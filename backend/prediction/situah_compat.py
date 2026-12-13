"""
Helper integrasi SituahEngine (5 PKL final) ke endpoint backend existing
(/api/prediction/*, /api/analysis/*, /api/insights/, /api/recommendations/)
secara konsisten tanpa duplikasi logika.
"""

import numpy as np
import pandas as pd

from prediction.data_adapter import (
    FITUR_12_SITUAH,
    get_available_analysis_years,
    get_data_indikator_kelurahan,
)
from prediction.ml_service import get_situah_engine, run_situah_analysis
from prediction.situah_questions import build_dua_belas_pertanyaan


def _kecamatan_map_by_kode():
    engine = get_situah_engine()
    # Master kecamatan dari kode 6 digit wilayah.json / fallback label
    import json
    wil_path = engine.root / "PARAMETERS" / "wilayah.json"
    wil_rows = json.loads(wil_path.read_text(encoding="utf-8"))
    kec_names = {
        str(r["kode_wilayah"]): str(r["nama_wilayah"])
        for r in wil_rows
        if len(str(r["kode_wilayah"])) == 6
    }
    return {
        kode: kec_names.get(kode[:6], kode[:6])
        for kode in engine.master
    }


def fetch_situah_indikator(tahun=None):
    """Mengambil dataset 12 indikator SITUAH dari PostgreSQL."""
    df = get_data_indikator_kelurahan(tahun=tahun)
    return df if df is not None else pd.DataFrame()


def cluster_code_to_legacy(kode_cluster):
    """Konversi C01/C02 -> C1/C2 agar komponen frontend saat ini tetap terbaca."""
    if str(kode_cluster).upper() in ("C01", "C1", "0"):
        return "C1"
    return "C2"


