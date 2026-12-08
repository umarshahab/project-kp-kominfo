import logging

import pandas as pd

from django.core.cache import cache
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from ml_models.engine import deteksi_outlier, hitung_gap_pendidikan_sd
from prediction.data_adapter import (
    get_data_fasilitas_kesehatan,
    get_data_imunisasi,
    get_data_kelurahan,
    get_data_kesiapan,
    get_data_pendidikan_sd_smp,
    get_data_penyakit,
    get_data_pertumbuhan_penduduk,
    get_data_tenaga_kerja,
)
from prediction.ml_service import get_prediction_engine

from .models import Recommendation
from .views import get_regional_data


logger = logging.getLogger(__name__)

INSIGHT_CACHE_KEY = "dashboard:insights:kmeans_d_k2:v5"
INSIGHT_CACHE_TTL = 60

INDIKATOR_INSIGHT = {
    "bansos_pbi_jk": {
        "nama": "Penerima Bantuan PBI-JK",
        "kategori": "Bantuan Sosial",
    },
    "bansos_pkh": {
        "nama": "Penerima Bantuan PKH",
        "kategori": "Bantuan Sosial",
    },
    "bansos_sembako": {
        "nama": "Penerima Bantuan Sembako",
        "kategori": "Bantuan Sosial",
    },
    "disabilitas_grand_total": {
        "nama": "Jumlah Penyandang Disabilitas",
        "kategori": "Disabilitas",
    },
    "penduduk_jumlah_penduduk": {
        "nama": "Jumlah Penduduk",
        "kategori": "Kependudukan",
    },
}


def _angka(nilai, desimal=2):
    """Mengubah nilai numerik menjadi tipe float Python."""
    return round(float(nilai), desimal)


def _format_id(nilai, desimal=2):
    """Memformat angka ke gaya desimal Indonesia untuk ringkasan naratif."""
    angka = round(float(nilai), desimal)
    if angka.is_integer() and desimal == 0:
        return f"{int(angka):,}".replace(",", ".")
    teks = f"{angka:,.{desimal}f}".rstrip("0").rstrip(".")
    return teks.replace(",", "_").replace(".", ",").replace("_", ".")


def _buat_profil_cluster(data, cluster):
    """Menghitung statistik deskriptif data mentah per cluster."""

    subset = data[data["cluster_d_k2"] == cluster]
    jumlah = len(subset)
    total_kelurahan = len(data)

    if jumlah == 0:
        indikator = [
            {
                "kolom": kolom,
                "nama": metadata["nama"],
                "kategori": metadata["kategori"],
                "rata_rata": None,
                "median": None,
                "minimum": None,
                "maksimum": None,
                "total": 0.0,
            }
            for kolom, metadata in INDIKATOR_INSIGHT.items()
        ]
    else:
        kolom_indikator = list(INDIKATOR_INSIGHT.keys())
        stats_df = subset[kolom_indikator].agg(["mean", "median", "min", "max", "sum"])

        indikator = [
            {
                "kolom": kolom,
                "nama": metadata["nama"],
                "kategori": metadata["kategori"],
                "rata_rata": _angka(stats_df[kolom]["mean"]),
                "median": _angka(stats_df[kolom]["median"]),
                "minimum": _angka(stats_df[kolom]["min"]),
                "maksimum": _angka(stats_df[kolom]["max"]),
                "total": _angka(stats_df[kolom]["sum"]),
            }
            for kolom, metadata in INDIKATOR_INSIGHT.items()
        ]

    return {
        "cluster": cluster,
        "jumlah_kelurahan": jumlah,
        "persentase": _angka(
            jumlah / total_kelurahan * 100
        ) if total_kelurahan else 0,
        "indikator": indikator,
    }


