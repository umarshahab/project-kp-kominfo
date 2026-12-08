
import logging
import json

import numpy as np
import pandas as pd
from scipy import stats

from django.core.cache import cache
from rest_framework.decorators import (
    api_view,
    permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework import status

from dashboard.views import get_regional_data
from prediction.data_adapter import (
    get_data_kelurahan,
    get_data_imunisasi,
    get_data_kesiapan,
    get_data_kesiapan_imunisasi,
    get_data_pertumbuhan_penduduk,
    get_data_tenaga_kerja,
)

from prediction.ml_service import get_prediction_engine

from ml_models.engine import (
    deskriptif_kelurahan,
    deteksi_outlier,
    korelasi,
    rekomendasi_dan_kesimpulan,
)


logger = logging.getLogger(__name__)

ANALYSIS_OVERVIEW_CACHE_KEY = "analysis:overview:v5"
ANALYSIS_CACHE_TTL = 60


def _kekuatan_korelasi(nilai):
    abs_v = abs(float(nilai))
    if abs_v >= 0.7:
        return "Kuat"
    if abs_v >= 0.4:
        return "Sedang"
    return "Lemah"


def build_enam_pertanyaan(
    df_kelurahan,
    hasil_cluster,
    profil_cluster,
    outlier_kelurahan,
    flags_outlier,
    hasil_deskriptif,
    df_imunisasi=None,
):
    """
    Menyusun 6 Pertanyaan Penelitian analitik:
    - P1: Integrasi Data dan Statistik Deskriptif
    - P2: Pearson dan Spearman Correlation (setelah koreksi BH/Holm)
    - P3: Pengelompokan Kelurahan (K-Means)
    - P4: Deteksi Outlier (IQR dan Modified Z-Score)
    - P5: Gap Analysis dan Rule-Based Screening
    - P6: Rule-Based Recommendation Engine (Insight, Rekomendasi & Kesimpulan)
    """

    df = df_kelurahan.copy()
    for col in [
        "penduduk_jumlah_penduduk",
        "bansos_pbi_jk",
        "bansos_pkh",
        "bansos_sembako",
        "disabilitas_grand_total",
    ]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    pop = df["penduduk_jumlah_penduduk"].replace(0, np.nan)
    df["total_bansos_per_1000"] = (
        (df["bansos_pbi_jk"] + df["bansos_pkh"] + df["bansos_sembako"]) / pop * 1000
    ).fillna(0.0)
    df["pbi_jk_per_1000"] = (df["bansos_pbi_jk"] / pop * 1000).fillna(0.0)
    df["pkh_per_1000"] = (df["bansos_pkh"] / pop * 1000).fillna(0.0)
    df["sembako_per_1000"] = (df["bansos_sembako"] / pop * 1000).fillna(0.0)
    df["disabilitas_per_1000"] = (df["disabilitas_grand_total"] / pop * 1000).fillna(0.0)

    # Gabungkan tenaga kerja & pertumbuhan penduduk tingkat kelurahan secara aman.
    try:
        df_kerja = get_data_tenaga_kerja()
        if df_kerja is not None and not df_kerja.empty:
            kel_kerja = df_kerja[df_kerja["tingkat_wilayah"] == "KELURAHAN"].copy()
            kel_kerja["total_penduduk_kerja"] = pd.to_numeric(
                kel_kerja["total_penduduk_kerja"], errors="coerce"
            ).fillna(0.0)
            kel_kerja["belum_bekerja"] = pd.to_numeric(
                kel_kerja["belum_bekerja"], errors="coerce"
            ).fillna(0.0)
            kel_kerja["persen_belum_bekerja"] = np.where(
                kel_kerja["total_penduduk_kerja"] > 0,
                kel_kerja["belum_bekerja"] / kel_kerja["total_penduduk_kerja"] * 100,
                0.0,
            )
            df = df.merge(
                kel_kerja[["kode_wilayah", "persen_belum_bekerja"]],
                on="kode_wilayah",
                how="left",
            )
    except Exception:
        logger.warning("Data tenaga kerja gagal digabung ke analisis P1/P2.", exc_info=True)

    if "persen_belum_bekerja" not in df.columns:
        df["persen_belum_bekerja"] = 0.0
    df["persen_belum_bekerja"] = df["persen_belum_bekerja"].fillna(0.0)

    try:
        df_pert = get_data_pertumbuhan_penduduk()
        if df_pert is not None and not df_pert.empty and "perubahan_penduduk_persen" in df_pert.columns:
            df_pert_sub = df_pert[["kode_wilayah", "perubahan_penduduk_persen"]].copy()
            df_pert_sub["perubahan_penduduk_persen"] = pd.to_numeric(
                df_pert_sub["perubahan_penduduk_persen"], errors="coerce"
            ).fillna(0.0)
            df = df.merge(df_pert_sub, on="kode_wilayah", how="left")
    except Exception:
        logger.warning("Data pertumbuhan penduduk gagal digabung ke analisis P1/P2.", exc_info=True)

    if "perubahan_penduduk_persen" not in df.columns:
        df["perubahan_penduduk_persen"] = 0.0
    df["perubahan_penduduk_persen"] = df["perubahan_penduduk_persen"].fillna(0.0)

    try:
        regional = get_regional_data() or []
    except Exception:
        regional = []

    jumlah_kelurahan = int(len(df))
    jumlah_kecamatan = int(len(regional)) if regional else int(df["kecamatan_induk"].nunique())

    kecamatan_names = sorted(
        {
            str(r.get("nama", "")).upper().strip()
            for r in regional
            if r.get("nama")
        }
        or set(df["kecamatan_induk"].astype(str).str.upper().str.strip().unique())
    )
    df["kec_upper"] = df["kecamatan_induk"].astype(str).str.upper().str.strip()
    reg_by_kec = {
        str(r.get("nama", "")).upper().strip(): r
        for r in regional
        if r.get("nama")
    }

    # P1: Integrasi Data dan Statistik Deskriptif (9 indikator x 7 kecamatan)
    def _p1_kel_sum_row(kode, label):
        nilai_kec = {
            kec: round(float(df.loc[df["kec_upper"] == kec, kode].sum()), 2)
            for kec in kecamatan_names
        }
        s = df[kode]
        return {
            "kode": kode,
            "kolom": kode,
            "indikator": label,
            "satuan": "jiwa",
            "kota": round(float(s.sum()), 2),
            "mean": round(float(s.mean()), 2) if len(s) else 0.0,
            "nilai_kecamatan": nilai_kec,
        }

    p1_tabel = [
        _p1_kel_sum_row("penduduk_jumlah_penduduk", "Jumlah Penduduk (Jiwa)"),
        _p1_kel_sum_row("bansos_pbi_jk", "Penerima Bantuan PBI-JK (Jiwa)"),
        _p1_kel_sum_row("bansos_pkh", "Penerima Bantuan PKH (Jiwa)"),
        _p1_kel_sum_row("bansos_sembako", "Penerima Bantuan Sembako (Jiwa)"),
        _p1_kel_sum_row("disabilitas_grand_total", "Penyandang Disabilitas (Jiwa)"),
        {
            "kode": "persen_belum_bekerja",
            "kolom": "persen_belum_bekerja",
            "indikator": "Tenaga Kerja Belum/Tidak Bekerja (%)",
            "satuan": "%",
            "kota": round(
                (
                    100.0
                    * sum(float(r.get("belum_bekerja") or 0) for r in regional)
                    / sum(float(r.get("tenaga_kerja_total") or 0) for r in regional)
                )
                if regional and sum(float(r.get("tenaga_kerja_total") or 0) for r in regional) > 0
                else float(df["persen_belum_bekerja"].mean() if len(df) else 0.0),
                2,
            ),
            "mean": round(float(df["persen_belum_bekerja"].mean() if len(df) else 0.0), 2),
            "nilai_kecamatan": {
                kec: round(
                    float(reg_by_kec[kec].get("persen_belum_bekerja", 0))
                    if kec in reg_by_kec
                    else float(df.loc[df["kec_upper"] == kec, "persen_belum_bekerja"].mean() or 0),
                    2,
                )
                for kec in kecamatan_names
            },
        },
        {
            "kode": "perubahan_penduduk_persen",
            "kolom": "perubahan_penduduk_persen",
            "indikator": "Pertumbuhan Penduduk (%)",
            "satuan": "%",
            "kota": round(float(df["perubahan_penduduk_persen"].mean() if len(df) else 0.0), 2),
            "mean": round(float(df["perubahan_penduduk_persen"].mean() if len(df) else 0.0), 2),
            "nilai_kecamatan": {
                kec: round(float(df.loc[df["kec_upper"] == kec, "perubahan_penduduk_persen"].mean() or 0), 2)
                for kec in kecamatan_names
            },
        },
    ]

    if regional:
        tot_rr_p1 = sum(float(r.get("ruang_rusak_sd_smp") or 0) for r in regional)
        tot_rt_p1 = sum(float(r.get("total_ruang_sd_smp") or 0) for r in regional)
        kota_rusak_p1 = round((100.0 * tot_rr_p1 / tot_rt_p1), 2) if tot_rt_p1 > 0 else 0.0
        p1_tabel.append({
            "kode": "persen_rusak_sd_smp",
            "kolom": "persen_rusak_sd_smp",
            "indikator": "Kerusakan Ruang Kelas SD–SMP (%)",
            "satuan": "%",
            "kota": kota_rusak_p1,
            "mean": kota_rusak_p1,
            "nilai_kecamatan": {
                kec: round(float(reg_by_kec[kec].get("persen_rusak_sd_smp", 0)), 2)
                if kec in reg_by_kec else "-"
                for kec in kecamatan_names
            },
        })
        tot_imu_p1 = sum(float(r.get("total_bayi_terimunisasi") or 0) for r in regional)
        p1_tabel.append({
            "kode": "total_bayi_terimunisasi",
            "kolom": "total_bayi_terimunisasi",
            "indikator": "Bayi Terimunisasi (Bayi)",
            "satuan": "bayi",
            "kota": round(tot_imu_p1, 0),
            "mean": round(tot_imu_p1 / max(len(regional), 1), 2),
            "nilai_kecamatan": {
                kec: round(float(reg_by_kec[kec].get("total_bayi_terimunisasi", 0)), 0)
                if kec in reg_by_kec else "-"
                for kec in kecamatan_names
            },
        })
    elif df_imunisasi is not None and not df_imunisasi.empty and "tingkat_wilayah" in df_imunisasi.columns:
        im_kec = df_imunisasi[df_imunisasi["tingkat_wilayah"] == "KECAMATAN"].copy()
        im_kec["kec_upper"] = im_kec["nama_wilayah"].astype(str).str.upper().str.strip()
        im_map = im_kec.set_index("kec_upper")["total_bayi_terimunisasi"].to_dict()
        tot_imu_p1 = float(im_kec["total_bayi_terimunisasi"].sum()) if not im_kec.empty else 0.0
        p1_tabel.append({
            "kode": "total_bayi_terimunisasi",
            "kolom": "total_bayi_terimunisasi",
            "indikator": "Bayi Terimunisasi (Bayi)",
            "satuan": "bayi",
            "kota": round(tot_imu_p1, 0),
            "mean": round(tot_imu_p1 / max(len(im_kec), 1), 2),
            "nilai_kecamatan": {
                kec: round(float(im_map.get(kec, 0)), 0) if kec in im_map else "-"
                for kec in kecamatan_names
            },
        })

    jumlah_indikator_p1 = len(p1_tabel)

    # P2: Korelasi Pearson dan Spearman + Koreksi BH/Holm (matriks x 7 kecamatan)
    pasangan_meta = [
        ("disabilitas_per_1000", "total_bansos_per_1000", "Disabilitas (/1000) vs Total Bansos (/1000)"),
        ("persen_belum_bekerja", "total_bansos_per_1000", "Belum/Tidak Bekerja (%) vs Total Bansos (/1000)"),
        ("penduduk_jumlah_penduduk", "total_bansos_per_1000", "Jumlah Penduduk vs Total Bansos (/1000)"),
        ("perubahan_penduduk_persen", "total_bansos_per_1000", "Pertumbuhan Penduduk (%) vs Total Bansos (/1000)"),
        ("pbi_jk_per_1000", "pkh_per_1000", "PBI-JK (/1000) vs PKH (/1000)"),
        ("pbi_jk_per_1000", "sembako_per_1000", "PBI-JK (/1000) vs Sembako (/1000)"),
    ]
    pasangan_aktif = [
        (x, y, label)
        for x, y, label in pasangan_meta
        if df[x].std() > 0 and df[y].std() > 0 and len(df) >= 4
    ]
    korelasi_hasil = []
    korelasi_df = None
    if pasangan_aktif:
        try:
            korelasi_df = korelasi(df, [(x, y) for x, y, _ in pasangan_aktif])
            label_by_pair = {(x, y): label for x, y, label in pasangan_aktif}
            for _, row in korelasi_df.iterrows():
                xcol, ycol = row["kolom_x"], row["kolom_y"]
                rho = float(row["spearman_rho"])
                r_val = float(row["pearson_r"])
                p_bh = float(row["spearman_p_bh"])
                p_holm = float(row["spearman_p_holm"])

                nilai_kec_corr = {}
                for kec in kecamatan_names:
                    sub = df[df["kec_upper"] == kec]
                    if (
                        len(sub) >= 4
                        and sub[xcol].astype(float).std() > 0
                        and sub[ycol].astype(float).std() > 0
                    ):
                        rho_k, _ = stats.spearmanr(
                            sub[xcol].to_numpy(dtype=float),
                            sub[ycol].to_numpy(dtype=float),
                        )
                        nilai_kec_corr[kec] = (
                            round(float(rho_k), 3) if np.isfinite(rho_k) else "-"
                        )
                    else:
                        nilai_kec_corr[kec] = "-"

                korelasi_hasil.append({
                    "kode": f"{xcol}__{ycol}",
                    "kolom": f"{xcol}__{ycol}",
                    "indikator": label_by_pair.get((xcol, ycol), f"{xcol} vs {ycol}"),
                    "satuan": "corr",
                    "kota": round(rho, 3),
                    "pearson_r": round(r_val, 3),
                    "pearson_p_bh": round(float(row["pearson_p_bh"]), 4),
                    "spearman_rho": round(rho, 3),
                    "spearman_p_bh": round(p_bh, 4),
                    "spearman_p_holm": round(p_holm, 4),
                    "arah": "Positif" if rho >= 0 else "Negatif",
                    "kekuatan": _kekuatan_korelasi(rho),
                    "signifikan_bh": p_bh < 0.05,
                    "signifikan_holm": p_holm < 0.05,
                    "nilai_kecamatan": nilai_kec_corr,
                })
            korelasi_hasil.sort(key=lambda item: abs(item["spearman_rho"]), reverse=True)
        except Exception:
            logger.warning("Korelasi BH/Holm gagal dihitung.", exc_info=True)

    sig_bh_count = sum(1 for k in korelasi_hasil if k["signifikan_bh"])
    sig_holm_count = sum(1 for k in korelasi_hasil if k["signifikan_holm"])

    # P3: K-Means Clustering (matriks indikator klaster x 7 kecamatan)
    distribusi_c = hasil_cluster["cluster_d_k2"].value_counts().to_dict()
    c1_count = int(distribusi_c.get("C1", 0))
    c2_count = int(distribusi_c.get("C2", 0))

    df_cl = df.merge(
        hasil_cluster[["kode_wilayah", "cluster_d_k2"]],
        on="kode_wilayah",
        how="left",
    )
    p3_matrix_rows = [
        {
            "kode": "jumlah_kelurahan",
            "indikator": "Jumlah Kelurahan (n)",
            "satuan": "kelurahan",
            "kota": int(len(df_cl)),
            "nilai_kecamatan": {
                kec: int((df_cl["kec_upper"] == kec).sum()) for kec in kecamatan_names
            },
        },
        {
            "kode": "cluster_c1",
            "indikator": "Klaster C1 — Tinggi Relatif (Kelurahan)",
            "satuan": "kelurahan",
            "kota": c1_count,
            "nilai_kecamatan": {
                kec: int(((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C1")).sum())
                for kec in kecamatan_names
            },
        },
        {
            "kode": "cluster_c2",
            "indikator": "Klaster C2 — Rendah Relatif (Kelurahan)",
            "satuan": "kelurahan",
            "kota": c2_count,
            "nilai_kecamatan": {
                kec: int(((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C2")).sum())
                for kec in kecamatan_names
            },
        },
        {
            "kode": "proporsi_c1",
            "indikator": "Proporsi Klaster C1 (%)",
            "satuan": "%",
            "kota": round(100.0 * c1_count / max(len(df_cl), 1), 1),
            "nilai_kecamatan": {
                kec: round(
                    100.0
                    * ((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C1")).sum()
                    / max((df_cl["kec_upper"] == kec).sum(), 1),
                    1,
                )
                for kec in kecamatan_names
            },
        },
        {
            "kode": "avg_penduduk",
            "indikator": "Rata-rata Penduduk / Kelurahan (Jiwa)",
            "satuan": "jiwa",
            "kota": round(float(df_cl["penduduk_jumlah_penduduk"].mean()), 1),
            "nilai_kecamatan": {
                kec: round(float(df_cl.loc[df_cl["kec_upper"] == kec, "penduduk_jumlah_penduduk"].mean() or 0), 1)
                for kec in kecamatan_names
            },
        },
        {
            "kode": "avg_pbi_per_1000",
            "indikator": "Rata-rata PBI-JK / 1.000 Penduduk",
            "satuan": "per1000",
            "kota": round(float(df_cl["pbi_jk_per_1000"].mean()), 1),
            "nilai_kecamatan": {
                kec: round(float(df_cl.loc[df_cl["kec_upper"] == kec, "pbi_jk_per_1000"].mean() or 0), 1)
                for kec in kecamatan_names
            },
        },
        {
            "kode": "avg_pkh_per_1000",
            "indikator": "Rata-rata PKH / 1.000 Penduduk",
            "satuan": "per1000",
            "kota": round(float(df_cl["pkh_per_1000"].mean()), 1),
            "nilai_kecamatan": {
                kec: round(float(df_cl.loc[df_cl["kec_upper"] == kec, "pkh_per_1000"].mean() or 0), 1)
                for kec in kecamatan_names
            },
        },
        {
            "kode": "avg_sembako_per_1000",
            "indikator": "Rata-rata Sembako / 1.000 Penduduk",
            "satuan": "per1000",
            "kota": round(float(df_cl["sembako_per_1000"].mean()), 1),
            "nilai_kecamatan": {
                kec: round(float(df_cl.loc[df_cl["kec_upper"] == kec, "sembako_per_1000"].mean() or 0), 1)
                for kec in kecamatan_names
            },
        },
        {
            "kode": "avg_disabilitas_per_1000",
            "indikator": "Rata-rata Disabilitas / 1.000 Penduduk",
            "satuan": "per1000",
            "kota": round(float(df_cl["disabilitas_per_1000"].mean()), 1),
            "nilai_kecamatan": {
                kec: round(float(df_cl.loc[df_cl["kec_upper"] == kec, "disabilitas_per_1000"].mean() or 0), 1)
                for kec in kecamatan_names
            },
        },
        {
            "kode": "klaster_dominan",
            "indikator": "Klaster Dominan",
            "satuan": "cluster",
            "kota": "C1" if c1_count > c2_count else ("C2" if c2_count > c1_count else "Seimbang"),
            "nilai_kecamatan": {
                kec: (
                    "C1"
                    if ((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C1")).sum()
                    > ((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C2")).sum()
                    else (
                        "C2"
                        if ((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C2")).sum()
                        > ((df_cl["kec_upper"] == kec) & (df_cl["cluster_d_k2"] == "C1")).sum()
                        else "Seimbang"
                    )
                )
                for kec in kecamatan_names
            },
        },
    ]

    # P4: Deteksi Outlier (IQR & Modified Z-Score / MAD) — matriks indikator outlier x 7 kecamatan
    jumlah_kelurahan_outlier = len(outlier_kelurahan)
    jumlah_flag_outlier = len(flags_outlier)

    def _flag_count_kec(kec, ind_name=None):
        return sum(
            1
            for f in flags_outlier
            if str(f.get("kecamatan_induk", "")).upper().strip() == kec
            and (ind_name is None or f.get("indikator") == ind_name)
        )

    def _kel_names_kec(kec):
        names = [
            str(o.get("nama_sumber", ""))
            for o in outlier_kelurahan
            if str(o.get("kecamatan_induk", "")).upper().strip() == kec and o.get("nama_sumber")
        ]
        return ", ".join(names) if names else "-"

    p4_matrix_rows = [
        {
            "kode": "jumlah_kelurahan_outlier",
            "indikator": "Jumlah Kelurahan Outlier",
            "satuan": "kelurahan",
            "kota": jumlah_kelurahan_outlier,
            "nilai_kecamatan": {
                kec: sum(
                    1
                    for o in outlier_kelurahan
                    if str(o.get("kecamatan_induk", "")).upper().strip() == kec
                )
                for kec in kecamatan_names
            },
        },
        {
            "kode": "total_flag_outlier",
            "indikator": "Total Flag Outlier (IQR & MAD)",
            "satuan": "flag",
            "kota": jumlah_flag_outlier,
            "nilai_kecamatan": {kec: _flag_count_kec(kec) for kec in kecamatan_names},
        },
        {
            "kode": "flag_pbi_jk",
            "indikator": "Flag Outlier Bantuan PBI-JK",
            "satuan": "flag",
            "kota": sum(1 for f in flags_outlier if f.get("indikator") == "PBI-JK"),
            "nilai_kecamatan": {kec: _flag_count_kec(kec, "PBI-JK") for kec in kecamatan_names},
        },
        {
            "kode": "flag_pkh",
            "indikator": "Flag Outlier Bantuan PKH",
            "satuan": "flag",
            "kota": sum(1 for f in flags_outlier if f.get("indikator") == "PKH"),
            "nilai_kecamatan": {kec: _flag_count_kec(kec, "PKH") for kec in kecamatan_names},
        },
        {
            "kode": "flag_sembako",
            "indikator": "Flag Outlier Bantuan Sembako",
            "satuan": "flag",
            "kota": sum(1 for f in flags_outlier if f.get("indikator") == "Sembako"),
            "nilai_kecamatan": {kec: _flag_count_kec(kec, "Sembako") for kec in kecamatan_names},
        },
        {
            "kode": "flag_disabilitas",
            "indikator": "Flag Outlier Disabilitas",
            "satuan": "flag",
            "kota": sum(1 for f in flags_outlier if f.get("indikator") == "Disabilitas"),
            "nilai_kecamatan": {kec: _flag_count_kec(kec, "Disabilitas") for kec in kecamatan_names},
        },
        {
            "kode": "daftar_kelurahan_outlier",
            "indikator": "Kelurahan Terdeteksi Outlier",
            "satuan": "text",
            "kota": f"{jumlah_kelurahan_outlier} kelurahan",
            "nilai_kecamatan": {kec: _kel_names_kec(kec) for kec in kecamatan_names},
        },
    ]

    # P5: Gap Analysis dan Rule-Based Screening antar kecamatan
    out_counts_kec = {}
    for item in outlier_kelurahan:
        kec = str(item.get("kecamatan_induk", "")).upper().strip()
        if kec:
            out_counts_kec[kec] = out_counts_kec.get(kec, 0) + 1

    tot_rusak = sum(float(r.get("ruang_rusak_sd_smp") or 0) for r in regional)
    tot_ruang = sum(float(r.get("total_ruang_sd_smp") or 0) for r in regional)
    kota_rusak_pct = (100.0 * tot_rusak / tot_ruang) if tot_ruang > 0 else 0.0

    tot_bb = sum(float(r.get("belum_bekerja") or 0) for r in regional)
    tot_tk = sum(float(r.get("tenaga_kerja_total") or 0) for r in regional)
    kota_kerja_pct = (100.0 * tot_bb / tot_tk) if tot_tk > 0 else 0.0

    tot_bansos = sum(float(r.get("total_bansos") or 0) for r in regional)
    tot_pop = sum(float(r.get("penduduk") or 0) for r in regional)
    kota_bansos_pct = (100.0 * tot_bansos / tot_pop) if tot_pop > 0 else 0.0

    p5_kecamatan_rows = []
    screened_engine_rows = []
    for r in regional:
        nama_kec = str(r.get("nama", "")).upper().strip()
        persen_rusak = round(float(r.get("persen_rusak_sd_smp") or 0), 2)
        persen_kerja = round(float(r.get("persen_belum_bekerja") or 0), 2)
        persen_bansos = round(float(r.get("rasio_penerima_bansos") or 0), 2)
        gap_kerusakan = round(persen_rusak - kota_rusak_pct, 2)
        gap_kerja = round(persen_kerja - kota_kerja_pct, 2)
        gap_bansos = round(persen_bansos - kota_bansos_pct, 2)
        kel_bertanda = int(out_counts_kec.get(nama_kec, 0))

        sinyal_gap = int(gap_kerusakan > 0) + int(gap_kerja > 0)
        if sinyal_gap > 0 and kel_bertanda > 0:
            kategori_screening = "GAP_DAN_OUTLIER_TERAMATI"
        elif sinyal_gap > 0:
            kategori_screening = "HANYA_GAP_TERAMATI"
        elif kel_bertanda > 0:
            kategori_screening = "HANYA_OUTLIER_TERAMATI"
        else:
            kategori_screening = "TIDAK_ADA_SINYAL_GAP"

        p5_kecamatan_rows.append({
            "nama_kecamatan": nama_kec,
            "kerusakan_sd_smp_persen": persen_rusak,
            "gap_kerusakan_pp": gap_kerusakan,
            "belum_bekerja_persen": persen_kerja,
            "gap_kerja_pp": gap_kerja,
            "rasio_bansos": persen_bansos,
            "gap_bansos_pp": gap_bansos,
            "kelurahan_bertanda": kel_bertanda,
            "jumlah_sinyal": sinyal_gap,
            "kategori_screening": kategori_screening,
        })
        screened_engine_rows.append({
            "nama_kecamatan": nama_kec,
            "gap_kerusakan_pp": gap_kerusakan,
            "gap_idl_pp": 0.0,
            "kelurahan_bertanda": kel_bertanda,
        })

    p5_kecamatan_rows.sort(key=lambda item: item["nama_kecamatan"])
    kecamatan_gap = [
        row["nama_kecamatan"].title()
        for row in p5_kecamatan_rows
        if row["jumlah_sinyal"] > 0
    ]
    kecamatan_outlier = [
        row["nama_kecamatan"].title()
        for row in p5_kecamatan_rows
        if row["kelurahan_bertanda"] > 0
    ]
    total_sinyal_gap = sum(row["jumlah_sinyal"] for row in p5_kecamatan_rows)

    p5_matrix_rows = [
        {
            "kode": "kerusakan_sd_smp_persen",
            "indikator": "Kerusakan Ruang Kelas SD–SMP (%)",
            "satuan": "%",
            "kota": round(kota_rusak_pct, 2),
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["kerusakan_sd_smp_persen"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "gap_kerusakan_pp",
            "indikator": "Gap Kerusakan SD–SMP vs Kota (pp)",
            "satuan": "pp",
            "kota": 0.0,
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["gap_kerusakan_pp"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "belum_bekerja_persen",
            "indikator": "Tenaga Kerja Belum/Tidak Bekerja (%)",
            "satuan": "%",
            "kota": round(kota_kerja_pct, 2),
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["belum_bekerja_persen"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "gap_kerja_pp",
            "indikator": "Gap Belum/Tidak Bekerja vs Kota (pp)",
            "satuan": "pp",
            "kota": 0.0,
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["gap_kerja_pp"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "rasio_bansos",
            "indikator": "Rasio Penerima Bansos (%)",
            "satuan": "%",
            "kota": round(kota_bansos_pct, 2),
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["rasio_bansos"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "gap_bansos_pp",
            "indikator": "Gap Rasio Bansos vs Kota (pp)",
            "satuan": "pp",
            "kota": 0.0,
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["gap_bansos_pp"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "kelurahan_bertanda",
            "indikator": "Kelurahan Outlier (IQR/MAD)",
            "satuan": "kelurahan",
            "kota": sum(row["kelurahan_bertanda"] for row in p5_kecamatan_rows),
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["kelurahan_bertanda"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "jumlah_sinyal",
            "indikator": "Jumlah Sinyal Kesenjangan",
            "satuan": "sinyal",
            "kota": total_sinyal_gap,
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["jumlah_sinyal"]
                for row in p5_kecamatan_rows
            },
        },
        {
            "kode": "kategori_screening",
            "indikator": "Status Rule-Based Screening",
            "satuan": "status",
            "kota": "-",
            "nilai_kecamatan": {
                row["nama_kecamatan"]: row["kategori_screening"]
                for row in p5_kecamatan_rows
            },
        },
    ] if p5_kecamatan_rows else []

    # P6: Rule-Based Recommendation Engine (Insight, Rekomendasi & Kesimpulan)
    screened_df = (
        pd.DataFrame(screened_engine_rows)
        if screened_engine_rows
        else pd.DataFrame(
            columns=["nama_kecamatan", "gap_kerusakan_pp", "gap_idl_pp", "kelurahan_bertanda"]
        )
    )
    tinjau_df = (
        pd.DataFrame(outlier_kelurahan)
        if outlier_kelurahan
        else pd.DataFrame(
            columns=[
                "kode_wilayah",
                "nama_sumber",
                "kecamatan_induk",
                "jumlah_kondisi_terdeteksi",
                "indikator_terdeteksi",
            ]
        )
    )

    hasil_engine = rekomendasi_dan_kesimpulan(
        screened=screened_df,
        klaster=hasil_cluster,
        tinjau=tinjau_df,
        korelasi_df=korelasi_df,
    )
    p6_insights = dataframe_to_records(hasil_engine.get("insight"))
    p6_rekomendasi = dataframe_to_records(hasil_engine.get("rekomendasi"))
    p6_kesimpulan = dataframe_to_records(hasil_engine.get("kesimpulan"))

    return [
        {
            "id": "P1",
            "judul": "1. Integrasi Data & Statistik Deskriptif",
            "jenis": "Analisis Perhitungan",
            "metode": "Integrasi Data dan Statistik Deskriptif",
            "pertanyaan": (
                "Bagaimana kondisi dan karakteristik indikator pembangunan multisektor "
                "pada tingkat kecamatan dan kelurahan di Kota Dumai?"
            ),
            "ringkasan": (
                f"{jumlah_indikator_p1} indikator lintas sektor terintegrasi pada "
                f"{jumlah_kecamatan} kecamatan dan {jumlah_kelurahan} kelurahan di Kota Dumai."
            ),
            "catatan": "Statistik deskriptif menyajikan nilai agregat maupun rata-rata indikator aktual pada Kota Dumai dan masing-masing 7 kecamatan.",
            "kecamatan_list": kecamatan_names,
            "tabel": p1_tabel,
        },
        {
            "id": "P2",
            "judul": "2. Hubungan Statistik Antarindikator",
            "jenis": "Analisis Perhitungan",
            "metode": "Pearson dan Spearman Correlation",
            "pertanyaan": (
                "Bagaimana hubungan statistik antarindikator pembangunan multisektor di Kota Dumai?"
            ),
            "ringkasan": (
                f"Dari {len(korelasi_hasil)} pasangan indikator yang diuji, {sig_bh_count} signifikan setelah koreksi BH "
                f"dan {sig_holm_count} signifikan setelah koreksi Holm (p < 0,05); "
                f"asosiasi terkuat pada {korelasi_hasil[0]['indikator']} "
                f"(Spearman ρ = {korelasi_hasil[0]['spearman_rho']}, Pearson r = {korelasi_hasil[0]['pearson_r']})."
                if korelasi_hasil
                else "Hasil korelasi dan signifikansi statistik setelah koreksi BH/Holm belum tersedia."
            ),
            "catatan": "Kolom Kota Dumai menampilkan Spearman ρ (36 kelurahan) beserta koreksi BH/Holm; kolom kecamatan menampilkan Spearman ρ antarkelurahan di tiap kecamatan (n = 4–7).",
            "jumlah_signifikan_bh": sig_bh_count,
            "jumlah_signifikan_holm": sig_holm_count,
            "kecamatan_list": kecamatan_names,
            "tabel": korelasi_hasil,
        },
        {
            "id": "P3",
            "judul": "3. Pengelompokan Kelurahan (K-Means)",
            "jenis": "Model AI (Machine Learning)",
            "metode": "K-Means",
            "pertanyaan": (
                "Bagaimana pengelompokan kelurahan berdasarkan kemiripan karakteristik indikator "
                "administratif menggunakan K-Means Clustering?"
            ),
            "ringkasan": (
                f"2 cluster: C1 ({c1_count} kelurahan: BANSOS & disabilitas tercatat cenderung lebih tinggi dibanding prediksi penduduk) "
                f"dan C2 ({c2_count} kelurahan: cenderung lebih rendah dibanding prediksi penduduk)."
            ),
            "catatan": "K-Means D-Residual K2 adalah satu-satunya model AI. Tabel merinci sebaran cluster C1/C2 dan rata-rata indikator per 1.000 penduduk di tiap kecamatan.",
            "kecamatan_list": kecamatan_names,
            "tabel": p3_matrix_rows,
        },
        {
            "id": "P4",
            "judul": "4. Deteksi Outlier Indikator Administratif",
            "jenis": "Analisis Perhitungan",
            "metode": "IQR dan Modified Z-Score",
            "pertanyaan": (
                "Kelurahan mana saja yang menunjukkan nilai indikator administratif tidak biasa "
                "berdasarkan metode deteksi outlier?"
            ),
            "ringkasan": (
                f"{jumlah_kelurahan_outlier} kelurahan dengan {jumlah_flag_outlier} flag outlier "
                f"terdeteksi menggunakan batas IQR (1,5) dan Modified Z-Score / MAD (3,5)."
            ),
            "catatan": "Nilai ekstrem belum tentu kesalahan pencatatan; tabel merinci jumlah kelurahan dan flag outlier per indikator di masing-masing kecamatan.",
            "kecamatan_list": kecamatan_names,
            "kelurahan_outlier": outlier_kelurahan,
            "tabel": p4_matrix_rows,
        },
        {
            "id": "P5",
            "judul": "5. Kesenjangan Kecamatan & Screening",
            "jenis": "Analisis Perhitungan",
            "metode": "Gap Analysis dan Rule-Based Screening",
            "pertanyaan": (
                "Kecamatan mana saja yang menunjukkan kesenjangan indikator pembangunan relatif "
                "terhadap agregat Kota Dumai?"
            ),
            "ringkasan": (
                f"{total_sinyal_gap} sinyal kesenjangan indikator pada {', '.join(kecamatan_gap)}"
                + (
                    f"; outlier kelurahan teramati di {', '.join(kecamatan_outlier)}."
                    if kecamatan_outlier
                    else "."
                )
                if kecamatan_gap
                else "Belum ditemukan sinyal kesenjangan antar kecamatan."
            ),
            "catatan": "Gap dihitung terhadap agregat Kota Dumai (bukan rata-rata 7 kecamatan) dan dipadukan dengan rule-based screening outlier kelurahan.",
            "total_sinyal_gap": total_sinyal_gap,
            "kecamatan_list": p5_kecamatan_rows,
            "tabel": p5_matrix_rows,
        },
        {
            "id": "P6",
            "judul": "6. Otomasi Insight, Rekomendasi & Kesimpulan",
            "jenis": "Analisis Perhitungan",
            "metode": "Rule-Based Recommendation Engine",
            "pertanyaan": (
                "Bagaimana hasil analisis multisektor dapat diolah secara otomatis menjadi "
                "identifikasi permasalahan, insight, rekomendasi kegiatan, dan kesimpulan?"
            ),
            "ringkasan": (
                f"{len(p6_insights)} insight, {len(p6_rekomendasi)} rekomendasi kegiatan, "
                f"dan {len(p6_kesimpulan)} poin kesimpulan disusun otomatis oleh Rule-Based Engine."
            ),
            "catatan": "Seluruh insight dan rekomendasi berstatus USULAN_BELUM_DIVALIDASI_INSTANSI dan menjadi bahan verifikasi perangkat daerah.",
            "jumlah_insight": len(p6_insights),
            "jumlah_rekomendasi": len(p6_rekomendasi),
            "kesimpulan_sections": p6_kesimpulan,
            "tabel": p6_rekomendasi,
        },
    ]


# ============================================================
# HELPER SERIALISASI
# ============================================================

def dataframe_to_records(data):
    """
    Mengubah DataFrame menjadi list dictionary JSON-safe.
    Nilai NaN akan dikonversi menjadi null.
    """

    if data is None:
        return []

    if isinstance(data, pd.DataFrame):
        return json.loads(
            data.to_json(
                orient="records",
                date_format="iso"
            )
        )

    if isinstance(data, list):
        return data

    return data


def build_cluster_profile(df_kelurahan, hasil_cluster):
    """
    Menghitung distribusi dan profil deskriptif
    K-Means D-Residual K2 untuk halaman Insight.
    Tidak membuat atau menyimpan rekomendasi.
    """

    kolom_numerik = [
        "penduduk_jumlah_penduduk",
        "bansos_pbi_jk",
        "bansos_pkh",
        "bansos_sembako",
        "disabilitas_grand_total",
    ]

    kolom_wajib = [
        "kode_wilayah",
        "cluster_d_k2",
    ]

    for kolom in kolom_wajib:
        if kolom not in hasil_cluster.columns:
            raise ValueError(
                f"Kolom hasil cluster tidak tersedia: {kolom}"
            )

    for kolom in ["kode_wilayah", *kolom_numerik]:
        if kolom not in df_kelurahan.columns:
            raise ValueError(
                f"Kolom data kelurahan tidak tersedia: {kolom}"
            )

    if hasil_cluster["kode_wilayah"].duplicated().any():
        raise ValueError("Kode wilayah cluster duplikat.")

    df = df_kelurahan.merge(
        hasil_cluster[["kode_wilayah", "cluster_d_k2"]],
        on="kode_wilayah",
        how="left",
        validate="one_to_one",
    )

    if df["cluster_d_k2"].isna().any():
        raise ValueError(
            "Ada kelurahan yang belum memiliki cluster."
        )

    for kolom in kolom_numerik:
        df[kolom] = pd.to_numeric(
            df[kolom], errors="coerce"
        )

    if df[kolom_numerik].isna().any().any():
        raise ValueError(
            "Data numerik profil cluster tidak lengkap."
        )

    if (df["penduduk_jumlah_penduduk"] <= 0).any():
        raise ValueError("Jumlah penduduk harus lebih dari nol.")

    indikator = {
        "bansos_pbi_jk": "PBI-JK",
        "bansos_pkh": "PKH",
        "bansos_sembako": "Sembako",
        "disabilitas_grand_total": "Disabilitas",
    }

    # Hitung rasio per 1.000 penduduk.
    for kolom in indikator:
        df[f"{kolom}_per_1000"] = (
            df[kolom] /
            df["penduduk_jumlah_penduduk"]
        ) * 1000

    kolom_profil = [
        "penduduk_jumlah_penduduk",
        *[f"{kolom}_per_1000" for kolom in indikator],
    ]

    grouped = df.groupby("cluster_d_k2", sort=True)

    mean = grouped[kolom_profil].mean().round(2)
    median = grouped[kolom_profil].median().round(2)
    counts = grouped.size()

    jumlah_kelurahan = len(df)
    profil = []

    for cluster in counts.index:
        jumlah = int(counts.loc[cluster])

        rata_rata = {}
        nilai_median = {}

        for kolom in kolom_profil:
            nama = indikator.get(
                kolom.replace("_per_1000", ""),
                "Jumlah penduduk"
            )

            key = (
                "jumlah_penduduk"
                if kolom == "penduduk_jumlah_penduduk"
                else kolom.replace("_per_1000", "")
            )

            satuan = (
                "jiwa"
                if kolom == "penduduk_jumlah_penduduk"
                else "per_1000_penduduk"
            )

            rata_rata[key] = {
                "nilai": float(mean.loc[cluster, kolom]),
                "label": nama,
                "satuan": satuan,
            }

            nilai_median[key] = float(
                median.loc[cluster, kolom]
            )

        profil.append({
            "cluster": str(cluster),
            "jumlah_kelurahan": jumlah,
            "persentase": round(
                jumlah / jumlah_kelurahan * 100, 2
            ),
            "rata_rata": rata_rata,
            "median": nilai_median,
        })

    return {
        "metode": "K-Means D-Residual K2",
        "jumlah_kelurahan": jumlah_kelurahan,
        "jumlah_cluster": len(profil),
        "distribusi": [
            {
                "cluster": item["cluster"],
                "jumlah": item["jumlah_kelurahan"],
                "persentase": item["persentase"],
            }
            for item in profil
        ],
        "profil": profil,
        "keterangan": (
            "Profil cluster merupakan statistik deskriptif "
            "kelompok kelurahan. Label cluster bukan tingkat "
            "kemiskinan atau penetapan prioritas."
        ),
    }



# ============================================================
# ANALYSIS OVERVIEW
# ============================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def analysis_overview(request):
    """
    Ringkasan analisis data kelurahan Kota Dumai.

    Fitur:
    - Clustering K-Means
    - Statistik deskriptif
    - Deteksi outlier
    - Data imunisasi kecamatan
    """

    try:
        force_refresh = (
            request.query_params.get("refresh") in ("1", "true")
            or request.query_params.get("force") in ("1", "true")
        )

        if not force_refresh:
            cached_payload = cache.get(ANALYSIS_OVERVIEW_CACHE_KEY)
            if cached_payload is not None:
                return Response(cached_payload)

        # ----------------------------------------------------
        # 1. VALIDASI DATA KELURAHAN (SATU QUERY SAJA)
        # ----------------------------------------------------

        df_kelurahan = get_data_kelurahan()
        readiness = get_data_kesiapan(df=df_kelurahan)

        if not readiness["siap"]:
            return Response({
                "success": False,
                "message": (
                    "Data belum memenuhi persyaratan analisis."
                ),
                "kesiapan_data": readiness,
            }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        # ----------------------------------------------------
        # 2. MEMUAT MODEL ML
        # ----------------------------------------------------

        engine = get_prediction_engine()

        bundle = engine.bundle

        # ----------------------------------------------------
        # 3. PREDIKSI CLUSTER
        # ----------------------------------------------------

        hasil_cluster = engine.prediksi_kmeans(
            df_kelurahan
        )

        if (
            not isinstance(hasil_cluster, pd.DataFrame)
            or "cluster_d_k2" not in hasil_cluster.columns
        ):
            raise ValueError(
                "Output model tidak memiliki kolom cluster_d_k2."
            )

        # ----------------------------------------------------
        # 4. STATISTIK DESKRIPTIF
        # ----------------------------------------------------

        hasil_deskriptif = deskriptif_kelurahan(
            df_kelurahan
        )

        # ----------------------------------------------------
        # 5. DETEKSI OUTLIER
        # ----------------------------------------------------

        hasil_outlier = deteksi_outlier(
            df_kelurahan
        )

        outlier_detail = dataframe_to_records(
            hasil_outlier.get("detail")
        )

        flags_outlier = dataframe_to_records(
            hasil_outlier.get("flags")
        )

        outlier_kelurahan = dataframe_to_records(
            hasil_outlier.get("kelurahan_tinjau")
        )

        # ----------------------------------------------------
        # 6. DISTRIBUSI CLUSTER
        # ----------------------------------------------------

        distribusi = (
            hasil_cluster["cluster_d_k2"]
            .value_counts()
            .sort_index()
            .to_dict()
        )

        distribusi = {
            str(cluster): int(jumlah)
            for cluster, jumlah in distribusi.items()
        }

        # 6A. PROFIL KARAKTERISTIK CLUSTER

        profil_cluster = build_cluster_profile(
            df_kelurahan,
            hasil_cluster,
        )

        # ----------------------------------------------------
        # 7. DATA IMUNISASI & 6 PERTANYAAN PENELITIAN (P1–P6)
        # ----------------------------------------------------

        df_imunisasi = get_data_imunisasi()
        readiness_imunisasi = (
            get_data_kesiapan_imunisasi(df=df_imunisasi)
        )

        if readiness_imunisasi["siap"]:
            hasil_imunisasi = dataframe_to_records(
                df_imunisasi
            )
        else:
            hasil_imunisasi = []

        enam_pertanyaan = build_enam_pertanyaan(
            df_kelurahan,
            hasil_cluster,
            profil_cluster,
            outlier_kelurahan,
            flags_outlier,
            hasil_deskriptif,
            df_imunisasi=df_imunisasi,
        )

        # ----------------------------------------------------
        # 8. STATUS MODEL DAN PERINGATAN
        # ----------------------------------------------------

        status_model = bundle.get("status")

        peringatan_model = [
            (
                "Interpretasi cluster C1 dan C2 perlu mengacu "
                "pada dokumentasi tim ML."
            ),
        ]

        # ----------------------------------------------------
        # 9. RESPONSE API
        # ----------------------------------------------------

        payload = {

            "success": True,

            "versi": "prototype-0.2",

            "model": bundle.get("nama_model"),

            "status_model": status_model,

            "status_analisis": (
                "USULAN_BELUM_DIVALIDASI_INSTANSI"
            ),

            # ------------------------------------------------
            # RINGKASAN
            # ------------------------------------------------

            "ringkasan": {

                "jumlah_kecamatan": (
                    readiness["jumlah_kecamatan"]
                ),

                "jumlah_kelurahan": (
                    readiness["jumlah_kelurahan"]
                ),

                "jumlah_cluster": (
                    bundle.get("jumlah_cluster")
                ),

                "distribusi_cluster": distribusi,

                "jumlah_kelurahan_outlier": (
                    len(outlier_kelurahan)
                ),

                "jumlah_flag_outlier": (
                    len(flags_outlier)
                ),

                "jumlah_detail_outlier": (
                    len(outlier_detail)
                ),

                "jumlah_wilayah_imunisasi": (
                    readiness_imunisasi.get(
                        "jumlah_baris", 0
                    )
                ),

                "jumlah_kecamatan_imunisasi": (
                    readiness_imunisasi.get(
                        "jumlah_kecamatan", 0
                    )
                ),

                "jumlah_kota_imunisasi": (
                    readiness_imunisasi.get(
                        "jumlah_kota", 0
                    )
                ),
            },

            # HASIL CLUSTER 
            "hasil_cluster": dataframe_to_records(
                hasil_cluster
            ),

            # PROFIL KARAKTERISTIK CLUSTER

            "profil_cluster": profil_cluster,

            # 6 PERTANYAAN PENELITIAN (P1–P6) + alias lama untuk kompatibilitas
            "enam_pertanyaan": enam_pertanyaan,
            "lima_pertanyaan": enam_pertanyaan,

            # ------------------------------------------------
            # STATISTIK DESKRIPTIF
            # ------------------------------------------------

            "statistik_deskriptif": dataframe_to_records(
                hasil_deskriptif
            ),

            # ------------------------------------------------
            # HASIL OUTLIER
            # ------------------------------------------------

            "outlier": {

                "jumlah_detail": len(outlier_detail),

                "jumlah_flags": len(flags_outlier),

                "jumlah_kelurahan_tinjau": (
                    len(outlier_kelurahan)
                ),

                "detail": outlier_detail,

                "flags": flags_outlier,

                "kelurahan_tinjau": outlier_kelurahan,
            },

            # ------------------------------------------------
            # DATA IMUNISASI
            # ------------------------------------------------

            "imunisasi": {

                "siap": readiness_imunisasi["siap"],

                "keterangan": (
                    readiness_imunisasi["pesan"]
                ),

                "persentase_idl_tersedia": False,

                "data": hasil_imunisasi,
            },

            # ------------------------------------------------
            # PERINGATAN
            # ------------------------------------------------

            "peringatan": peringatan_model,

            # ------------------------------------------------
            # CATATAN ANALISIS
            # ------------------------------------------------

            "catatan": [

                "Hasil cluster merupakan analisis pola data.",

                (
                    "Label C1 dan C2 belum diinterpretasikan "
                    "sebagai tingkat prioritas."
                ),

                (
                    "Outlier merupakan indikasi statistik "
                    "yang memerlukan pemeriksaan lebih lanjut."
                ),

                (
                    "Outlier bukan bukti kesalahan data "
                    "atau masalah sosial."
                ),

                (
                    "Hasil analisis belum divalidasi "
                    "oleh instansi terkait."
                ),

                (
                    "Analisis gap pendidikan belum dijalankan "
                    "karena tabel kerusakan sarana pendidikan "
                    "masih kosong."
                ),

                (
                    "Persentase IDL belum dapat dihitung "
                    "karena data sasaran bayi belum tersedia."
                ),

            ],

        }

        cache.set(ANALYSIS_OVERVIEW_CACHE_KEY, payload, ANALYSIS_CACHE_TTL)

        return Response(payload)

    except (ValueError, TypeError, KeyError) as exc:

        logger.exception(
            "Validasi atau pemrosesan analisis SITUAH gagal."
        )

        return Response({

            "success": False,

            "message": str(exc),

        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    except Exception:

        logger.exception(
            "Gagal menjalankan analisis SITUAH."
        )

        return Response({

            "success": False,

            "message": (
                "Terjadi kesalahan saat menjalankan analisis."
            ),

        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ============================================================
# ANALYSIS READINESS
# ============================================================

@api_view(["GET"])
@permission_classes([IsAuthenticated])
def analysis_readiness(request):
    """
    Memeriksa kesiapan seluruh sumber data analisis SITUAH.
    """

    try:

        # ----------------------------------------------------
        # 1. KESIAPAN DATA KELURAHAN
        # ----------------------------------------------------

        readiness = get_data_kesiapan()

        # ----------------------------------------------------
        # 2. KESIAPAN DATA IMUNISASI
        # ----------------------------------------------------

        readiness_imunisasi = (
            get_data_kesiapan_imunisasi()
        )

        # ----------------------------------------------------
        # 3. RESPONSE
        # ----------------------------------------------------

        return Response({

            "success": True,

            "data": {

                "kelurahan": readiness,

                "imunisasi": readiness_imunisasi,

            },

            "fitur_analisis": {

                "cluster_kelurahan": (
                    readiness["siap"]
                ),

                "statistik_deskriptif": (
                    readiness["siap"]
                ),

                "deteksi_outlier": (
                    readiness["siap"]
                ),

                "data_imunisasi_kecamatan": (
                    readiness_imunisasi["siap"]
                ),

                "gap_pendidikan": False,

                "gap_kesehatan_idl": False,

            },

            "keterangan": [

                (
                    "Analisis clustering, statistik deskriptif, "
                    "dan deteksi outlier menggunakan data "
                    "36 kelurahan."
                ),

                (
                    "Data imunisasi tersedia untuk 7 kecamatan "
                    "dan 1 agregat Kota Dumai."
                ),

                (
                    "Gap pendidikan belum tersedia karena "
                    "tabel kerusakan sarana pendidikan masih kosong."
                ),

                (
                    "Gap kesehatan IDL belum dapat dihitung "
                    "karena data sasaran bayi belum tersedia."
                ),

            ],

        })

    except Exception:

        logger.exception(
            "Gagal memeriksa kesiapan analisis."
        )

        return Response({

            "success": False,

            "message": (
                "Gagal memeriksa kesiapan analisis."
            ),

        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