def build_situah_analysis_overview_payload(
    *,
    tahun=None,
    skenario_bobot="BOBOT_SETARA",
    df_ind=None,
    df_imunisasi=None,
    regional=None,
    tenaga_kerja_df=None,
    pertumbuhan_df=None,
):
    """Membangun payload /api/analysis/overview/ menggunakan SituahEngine terbaru."""
    engine = get_situah_engine()
    result = run_situah_analysis(
        tahun=tahun,
        skenario_bobot=skenario_bobot,
        df_indikator=df_ind,
    )
    meta = result["metadata"]
    resolved_year = int(meta["tahun"])
    analisis_rows = result["analisis"]
    indikator_rows = result["indikator"]
    sektor_rows = result["sektor"]
    rekom_rows = result["rekomendasi"]
    ranking_skenario_rows = result["ranking_skenario"]

    kec_by_kode = _kecamatan_map_by_kode()
    df_ind_map = (
        df_ind.set_index("kode_wilayah").to_dict("index")
        if df_ind is not None and not df_ind.empty
        else {}
    )

    # 1. hasil_cluster compatible + enriched with TOPSIS / PCA / 4-sector scores
    hasil_cluster = []
    distribusi = {"C1": 0, "C2": 0}
    for row in analisis_rows:
        kode = str(row["kode_wilayah"])
        c_legacy = cluster_code_to_legacy(row["kode_cluster"])
        distribusi[c_legacy] = distribusi.get(c_legacy, 0) + 1
        hasil_cluster.append({
            "kode_wilayah": kode,
            "nama_sumber": row["nama_wilayah"],
            "kecamatan_induk": kec_by_kode.get(kode, ""),
            "cluster_d_k2": c_legacy,
            "kode_cluster": row["kode_cluster"],
            "cluster": row["cluster"],
            "PC1": row["PC1"],
            "PC2": row["PC2"],
            "peringkat_topsis": row["peringkat_topsis"],
            "nilai_preferensi": row["nilai_preferensi"],
            "masuk_top_10": row["masuk_top_10"],
            "sektor_dominan": row["sektor_dominan"],
            "skor_kebutuhan_multisektor": row["skor_kebutuhan_multisektor"],
            "skor_kebutuhan_pendidikan": row["skor_kebutuhan_pendidikan"],
            "skor_kebutuhan_kesehatan": row["skor_kebutuhan_kesehatan"],
            "skor_kebutuhan_ekonomi": row["skor_kebutuhan_ekonomi"],
            "skor_kebutuhan_sosial": row["skor_kebutuhan_sosial"],
            "jumlah_rekomendasi": row["jumlah_rekomendasi"],
            "estimasi_kemiskinan_pct": row.get("estimasi_kemiskinan_pct"),
            "status_estimasi": row.get("status_estimasi"),
            "flag_z_ekstrem": row.get("flag_z_ekstrem"),
        })

    # 2. Deskriptif & Outlier dari SituahEngine indikator (|z| >= 2.0 atau skor_kebutuhan >= 1.5)
    df_ind_res = pd.DataFrame(indikator_rows)
    outlier_flags = []
    kel_outlier_map = {}
    for row in indikator_rows:
        z_val = float(row["z_score"])
        skor = row["skor_kebutuhan"]
        if abs(z_val) >= 2.0 or (skor is not None and float(skor) >= 2.0):
            kode = str(row["kode_wilayah"])
            kec = kec_by_kode.get(kode, "")
            metode = "Z_EKSTREM" if abs(z_val) > 3.0 else "SKOR_TINGGI_Z"
            outlier_flags.append({
                "kode_wilayah": kode,
                "nama_sumber": row["nama_wilayah"],
                "kecamatan_induk": kec,
                "indikator": row["nama_indikator"],
                "nilai": round(float(row["nilai_indikator"]), 2),
                "z_score": round(z_val, 2),
                "skor_kebutuhan": round(float(skor), 2) if skor is not None else None,
                "kategori_kebutuhan": row["kategori_kebutuhan"],
                "metode": metode,
            })
            entry = kel_outlier_map.setdefault(kode, {
                "kode_wilayah": kode,
                "nama_sumber": row["nama_wilayah"],
                "kecamatan_induk": kec,
                "jumlah_indikator_terdeteksi": 0,
                "jumlah_kondisi_terdeteksi": 0,
                "indikator_set": set(),
            })
            entry["jumlah_kondisi_terdeteksi"] += 1
            if row["nama_indikator"] not in entry["indikator_set"]:
                entry["indikator_set"].add(row["nama_indikator"])
                entry["jumlah_indikator_terdeteksi"] += 1

    outlier_kelurahan = sorted([
        {
            "kode_wilayah": v["kode_wilayah"],
            "nama_sumber": v["nama_sumber"],
            "kecamatan_induk": v["kecamatan_induk"],
            "jumlah_indikator_terdeteksi": v["jumlah_indikator_terdeteksi"],
            "jumlah_kondisi_terdeteksi": v["jumlah_kondisi_terdeteksi"],
            "indikator_terdeteksi": ", ".join(sorted(v["indikator_set"])),
        }
        for v in kel_outlier_map.values()
    ], key=lambda r: (-r["jumlah_kondisi_terdeteksi"], r["kode_wilayah"]))

    # 3. Statistik deskriptif untuk 12 indikator SituahEngine
    statistik_deskriptif = []
    for feat in FITUR_12_SITUAH:
        sub = df_ind_res.loc[df_ind_res["fitur"] == feat, "nilai_indikator"]
        if sub.empty:
            continue
        meta_kamus = engine.kamus.loc[feat]
        statistik_deskriptif.append({
            "indikator": str(meta_kamus["nama_indikator"]),
            "kolom": feat,
            "sektor": str(meta_kamus["sektor"]),
            "satuan": str(meta_kamus["satuan"]),
            "n": int(len(sub)),
            "mean": round(float(sub.mean()), 2),
            "std": round(float(sub.std(ddof=1)), 2) if len(sub) > 1 else 0.0,
            "min": round(float(sub.min()), 2),
            "q1": round(float(sub.quantile(0.25)), 2),
            "median": round(float(sub.median()), 2),
            "q3": round(float(sub.quantile(0.75)), 2),
            "max": round(float(sub.max()), 2),
        })

    # 4. Profil cluster C1 & C2 pada 4 skor sektor + indikator utama
    df_an = pd.DataFrame(analisis_rows)
    df_an["c_legacy"] = df_an["kode_cluster"].map(cluster_code_to_legacy)
    profil_cluster = []
    for cl in ("C1", "C2"):
        grp = df_an.loc[df_an["c_legacy"] == cl]
        if grp.empty:
            continue
        kode_cl = str(grp["kode_cluster"].iloc[0])
        ind_list = []
        for col, label in [
            ("skor_kebutuhan_pendidikan", "Skor Kebutuhan Pendidikan"),
            ("skor_kebutuhan_kesehatan", "Skor Kebutuhan Kesehatan"),
            ("skor_kebutuhan_ekonomi", "Skor Kebutuhan Ekonomi"),
            ("skor_kebutuhan_sosial", "Skor Kebutuhan Sosial"),
            ("skor_kebutuhan_multisektor", "Skor Kebutuhan Multisektor"),
            ("nilai_preferensi", "Nilai Preferensi TOPSIS"),
        ]:
            s = pd.to_numeric(grp[col], errors="coerce").dropna()
            ind_list.append({
                "kolom": col,
                "label": label,
                "rata_rata": round(float(s.mean()), 4) if not s.empty else 0.0,
                "median": round(float(s.median()), 4) if not s.empty else 0.0,
                "min": round(float(s.min()), 4) if not s.empty else 0.0,
                "max": round(float(s.max()), 4) if not s.empty else 0.0,
            })
        profil_cluster.append({
            "cluster": cl,
            "kode_cluster": kode_cl,
            "jumlah_kelurahan": int(len(grp)),
            "persentase_kelurahan": round(float(len(grp) / len(df_an) * 100.0), 1),
            "top_kecamatan": [
                {"kecamatan": k, "jumlah": int(v)}
                for k, v in grp["kode_wilayah"].map(lambda kw: kec_by_kode.get(kw, "")).value_counts().items()
            ],
            "indikator": ind_list,
            "ringkasan_profil": (
                f"Kelompok {kode_cl} ({cl}, {len(grp)} kelurahan): rata-rata skor kebutuhan multisektor "
                f"{grp['skor_kebutuhan_multisektor'].mean():.3f} dan preferensi TOPSIS {grp['nilai_preferensi'].mean():.3f}."
            ),
        })

    # 5. Dua Belas Pertanyaan Utama Model SITUAH (P1-P12)
    kecamatan_names = sorted(set(kec_by_kode.values()))
    tahun_tersedia = get_available_analysis_years()
    dua_belas_pertanyaan = build_dua_belas_pertanyaan(
        resolved_year=resolved_year,
        tahun_tersedia=tahun_tersedia,
        skenario_bobot=skenario_bobot,
        df_ind=df_ind,
        result=result,
        kec_by_kode=kec_by_kode,
    )

    # Imunisasi payload
    hasil_imunisasi = []
    if df_imunisasi is not None and not df_imunisasi.empty:
        hasil_imunisasi = df_imunisasi.to_dict("records")

    top1_row = analisis_rows[0] if analisis_rows else None

    # Hitung jarak ke centroid KMeans (untuk pengurutan P4 Pengelompokan) & siapkan kelurahan_detail
    centroid_dist_by_kode = {}
    if df_ind is not None and not df_ind.empty and set(FITUR_12_SITUAH).issubset(df_ind.columns):
        try:
            df_sorted_ind = df_ind.sort_values("kode_wilayah").reset_index(drop=True)
            z_mat = engine.clustering["scaler"].transform(df_sorted_ind[FITUR_12_SITUAH].astype(float))
            x_w = z_mat * engine.bobot
            dists = engine.clustering["model"].transform(x_w)
            lbls = engine.clustering["model"].predict(x_w)
            for idx_k, k_val in enumerate(df_sorted_ind["kode_wilayah"].astype(str)):
                centroid_dist_by_kode[k_val] = round(float(dists[idx_k, int(lbls[idx_k])]), 4)
        except Exception:
            centroid_dist_by_kode = {}

    anc6_skor_by_kode = {}
    for ind_r in indikator_rows:
        if ind_r.get("fitur") == "kesehatan__cakupan_anc6_pct":
            anc6_skor_by_kode[str(ind_r["kode_wilayah"])] = round(float(ind_r.get("skor_kebutuhan") or 0.0), 4)

    rek_stats_by_kode = {}
    for rr in rekom_rows:
        kw = str(rr.get("kode_wilayah"))
        st = rek_stats_by_kode.setdefault(kw, {"max_skor": 0.0, "sektors": set()})
        st["max_skor"] = max(st["max_skor"], float(rr.get("skor_kebutuhan") or 0.0))
        st["sektors"].add(str(rr.get("sektor") or ""))

    kelurahan_detail = []
    for row in analisis_rows:
        kode = str(row["kode_wilayah"])
        raw_feats = df_ind_map.get(kode, {})
        rek_st = rek_stats_by_kode.get(kode, {"max_skor": 0.0, "sektors": set()})
        aktual_raw = raw_feats.get("rasio_kemiskinan_aktual_pct")
        prev_raw = raw_feats.get("rasio_kemiskinan_tahun_sebelumnya_pct")
        est_val = row.get("estimasi_kemiskinan_pct")
        aktual_val = round(float(aktual_raw), 4) if (resolved_year != 2026 and aktual_raw is not None and pd.notna(aktual_raw)) else None
        prev_val = round(float(prev_raw), 4) if (prev_raw is not None and pd.notna(prev_raw)) else None
        err_abs = round(abs(float(aktual_val) - float(est_val)), 4) if (aktual_val is not None and est_val is not None) else None
        chg_val = round(float(aktual_val) - float(prev_val), 4) if (aktual_val is not None and prev_val is not None) else None

        entry = {
            "kode_wilayah": kode,
            "nama_wilayah": row["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "tahun": resolved_year,
            "penduduk_kandidat": int(round(float(raw_feats.get("penduduk_kandidat") or 0.0))),
            "kemiskinan_jiwa": int(round(float(raw_feats.get("kemiskinan_jiwa") or 0.0))) if (resolved_year < 2026 and pd.notna(raw_feats.get("kemiskinan_jiwa"))) else None,
            "kode_cluster": row["kode_cluster"],
            "cluster": cluster_code_to_legacy(row["kode_cluster"]),
            "PC1": round(float(row["PC1"]), 4),
            "PC2": round(float(row["PC2"]), 4),
            "jarak_centroid": centroid_dist_by_kode.get(kode),
            "flag_z_ekstrem": bool(row.get("flag_z_ekstrem")),
            "perlu_tinjau_profil": bool(row.get("perlu_tinjau_profil")),
            "peringkat_topsis": int(row["peringkat_topsis"]),
            "nilai_preferensi": round(float(row["nilai_preferensi"]), 4),
            "masuk_top_10": bool(row["masuk_top_10"]),
            "sektor_dominan": row["sektor_dominan"],
            "skor_kebutuhan_pendidikan": round(float(row["skor_kebutuhan_pendidikan"]), 4),
            "skor_kebutuhan_kesehatan": round(float(row["skor_kebutuhan_kesehatan"]), 4),
            "skor_kebutuhan_ekonomi": round(float(row["skor_kebutuhan_ekonomi"]), 4),
            "skor_kebutuhan_sosial": round(float(row["skor_kebutuhan_sosial"]), 4),
            "skor_kebutuhan_multisektor": round(float(row["skor_kebutuhan_multisektor"]), 4),
            "skor_anc6": anc6_skor_by_kode.get(kode, 0.0),
            "jumlah_rekomendasi": int(row["jumlah_rekomendasi"]),
            "skor_rekomendasi_maksimum": round(float(rek_st["max_skor"]), 4),
            "jumlah_sektor_rekomendasi": len(rek_st["sektors"]),
            "rasio_kemiskinan_aktual_pct": aktual_val,
            "rasio_kemiskinan_tahun_sebelumnya_pct": prev_val,
            "estimasi_kemiskinan_pct": round(float(est_val), 4) if est_val is not None else None,
            "error_absolut_estimasi_pp": err_abs,
            "perubahan_kemiskinan_pp": chg_val,
        }
        for feat in FITUR_12_SITUAH:
            entry[feat] = round(float(raw_feats.get(feat) or 0.0), 4)
        kelurahan_detail.append(entry)

    return {
        "success": True,
        "versi": "situah-v1.1.0",
        "tahun": resolved_year,
        "tahun_tersedia": tahun_tersedia,
        "skenario_bobot": skenario_bobot,
        "skenario_tersedia": list(engine.topsis["bobot_skenario"]),
        "model": "SITUAH v1.1.0 (StandardScaler + KMeans + PCA + Profiling + Rule-Based + TOPSIS)",
        "status_model": "SIMULASI_TEKNIS",
        "status_analisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
        "ringkasan": {
            "jumlah_kecamatan": len(kecamatan_names),
            "jumlah_kelurahan": len(hasil_cluster),
            "jumlah_cluster": 2,
            "distribusi_cluster": distribusi,
            "jumlah_kelurahan_outlier": len(outlier_kelurahan),
            "jumlah_flag_outlier": len(outlier_flags),
            "jumlah_detail_outlier": len(outlier_flags),
            "jumlah_rekomendasi_rule": len(rekom_rows),
            "prioritas_pertama": top1_row["nama_wilayah"] if top1_row else "-",
            "preferensi_tertinggi": round(float(top1_row["nilai_preferensi"]), 4) if top1_row else 0.0,
            "jumlah_wilayah_imunisasi": len(hasil_imunisasi),
            "jumlah_kecamatan_imunisasi": sum(1 for r in hasil_imunisasi if r.get("tingkat_wilayah") == "KECAMATAN"),
            "jumlah_kota_imunisasi": sum(1 for r in hasil_imunisasi if r.get("tingkat_wilayah") == "KOTA"),
        },
        "hasil_cluster": hasil_cluster,
        "kelurahan_detail": kelurahan_detail,
        "profil_cluster": profil_cluster,
        "dua_belas_pertanyaan": dua_belas_pertanyaan,
        "statistik_deskriptif": statistik_deskriptif,
        "outlier": {
            "jumlah_detail": len(outlier_flags),
            "jumlah_flags": len(outlier_flags),
            "jumlah_kelurahan_tinjau": len(outlier_kelurahan),
            "detail": outlier_flags,
            "flags": outlier_flags,
            "kelurahan_tinjau": outlier_kelurahan,
        },
        "imunisasi": {
            "siap": bool(hasil_imunisasi),
            "keterangan": f"Data imunisasi {resolved_year} tersedia untuk 7 kecamatan, 36 kelurahan, dan Kota Dumai (IDL % tersedia).",
            "persentase_idl_tersedia": True,
            "data": hasil_imunisasi,
        },
        # Payload lengkap langsung dari SituahEngine terbaru untuk UI/integrasi baru
        "situah_metadata": meta,
        "situah_analisis": analisis_rows,
        "situah_indikator": indikator_rows,
        "situah_sektor": sektor_rows,
        "situah_rekomendasi": rekom_rows,
        "situah_ranking_skenario": ranking_skenario_rows,
        "peringatan": [
            "Seluruh hasil merupakan simulasi teknis model SITUAH v1.1.0 dan belum merupakan penetapan kebijakan resmi.",
        ],
        "catatan": [
            "Clustering menggunakan StandardScaler + KMeans (K=2) + PCA dengan bobot sektor setara pada 12 indikator.",
            f"Pemeringkatan prioritas kelurahan menggunakan metode TOPSIS skenario {skenario_bobot}.",
            "Estimasi kemiskinan (Mean Change Baseline) hanya tersedia untuk evaluasi tahun 2025.",
        ],
    }


def _fmt_id(val, decimals=1):
    num = float(val or 0)
    if decimals == 0:
        return f"{int(round(num)):,}".replace(",", ".")
    return f"{num:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def build_situah_insights_payload(
    *,
    tahun=None,
    skenario_bobot="BOBOT_SETARA",
    df_ind=None,
    pendidikan_sd=None,
    kesehatan=None,
    kependudukan=None,
    tenaga_kerja=None,
    rekomendasi_db=None,
    regional=None,
):
    """Membangun payload /api/insights/ menggunakan SituahEngine terbaru."""
    engine = get_situah_engine()
    result = run_situah_analysis(
        tahun=tahun,
        skenario_bobot=skenario_bobot,
        df_indikator=df_ind,
    )
    meta = result["metadata"]
    resolved_year = int(meta["tahun"])
    analisis_rows = result["analisis"]
    indikator_rows = result["indikator"]
    sektor_rows = result["sektor"]
    rekom_rows = result["rekomendasi"]
    ranking_skenario_rows = result["ranking_skenario"]

    kec_by_kode = _kecamatan_map_by_kode()
    df_ind_map = (
        df_ind.set_index("kode_wilayah").to_dict("index")
        if df_ind is not None and not df_ind.empty
        else {}
    )

    df_an = pd.DataFrame(analisis_rows)
    df_an["c_legacy"] = df_an["kode_cluster"].map(cluster_code_to_legacy)
    distribusi = df_an["c_legacy"].value_counts().to_dict()
    total_kel = max(len(df_an), 1)
    distribusi_cluster = {
        cl: {
            "jumlah": int(distribusi.get(cl, 0)),
            "persentase": round(float(distribusi.get(cl, 0) / total_kel * 100.0), 1),
        }
        for cl in ("C1", "C2")
    }

    # Outlier / flag Z-score dari 12 indikator SituahEngine
    outlier_map = {}
    outlier_list = []
    flag_count = 0
    for row in indikator_rows:
        z_val = float(row["z_score"])
        skor = row["skor_kebutuhan"]
        if abs(z_val) >= 2.0 or (skor is not None and float(skor) >= 2.0):
            flag_count += 1
            kode = str(row["kode_wilayah"])
            entry = outlier_map.setdefault(kode, {
                "kode_wilayah": kode,
                "nama_kelurahan": row["nama_wilayah"],
                "kecamatan": kec_by_kode.get(kode, ""),
                "cluster": cluster_code_to_legacy(
                    df_an.loc[df_an["kode_wilayah"] == kode, "kode_cluster"].iloc[0]
                ),
                "jumlah_indikator_terdeteksi": 0,
                "jumlah_kondisi_terdeteksi": 0,
                "indikator_set": set(),
            })
            entry["jumlah_kondisi_terdeteksi"] += 1
            if row["nama_indikator"] not in entry["indikator_set"]:
                entry["indikator_set"].add(row["nama_indikator"])
                entry["jumlah_indikator_terdeteksi"] += 1

    for entry in sorted(outlier_map.values(), key=lambda x: (-x["jumlah_kondisi_terdeteksi"], x["kode_wilayah"])):
        outlier_list.append({
            "kode_wilayah": entry["kode_wilayah"],
            "nama_kelurahan": entry["nama_kelurahan"],
            "kecamatan": entry["kecamatan"],
            "cluster": entry["cluster"],
            "jumlah_indikator_terdeteksi": entry["jumlah_indikator_terdeteksi"],
            "jumlah_kondisi_terdeteksi": entry["jumlah_kondisi_terdeteksi"],
            "indikator_terdeteksi": ", ".join(sorted(entry["indikator_set"])),
        })

    # Perbandingan 12 indikator antar cluster C1 vs C2
    c1_kodes = set(df_an.loc[df_an["c_legacy"] == "C1", "kode_wilayah"])
    c2_kodes = set(df_an.loc[df_an["c_legacy"] == "C2", "kode_wilayah"])
    perbandingan_indikator = []
    if df_ind is not None and not df_ind.empty:
        c1_df = df_ind.loc[df_ind["kode_wilayah"].isin(c1_kodes)]
        c2_df = df_ind.loc[df_ind["kode_wilayah"].isin(c2_kodes)]
        for feat in FITUR_12_SITUAH:
            kamus_row = engine.kamus.loc[feat]
            perbandingan_indikator.append({
                "kolom": feat,
                "nama": str(kamus_row["nama_indikator"]),
                "kategori": str(kamus_row["sektor"]),
                "satuan": str(kamus_row["satuan"]),
                "rata_rata_c1": round(float(c1_df[feat].mean()), 2) if not c1_df.empty else None,
                "rata_rata_c2": round(float(c2_df[feat].mean()), 2) if not c2_df.empty else None,
            })

    # Profil cluster ringkas
    profil_cluster = []
    for cl in ("C1", "C2"):
        grp = df_an.loc[df_an["c_legacy"] == cl]
        if grp.empty:
            continue
        profil_cluster.append({
            "cluster": cl,
            "kode_cluster": str(grp["kode_cluster"].iloc[0]),
            "jumlah_kelurahan": int(len(grp)),
            "persentase": round(float(len(grp) / total_kel * 100.0), 1),
            "indikator": [
                {
                    "kolom": col,
                    "nama": lbl,
                    "rata_rata": round(float(grp[col].mean()), 3),
                }
                for col, lbl in [
                    ("skor_kebutuhan_pendidikan", "Pendidikan"),
                    ("skor_kebutuhan_kesehatan", "Kesehatan"),
                    ("skor_kebutuhan_ekonomi", "Ekonomi"),
                    ("skor_kebutuhan_sosial", "Sosial"),
                    ("skor_kebutuhan_multisektor", "Multisektor"),
                ]
            ],
        })

    # Daftar 36 kelurahan sorted by TOPSIS rank
    daftar_kelurahan = []
    for row in analisis_rows:
        kode = str(row["kode_wilayah"])
        raw_feats = df_ind_map.get(kode, {})
        out_info = next((o for o in outlier_list if o["kode_wilayah"] == kode), None)
        ind_dict = {
            feat: round(float(raw_feats.get(feat) or 0.0), 2)
            for feat in FITUR_12_SITUAH
        }
        # Kompatibilitas key lama agar komponen table lama tidak NaN sebelum UI diupdate
        ind_dict.update({
            "skor_kebutuhan_pendidikan": round(float(row["skor_kebutuhan_pendidikan"]), 3),
            "skor_kebutuhan_kesehatan": round(float(row["skor_kebutuhan_kesehatan"]), 3),
            "skor_kebutuhan_ekonomi": round(float(row["skor_kebutuhan_ekonomi"]), 3),
            "skor_kebutuhan_sosial": round(float(row["skor_kebutuhan_sosial"]), 3),
            "skor_kebutuhan_multisektor": round(float(row["skor_kebutuhan_multisektor"]), 3),
        })
        daftar_kelurahan.append({
            "kode_wilayah": kode,
            "nama_kelurahan": row["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "cluster": cluster_code_to_legacy(row["kode_cluster"]),
            "kode_cluster": row["kode_cluster"],
            "PC1": row["PC1"],
            "PC2": row["PC2"],
            "peringkat_topsis": row["peringkat_topsis"],
            "nilai_preferensi": row["nilai_preferensi"],
            "masuk_top_10": row["masuk_top_10"],
            "sektor_dominan": row["sektor_dominan"],
            "jumlah_rekomendasi": row["jumlah_rekomendasi"],
            "estimasi_kemiskinan_pct": row.get("estimasi_kemiskinan_pct"),
            "is_outlier": out_info is not None,
            "indikator_outlier": out_info["indikator_terdeteksi"] if out_info else "",
            "indikator": ind_dict,
        })

    pendidikan_sd = pendidikan_sd or {"tersedia": False, "kecamatan": []}
    kesehatan = kesehatan or {"tersedia": False}
    kependudukan = kependudukan or {"tersedia": False, "kecamatan": []}
    tenaga_kerja = tenaga_kerja or {"tersedia": False, "kecamatan": []}
    rekomendasi_db = rekomendasi_db or {"total": len(rekom_rows), "baru": len(rekom_rows), "tersimpan": 0, "diterapkan": 0, "diabaikan": 0}
    regional = regional or []
    top_kec = max(regional, key=lambda r: float(r.get("rasio_penerima_bansos") or 0)) if regional else None

    c1_n = distribusi_cluster["C1"]["jumlah"]
    c2_n = distribusi_cluster["C2"]["jumlah"]
    top3_topsis = analisis_rows[:3]
    top1 = top3_topsis[0] if top3_topsis else None
    tk_ok = bool(tenaga_kerja.get("tersedia"))
    sd_ok = bool(pendidikan_sd.get("tersedia"))

    kpis = {
        "klasterC1": {
            "nilai": f"{c1_n} Kel",
            "persen": f"{_fmt_id(distribusi_cluster['C1']['persentase'])}%",
            "subnilai": f"vs {c2_n} Kel (C2)",
            "keterangan": f"K-Means C01/C1 ({c1_n}) & C02/C2 ({c2_n}) tahun {resolved_year}",
        },
        "topsisPrioritas": {
            "nilai": top1["nama_wilayah"] if top1 else "-",
            "subnilai": f"Skor {_fmt_id(top1['nilai_preferensi'], 3)} (#1)" if top1 else "-",
            "keterangan": f"Prioritas #1 TOPSIS ({skenario_bobot})",
        },
        "outlier": {
            "nilai": f"{len(outlier_list)} Kel",
            "subnilai": f"{flag_count} Flag Z-Score",
            "keterangan": "Deteksi |Z-Score| >= 2,0 atau skor >= 2,0",
        },
        "tenagaKerja": {
            "nilai": f"{_fmt_id(tenaga_kerja['persen_bekerja'])}%" if tk_ok else "-",
            "subnilai": f"{_fmt_id(tenaga_kerja['persen_belum_bekerja'])}% belum bekerja" if tk_ok else "-",
            "keterangan": "Rasio tenaga kerja terdata",
        },
        "pendidikanSd": {
            "nilai": f"{_fmt_id(pendidikan_sd['persen_rusak_kota'])}%" if sd_ok else "-",
            "subnilai": f"{_fmt_id(pendidikan_sd['total_ruang_rusak'], 0)} ruang rusak" if sd_ok else "-",
            "keterangan": "Kerusakan ruang kelas SD-SMP",
        },
        "rekomendasi": {
            "nilai": str(rekomendasi_db.get("total", len(rekom_rows))),
            "subnilai": f"{len(rekom_rows)} aturan terpicu",
            "keterangan": f"Status: {rekomendasi_db.get('diterapkan', 0)} diterapkan",
        },
    }

    top3_labels = ", ".join(
        f"{r['nama_wilayah']} (TOPSIS={_fmt_id(r['nilai_preferensi'], 3)}, sektor {r['sektor_dominan']})"
        for r in top3_topsis
    )

    sorotan_utama = [
        {
            "id": "fokus-wilayah",
            "judul": f"Prioritas TOPSIS & Klaster AI ({resolved_year})",
            "badge": "Simulasi Teknis",
            "badgeVariant": "danger",
            "deskripsi": (
                f"SITUAH Engine (5 PKL, skenario {skenario_bobot}) mengelompokkan 36 kelurahan menjadi "
                f"C01/C1 ({c1_n} kelurahan) & C02/C2 ({c2_n} kelurahan). 3 prioritas teratas TOPSIS: {top3_labels}."
            ),
        },
        {
            "id": "kemajuan-sektor",
            "judul": "Rasio Tenaga Kerja & Pendidikan SD–SMP",
            "badge": "Terpantau",
            "badgeVariant": "success",
            "deskripsi": (
                (f"Tenaga kerja bekerja {_fmt_id(tenaga_kerja['persen_bekerja'])}% (belum/tidak bekerja {_fmt_id(tenaga_kerja['persen_belum_bekerja'])}%). " if tk_ok else "")
                + (f"Kerusakan sarana SD–SMP kota {_fmt_id(pendidikan_sd['persen_rusak_kota'])}%." if sd_ok else "")
            ).strip(),
        },
    ]

    sintesis_kebijakan = {
        "judul": f"Kesimpulan & Sintesis Multisektor ({resolved_year})",
        "ringkasan": (
            f"Evaluasi 12 indikator lintas 4 sektor pada {len(daftar_kelurahan)} kelurahan tahun {resolved_year} "
            f"menghasilkan {len(rekom_rows)} usulan intervensi Rule-Based Engine, {len(outlier_list)} kelurahan berindikator menonjol, "
            f"dan pemeringkatan TOPSIS dengan fokus tertinggi pada {top1['nama_wilayah'] if top1 else 'Kota Dumai'}."
        ),
        "model": f"SITUAH v1.1.0 (KMeans + Profiling + Rule-Based + TOPSIS {skenario_bobot})",
        "statusModel": "SIMULASI_TEKNIS",
        "statusAnalisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
        "metrikUtama": [
            {"label": "Klaster AI (K-Means)", "nilai": f"C1: {c1_n} Kel | C2: {c2_n} Kel"},
            {"label": "Prioritas #1 TOPSIS", "nilai": top1["nama_wilayah"] if top1 else "-"},
            {"label": "Rule Terpicu", "nilai": f"{len(rekom_rows)} usulan"},
        ],
        "rekomendasiTaktis": [
            f"Prioritas TOPSIS #1–#3 ({skenario_bobot}): {top3_labels}.",
            f"Klaster & Anomali Indikator: Tinjau {len(outlier_list)} kelurahan dengan Z-Score menonjol ({flag_count} flag).",
            f"Rule-Based Intervensi: {len(rekom_rows)} usulan program telah dipetakan ke unit koordinasi lintas sektor.",
        ],
        "lokasiUtama": top1["nama_wilayah"] if top1 else (top_kec["nama"] if top_kec else "Kota Dumai"),
    }

    # Temuan per sektor dari output sektor_rows
    df_sek = pd.DataFrame(sektor_rows)
    temuan_sektor = []
    opd_by_sektor = {
        "Pendidikan": "Dinas Pendidikan dan Kebudayaan",
        "Kesehatan": "Dinas Kesehatan & Puskesmas",
        "Ekonomi": "Disnakertrans & Diskop UKM",
        "Sosial": "Dinas Sosial Kota Dumai",
    }
    for sek_name in ("Pendidikan", "Kesehatan", "Ekonomi", "Sosial"):
        sub_s = df_sek.loc[df_sek["sektor"] == sek_name]
        if sub_s.empty:
            continue
        top_s = sub_s.sort_values("skor_kebutuhan_sektor", ascending=False).iloc[0]
        cnt_menonjol = int((sub_s["skor_kebutuhan_sektor"] >= 0.5).sum())
        avg_s = float(sub_s["skor_kebutuhan_sektor"].mean())
        temuan_sektor.append({
            "kategori": "Kemiskinan" if sek_name == "Ekonomi" else sek_name,
            "sektorLabel": f"Sektor {sek_name} (SITUAH Profiling)",
            "judul": f"Tertinggi di {top_s['nama_wilayah']} (Skor {_fmt_id(top_s['skor_kebutuhan_sektor'], 2)})",
            "deskripsi": (
                f"Rata-rata skor kebutuhan sektor {sek_name} kota adalah {_fmt_id(avg_s, 3)} "
                f"dengan {cnt_menonjol} kelurahan berstatus PERLU_PERHATIAN ke atas."
            ),
            "opd": opd_by_sektor.get(sek_name, "Pemerintah Kota Dumai"),
            "prioritas": "Tinggi" if float(top_s["skor_kebutuhan_sektor"]) >= 1.5 else "Sedang",
            "statUtama": f"{cnt_menonjol} Kel Perhatian",
            "badge": "warning" if cnt_menonjol >= 15 else "info",
        })

    if tk_ok:
        temuan_sektor.append({
            "kategori": "Tenaga Kerja",
            "sektorLabel": "Tenaga Kerja (Pekerjaan Penduduk)",
            "judul": f"{_fmt_id(tenaga_kerja['persen_bekerja'])}% Bekerja di Kota Dumai",
            "deskripsi": f"Proporsi belum/tidak bekerja sebesar {_fmt_id(tenaga_kerja['persen_belum_bekerja'])}% pada data {resolved_year}.",
            "opd": "Dinas Tenaga Kerja dan Transmigrasi",
            "prioritas": "Sedang",
            "statUtama": f"{_fmt_id(tenaga_kerja['persen_bekerja'])}% Bekerja",
            "badge": "info",
        })

    return {
        "success": True,
        "tahun": resolved_year,
        "tahun_tersedia": get_available_analysis_years(),
        "skenario_bobot": skenario_bobot,
        "skenario_tersedia": list(engine.topsis["bobot_skenario"]),
        "model": "SITUAH v1.1.0 (StandardScaler + KMeans + PCA + Profiling + Rule-Based + TOPSIS)",
        "status_model": "SIMULASI_TEKNIS",
        "status_analisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
        "jumlah_kelurahan": len(daftar_kelurahan),
        "jumlah_cluster": 2,
        "distribusi_cluster": distribusi_cluster,
        "profil_cluster": profil_cluster,
        "perbandingan_indikator": perbandingan_indikator,
        "daftar_kelurahan": daftar_kelurahan,
        "ringkasan_outlier": {
            "jumlah_kelurahan": len(outlier_list),
            "jumlah_flag": flag_count,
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
        "situah_analisis": analisis_rows,
        "situah_sektor": sektor_rows,
        "situah_ranking_skenario": ranking_skenario_rows,
        "situah_rekomendasi": rekom_rows,
        "catatan": (
            "C01/C1 dan C02/C2 berasal dari clustering.pkl (StandardScaler + KMeans 12 fitur). "
            "Pemeringkatan prioritas menggunakan TOPSIS dan usulan program dihasilkan oleh recommendation.pkl (status simulasi teknis)."
        ),
    }


def generate_situah_recommendation_records(
    *,
    tahun=None,
    skenario_bobot="BOBOT_SETARA",
    df_ind=None,
    sekolah_by_kec=None,
):
    """Mengonversi output rule-based SituahEngine menjadi record model Recommendation Django."""
    result = run_situah_analysis(
        tahun=tahun,
        skenario_bobot=skenario_bobot,
        df_indikator=df_ind,
    )
    rekom_rows = result["rekomendasi"]
    kec_by_kode = _kecamatan_map_by_kode()
    sekolah_by_kec = sekolah_by_kec or {}

    kategori_map = {
        "Pendidikan": "Pendidikan",
        "Kesehatan": "Kesehatan",
        "Ekonomi": "Kemiskinan",
        "Sosial": "Sosial",
    }

    daftar = []
    for row in rekom_rows:
        kode = str(row["kode_wilayah"])
        kec = kec_by_kode.get(kode, "")
        sektor_raw = str(row["sektor"])
        kategori = kategori_map.get(sektor_raw, "Sosial")
        tingkat = str(row.get("tingkat_perhatian") or "")
        rank = int(row.get("peringkat_topsis") or 99)

        if tingkat in ("SANGAT_MENONJOL", "MENONJOL") or rank <= 10:
            prioritas = "Tinggi"
        elif tingkat == "PERLU_PERHATIAN":
            prioritas = "Sedang"
        else:
            prioritas = "Rendah"

        detail_sek = (
            sekolah_by_kec.get(kec.upper().strip(), [])
            if row.get("rule_id") in ("R-P01", "R-P02")
            else []
        )

        deskripsi = (
            f"ID Rekomendasi: {row['id_rekomendasi']} | Rule: {row['rule_id']} ({tingkat})\n\n"
            f"Alasan: {row['alasan_rekomendasi']}\n"
            f"Indikator ({row['nama_indikator']}): {float(row['nilai_indikator']):.2f} {row['satuan']} "
            f"(Z-Score: {float(row['z_score']):+.2f})\n"
            f"Peringkat TOPSIS ({skenario_bobot}): #{rank} dari 36 kelurahan "
            f"(Preferensi: {float(row['nilai_preferensi']):.4f} | Klaster: {row['kode_cluster']})\n\n"
            f"Usulan Tindakan:\n{row['usulan_tindakan']}"
        )

        daftar.append({
            "source_key": f"SITUAH:{row['id_rekomendasi']}",
            "judul": f"{row['rule_id']} • {row['rekomendasi_program']} - {row['nama_wilayah']}",
            "deskripsi": deskripsi,
            "prioritas": prioritas,
            "kategori": kategori,
            "sektor": sektor_raw,
            "lokasi": f"{row['nama_wilayah']}, {kec}" if kec else str(row["nama_wilayah"]),
            "dampak": f"Menurunkan skor kebutuhan sektor {sektor_raw} di {row['nama_wilayah']} (skor saat ini: {float(row['skor_kebutuhan']):.2f}).",
            "target_waktu": f"Tahun {row['tahun']} (Perlu verifikasi instansi)",
            "opd": str(row["unit_koordinasi_usulan"]),
            "confidence": f"TOPSIS #{rank} ({float(row['nilai_preferensi']):.3f})",
            "sumber_analisis": "SITUAH_RULE_ENGINE_TOPSIS",
            "detail_sekolah": detail_sek,
        })

    return daftar, len({r["kode_wilayah"] for r in rekom_rows})