def _ambil_ringkasan_pendidikan_sd():
    """Mengambil analisis gap kerusakan ruang kelas SD–SMP per kecamatan."""
    try:
        df_sd = get_data_pendidikan_sd_smp()
        if df_sd is None or df_sd.empty:
            return {"tersedia": False, "kecamatan": []}

        gap_df = hitung_gap_pendidikan_sd(df_sd)
        persen_kota = _angka(gap_df.attrs.get("persen_rusak_kota", 0))
        total_rusak_kota = int(gap_df.attrs.get("total_ruang_rusak_kota", 0))
        total_kelas_kota = int(gap_df.attrs.get("total_ruang_kelas_kota", 0))

        kecamatan = [
            {
                "nama_kecamatan": str(row.nama_kecamatan),
                "jumlah_sekolah": int(row.jumlah_sekolah),
                "total_ruang_rusak": int(row.total_ruang_rusak),
                "total_ruang_kelas": int(row.total_ruang_kelas),
                "rusak_berat": int(row.rusak_berat),
                "persen_rusak": _angka(row.pendidikan_sd_persen_ruang_rusak),
                "gap_pp": _angka(row.gap_kerusakan_pp),
                "di_atas_rata_kota": bool(row.sinyal_di_atas_rata_kota),
                "peringkat": int(row.peringkat_kerusakan),
            }
            for row in gap_df.itertuples(index=False)
        ]

        di_atas_kota = [k for k in kecamatan if k["di_atas_rata_kota"]]
        return {
            "tersedia": True,
            "persen_rusak_kota": persen_kota,
            "total_ruang_rusak": total_rusak_kota,
            "total_ruang_kelas": total_kelas_kota,
            "jumlah_kecamatan_di_atas_kota": len(di_atas_kota),
            "kecamatan": kecamatan,
        }
    except Exception:
        logger.warning("Ringkasan pendidikan SD tidak tersedia untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_kesehatan():
    """Mengambil ringkasan imunisasi, fasilitas kesehatan, dan penyakit dari database."""
    hasil = {
        "tersedia": False,
        "total_bayi_terimunisasi": 0,
        "imunisasi_kecamatan": [],
        "total_fasilitas_kesehatan": 0,
        "rincian_fasilitas": {},
        "penyakit_tertinggi": [],
    }

    try:
        df_imu = get_data_imunisasi()
        if df_imu is not None and not df_imu.empty and "tingkat_wilayah" in df_imu.columns:
            kec_imu = df_imu[df_imu["tingkat_wilayah"] == "KECAMATAN"].copy()
            kota_imu = df_imu[df_imu["tingkat_wilayah"] == "KOTA"]
            if not kota_imu.empty:
                hasil["total_bayi_terimunisasi"] = int(
                    pd.to_numeric(kota_imu["total_bayi_terimunisasi"], errors="coerce").fillna(0).sum()
                )
            else:
                hasil["total_bayi_terimunisasi"] = int(
                    pd.to_numeric(kec_imu["total_bayi_terimunisasi"], errors="coerce").fillna(0).sum()
                )

            hasil["imunisasi_kecamatan"] = [
                {
                    "nama_kecamatan": str(row.nama_wilayah),
                    "laki_laki": int(row.imunisasi_laki_laki or 0),
                    "perempuan": int(row.imunisasi_perempuan or 0),
                    "total_bayi": int(row.total_bayi_terimunisasi or 0),
                }
                for row in kec_imu.sort_values("total_bayi_terimunisasi", ascending=False).itertuples(index=False)
            ]
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data imunisasi gagal dimuat untuk insight.", exc_info=True)

    try:
        df_faskes = get_data_fasilitas_kesehatan()
        if df_faskes is not None and not df_faskes.empty and "tingkat_wilayah" in df_faskes.columns:
            sumber = df_faskes[df_faskes["tingkat_wilayah"] == "KOTA"]
            if sumber.empty:
                sumber = df_faskes[df_faskes["tingkat_wilayah"] == "KECAMATAN"]
            kolom_faskes = [
                "rumah_sakit_umum",
                "rumah_sakit_khusus",
                "puskesmas_rawat_inap",
                "puskesmas_non_rawat_inap",
                "klinik_pratama",
                "posyandu",
            ]
            rincian = {
                kol: int(pd.to_numeric(sumber[kol], errors="coerce").fillna(0).sum())
                for kol in kolom_faskes
                if kol in sumber.columns
            }
            hasil["rincian_fasilitas"] = rincian
            hasil["total_fasilitas_kesehatan"] = sum(rincian.values())
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data fasilitas kesehatan gagal dimuat untuk insight.", exc_info=True)

    try:
        df_penyakit = get_data_penyakit()
        if df_penyakit is not None and not df_penyakit.empty and "nama_penyakit" in df_penyakit.columns:
            spesifik = df_penyakit[
                ~df_penyakit["nama_penyakit"].astype(str).str.lower().str.contains("penyakit lain")
            ].head(5)
            hasil["penyakit_tertinggi"] = [
                {
                    "nama_penyakit": str(row.nama_penyakit),
                    "total_kasus": int(row.total_kasus or 0),
                    "laki_laki": int(row.jumlah_laki_laki or 0),
                    "perempuan": int(row.jumlah_perempuan or 0),
                }
                for row in spesifik.itertuples(index=False)
            ]
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data penyakit gagal dimuat untuk insight.", exc_info=True)

    return hasil


def _ambil_ringkasan_kependudukan():
    """Mengambil ringkasan perubahan penduduk antar periode (Feb 2023 vs Jan 2024)."""
    try:
        df_pert = get_data_pertumbuhan_penduduk()
        required = {"nama_kecamatan", "jumlah_202302", "jumlah_202401"}
        if df_pert is None or df_pert.empty or not required.issubset(df_pert.columns):
            return {"tersedia": False, "kecamatan": []}

        df = df_pert.copy()
        df["jumlah_202302"] = pd.to_numeric(df["jumlah_202302"], errors="coerce").fillna(0)
        df["jumlah_202401"] = pd.to_numeric(df["jumlah_202401"], errors="coerce").fillna(0)

        total_2023 = int(df["jumlah_202302"].sum())
        total_2024 = int(df["jumlah_202401"].sum())
        selisih = total_2024 - total_2023
        persen = _angka((selisih / total_2023 * 100) if total_2023 > 0 else 0)

        grouped = (
            df.groupby("nama_kecamatan", as_index=False)[["jumlah_202302", "jumlah_202401"]]
            .sum()
        )
        grouped["selisih"] = grouped["jumlah_202401"] - grouped["jumlah_202302"]
        grouped["persen"] = grouped.apply(
            lambda r: _angka((r["selisih"] / r["jumlah_202302"] * 100) if r["jumlah_202302"] > 0 else 0),
            axis=1,
        )
        grouped = grouped.sort_values("persen", ascending=False)

        kecamatan = [
            {
                "nama_kecamatan": str(row.nama_kecamatan),
                "penduduk_202302": int(row.jumlah_202302),
                "penduduk_202401": int(row.jumlah_202401),
                "selisih": int(row.selisih),
                "perubahan_persen": float(row.persen),
            }
            for row in grouped.itertuples(index=False)
        ]

        tahun_akhir = int(pd.to_numeric(df["tahun"], errors="coerce").dropna().max()) if "tahun" in df.columns and df["tahun"].notna().any() else 2026
        tahun_awal = tahun_akhir - 1

        return {
            "tersedia": True,
            "tahun": tahun_akhir,
            "periode_awal": str(tahun_awal),
            "periode_akhir": str(tahun_akhir),
            "total_202302": total_2023,
            "total_202401": total_2024,
            "selisih": selisih,
            "perubahan_persen": persen,
            "kecamatan": kecamatan,
        }
    except Exception:
        logger.warning("Data pertumbuhan penduduk gagal dimuat untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_tenaga_kerja():
    """Mengambil ringkasan tenaga kerja dari tabel pekerjaan_penduduk."""
    try:
        df_kerja = get_data_tenaga_kerja()
        if df_kerja is None or df_kerja.empty or "tingkat_wilayah" not in df_kerja.columns:
            return {"tersedia": False, "kecamatan": []}

        kec = df_kerja[df_kerja["tingkat_wilayah"] == "KECAMATAN"].copy()
        if kec.empty:
            return {"tersedia": False, "kecamatan": []}

        for col in ("total_penduduk_kerja", "belum_bekerja", "bekerja"):
            kec[col] = pd.to_numeric(kec[col], errors="coerce").fillna(0)

        total = int(kec["total_penduduk_kerja"].sum())
        bekerja = int(kec["bekerja"].sum())
        belum = int(kec["belum_bekerja"].sum())

        kec["persen_belum_bekerja"] = kec.apply(
            lambda r: _angka((r["belum_bekerja"] / r["total_penduduk_kerja"] * 100) if r["total_penduduk_kerja"] > 0 else 0),
            axis=1,
        )
        kec["persen_bekerja"] = kec.apply(
            lambda r: _angka((r["bekerja"] / r["total_penduduk_kerja"] * 100) if r["total_penduduk_kerja"] > 0 else 0),
            axis=1,
        )
        kec = kec.sort_values("persen_belum_bekerja", ascending=False)

        return {
            "tersedia": True,
            "total": total,
            "bekerja": bekerja,
            "belum_bekerja": belum,
            "persen_bekerja": _angka((bekerja / total * 100) if total > 0 else 0),
            "persen_belum_bekerja": _angka((belum / total * 100) if total > 0 else 0),
            "kecamatan": [
                {
                    "nama_kecamatan": str(row.nama_wilayah),
                    "total": int(row.total_penduduk_kerja),
                    "bekerja": int(row.bekerja),
                    "belum_bekerja": int(row.belum_bekerja),
                    "persen_bekerja": float(row.persen_bekerja),
                    "persen_belum_bekerja": float(row.persen_belum_bekerja),
                }
                for row in kec.itertuples(index=False)
            ],
        }
    except Exception:
        logger.warning("Data tenaga kerja gagal dimuat untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_rekomendasi():
    """Mengambil ringkasan status rekomendasi yang tersimpan di database."""
    try:
        agg = Recommendation.objects.aggregate(
            total=Count("id"),
            baru=Count("id", filter=Q(status="baru")),
            tersimpan=Count("id", filter=Q(status="tersimpan")),
            diterapkan=Count("id", filter=Q(status="diterapkan")),
            diabaikan=Count("id", filter=Q(status="diabaikan")),
        )
        return {k: int(v or 0) for k, v in agg.items()}
    except Exception:
        logger.warning("Ringkasan tabel rekomendasi gagal diambil.", exc_info=True)
        return {"total": 0, "baru": 0, "tersimpan": 0, "diterapkan": 0, "diabaikan": 0}


def _bangun_kpis_dan_temuan(
    *,
    distribusi_cluster,
    daftar_kelurahan,
    outlier_list,
    jumlah_flag_outlier,
    pendidikan_sd,
    kesehatan,
    kependudukan,
    tenaga_kerja,
    rekomendasi_db,
    models,
):
    """Menyusun sorotan utama ringkas, kesimpulan, dan temuan lintas sektor dari data nyata."""

    c1_info = distribusi_cluster.get("C1", {"jumlah": 0, "persentase": 0})
    c2_info = distribusi_cluster.get("C2", {"jumlah": 0, "persentase": 0})

    sd_tersedia = pendidikan_sd.get("tersedia", False)
    sd_top = pendidikan_sd["kecamatan"][0] if sd_tersedia and pendidikan_sd.get("kecamatan") else None

    pend_tersedia = kependudukan.get("tersedia", False)
    pend_top = kependudukan["kecamatan"][0] if pend_tersedia and kependudukan.get("kecamatan") else None

    tk_tersedia = tenaga_kerja.get("tersedia", False)
    tk_top = tenaga_kerja["kecamatan"][0] if tk_tersedia and tenaga_kerja.get("kecamatan") else None

    try:
        regional = get_regional_data()
        top_wilayah = min(regional, key=lambda r: r.get("prioritas", 99)) if regional else None
    except Exception:
        top_wilayah = None

    kpis = {
        "klasterKmeans": {
            "nilai": f"C1: {c1_info['jumlah']} | C2: {c2_info['jumlah']}",
            "subnilai": "C1 lebih tinggi, C2 lebih rendah dari prediksi penduduk (AI K-Means)",
            "status": "Model AI K2",
            "badge": "info",
        },
        "kelurahanOutlier": {
            "nilai": f"{len(outlier_list)} Kelurahan",
            "subnilai": f"{jumlah_flag_outlier} flag pencilan (Perhitungan IQR & MAD)",
            "status": "Perlu Tinjau" if outlier_list else "Stabil",
            "badge": "warning" if outlier_list else "success",
        },
        "pendidikanSd": {
            "nilai": (
                f"{_format_id(pendidikan_sd['persen_rusak_kota'])}%"
                if sd_tersedia else "Belum Tersedia"
            ),
            "subnilai": (
                f"SD–SMP: {pendidikan_sd['total_ruang_rusak']:,} dari {pendidikan_sd['total_ruang_kelas']:,} ruang rusak"
                .replace(",", ".")
                + (f" • Tertinggi {sd_top['nama_kecamatan']}" if sd_top else "")
                if sd_tersedia else "Data kerusakan SD–SMP belum tersedia"
            ),
            "status": "Pendidikan SD–SMP",
            "badge": "danger" if sd_tersedia and pendidikan_sd["jumlah_kecamatan_di_atas_kota"] > 0 else "neutral",
        },
        "tenagaKerja": {
            "nilai": (
                f"{_format_id(tenaga_kerja['persen_bekerja'])}% Bekerja"
                if tk_tersedia else "Belum Tersedia"
            ),
            "subnilai": (
                f"{_format_id(tenaga_kerja['persen_belum_bekerja'])}% belum/tidak bekerja"
                + (f" • Tertinggi {tk_top['nama_kecamatan']}" if tk_top else "")
                if tk_tersedia else "Data tenaga kerja belum tersedia"
            ),
            "status": "Tenaga Kerja 2025",
            "badge": "success" if tk_tersedia else "neutral",
        },
    }

    multi_outlier = [o for o in outlier_list if o["jumlah_indikator_terdeteksi"] >= 2]
    sorotan_utama = [
        {
            "id": "fokus-wilayah",
            "judul": "Fokus Klaster & Prioritas Wilayah",
            "badge": "Perlu Tinjau",
            "badgeVariant": "danger",
            "deskripsi": (
                f"K-Means AI: C1 ({c1_info['jumlah']} kelurahan) memiliki pencatatan BANSOS & disabilitas lebih tinggi dari prediksi penduduk, "
                f"sedangkan C2 ({c2_info['jumlah']} kelurahan) lebih rendah. "
                + (
                    f"Rasio pencatatan BANSOS tertinggi berada di {top_wilayah['nama']} ({_format_id(top_wilayah['rasio_penerima_bansos'])}%)."
                    if top_wilayah else ""
                )
            ),
        },
        {
            "id": "kemajuan-sektor",
            "judul": "Rasio Tenaga Kerja & Pendidikan SD–SMP",
            "badge": "Terpantau",
            "badgeVariant": "success",
            "deskripsi": (
                (
                    f"Tenaga kerja bekerja {_format_id(tenaga_kerja['persen_bekerja'])}% "
                    f"(belum/tidak bekerja {_format_id(tenaga_kerja['persen_belum_bekerja'])}%). "
                    if tk_tersedia else ""
                )
                + (
                    f"Kerusakan sarana SD–SMP kota {_format_id(pendidikan_sd['persen_rusak_kota'])}% "
                    f"({pendidikan_sd['jumlah_kecamatan_di_atas_kota']} kecamatan di atas rata-rata kota)."
                    if sd_tersedia else ""
                )
            ).strip(),
        },
    ]

    ringkasan_narasi = (
        f"Klaster AI (K-Means) membagi {len(daftar_kelurahan)} kelurahan menjadi C1 ({c1_info['jumlah']} kelurahan) dan "
        f"C2 ({c2_info['jumlah']} kelurahan); hanya pengelompokan klaster ini yang memakai AI, sementara korelasi, "
        f"deteksi {len(outlier_list)} kelurahan outlier (IQR/Modified Z-Score), dan gap sektor berbasis analisis statistik. "
        + (
            f"Rasio pencatatan BANSOS tertinggi berada di {top_wilayah['nama']} ({_format_id(top_wilayah['rasio_penerima_bansos'])}%)."
            if top_wilayah else ""
        )
    )

    rekomendasi_taktis = [
        (
            f"Klaster & Outlier Sosial: Verifikasi data PBI-JK, PKH, Sembako, dan disabilitas pada {len(outlier_list)} kelurahan outlier"
            + (f" (fokus awal: {', '.join(o['nama_kelurahan'] for o in (multi_outlier or outlier_list)[:3])})." if outlier_list else ".")
        ),
        (
            f"Tenaga Kerja & Pendidikan SD–SMP: Perkuat pelatihan kerja di {tk_top['nama_kecamatan']} ({_format_id(tk_top['persen_belum_bekerja'])}% belum bekerja) "
            if tk_tersedia and tk_top else "Tenaga Kerja & Pendidikan SD–SMP: "
        )
        + (
            f"serta rehabilitasi ruang kelas SD–SMP di {sd_top['nama_kecamatan']} ({_format_id(sd_top['persen_rusak'])}% rusak)."
            if sd_tersedia and sd_top else "dan validasi sarana pendidikan SD–SMP."
        ),
        (
            f"Kesehatan (Agregat Kota): Data penyakit bersifat agregat kota demi privasi pasien; lanjutkan pemantauan "
            f"{kesehatan['total_fasilitas_kesehatan']} faskes dan {_format_id(kesehatan['total_bayi_terimunisasi'], 0)} bayi terimunisasi."
            if kesehatan.get("tersedia") else
            "Validasi lintas perangkat daerah sebelum penetapan prioritas operasional."
        ),
    ]

    sintesis_kebijakan = {
        "judul": "Kesimpulan & Rekomendasi Utama",
        "ringkasan": ringkasan_narasi,
        "model": f"{models.get('nama_model')} (AI K-Means + Analisis Statistik & Gap)",
        "statusModel": models.get("status"),
        "statusAnalisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
        "metrikUtama": [
            {
                "label": "Klaster AI (K-Means)",
                "nilai": f"C1: {c1_info['jumlah']} Kel | C2: {c2_info['jumlah']} Kel",
            },
            {
                "label": "Tenaga Kerja Bekerja",
                "nilai": f"{_format_id(tenaga_kerja['persen_bekerja'])}%" if tk_tersedia else "-",
            },
            {
                "label": "Kerusakan SD–SMP Kota",
                "nilai": f"{_format_id(pendidikan_sd['persen_rusak_kota'])}%" if sd_tersedia else "-",
            },
        ],
        "rekomendasiTaktis": rekomendasi_taktis,
        "lokasiUtama": (
            top_wilayah["nama"] if top_wilayah else "Kota Dumai"
        ),
    }

    temuan_sektor = [
        {
            "kategori": "Sosial",
            "sektorLabel": "Sosial & Klaster AI (K-Means)",
            "judul": f"C1 ({c1_info['jumlah']} Kel) Lebih Tinggi vs C2 ({c2_info['jumlah']} Kel) Lebih Rendah",
            "deskripsi": (
                f"C1 cenderung memiliki nilai BANSOS & disabilitas tercatat lebih tinggi dari prediksi jumlah penduduk; "
                f"C2 cenderung lebih rendah. {len(outlier_list)} kelurahan terdeteksi outlier (perhitungan IQR/MAD)."
            ),
            "opd": "Dinas Sosial Kota Dumai",
            "prioritas": "Tinggi" if multi_outlier else "Sedang",
            "statUtama": f"{len(outlier_list)} Outlier",
            "badge": "warning" if outlier_list else "info",
        },
    ]

    if tk_tersedia and tk_top:
        temuan_sektor.append({
            "kategori": "Tenaga Kerja",
            "sektorLabel": "Tenaga Kerja (Pekerjaan Penduduk)",
            "judul": f"{_format_id(tenaga_kerja['persen_bekerja'])}% Bekerja • Tertinggi Belum Bekerja di {tk_top['nama_kecamatan']}",
            "deskripsi": (
                f"Dari {_format_id(tenaga_kerja['total'], 0)} penduduk terdata pada pekerjaan_penduduk (2025), "
                f"{_format_id(tenaga_kerja['belum_bekerja'], 0)} jiwa ({_format_id(tenaga_kerja['persen_belum_bekerja'])}%) belum/tidak bekerja."
            ),
            "opd": "Disnakertrans Kota Dumai",
            "prioritas": "Tinggi",
            "statUtama": f"{_format_id(tenaga_kerja['persen_bekerja'])}% Bekerja",
            "badge": "info",
        })

    if sd_tersedia and sd_top:
        temuan_sektor.append({
            "kategori": "Pendidikan",
            "sektorLabel": "Pendidikan (Sarana SD–SMP)",
            "judul": f"Kerusakan Ruang Kelas SD–SMP Kota {_format_id(pendidikan_sd['persen_rusak_kota'])}%",
            "deskripsi": (
                f"Data kerusakan hanya mencakup SD–SMP. {sd_top['nama_kecamatan']} tertinggi "
                f"({_format_id(sd_top['persen_rusak'])}%, +{_format_id(sd_top['gap_pp'])} pp di atas agregat kota)."
            ),
            "opd": "Dinas Pendidikan & Kebudayaan",
            "prioritas": "Tinggi" if pendidikan_sd["jumlah_kecamatan_di_atas_kota"] > 0 else "Rendah",
            "statUtama": f"{_format_id(pendidikan_sd['persen_rusak_kota'])}% Rusak",
            "badge": "danger" if pendidikan_sd["jumlah_kecamatan_di_atas_kota"] > 0 else "success",
        })

    if kesehatan.get("tersedia"):
        temuan_sektor.append({
            "kategori": "Kesehatan",
            "sektorLabel": "Kesehatan (Agregat Kota & Imunisasi)",
            "judul": f"{kesehatan['total_fasilitas_kesehatan']} Faskes & {_format_id(kesehatan['total_bayi_terimunisasi'], 0)} Bayi Terimunisasi",
            "deskripsi": (
                "Data penyakit hanya tersedia sebagai agregat keseluruhan kota demi menjaga privasi pasien "
                "(bukan data per kelurahan/individu)."
            ),
            "opd": "Dinas Kesehatan Kota Dumai",
            "prioritas": "Sedang",
            "statUtama": f"{kesehatan['total_fasilitas_kesehatan']} Faskes",
            "badge": "info",
        })

    if pend_tersedia:
        temuan_sektor.append({
            "kategori": "Kependudukan",
            "sektorLabel": "Kependudukan (2023–2024)",
            "judul": f"Pertumbuhan Penduduk +{_format_id(kependudukan['perubahan_persen'])}%",
            "deskripsi": (
                f"Penduduk 36 kelurahan naik dari {_format_id(kependudukan['total_202302'], 0)} menjadi "
                f"{_format_id(kependudukan['total_202401'], 0)} jiwa"
                + (f", tertinggi di {pend_top['nama_kecamatan']}." if pend_top else ".")
            ),
            "opd": "Disdukcapil & Bappeda Kota Dumai",
            "prioritas": "Rendah",
            "statUtama": f"+{_format_id(kependudukan['selisih'], 0)} Jiwa",
            "badge": "success",
        })

    return kpis, sorotan_utama, sintesis_kebijakan, temuan_sektor


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_insights(request):
    """
    Menyediakan insight deskriptif lintas sektor yang terhubung ke:
    - Model K-Means D-Residual K2 & Deteksi Outlier (IQR/MAD)
    - Database PostgreSQL (kelurahan, pendidikan SD, imunisasi, faskes, penyakit,
      pertumbuhan penduduk, dan ringkasan tabel rekomendasi).
    """

    try:
        kategori_filter = (request.query_params.get("kategori") or "").strip()
        force_refresh = (
            request.query_params.get("refresh") in ("1", "true")
            or request.query_params.get("force") in ("1", "true")
        )

        payload = None if force_refresh else cache.get(INSIGHT_CACHE_KEY)

        if payload is None:
            # 1. Ambil data mentah kelurahan sekali saja untuk validasi, K-Means, & outlier.
            df_kelurahan = get_data_kelurahan()

            if df_kelurahan.empty:
                return Response({
                    "success": False,
                    "message": "Data kelurahan tidak tersedia.",
                }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

            # 2. Periksa kesiapan data menggunakan DataFrame yang sudah diambil.
            readiness = get_data_kesiapan(df=df_kelurahan)

            if not readiness.get("siap"):
                return Response({
                    "success": False,
                    "message": "Data belum memenuhi persyaratan model.",
                    "data": readiness,
                }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

            # 3. Jalankan model K-Means yang sudah tersedia.
            engine = get_prediction_engine()
            hasil_prediksi = engine.prediksi_kmeans(df_kelurahan)

            # 4. Jalankan deteksi outlier statistik (IQR & MAD) dari engine ML.
            hasil_outlier = deteksi_outlier(df_kelurahan)
            outlier_df = hasil_outlier.get("kelurahan_tinjau", pd.DataFrame())
            outlier_flags = hasil_outlier.get("flags", pd.DataFrame())

            # 5. Normalisasi kode wilayah data mentah dan gabungkan dengan cluster.
            kolom_indikator = list(INDIKATOR_INSIGHT.keys())
            data_mentah = df_kelurahan[["kode_wilayah", *kolom_indikator]].copy()
            data_mentah["kode_wilayah"] = (
                data_mentah["kode_wilayah"]
                .astype("string")
                .str.strip()
                .str.replace(r"\.0$", "", regex=True)
            )

            data = hasil_prediksi.merge(
                data_mentah,
                on="kode_wilayah",
                how="left",
                validate="one_to_one",
            )

            if data[kolom_indikator].isna().any().any():
                raise ValueError(
                    "Terdapat indikator kosong setelah penggabungan data cluster."
                )

            if len(data) != 36:
                raise ValueError(
                    f"Jumlah hasil penggabungan tidak sesuai: {len(data)} "
                    "kelurahan, seharusnya 36."
                )

            for kolom in kolom_indikator:
                data[kolom] = pd.to_numeric(data[kolom], errors="raise")

            # Petakan outlier berdasarkan kode_wilayah.
            outlier_map = {}
            outlier_list = []
            if not outlier_df.empty:
                outlier_merged = outlier_df.merge(
                    hasil_prediksi[["kode_wilayah", "cluster_d_k2"]],
                    on="kode_wilayah",
                    how="left",
                )
                for row in outlier_merged.sort_values(
                    ["jumlah_kondisi_terdeteksi", "kode_wilayah"],
                    ascending=[False, True],
                ).itertuples(index=False):
                    item = {
                        "kode_wilayah": str(row.kode_wilayah),
                        "nama_kelurahan": str(row.nama_sumber),
                        "kecamatan": str(row.kecamatan_induk),
                        "cluster": str(row.cluster_d_k2),
                        "jumlah_indikator_terdeteksi": int(row.jumlah_indikator_terdeteksi),
                        "jumlah_kondisi_terdeteksi": int(row.jumlah_kondisi_terdeteksi),
                        "indikator_terdeteksi": str(row.indikator_terdeteksi),
                    }
                    outlier_list.append(item)
                    outlier_map[item["kode_wilayah"]] = item

            # 6. Hitung distribusi cluster.
            daftar_cluster = ["C1", "C2"]
            distribusi = data["cluster_d_k2"].value_counts().to_dict()
            distribusi_cluster = {
                cluster: {
                    "jumlah": int(distribusi.get(cluster, 0)),
                    "persentase": _angka(int(distribusi.get(cluster, 0)) / len(data) * 100),
                }
                for cluster in daftar_cluster
            }

            # 7. Hitung profil deskriptif masing-masing cluster.
            profil_cluster = [
                _buat_profil_cluster(data, cluster)
                for cluster in daftar_cluster
            ]

            # 8. Siapkan perbandingan rata-rata indikator dari profil yang sudah dihitung.
            rata_rata_by_cluster = {
                profil["cluster"]: {
                    item["kolom"]: item["rata_rata"]
                    for item in profil["indikator"]
                }
                for profil in profil_cluster
            }
            jumlah_by_cluster = {
                profil["cluster"]: profil["jumlah_kelurahan"]
                for profil in profil_cluster
            }

            perbandingan_indikator = [
                {
                    "kolom": kolom,
                    "nama": metadata["nama"],
                    "kategori": metadata["kategori"],
                    "rata_rata_c1": (
                        rata_rata_by_cluster["C1"][kolom]
                        if jumlah_by_cluster.get("C1", 0) > 0 else None
                    ),
                    "rata_rata_c2": (
                        rata_rata_by_cluster["C2"][kolom]
                        if jumlah_by_cluster.get("C2", 0) > 0 else None
                    ),
                }
                for kolom, metadata in INDIKATOR_INSIGHT.items()
            ]

            # 9. Siapkan daftar kelurahan beserta status outlier.
            sorted_data = data.sort_values(["cluster_d_k2", "kode_wilayah"])
            daftar_kelurahan = []
            for row in sorted_data.itertuples(index=False):
                kode = str(row.kode_wilayah)
                out_info = outlier_map.get(kode)
                daftar_kelurahan.append({
                    "kode_wilayah": kode,
                    "nama_kelurahan": str(row.nama_sumber),
                    "kecamatan": str(row.kecamatan_induk),
                    "cluster": str(row.cluster_d_k2),
                    "is_outlier": out_info is not None,
                    "indikator_outlier": out_info["indikator_terdeteksi"] if out_info else "",
                    "indikator": {
                        kolom: _angka(getattr(row, kolom))
                        for kolom in kolom_indikator
                    },
                })

            # 10. Ambil ringkasan lintas sektor dari tabel database lainnya.
            pendidikan_sd = _ambil_ringkasan_pendidikan_sd()
            kesehatan = _ambil_ringkasan_kesehatan()
            kependudukan = _ambil_ringkasan_kependudukan()
            tenaga_kerja = _ambil_ringkasan_tenaga_kerja()
            rekomendasi_db = _ambil_ringkasan_rekomendasi()

            models = engine.bundle
            jumlah_flag_outlier = int(len(outlier_flags))

            kpis, sorotan_utama, sintesis_kebijakan, temuan_sektor = _bangun_kpis_dan_temuan(
                distribusi_cluster=distribusi_cluster,
                daftar_kelurahan=daftar_kelurahan,
                outlier_list=outlier_list,
                jumlah_flag_outlier=jumlah_flag_outlier,
                pendidikan_sd=pendidikan_sd,
                kesehatan=kesehatan,
                kependudukan=kependudukan,
                tenaga_kerja=tenaga_kerja,
                rekomendasi_db=rekomendasi_db,
                models=models,
            )

            payload = {
                "success": True,
                "model": models.get("nama_model"),
                "status_model": models.get("status"),
                "status_analisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
                "jumlah_kelurahan": len(data),
                "jumlah_cluster": models.get("jumlah_cluster"),
                "distribusi_cluster": distribusi_cluster,
                "profil_cluster": profil_cluster,
                "perbandingan_indikator": perbandingan_indikator,
                "daftar_kelurahan": daftar_kelurahan,
                "ringkasan_outlier": {
                    "jumlah_kelurahan": len(outlier_list),
                    "jumlah_flag": jumlah_flag_outlier,
                    "daftar_kelurahan": outlier_list,
                },
                "ringkasan_sektoral": {
                    "pendidikan_sd": pendidikan_sd,
                    "kesehatan": kesehatan,
                    "kependudukan": kependudukan,
                    "tenaga_kerja": tenaga_kerja,
                    "rekomendasi_db": rekomendasi_db,
                },
                "kpis": kpis,
                "sorotanUtama": sorotan_utama,
                "sintesisKebijakan": sintesis_kebijakan,
                "temuanSektor": temuan_sektor,
                "catatan": (
                    "C1 dan C2 merupakan label kelompok hasil "
                    "pengelompokan K-Means D-Residual K2. "
                    "Label tersebut bukan kategori kesejahteraan, "
                    "tingkat kemiskinan, atau penetapan prioritas resmi. "
                    "Statistik indikator merupakan deskripsi data mentah "
                    "setiap kelompok, bukan nilai fitur residual model."
                ),
            }

            cache.set(INSIGHT_CACHE_KEY, payload, INSIGHT_CACHE_TTL)

        # Terapkan filter kategori secara ringan di memory tanpa membuang cache utama.
        if kategori_filter and kategori_filter.lower() != "semua kategori":
            filtered_findings = [
                item for item in payload.get("temuanSektor", [])
                if kategori_filter.lower() in item.get("kategori", "").lower()
                or kategori_filter.lower() in item.get("sektorLabel", "").lower()
            ]
            response_payload = {
                **payload,
                "temuanSektor": filtered_findings,
            }
        else:
            response_payload = payload

        return Response(response_payload)

    except (ValueError, TypeError, KeyError) as exc:
        return Response({
            "success": False,
            "message": str(exc),
        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    except Exception:
        logger.exception(
            "Gagal menghasilkan insight cluster K-Means."
        )

        return Response({
            "success": False,
            "message": "Terjadi kesalahan saat menghasilkan insight.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
