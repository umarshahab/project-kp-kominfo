"""
Generator 12 Pertanyaan Utama SITUAH v1.1.0 (Berorientasi Pengguna Dinas).
Prinsip: Data -> Informasi -> Insight -> Prioritas -> Rekomendasi Kebijakan.
Urutan pertanyaan:
  P1.  Kaitan Multisektor (Pearson & Spearman)
  P2.  Estimasi Kemiskinan (Mean Change Baseline & Regresi)
  P3.  Pengelompokan Wilayah (K-Means, Hierarchical Ward, StandardScaler, PCA)
  P4.  Profil Kelompok (Cluster Profiling)
  P5.  Kebutuhan Sektor (Z-Score & Need Scoring)
  P6.  Permasalahan Indikator (Indicator Profiling)
  P7.  Usulan Program (Rule-Based Recommendation)
  P8.  Dasar & Tindak Lanjut (Knowledge Base & Rule-Based Inference)
  P9.  Prioritas Wilayah (TOPSIS)
  P10. Simulasi Fokus Kebijakan (TOPSIS Sensitivity Analysis)
  P11. Perkembangan Tahunan (Analisis Temporal)
  P12. Sebaran Geografis (GIS & Thematic Mapping)
"""

from functools import lru_cache
import json

import joblib
import numpy as np
import pandas as pd
from django.core.cache import cache
from scipy import stats
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.metrics import (
    davies_bouldin_score,
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
    silhouette_score,
)

from prediction.data_adapter import FITUR_12_SITUAH, get_data_indikator_kelurahan
from prediction.ml_service import get_situah_engine, run_situah_analysis


@lru_cache(maxsize=1)
def _load_parameter_sistem():
    engine = get_situah_engine()
    param_path = engine.root / "PARAMETERS" / "parameter_sistem.json"
    return json.loads(param_path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _load_experimental_models():
    engine = get_situah_engine()
    exp_dir = engine.root / "EXPERIMENTAL"
    models = []
    if not exp_dir.exists():
        return models
    for pkl_path in sorted(exp_dir.glob("*.pkl")):
        try:
            models.append(joblib.load(pkl_path))
        except Exception:
            continue
    return models


def _benjamini_hochberg(p_values):
    p_arr = np.asarray(p_values, dtype=float)
    n = len(p_arr)
    if n == 0:
        return []
    order = np.argsort(p_arr)
    ranked = p_arr[order]
    adj = np.empty(n, dtype=float)
    running_min = 1.0
    for i in range(n - 1, -1, -1):
        rank = i + 1
        val = min(running_min, ranked[i] * n / rank)
        running_min = val
        adj[i] = min(1.0, val)
    out = np.empty(n, dtype=float)
    out[order] = adj
    return out.tolist()


def _corr_strength_label(rho):
    abs_r = abs(float(rho))
    arah = "positif" if rho >= 0 else "negatif"
    if abs_r >= 0.60:
        kuat = "Kuat"
    elif abs_r >= 0.40:
        kuat = "Sedang"
    elif abs_r >= 0.20:
        kuat = "Lemah"
    else:
        kuat = "Sangat lemah"
    return f"Hubungan {arah} · {kuat}"


def _need_category_label(score):
    if score is None:
        return "Tidak dinilai"
    val = float(score)
    if val >= 2.0:
        return "Sangat menonjol"
    if val >= 1.0:
        return "Menonjol"
    if val >= 0.5:
        return "Perlu perhatian"
    return "Monitoring"


def _compute_two_way_within_corr(df_ref, feat_col, target_col="rasio_kemiskinan_aktual_pct"):
    sub = df_ref[["kode_wilayah", "tahun", feat_col, target_col]].dropna().copy()
    if len(sub) < 12:
        return None
    sub[feat_col] = sub[feat_col].astype(float)
    sub[target_col] = sub[target_col].astype(float)
    x_grand = sub[feat_col].mean()
    y_grand = sub[target_col].mean()
    x_kel = sub.groupby("kode_wilayah")[feat_col].transform("mean")
    y_kel = sub.groupby("kode_wilayah")[target_col].transform("mean")
    x_yr = sub.groupby("tahun")[feat_col].transform("mean")
    y_yr = sub.groupby("tahun")[target_col].transform("mean")
    xr = (sub[feat_col] - x_kel - x_yr + x_grand).to_numpy()
    yr = (sub[target_col] - y_kel - y_yr + y_grand).to_numpy()
    if np.std(xr) < 1e-12 or np.std(yr) < 1e-12:
        return 0.0
    return float(stats.pearsonr(xr, yr)[0])


def _collect_multiyear_context(
    *,
    resolved_year,
    tahun_tersedia,
    skenario_bobot,
    current_df,
    current_result,
):
    years = sorted({int(y) for y in (tahun_tersedia or [resolved_year])})
    dfs_by_year = {}
    results_by_year = {}

    for yr in years:
        if yr == resolved_year:
            if current_df is not None and not current_df.empty:
                dfs_by_year[yr] = current_df
            results_by_year[yr] = current_result
        else:
            cache_key = f"situah:multiyear:{yr}:{skenario_bobot}"
            cached_bundle = cache.get(cache_key)
            if cached_bundle is not None:
                dfs_by_year[yr] = pd.DataFrame(cached_bundle["df_records"])
                results_by_year[yr] = cached_bundle["result"]
                continue
            try:
                df_y = get_data_indikator_kelurahan(tahun=yr)
                if df_y is not None and len(df_y) == 36:
                    res_y = run_situah_analysis(
                        tahun=yr,
                        skenario_bobot=skenario_bobot,
                        df_indikator=df_y,
                    )
                    dfs_by_year[yr] = df_y
                    results_by_year[yr] = res_y
                    cache.set(
                        cache_key,
                        {
                            "df_records": json.loads(df_y.to_json(orient="records", force_ascii=False)),
                            "result": res_y,
                        },
                        60,
                    )
            except Exception:
                continue

    return dfs_by_year, results_by_year


def _evaluate_regression_models(df25, engine, param_sistem):
    """Evaluasi lengkap Mean Change Baseline, Persistence, dan seluruh model eksperimen A & B pada 2025."""
    rows = []
    if df25 is None or df25.empty or "rasio_kemiskinan_aktual_pct" not in df25.columns:
        return rows
    valid = df25["rasio_kemiskinan_aktual_pct"].notna() & df25["rasio_kemiskinan_tahun_sebelumnya_pct"].notna()
    sub = df25.loc[valid].copy()
    if sub.empty:
        return rows

    y25 = sub["rasio_kemiskinan_aktual_pct"].astype(float).to_numpy()
    y24 = sub["rasio_kemiskinan_tahun_sebelumnya_pct"].astype(float).to_numpy()

    mean_delta = float(engine.regression["mean_delta_pp"])
    pred_mcb = y24 + mean_delta
    rows.append({
        "metode": "Mean Change Baseline",
        "skenario": "B",
        "formula_output": "LAG_PLUS_MEAN_DELTA",
        "is_primary": True,
        "mae": round(float(mean_absolute_error(y25, pred_mcb)), 4),
        "rmse": round(float(root_mean_squared_error(y25, pred_mcb)), 4),
        "r2": round(float(r2_score(y25, pred_mcb)), 4),
        "r2_perubahan": round(float(param_sistem["parameter_estimasi"]["testing"]["R2_perubahan"]), 4),
    })

    rows.append({
        "metode": "Persistence Baseline",
        "skenario": "B",
        "formula_output": "LAG_ONLY_ZERO_DELTA",
        "is_primary": False,
        "mae": round(float(mean_absolute_error(y25, y24)), 4),
        "rmse": round(float(root_mean_squared_error(y25, y24)), 4),
        "r2": round(float(r2_score(y25, y24)), 4),
        "r2_perubahan": None,
    })

    for artifact in _load_experimental_models():
        feats = artifact.get("fitur") or []
        if not set(feats).issubset(sub.columns):
            continue
        X = sub[feats].astype(float)
        raw_pred = np.asarray(artifact["model"].predict(X), dtype=float)
        pred = y24 + raw_pred if artifact.get("formula_output") == "LAG_PLUS_DELTA" else raw_pred
        rows.append({
            "metode": str(artifact["metode"]),
            "skenario": str(artifact["skenario"]),
            "formula_output": str(artifact.get("formula_output") or ""),
            "is_primary": False,
            "mae": round(float(mean_absolute_error(y25, pred)), 4),
            "rmse": round(float(root_mean_squared_error(y25, pred)), 4),
            "r2": round(float(r2_score(y25, pred)), 4),
            "r2_perubahan": None,
        })

    rows.sort(key=lambda r: (0 if r["skenario"] == "B" else 1, r["rmse"]))
    return rows


def _evaluate_clustering_and_ward(engine, df_ref, df_curr, param_sistem):
    """Hitung metrik K-Means vs Hierarchical Ward & selisih keanggotaan tahun berjalan."""
    km_model = engine.clustering["model"]
    scaler = engine.clustering["scaler"]
    km_c = km_model.cluster_centers_

    comparison_configs = []
    ward_diff_names = []
    ward_labels_curr = {}
    sil_ref = round(float(param_sistem["parameter_clustering"]["silhouette_referensi"]), 4)
    dbi_ref = None
    ari_ref = round(float(param_sistem["parameter_clustering"]["ARI_stabilitas_mean"]), 4)

    if df_ref is not None and not df_ref.empty and set(FITUR_12_SITUAH).issubset(df_ref.columns):
        Z_ref = scaler.transform(df_ref[FITUR_12_SITUAH].astype(float))
        Xw_ref = pd.DataFrame(Z_ref * engine.bobot, columns=FITUR_12_SITUAH)
        km_lbl_ref = km_model.predict(Xw_ref)

        sil_ref = round(float(silhouette_score(Xw_ref, km_lbl_ref)), 4)
        dbi_ref = round(float(davies_bouldin_score(Xw_ref, km_lbl_ref)), 4)

        km_f8 = KMeans(n_clusters=8, random_state=42, n_init=20).fit(Z_ref)
        ward_w2 = AgglomerativeClustering(n_clusters=2, linkage="ward").fit(Xw_ref)
        ward_f7 = AgglomerativeClustering(n_clusters=7, linkage="ward").fit(Z_ref)

        comparison_configs = [
            {
                "metode": "K-Means (Model Utama)",
                "bobot": "Sektor setara",
                "jumlah_cluster": 2,
                "silhouette": sil_ref,
                "davies_bouldin": dbi_ref,
                "utama": True,
            },
            {
                "metode": "K-Means",
                "bobot": "Fitur setara",
                "jumlah_cluster": 8,
                "silhouette": round(float(silhouette_score(Z_ref, km_f8.labels_)), 4),
                "davies_bouldin": round(float(davies_bouldin_score(Z_ref, km_f8.labels_)), 4),
                "utama": False,
            },
            {
                "metode": "Hierarchical Ward",
                "bobot": "Sektor setara",
                "jumlah_cluster": 2,
                "silhouette": round(float(silhouette_score(Xw_ref, ward_w2.labels_)), 4),
                "davies_bouldin": round(float(davies_bouldin_score(Xw_ref, ward_w2.labels_)), 4),
                "utama": False,
            },
            {
                "metode": "Hierarchical Ward",
                "bobot": "Fitur setara",
                "jumlah_cluster": 7,
                "silhouette": round(float(silhouette_score(Z_ref, ward_f7.labels_)), 4),
                "davies_bouldin": round(float(davies_bouldin_score(Z_ref, ward_f7.labels_)), 4),
                "utama": False,
            },
        ]

        if df_curr is not None and not df_curr.empty and set(FITUR_12_SITUAH).issubset(df_curr.columns):
            centroids_w = np.array([Xw_ref.to_numpy()[ward_w2.labels_ == c].mean(axis=0) for c in range(2)])
            if (
                np.linalg.norm(centroids_w[0] - km_c[0]) + np.linalg.norm(centroids_w[1] - km_c[1])
                > np.linalg.norm(centroids_w[0] - km_c[1]) + np.linalg.norm(centroids_w[1] - km_c[0])
            ):
                centroids_w = centroids_w[[1, 0]]

            Z_curr = scaler.transform(df_curr[FITUR_12_SITUAH].astype(float))
            Xw_curr = pd.DataFrame(Z_curr * engine.bobot, columns=FITUR_12_SITUAH)
            km_curr = km_model.predict(Xw_curr)
            ward_curr = np.argmin(((Xw_curr.to_numpy()[:, None, :] - centroids_w[None, :, :]) ** 2).sum(axis=2), axis=1)

            for idx, row_c in df_curr.reset_index(drop=True).iterrows():
                kode = str(row_c["kode_wilayah"])
                w_code = "C01" if int(ward_curr[idx]) == 0 else "C02"
                ward_labels_curr[kode] = w_code
                if int(km_curr[idx]) != int(ward_curr[idx]):
                    ward_diff_names.append(str(row_c["nama_wilayah"]))

    return {
        "silhouette_ref": sil_ref,
        "davies_bouldin_ref": dbi_ref,
        "ari_stabilitas": ari_ref,
        "comparison_configs": comparison_configs,
        "ward_labels_curr": ward_labels_curr,
        "ward_diff_names": ward_diff_names,
    }


def _compute_centroid_distances(engine, df_curr):
    if df_curr is None or df_curr.empty or not set(FITUR_12_SITUAH).issubset(df_curr.columns):
        return {}
    try:
        df_s = df_curr.sort_values("kode_wilayah").reset_index(drop=True)
        Z = engine.clustering["scaler"].transform(df_s[FITUR_12_SITUAH].astype(float))
        Xw = pd.DataFrame(Z * engine.bobot, columns=FITUR_12_SITUAH)
        dists = engine.clustering["model"].transform(Xw)
        lbls = engine.clustering["model"].predict(Xw)
        return {
            str(k): round(float(dists[idx, int(lbls[idx])]), 4)
            for idx, k in enumerate(df_s["kode_wilayah"])
        }
    except Exception:
        return {}


def build_dua_belas_pertanyaan(
    *,
    resolved_year,
    tahun_tersedia,
    skenario_bobot,
    df_ind,
    result,
    kec_by_kode,
):
    engine = get_situah_engine()
    param_sistem = _load_parameter_sistem()
    dfs_by_year, results_by_year = _collect_multiyear_context(
        resolved_year=resolved_year,
        tahun_tersedia=tahun_tersedia,
        skenario_bobot=skenario_bobot,
        current_df=df_ind,
        current_result=result,
    )

    kamus_map = {str(k): v for k, v in engine.kamus.to_dict("index").items()}
    kb_rules = engine.recommendation.get("knowledge_base") or []
    kb_map = {str(r["rule_id"]): r for r in kb_rules}

    curr_analisis = result["analisis"]
    curr_indikator = result["indikator"]
    curr_sektor = result["sektor"]
    curr_rekom = result["rekomendasi"]
    curr_ranking = result["ranking_skenario"]
    curr_analisis_map = {str(r["kode_wilayah"]): r for r in curr_analisis}
    curr_df_map = (
        df_ind.set_index("kode_wilayah").to_dict("index")
        if df_ind is not None and not df_ind.empty
        else {}
    )
    centroid_dists = _compute_centroid_distances(engine, df_ind)

    # Frame referensi 2023-2025 untuk P1, P2, P3, P4
    ref_years = [yr for yr in sorted(dfs_by_year) if yr < 2026]
    df_ref = (
        pd.concat([dfs_by_year[yr] for yr in ref_years], ignore_index=True)
        if ref_years
        else (df_ind.copy() if df_ind is not None else pd.DataFrame())
    )
    df_ref_valid = (
        df_ref.loc[df_ref["rasio_kemiskinan_aktual_pct"].notna()].copy()
        if (df_ref is not None and not df_ref.empty and "rasio_kemiskinan_aktual_pct" in df_ref.columns)
        else pd.DataFrame()
    )

    # =========================================================================
    # P1: Kaitan Multisektor (Pearson & Spearman)
    # =========================================================================
    p1_ind_rows = []
    p1_sector_rows = []
    p1_stability_rows = []
    p1_scatter_by_feat = {}
    p1_within_fe_pendapatan = None
    p1_ind_matrix = None

    if not df_ref_valid.empty:
        # Korelasi level sektor (skor_kebutuhan_{sektor} vs rasio kemiskinan) pada periode referensi
        ref_an_frames = [
            pd.DataFrame(results_by_year[yr]["analisis"])
            for yr in ref_years
            if yr in results_by_year
        ]
        if ref_an_frames:
            ref_an_df = pd.concat(ref_an_frames, ignore_index=True)
            merged_ref = ref_an_df.merge(
                df_ref_valid[["tahun", "kode_wilayah", "rasio_kemiskinan_aktual_pct"]],
                on=["tahun", "kode_wilayah"],
            )
            for sek_key, sek_label in [
                ("ekonomi", "Ekonomi"),
                ("sosial", "Sosial"),
                ("kesehatan", "Kesehatan"),
                ("pendidikan", "Pendidikan"),
            ]:
                col_s = f"skor_kebutuhan_{sek_key}"
                if col_s in merged_ref.columns and len(merged_ref) >= 6:
                    x_s = merged_ref[col_s].astype(float).to_numpy()
                    y_s = merged_ref["rasio_kemiskinan_aktual_pct"].astype(float).to_numpy()
                    pr_s, pp_s = stats.pearsonr(x_s, y_s)
                    sr_s, sp_s = stats.spearmanr(x_s, y_s)
                    p1_sector_rows.append({
                        "sektor": sek_label,
                        "sektor_key": sek_key,
                        "pearson_r": round(float(pr_s), 4),
                        "pearson_p": round(float(pp_s), 4),
                        "spearman_rho": round(float(sr_s), 4),
                        "spearman_p": round(float(sp_s), 4),
                        "interpretasi": _corr_strength_label(sr_s),
                    })
            p1_sector_rows.sort(key=lambda r: abs(r["spearman_rho"]), reverse=True)

        # Korelasi 12 indikator asli vs rasio kemiskinan
        p_raw_list, s_raw_list, tmp_rows = [], [], []
        y_arr = df_ref_valid["rasio_kemiskinan_aktual_pct"].astype(float).to_numpy()
        for feat in FITUR_12_SITUAH:
            x_arr = df_ref_valid[feat].astype(float).to_numpy()
            if np.std(x_arr) < 1e-12 or np.std(y_arr) < 1e-12:
                pr, pp, sr, sp = 0.0, 1.0, 0.0, 1.0
            else:
                pr, pp = stats.pearsonr(x_arr, y_arr)
                sr, sp = stats.spearmanr(x_arr, y_arr)
            p_raw_list.append(float(pp))
            s_raw_list.append(float(sp))
            k_info = kamus_map.get(feat, {})
            tmp_rows.append({
                "fitur": feat,
                "indikator": str(k_info.get("nama_indikator", feat)),
                "sektor": str(k_info.get("sektor", "-")),
                "satuan": str(k_info.get("satuan", "")),
                "pearson_r": round(float(pr), 4),
                "pearson_p": round(float(pp), 4),
                "spearman_rho": round(float(sr), 4),
                "spearman_p": round(float(sp), 4),
                "interpretasi": _corr_strength_label(sr),
            })
        q_pear = _benjamini_hochberg(p_raw_list)
        q_spear = _benjamini_hochberg(s_raw_list)
        for idx, row in enumerate(tmp_rows):
            row["pearson_q_fdr"] = round(float(q_pear[idx]), 4)
            row["spearman_q_fdr"] = round(float(q_spear[idx]), 4)
        p1_ind_rows = sorted(tmp_rows, key=lambda r: abs(r["spearman_rho"]), reverse=True)

        # Matriks korelasi 13x13 (12 indikator 4 sektor + Rasio Kemiskinan Simulasi)
        if len(df_ref_valid) >= 6:
            matrix_cols = [*FITUR_12_SITUAH, "rasio_kemiskinan_aktual_pct"]
            mat_df = df_ref_valid[matrix_cols].astype(float)
            corr_s_df = mat_df.corr(method="spearman").fillna(0.0)
            corr_p_df = mat_df.corr(method="pearson").fillna(0.0)
            n_feat = len(matrix_cols)
            s_mat = [
                [1.0 if i == j else round(float(corr_s_df.iloc[i, j]), 4) for j in range(n_feat)]
                for i in range(n_feat)
            ]
            p_mat = [
                [1.0 if i == j else round(float(corr_p_df.iloc[i, j]), 4) for j in range(n_feat)]
                for i in range(n_feat)
            ]
            off_diag_abs = [
                max(abs(s_mat[i][j]), abs(p_mat[i][j]))
                for i in range(n_feat)
                for j in range(i + 1, n_feat)
            ]
            max_abs_off = max(off_diag_abs) if off_diag_abs else 0.0
            strong_threshold = 0.50 if max_abs_off >= 0.50 else 0.40 if max_abs_off >= 0.40 else 0.20
            p1_ind_matrix = {
                "indicators": [
                    {
                        "fitur": f,
                        "indikator": "Rasio Kemiskinan Simulasi"
                        if f == "rasio_kemiskinan_aktual_pct"
                        else str(kamus_map.get(f, {}).get("nama_indikator", f)),
                        "sektor": "Target"
                        if f == "rasio_kemiskinan_aktual_pct"
                        else str(kamus_map.get(f, {}).get("sektor", "-")),
                    }
                    for f in matrix_cols
                ],
                "spearman": s_mat,
                "pearson": p_mat,
                "max_abs_off_diag": round(float(max_abs_off), 4),
                "strong_threshold": strong_threshold,
                "n_observasi": int(len(df_ref_valid)),
            }

        # Stabilitas korelasi per tahun & fixed effects within correlation
        for yr in ref_years:
            sub_y = df_ref_valid.loc[df_ref_valid["tahun"] == yr]
            if len(sub_y) >= 10:
                yy = sub_y["rasio_kemiskinan_aktual_pct"].astype(float).to_numpy()
                stab = {"tahun": yr}
                for feat in FITUR_12_SITUAH:
                    xx = sub_y[feat].astype(float).to_numpy()
                    sr_y = float(stats.spearmanr(xx, yy)[0]) if np.std(xx) > 1e-12 else 0.0
                    stab[feat] = round(sr_y, 4)
                p1_stability_rows.append(stab)

        p1_within_fe_pendapatan = _compute_two_way_within_corr(df_ref_valid, "ekonomi__pendapatan_indikator_rp")
        if p1_within_fe_pendapatan is not None:
            p1_within_fe_pendapatan = round(float(p1_within_fe_pendapatan), 4)

        # Scatter & tabel pasangan nilai indikator vs kemiskinan (pakai tahun aktif jika ada kemiskinan, else 2025)
        scatter_yr = resolved_year if (resolved_year < 2026 and resolved_year in dfs_by_year) else (max(ref_years) if ref_years else None)
        df_scat = dfs_by_year.get(scatter_yr) if scatter_yr else None
        if df_scat is not None and not df_scat.empty and "rasio_kemiskinan_aktual_pct" in df_scat.columns:
            an_scat_map = {str(r["kode_wilayah"]): r for r in results_by_year[scatter_yr]["analisis"]}
            for feat in FITUR_12_SITUAH:
                pts = []
                for _, row_s in df_scat.iterrows():
                    kode = str(row_s["kode_wilayah"])
                    an_r = an_scat_map.get(kode, {})
                    pts.append({
                        "kode_wilayah": kode,
                        "nama_wilayah": str(row_s["nama_wilayah"]),
                        "kecamatan": kec_by_kode.get(kode, ""),
                        "tahun": int(scatter_yr),
                        "nilai_indikator": round(float(row_s[feat]), 4),
                        "rasio_kemiskinan_pct": round(float(row_s["rasio_kemiskinan_aktual_pct"]), 4)
                        if pd.notna(row_s["rasio_kemiskinan_aktual_pct"])
                        else None,
                        "skor_kebutuhan_sektor": round(
                            float(an_r.get(f"skor_kebutuhan_{str(kamus_map.get(feat, {}).get('sektor', 'ekonomi')).lower()}", 0.0)),
                            4,
                        ),
                    })
                p1_scatter_by_feat[feat] = pts

    top_sector_p1 = p1_sector_rows[0] if p1_sector_rows else {"sektor": "Ekonomi", "spearman_rho": 0.0, "pearson_r": 0.0}
    top_ind_p1 = p1_ind_rows[0] if p1_ind_rows else {"indikator": "Pendapatan per kapita", "spearman_rho": 0.0, "pearson_r": 0.0}

    p1 = {
        "id": "P1",
        "nomor": 1,
        "judul": "Kaitan Multisektor",
        "pertanyaan": "Indikator pendidikan, kesehatan, ekonomi, dan sosial apa yang paling berkaitan dengan kemiskinan di Kota Dumai?",
        "metode": "Pearson dan Spearman",
        "pilar": "Diagnostic Analytics",
        "summary_cards": [
            {
                "label": "Sektor Korelasi Tertinggi",
                "value": top_sector_p1["sektor"],
                "note": f"Spearman {top_sector_p1['spearman_rho']:+.4f} (2023–2025)",
            },
            {
                "label": "Indikator Kaitan Terbesar",
                "value": top_ind_p1["indikator"],
                "note": f"Spearman {top_ind_p1['spearman_rho']:+.4f} · Pearson {top_ind_p1['pearson_r']:+.4f}",
            },
            {
                "label": "Observasi Referensi",
                "value": f"{len(df_ref_valid)}",
                "note": "Kelurahan-tahun periode 2023–2025",
            },
            {
                "label": "Catatan Kausalitas",
                "value": f"{p1_within_fe_pendapatan:+.4f}" if p1_within_fe_pendapatan is not None else "Lemah",
                "note": "Korelasi fixed-effects pendapatan (belum membuktikan sebab-akibat)",
            },
        ],
        "temuan_kunci": [
            f"Sektor {top_sector_p1['sektor']} memiliki hubungan relatif tertinggi dengan kemiskinan (Spearman {top_sector_p1['spearman_rho']:+.4f}), namun kekuatannya tergolong lemah.",
            f"Pada tingkat indikator, {top_ind_p1['indikator']} menempati posisi pertama (Spearman {top_ind_p1['spearman_rho']:+.4f}; Pearson {top_ind_p1['pearson_r']:+.4f}).",
            "Korelasi tidak membuktikan bahwa suatu indikator menyebabkan kemiskinan; pada 2026 hubungan tidak dihitung ulang karena target kemiskinan ditahan.",
        ],
        "insight_dinas": f"{top_ind_p1['indikator']} merupakan indikator paling menonjol untuk dikaji lebih lanjut bersama {top_sector_p1['sektor']}.",
        "arah_tindak_lanjut": "Buka tab Kebutuhan Sektor (P5) dan Usulan Program (P7) untuk memeriksa kebutuhan penanganan wilayah terkait.",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": "Korelasi Skor Kebutuhan Sektor vs Kemiskinan (2023–2025)",
            "labels": [r["sektor"] for r in p1_sector_rows],
            "datasets": [
                {
                    "label": "Spearman (ρ)",
                    "data": [r["spearman_rho"] for r in p1_sector_rows],
                    "color": "#2563eb",
                },
                {
                    "label": "Pearson (r)",
                    "data": [r["pearson_r"] for r in p1_sector_rows],
                    "color": "#64748b",
                },
            ],
        },
        "secondary_chart": {
            "stability_rows": p1_stability_rows,
            "scatter_by_feat": p1_scatter_by_feat,
            "sector_rows": p1_sector_rows,
            "indicator_matrix": p1_ind_matrix,
        },
        "kolom_tabel": [
            {"key": "indikator", "label": "Indikator"},
            {"key": "sektor", "label": "Sektor"},
            {"key": "pearson_r", "label": "Pearson r"},
            {"key": "spearman_rho", "label": "Spearman ρ"},
            {"key": "spearman_q_fdr", "label": "FDR q-val"},
            {"key": "interpretasi", "label": "Interpretasi"},
        ],
        "tabel": p1_ind_rows,
        "detail_teknis": {
            "periode_referensi": "2023–2025 (N=108 observasi kelurahan-tahun)",
            "korelasi_sektor": p1_sector_rows,
            "stabilitas_tahunan": p1_stability_rows,
            "within_fe_pendapatan": p1_within_fe_pendapatan,
            "catatan": "Tabel indikator diurutkan berdasarkan nilai absolut Spearman |ρ| secara menurun.",
        },
    }

    # =========================================================================
    # P2: Estimasi Kemiskinan (Regression, Residual Learning & Mean Change Baseline)
    # =========================================================================
    df25 = dfs_by_year.get(2025)
    all_reg_models = _evaluate_regression_models(df25, engine, param_sistem)
    mcb_row = next((m for m in all_reg_models if m["is_primary"]), None)
    param_est_test = param_sistem["parameter_estimasi"]["testing"]
    mean_delta_pp = float(engine.regression["mean_delta_pp"])

    p2_kel_rows = []
    if df25 is not None and not df25.empty and 2025 in results_by_year:
        an25_map = {str(r["kode_wilayah"]): r for r in results_by_year[2025]["analisis"]}
        for _, row25 in df25.iterrows():
            kode = str(row25["kode_wilayah"])
            y24_v = float(row25["rasio_kemiskinan_tahun_sebelumnya_pct"]) if pd.notna(row25["rasio_kemiskinan_tahun_sebelumnya_pct"]) else None
            y25_v = float(row25["rasio_kemiskinan_aktual_pct"]) if pd.notna(row25["rasio_kemiskinan_aktual_pct"]) else None
            est_v = float(an25_map.get(kode, {}).get("estimasi_kemiskinan_pct")) if an25_map.get(kode, {}).get("estimasi_kemiskinan_pct") is not None else None
            err_pp = round(abs(y25_v - est_v), 4) if (y25_v is not None and est_v is not None) else None
            chg_pp = round(y25_v - y24_v, 4) if (y25_v is not None and y24_v is not None) else None
            p2_kel_rows.append({
                "kode_wilayah": kode,
                "nama_wilayah": str(row25["nama_wilayah"]),
                "kecamatan": kec_by_kode.get(kode, ""),
                "tahun_evaluasi": 2025,
                "riwayat_2024_pct": round(y24_v, 4) if y24_v is not None else None,
                "aktual_2025_pct": round(y25_v, 4) if y25_v is not None else None,
                "estimasi_2025_pct": round(est_v, 4) if est_v is not None else None,
                "error_absolut_pp": err_pp,
                "perubahan_pp": chg_pp,
            })
        p2_kel_rows.sort(key=lambda r: -(r["error_absolut_pp"] or 0.0))

    scen_b_models = [m for m in all_reg_models if m["skenario"] == "B"]
    scen_a_models = [m for m in all_reg_models if m["skenario"] == "A"]
    mae_val = mcb_row["mae"] if mcb_row else round(float(param_est_test["MAE"]), 4)
    rmse_val = mcb_row["rmse"] if mcb_row else round(float(param_est_test["RMSE"]), 4)
    r2_val = mcb_row["r2"] if mcb_row else round(float(param_est_test["R2"]), 4)
    r2_chg_val = mcb_row["r2_perubahan"] if mcb_row else round(float(param_est_test["R2_perubahan"]), 4)

    p2 = {
        "id": "P2",
        "nomor": 2,
        "judul": "Estimasi Kemiskinan",
        "pertanyaan": "Bagaimana estimasi tingkat kemiskinan berdasarkan data historis dan seberapa andal hasilnya?",
        "metode": "Regression, Residual Learning dan Mean Change Baseline",
        "pilar": "Predictive Analytics",
        "estimasi_2026_tersedia": False,
        "status_estimasi_2026": "Estimasi belum tersedia (target kemiskinan 2026 ditahan karena validasi data).",
        "summary_cards": [
            {
                "label": "MAE Estimasi 2025",
                "value": f"{mae_val:.4f} pp",
                "note": "Mean Change Baseline (utama)",
            },
            {
                "label": "RMSE Estimasi 2025",
                "value": f"{rmse_val:.4f} pp",
                "note": "Mean Change Baseline · 36 kelurahan",
            },
            {
                "label": "R² Level 2025",
                "value": f"{r2_val:.4f}",
                "note": f"R² perubahan {r2_chg_val:.4f} (bukan % akurasi)",
            },
            {
                "label": "Estimasi 2026",
                "value": "Belum tersedia",
                "note": "Data target 2026 ditahan untuk verifikasi",
            },
        ],
        "temuan_kunci": [
            f"Riwayat kemiskinan jauh lebih andal dibanding model tanpa riwayat (RMSE Skenario B {rmse_val:.4f} vs Skenario A > {min((m['rmse'] for m in scen_a_models), default=3.6):.4f}).",
            f"Mean Change Baseline menghasilkan MAE {mae_val:.4f} poin persentase dengan rumus y_2025 = y_2024 {mean_delta_pp:+.6f}.",
            f"Nilai R² perubahan masih {r2_chg_val:.4f}, dan untuk tahun 2026 estimasi ditahan ('Estimasi belum tersedia', bukan 0%).",
        ],
        "insight_dinas": "Hasil estimasi 2025 dapat dijadikan pembanding teknis terhadap tren historis, namun belum layak menjadi proyeksi resmi kebijakan.",
        "arah_tindak_lanjut": "Lakukan verifikasi data lapangan pada kelurahan dengan error absolut estimasi tertinggi pada evaluasi 2025.",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": "Perbandingan RMSE Model Skenario B (Evaluasi 2025 · Lebih Kecil Lebih Baik)",
            "labels": [m["metode"] for m in scen_b_models],
            "datasets": [
                {
                    "label": "RMSE (pp)",
                    "data": [m["rmse"] for m in scen_b_models],
                    "color": "#2563eb",
                    "colors": ["#2563eb" if m["is_primary"] else "#94a3b8" for m in scen_b_models],
                }
            ],
        },
        "secondary_chart": {
            "scatter_aktual_estimasi": [
                {
                    "kode_wilayah": r["kode_wilayah"],
                    "nama_wilayah": r["nama_wilayah"],
                    "kecamatan": r["kecamatan"],
                    "x": r["aktual_2025_pct"],
                    "y": r["estimasi_2025_pct"],
                    "error_pp": r["error_absolut_pp"],
                }
                for r in p2_kel_rows
                if r["aktual_2025_pct"] is not None and r["estimasi_2025_pct"] is not None
            ],
            "all_models_eval": all_reg_models,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "riwayat_2024_pct", "label": "Riwayat 2024 (%)"},
            {"key": "aktual_2025_pct", "label": "Aktual 2025 (%)"},
            {"key": "estimasi_2025_pct", "label": "Estimasi 2025 (%)"},
            {"key": "error_absolut_pp", "label": "Error (pp)"},
        ],
        "tabel": p2_kel_rows,
        "detail_teknis": {
            "formula_utama": f"y_t = y_(t-1) {mean_delta_pp:+.6f}",
            "mean_delta_pp": round(mean_delta_pp, 6),
            "r2_level": r2_val,
            "r2_perubahan": r2_chg_val,
            "semua_model_evaluasi": all_reg_models,
        },
    }

    # =========================================================================
    # P3: Pengelompokan Wilayah (K-Means, Hierarchical Ward, StandardScaler, PCA)
    # =========================================================================
    clust_eval = _evaluate_clustering_and_ward(engine, df_ref, df_ind, param_sistem)
    c01_count = sum(1 for r in curr_analisis if r["kode_cluster"] == "C01")
    c02_count = sum(1 for r in curr_analisis if r["kode_cluster"] == "C02")
    total_curr = max(len(curr_analisis), 1)
    flagged_count = sum(1 for r in curr_analisis if r.get("perlu_tinjau_profil"))

    p3_table = []
    pca_points = []
    for row in curr_analisis:
        kode = str(row["kode_wilayah"])
        ward_c = clust_eval["ward_labels_curr"].get(kode, row["kode_cluster"])
        pc1 = round(float(row["PC1"]), 4)
        pc2 = round(float(row["PC2"]), 4)
        j_cent = centroid_dists.get(kode)
        flag_tinjau = bool(row.get("perlu_tinjau_profil"))
        item = {
            "kode_wilayah": kode,
            "nama_wilayah": row["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "kode_cluster": row["kode_cluster"],
            "ward_cluster": ward_c,
            "konsisten_ward": ward_c == row["kode_cluster"],
            "sektor_dominan": row["sektor_dominan"],
            "jarak_centroid": j_cent,
            "perlu_tinjau_profil": flag_tinjau,
            "status_peninjauan": "Perlu ditinjau" if flag_tinjau else "Normal",
            "PC1": pc1,
            "PC2": pc2,
        }
        p3_table.append(item)
        pca_points.append(item)
    p3_table.sort(key=lambda r: (r["kode_cluster"], r["jarak_centroid"] or 999.0))

    p3 = {
        "id": "P3",
        "nomor": 3,
        "judul": "Pengelompokan Wilayah",
        "pertanyaan": "Wilayah mana saja yang memiliki kesamaan karakteristik multisektor?",
        "metode": "K-Means, Hierarchical Ward, StandardScaler dan PCA",
        "pilar": "Diagnostic Analytics",
        "summary_cards": [
            {
                "label": f"Kelompok C01 ({resolved_year})",
                "value": f"{c01_count} kelurahan",
                "note": f"{(c01_count / total_curr * 100):.1f}% wilayah",
            },
            {
                "label": f"Kelompok C02 ({resolved_year})",
                "value": f"{c02_count} kelurahan",
                "note": f"{(c02_count / total_curr * 100):.1f}% wilayah",
            },
            {
                "label": "Silhouette & DBI Ref",
                "value": f"{clust_eval['silhouette_ref']:.4f}",
                "note": f"DBI {clust_eval['davies_bouldin_ref']} · ARI {clust_eval['ari_stabilitas']:.4f}",
            },
            {
                "label": "Selisih K-Means vs Ward",
                "value": f"{len(clust_eval['ward_diff_names'])} kelurahan",
                "note": ", ".join(clust_eval["ward_diff_names"][:4]) or "Sepenuhnya konsisten",
            },
        ],
        "temuan_kunci": [
            f"Kelompok C01 ({c01_count} kelurahan) dan C02 ({c02_count} kelurahan) mengelompokkan kesamaan profil multisektor, bukan peringkat miskin/sejahtera.",
            f"Kualitas pemisahan masih lemah (Silhouette {clust_eval['silhouette_ref']:.4f}, DBI {clust_eval['davies_bouldin_ref']}, ARI {clust_eval['ari_stabilitas']:.4f}).",
            f"Terdapat {len(clust_eval['ward_diff_names'])} wilayah berbeda antara K-Means dan pendekatan nearest-centroid Ward pada {resolved_year}: {', '.join(clust_eval['ward_diff_names']) or '-'}.",
        ],
        "insight_dinas": "Kelompok wilayah membantu mengelompokkan pola kesamaan multisektor, tetapi profil tiap kelurahan tetap wajib ditinjau masing-masing karena pemisahan cluster lemah.",
        "arah_tindak_lanjut": f"Periksa {flagged_count} kelurahan yang memiliki flag peninjauan profil serta wilayah perbatasan pada plot PCA.",
        "chart": {
            "type": "bar",
            "title": f"Distribusi Keanggotaan Cluster Tahun {resolved_year}",
            "labels": ["Kelompok C01", "Kelompok C02"],
            "datasets": [
                {
                    "label": "Jumlah Kelurahan",
                    "data": [c01_count, c02_count],
                    "color": "#2563eb",
                    "colors": ["#2563eb", "#7c3aed"],
                }
            ],
        },
        "secondary_chart": {
            "pca_points": pca_points,
            "comparison_configs": clust_eval["comparison_configs"],
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "kode_cluster", "label": "Kelompok"},
            {"key": "sektor_dominan", "label": "Sektor Dominan"},
            {"key": "jarak_centroid", "label": "Jarak Centroid"},
            {"key": "status_peninjauan", "label": "Peninjauan Profil"},
        ],
        "tabel": p3_table,
        "detail_teknis": {
            "silhouette_score": clust_eval["silhouette_ref"],
            "davies_bouldin_index": clust_eval["davies_bouldin_ref"],
            "ari_stabilitas": clust_eval["ari_stabilitas"],
            "perbandingan_konfigurasi": clust_eval["comparison_configs"],
            "wilayah_berbeda_ward": clust_eval["ward_diff_names"],
        },
    }

    # =========================================================================
    # P4: Profil Kelompok (Cluster Profiling)
    # =========================================================================
    pcfg = param_sistem["parameter_clustering"]
    centroid_z = pcfg["centroid_z"]
    centroid_raw = pcfg["centroid_satuan_asli"]

    # Rata-rata kebutuhan sektor & kemiskinan per cluster pada periode referensi 2023-2025
    ref_cluster_summary = {"C01": {}, "C02": {}}
    if ref_years:
        ref_an_all = pd.concat(
            [pd.DataFrame(results_by_year[yr]["analisis"]) for yr in ref_years if yr in results_by_year],
            ignore_index=True,
        )
        if not df_ref_valid.empty:
            ref_an_all = ref_an_all.merge(
                df_ref_valid[["tahun", "kode_wilayah", "rasio_kemiskinan_aktual_pct"]],
                on=["tahun", "kode_wilayah"],
                how="left",
            )
        for ck in ("C01", "C02"):
            sub_c = ref_an_all.loc[ref_an_all["kode_cluster"] == ck]
            ref_cluster_summary[ck] = {
                "n_obs": int(len(sub_c)),
                "pendidikan": round(float(sub_c["skor_kebutuhan_pendidikan"].mean()), 4) if not sub_c.empty else 0.0,
                "kesehatan": round(float(sub_c["skor_kebutuhan_kesehatan"].mean()), 4) if not sub_c.empty else 0.0,
                "ekonomi": round(float(sub_c["skor_kebutuhan_ekonomi"].mean()), 4) if not sub_c.empty else 0.0,
                "sosial": round(float(sub_c["skor_kebutuhan_sosial"].mean()), 4) if not sub_c.empty else 0.0,
                "kemiskinan_mean": round(float(sub_c["rasio_kemiskinan_aktual_pct"].mean()), 4)
                if ("rasio_kemiskinan_aktual_pct" in sub_c.columns and sub_c["rasio_kemiskinan_aktual_pct"].notna().any())
                else None,
            }

    curr_cluster_summary = {}
    curr_an_df = pd.DataFrame(curr_analisis)
    for ck in ("C01", "C02"):
        sub_c = curr_an_df.loc[curr_an_df["kode_cluster"] == ck]
        curr_cluster_summary[ck] = {
            "jumlah": int(len(sub_c)),
            "pendidikan": round(float(sub_c["skor_kebutuhan_pendidikan"].mean()), 4) if not sub_c.empty else 0.0,
            "kesehatan": round(float(sub_c["skor_kebutuhan_kesehatan"].mean()), 4) if not sub_c.empty else 0.0,
            "ekonomi": round(float(sub_c["skor_kebutuhan_ekonomi"].mean()), 4) if not sub_c.empty else 0.0,
            "sosial": round(float(sub_c["skor_kebutuhan_sosial"].mean()), 4) if not sub_c.empty else 0.0,
        }

    p4_ind_diff = []
    for idx, feat in enumerate(FITUR_12_SITUAH):
        z0, z1 = float(centroid_z[0][idx]), float(centroid_z[1][idx])
        r0, r1 = float(centroid_raw[0][idx]), float(centroid_raw[1][idx])
        k_info = kamus_map.get(feat, {})
        p4_ind_diff.append({
            "fitur": feat,
            "indikator": str(k_info.get("nama_indikator", feat)),
            "sektor": str(k_info.get("sektor", "-")),
            "satuan": str(k_info.get("satuan", "")),
            "centroid_z_c01": round(z0, 4),
            "centroid_z_c02": round(z1, 4),
            "selisih_z_abs": round(abs(z0 - z1), 4),
            "nilai_asli_c01": round(r0, 4),
            "nilai_asli_c02": round(r1, 4),
        })
    p4_ind_diff.sort(key=lambda r: r["selisih_z_abs"], reverse=True)

    c01_top_sek = max(["pendidikan", "kesehatan", "ekonomi", "sosial"], key=lambda s: ref_cluster_summary["C01"].get(s, 0.0))
    c02_top_sek = max(["pendidikan", "kesehatan", "ekonomi", "sosial"], key=lambda s: ref_cluster_summary["C02"].get(s, 0.0))

    p4 = {
        "id": "P4",
        "nomor": 4,
        "judul": "Profil Kelompok",
        "pertanyaan": "Apa karakteristik pembeda dan kebutuhan utama setiap kelompok wilayah?",
        "metode": "Cluster Profiling",
        "pilar": "Diagnostic Analytics",
        "summary_cards": [
            {
                "label": "Kebutuhan Dominan C01",
                "value": f"{c01_top_sek.title()} ({ref_cluster_summary['C01'].get(c01_top_sek, 0):.4f})",
                "note": f"Kemiskinan simulasi ref: {ref_cluster_summary['C01'].get('kemiskinan_mean') or '-'}%",
            },
            {
                "label": "Kebutuhan Tertinggi C02",
                "value": f"{c02_top_sek.title()} ({ref_cluster_summary['C02'].get(c02_top_sek, 0):.4f})",
                "note": "Di bawah ambang 0,5 — tidak berarti seluruh C02 bermasalah",
            },
            {
                "label": "Pembeda Terbesar #1",
                "value": p4_ind_diff[0]["indikator"],
                "note": f"Selisih centroid Z = {p4_ind_diff[0]['selisih_z_abs']:.4f}",
            },
            {
                "label": "Pembeda Terbesar #2",
                "value": p4_ind_diff[1]["indikator"],
                "note": f"Selisih centroid Z = {p4_ind_diff[1]['selisih_z_abs']:.4f}",
            },
        ],
        "temuan_kunci": [
            f"Pada profil referensi 2023–2025, C01 menonjol pada sektor Ekonomi ({ref_cluster_summary['C01'].get('ekonomi', 0):.4f}) dengan pendapatan per kapita relatif lebih rendah dan rasio anak tidak sekolah lebih tinggi.",
            f"Kelompok C02 memiliki rata-rata kebutuhan Sosial tertinggi ({ref_cluster_summary['C02'].get('sosial', 0):.4f}), namun masih di bawah ambang perhatian 0,5.",
            f"Tiga indikator pembeda centroid terbesar adalah {p4_ind_diff[0]['indikator']} ({p4_ind_diff[0]['selisih_z_abs']:.4f}), {p4_ind_diff[1]['indikator']} ({p4_ind_diff[1]['selisih_z_abs']:.4f}), dan {p4_ind_diff[2]['indikator']} ({p4_ind_diff[2]['selisih_z_abs']:.4f}).",
        ],
        "insight_dinas": "Gunakan profil kelompok untuk menentukan fokus pemeriksaan karakteristik bersama, kemudian verifikasi skor indikator masing-masing kelurahan anggota.",
        "arah_tindak_lanjut": "Pilih Kelompok C01 atau C02 di bawah lalu urutkan anggotanya berdasarkan skor kebutuhan sektor untuk menentukan prioritas pemeriksaan.",
        "chart": {
            "type": "bar",
            "title": "Perbandingan Rata-Rata Skor Kebutuhan Sektor C01 vs C02 (Referensi 2023–2025)",
            "labels": ["Pendidikan", "Kesehatan", "Ekonomi", "Sosial"],
            "datasets": [
                {
                    "label": "Kelompok C01",
                    "data": [
                        ref_cluster_summary["C01"].get("pendidikan", 0.0),
                        ref_cluster_summary["C01"].get("kesehatan", 0.0),
                        ref_cluster_summary["C01"].get("ekonomi", 0.0),
                        ref_cluster_summary["C01"].get("sosial", 0.0),
                    ],
                    "color": "#2563eb",
                },
                {
                    "label": "Kelompok C02",
                    "data": [
                        ref_cluster_summary["C02"].get("pendidikan", 0.0),
                        ref_cluster_summary["C02"].get("kesehatan", 0.0),
                        ref_cluster_summary["C02"].get("ekonomi", 0.0),
                        ref_cluster_summary["C02"].get("sosial", 0.0),
                    ],
                    "color": "#7c3aed",
                },
            ],
        },
        "secondary_chart": {
            "ref_cluster_summary": ref_cluster_summary,
            "curr_cluster_summary": curr_cluster_summary,
        },
        "kolom_tabel": [
            {"key": "indikator", "label": "Indikator"},
            {"key": "sektor", "label": "Sektor"},
            {"key": "centroid_z_c01", "label": "Centroid Z C01"},
            {"key": "centroid_z_c02", "label": "Centroid Z C02"},
            {"key": "selisih_z_abs", "label": "Selisih Absolut"},
            {"key": "nilai_asli_c01", "label": "Ref Asli C01"},
            {"key": "nilai_asli_c02", "label": "Ref Asli C02"},
        ],
        "tabel": p4_ind_diff,
        "detail_teknis": {
            "ref_cluster_summary": ref_cluster_summary,
            "curr_cluster_summary": curr_cluster_summary,
        },
    }

    # =========================================================================
    # P5: Kebutuhan Sektor (Z-Score & Need Scoring)
    # =========================================================================
    p5_sektor_summary = []
    for s_key, s_lbl in [("Pendidikan", "Pendidikan"), ("Kesehatan", "Kesehatan"), ("Ekonomi", "Ekonomi"), ("Sosial", "Sosial")]:
        col = f"skor_kebutuhan_{s_key.lower()}"
        vals = [float(r[col]) for r in curr_analisis]
        n_perlu = sum(1 for v in vals if v >= 0.5)
        n_menonjol = sum(1 for v in vals if v >= 1.0)
        p5_sektor_summary.append({
            "sektor": s_lbl,
            "avg_skor": round(float(np.mean(vals)), 4) if vals else 0.0,
            "kelurahan_perlu_perhatian": n_perlu,
            "pct_perlu_perhatian": round(float(n_perlu / max(len(vals), 1) * 100.0), 1),
            "kelurahan_menonjol": n_menonjol,
        })
    p5_top_sek = max(p5_sektor_summary, key=lambda s: (s["kelurahan_perlu_perhatian"], s["avg_skor"]))

    # Indikator pemicu tertinggi per kelurahan per sektor
    top_ind_by_kel_sek = {}
    for ind_r in curr_indikator:
        if ind_r.get("skor_kebutuhan") is None:
            continue
        kw = str(ind_r["kode_wilayah"])
        sek = str(ind_r["sektor"])
        sc = float(ind_r["skor_kebutuhan"])
        for bucket_key in ((kw, "Multisektor"), (kw, sek)):
            cur = top_ind_by_kel_sek.get(bucket_key)
            if cur is None or sc > cur["skor"]:
                top_ind_by_kel_sek[bucket_key] = {
                    "nama": str(ind_r["nama_indikator"]),
                    "skor": round(sc, 4),
                }

    p5_kel_rows = []
    for row in sorted(curr_analisis, key=lambda r: -float(r["skor_kebutuhan_multisektor"])):
        kode = str(row["kode_wilayah"])
        p5_kel_rows.append({
            "kode_wilayah": kode,
            "nama_wilayah": row["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "pendidikan": round(float(row["skor_kebutuhan_pendidikan"]), 4),
            "kesehatan": round(float(row["skor_kebutuhan_kesehatan"]), 4),
            "ekonomi": round(float(row["skor_kebutuhan_ekonomi"]), 4),
            "sosial": round(float(row["skor_kebutuhan_sosial"]), 4),
            "multisektor": round(float(row["skor_kebutuhan_multisektor"]), 4),
            "kategori_multisektor": _need_category_label(row["skor_kebutuhan_multisektor"]),
            "sektor_dominan": row["sektor_dominan"],
            "indikator_pemicu": (top_ind_by_kel_sek.get((kode, "Multisektor")) or {}).get("nama", "-"),
            "jumlah_rekomendasi": int(row["jumlah_rekomendasi"]),
            "status_peninjauan": "Perlu ditinjau" if row.get("perlu_tinjau_profil") else "Normal",
            "top_indikator_per_sektor": {
                k_s: (top_ind_by_kel_sek.get((kode, k_s)) or {}).get("nama", "-")
                for k_s in ("Pendidikan", "Kesehatan", "Ekonomi", "Sosial", "Multisektor")
            },
        })

    p5 = {
        "id": "P5",
        "nomor": 5,
        "judul": "Kebutuhan Sektor",
        "pertanyaan": "Sektor dan wilayah mana yang paling membutuhkan perhatian?",
        "metode": "Z-Score dan Need Scoring",
        "pilar": "Diagnostic Analytics",
        "summary_cards": [
            {
                "label": f"{s['sektor']} ({resolved_year})",
                "value": f"{s['kelurahan_perlu_perhatian']}/36 kelurahan",
                "note": f"Rata-rata skor {s['avg_skor']:.4f} ({s['pct_perlu_perhatian']:.1f}% ≥ 0,5)",
            }
            for s in p5_sektor_summary
        ],
        "temuan_kunci": [
            f"Sektor {p5_top_sek['sektor']} memiliki cakupan kelurahan di atas ambang perhatian (≥ 0,5) terbanyak pada {resolved_year}, yaitu {p5_top_sek['kelurahan_perlu_perhatian']} kelurahan ({p5_top_sek['pct_perlu_perhatian']:.1f}%).",
            "Skor kebutuhan sektor merupakan rata-rata skor indikator yang dinilai pada sektor bersangkutan, sedangkan multisektor rata-rata keempat sektor.",
            "Kategori tingkat kebutuhan: < 0,5 Monitoring · 0,5–<1 Perlu perhatian · 1–<2 Menonjol · ≥ 2 Sangat menonjol.",
        ],
        "insight_dinas": f"Meskipun {p5_top_sek['sektor']} menjangkau wilayah paling luas, sektor dominan setiap kelurahan berbeda-beda sesuai kondisi lokalnya.",
        "arah_tindak_lanjut": "Pilih sektor sesuai tanggung jawab OPD untuk mengurutkan 36 kelurahan dari skor kebutuhan tertinggi.",
        "chart": {
            "type": "bar",
            "title": f"Rata-Rata Skor Kebutuhan per Sektor Tahun {resolved_year}",
            "labels": [s["sektor"] for s in p5_sektor_summary],
            "datasets": [
                {
                    "label": "Rata-Rata Skor Kebutuhan",
                    "data": [s["avg_skor"] for s in p5_sektor_summary],
                    "color": "#2563eb",
                }
            ],
        },
        "secondary_chart": {
            "sektor_summary": p5_sektor_summary,
            "thresholds": [
                {"rentang": "0 sampai < 0,5", "kategori": "Monitoring"},
                {"rentang": "0,5 sampai < 1,0", "kategori": "Perlu perhatian"},
                {"rentang": "1,0 sampai < 2,0", "kategori": "Menonjol"},
                {"rentang": "≥ 2,0", "kategori": "Sangat menonjol"},
            ],
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "pendidikan", "label": "Pendidikan"},
            {"key": "kesehatan", "label": "Kesehatan"},
            {"key": "ekonomi", "label": "Ekonomi"},
            {"key": "sosial", "label": "Sosial"},
            {"key": "multisektor", "label": "Multisektor"},
            {"key": "sektor_dominan", "label": "Dominan"},
        ],
        "tabel": p5_kel_rows,
        "detail_teknis": {
            "sektor_summary": p5_sektor_summary,
            "ambang_kebutuhan": 0.5,
        },
    }

    # =========================================================================
    # P6: Permasalahan Indikator (Indicator Profiling)
    # =========================================================================
    ref_means = engine.clustering["scaler"].mean_
    p6_ind_meta = []
    for idx, feat in enumerate(FITUR_12_SITUAH):
        k_info = kamus_map.get(feat, {})
        dinilai = bool(k_info.get("dinilai_kebutuhan", True))
        arah_raw = str(k_info.get("arah_risiko", k_info.get("arah", ""))).lower()
        pemicu_lbl = (
            "Kontekstual"
            if not dinilai
            else ("Relatif tinggi" if "tinggi" in arah_raw or "+" in arah_raw else "Relatif rendah")
        )
        p6_ind_meta.append({
            "fitur": feat,
            "nama_indikator": str(k_info.get("nama_indikator", feat)),
            "sektor": str(k_info.get("sektor", "-")),
            "satuan": str(k_info.get("satuan", "")),
            "dinilai": dinilai,
            "pemicu": pemicu_lbl,
            "rata_referensi": round(float(ref_means[idx]), 4),
        })

    ref_mean_by_feat = {m["fitur"]: m["rata_referensi"] for m in p6_ind_meta}
    p6_all_ind_rows = []
    for ind_r in curr_indikator:
        feat = str(ind_r["fitur"])
        kode = str(ind_r["kode_wilayah"])
        sc = ind_r.get("skor_kebutuhan")
        p6_all_ind_rows.append({
            "kode_wilayah": kode,
            "nama_wilayah": ind_r["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "fitur": feat,
            "nama_indikator": ind_r["nama_indikator"],
            "sektor": ind_r["sektor"],
            "satuan": ind_r["satuan"],
            "nilai_indikator": round(float(ind_r["nilai_indikator"]), 4),
            "rata_referensi": ref_mean_by_feat.get(feat),
            "z_score": round(float(ind_r["z_score"]), 4),
            "skor_kebutuhan": round(float(sc), 4) if sc is not None else None,
            "kategori_kebutuhan": _need_category_label(sc),
            "dinilai_dalam_skor": sc is not None,
        })

    default_kel_p6 = curr_analisis[0]["kode_wilayah"] if curr_analisis else ""
    default_kel_name_p6 = curr_analisis[0]["nama_wilayah"] if curr_analisis else "-"
    default_kel_inds = sorted(
        [r for r in p6_all_ind_rows if r["kode_wilayah"] == default_kel_p6 and r["skor_kebutuhan"] is not None],
        key=lambda r: -(r["skor_kebutuhan"] or 0.0),
    )

    p6_disability_note = (
        "Anomali distribusi disabilitas tercatat terdeteksi pada 2026 — perlakukan perubahan sebagai item verifikasi keterbandingan data, bukan kesimpulan perbaikan kondisi."
        if resolved_year == 2026
        else "Indikator disabilitas tercatat & rasio pengeluaran/pendapatan berperan sebagai indikator kontekstual (tidak masuk skor kebutuhan otomatis)."
    )

    p6 = {
        "id": "P6",
        "nomor": 6,
        "judul": "Permasalahan Indikator",
        "pertanyaan": "Indikator apa yang menunjukkan kebutuhan penanganan paling menonjol pada setiap wilayah?",
        "metode": "Indicator Profiling",
        "pilar": "Diagnostic Analytics",
        "summary_cards": [
            {
                "label": "Total Indikator Model",
                "value": "12 indikator",
                "note": "10 dinilai dalam skor kebutuhan · 2 kontekstual",
            },
            {
                "label": f"Pemicu Utama ({default_kel_name_p6})",
                "value": default_kel_inds[0]["nama_indikator"] if default_kel_inds else "-",
                "note": f"Skor kebutuhan {default_kel_inds[0]['skor_kebutuhan']:.4f}" if default_kel_inds else "-",
            },
            {
                "label": "Kelurahan Menonjol (≥1,0)",
                "value": f"{sum(1 for r in p6_all_ind_rows if (r['skor_kebutuhan'] or 0) >= 1.0)} kondisi",
                "note": f"Pada seluruh kelurahan tahun {resolved_year}",
            },
            {
                "label": "Catatan Validitas Data",
                "value": "Perlu verifikasi" if resolved_year == 2026 else "Normal",
                "note": "Disabilitas 2026 memerlukan pengecekan konsistensi pencatatan",
            },
        ],
        "temuan_kunci": [
            "Hanya 10 dari 12 indikator yang digunakan menghitung skor kebutuhan & aturan rekomendasi; 2 indikator lainnya berstatus kontekstual.",
            f"Pada prioritas pertama {default_kel_name_p6} ({resolved_year}), indikator paling menonjol adalah {default_kel_inds[0]['nama_indikator'] if default_kel_inds else '-'} dengan skor {default_kel_inds[0]['skor_kebutuhan'] if default_kel_inds else 0:.4f}.",
            p6_disability_note,
        ],
        "insight_dinas": "Bedakan nilai asli indikator (mis. persen atau per 1.000 penduduk) dengan Z-Score dan skor kebutuhan agar tidak salah membaca persentase cakupan.",
        "arah_tindak_lanjut": "Pilih kelurahan atau pilih satu indikator spesifik (mis. ANC6) untuk melihat urutan wilayah dengan kebutuhan tertinggi.",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": "Skor Kebutuhan Indikator",
            "labels": [r["nama_indikator"] for r in default_kel_inds],
            "datasets": [
                {
                    "label": "Skor Kebutuhan",
                    "data": [r["skor_kebutuhan"] for r in default_kel_inds],
                    "color": "#ea580c",
                }
            ],
        },
        "secondary_chart": {
            "indikator_meta": p6_ind_meta,
            "disability_note": p6_disability_note,
        },
        "kolom_tabel": [
            {"key": "nama_indikator", "label": "Indikator"},
            {"key": "sektor", "label": "Sektor"},
            {"key": "nilai_indikator", "label": "Nilai Asli"},
            {"key": "rata_referensi", "label": "Rata Ref"},
            {"key": "z_score", "label": "Z-Score"},
            {"key": "skor_kebutuhan", "label": "Skor Kebutuhan"},
            {"key": "kategori_kebutuhan", "label": "Kategori"},
        ],
        "tabel": p6_all_ind_rows,
        "detail_teknis": {
            "indikator_meta": p6_ind_meta,
            "catatan_disabilitas": p6_disability_note,
        },
    }

    # =========================================================================
    # P7: Usulan Program (Rule-Based Recommendation)
    # =========================================================================
    total_rekom = len(curr_rekom)
    kel_with_rekom = len({str(r["kode_wilayah"]) for r in curr_rekom})
    rekom_peninjauan = sum(1 for r in curr_rekom if "peninjauan" in str(r.get("status_rekomendasi", "")).lower())

    sektor_rekom_counts = {}
    rule_freq_counts = {}
    for rr in curr_rekom:
        sek = str(rr.get("sektor", "-"))
        sektor_rekom_counts[sek] = sektor_rekom_counts.get(sek, 0) + 1
        prog = str(rr.get("rekomendasi_program", "-"))
        kw = str(rr.get("kode_wilayah", ""))
        rank_t = int(curr_analisis_map.get(kw, {}).get("peringkat_topsis", 99))
        entry = rule_freq_counts.setdefault(
            prog,
            {
                "rekomendasi_program": prog,
                "rule_id": str(rr.get("rule_id", "")),
                "sektor": sek,
                "jumlah_kelurahan": 0,
                "skor_maks": 0.0,
                "kelurahan_items": [],
            },
        )
        entry["jumlah_kelurahan"] += 1
        entry["skor_maks"] = max(entry["skor_maks"], round(float(rr.get("skor_kebutuhan") or 0.0), 4))
        entry["kelurahan_items"].append((rank_t, str(rr.get("nama_wilayah", ""))))

    for entry in rule_freq_counts.values():
        items_sorted = sorted(entry.pop("kelurahan_items", []), key=lambda x: x[0])
        entry["kelurahan_sasaran"] = [name for _, name in items_sorted]

    rule_freq_sorted = sorted(rule_freq_counts.values(), key=lambda x: (-x["jumlah_kelurahan"], -x["skor_maks"]))
    sektor_rekom_sorted = sorted(sektor_rekom_counts.items(), key=lambda kv: -kv[1])

    p7_rekom_rows = sorted(
        [
            {
                "kode_wilayah": str(rr["kode_wilayah"]),
                "nama_wilayah": rr["nama_wilayah"],
                "kecamatan": kec_by_kode.get(str(rr["kode_wilayah"]), ""),
                "rule_id": rr["rule_id"],
                "rekomendasi_program": rr["rekomendasi_program"],
                "sektor": rr["sektor"],
                "nama_indikator": rr["nama_indikator"],
                "skor_kebutuhan": round(float(rr["skor_kebutuhan"]), 4),
                "tingkat_perhatian": rr["tingkat_perhatian"],
                "status_rekomendasi": rr["status_rekomendasi"],
                "peringkat_topsis": int(curr_analisis_map.get(str(rr["kode_wilayah"]), {}).get("peringkat_topsis", 99)),
            }
            for rr in curr_rekom
        ],
        key=lambda r: -r["skor_kebutuhan"],
    )

    p7 = {
        "id": "P7",
        "nomor": 7,
        "judul": "Usulan Program",
        "pertanyaan": "Program apa yang dapat diusulkan untuk setiap wilayah berdasarkan kebutuhan yang teridentifikasi?",
        "metode": "Rule-Based Recommendation",
        "pilar": "Prescriptive Analytics",
        "summary_cards": [
            {
                "label": f"Total Usulan ({resolved_year})",
                "value": f"{total_rekom}",
                "note": f"Mencakup {kel_with_rekom}/36 kelurahan · {len(rule_freq_sorted)} jenis program",
            },
            {
                "label": "Perlu Peninjauan Profil",
                "value": f"{rekom_peninjauan}",
                "note": f"Dari {total_rekom} usulan berbasis aturan",
            },
            {
                "label": "Sektor Usulan Terbanyak",
                "value": f"{sektor_rekom_sorted[0][0] if sektor_rekom_sorted else '-'} ({sektor_rekom_sorted[0][1] if sektor_rekom_sorted else 0})",
                "note": " · ".join(f"{k}: {v}" for k, v in sektor_rekom_sorted),
            },
            {
                "label": "Program Jangkauan Terluas",
                "value": rule_freq_sorted[0]["rekomendasi_program"] if rule_freq_sorted else "-",
                "note": f"{rule_freq_sorted[0]['jumlah_kelurahan'] if rule_freq_sorted else 0} kelurahan sasaran",
            },
        ],
        "temuan_kunci": [
            f"Sistem menghasilkan {total_rekom} pasangan kelurahan–program untuk {kel_with_rekom}/36 kelurahan pada {resolved_year}.",
            f"Secara sektor, {sektor_rekom_sorted[0][0] if sektor_rekom_sorted else '-'} memiliki usulan terbanyak ({sektor_rekom_sorted[0][1] if sektor_rekom_sorted else 0}), sedangkan program individual dengan jangkauan kelurahan terluas adalah {rule_freq_sorted[0]['rekomendasi_program'] if rule_freq_sorted else '-'} ({rule_freq_sorted[0]['jumlah_kelurahan'] if rule_freq_sorted else 0} kelurahan).",
            "Jumlah rekomendasi terbanyak tidak selalu berarti peringkat TOPSIS tertinggi — keduanya memiliki fungsi analisis berbeda.",
        ],
        "insight_dinas": "Kelurahan dengan usulan terbanyak menunjukkan banyaknya jenis indikator yang melewati ambang 0,5, sementara TOPSIS menilai tingkat keparahan gabungan empat sektor.",
        "arah_tindak_lanjut": "Pilih program atau sektor yang menjadi kewenangan dinas untuk melihat kelurahan sasaran dan lanjutkan ke tab Dasar & Tindak Lanjut (P8).",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": f"Jangkauan Usulan Program per Kelurahan Tahun {resolved_year}",
            "labels": [r["rekomendasi_program"] for r in rule_freq_sorted],
            "datasets": [
                {
                    "label": "Jumlah Kelurahan Sasaran",
                    "data": [r["jumlah_kelurahan"] for r in rule_freq_sorted],
                    "color": "#0d9488",
                }
            ],
        },
        "secondary_chart": {
            "distribusi_sektor": [{"sektor": k, "jumlah": v} for k, v in sektor_rekom_sorted],
            "program_frekuensi": rule_freq_sorted,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "rekomendasi_program", "label": "Program"},
            {"key": "sektor", "label": "Sektor"},
            {"key": "skor_kebutuhan", "label": "Skor Kebutuhan"},
            {"key": "tingkat_perhatian", "label": "Tingkat Perhatian"},
        ],
        "tabel": p7_rekom_rows,
        "detail_teknis": {
            "ambang_aturan": 0.5,
            "jumlah_aturan_aktif": len(kb_rules),
            "distribusi_sektor": dict(sektor_rekom_sorted),
        },
    }

    # =========================================================================
    # P8: Dasar & Tindak Lanjut (Knowledge Base & Rule-Based Inference)
    # =========================================================================
    tier_counts = {"Perlu perhatian": 0, "Menonjol": 0, "Sangat menonjol": 0}
    opd_set = set()
    prog_set = set()
    p8_rows = []
    for rr in curr_rekom:
        kode = str(rr["kode_wilayah"])
        rule_id = str(rr.get("rule_id", ""))
        kb_entry = kb_map.get(rule_id, {})
        tp = str(rr.get("tingkat_perhatian", _need_category_label(rr.get("skor_kebutuhan"))))
        if tp in tier_counts:
            tier_counts[tp] += 1
        elif "menonjol" in tp.lower():
            tier_counts["Menonjol" if "sangat" not in tp.lower() else "Sangat menonjol"] += 1
        else:
            tier_counts["Perlu perhatian"] += 1

        opd = str(rr.get("unit_koordinasi_usulan") or kb_entry.get("unit_koordinasi_usulan") or "-")
        opd_set.add(opd)
        prog_set.add(str(rr.get("rekomendasi_program", "-")))
        p8_rows.append({
            "kode_wilayah": kode,
            "nama_wilayah": rr["nama_wilayah"],
            "kecamatan": kec_by_kode.get(kode, ""),
            "sektor": rr["sektor"],
            "rule_id": rule_id,
            "ambang": float(kb_entry.get("ambang", 0.5)),
            "fitur": rr.get("fitur"),
            "nama_indikator": rr["nama_indikator"],
            "nilai_indikator": round(float(rr["nilai_indikator"]), 4),
            "z_score": round(float(rr["z_score"]), 4),
            "skor_kebutuhan": round(float(rr["skor_kebutuhan"]), 4),
            "tingkat_perhatian": tp,
            "kondisi_indikator": rr.get("kondisi_indikator", ""),
            "alasan_rekomendasi": rr.get("alasan_rekomendasi", ""),
            "rekomendasi_program": rr["rekomendasi_program"],
            "usulan_tindakan": rr.get("usulan_tindakan") or kb_entry.get("usulan_tindakan") or "",
            "unit_koordinasi_usulan": opd,
            "status_rekomendasi": rr.get("status_rekomendasi", "Usulan untuk peninjauan"),
        })
    p8_rows.sort(key=lambda r: -r["skor_kebutuhan"])

    p8 = {
        "id": "P8",
        "nomor": 8,
        "judul": "Dasar & Tindak Lanjut",
        "pertanyaan": "Mengapa program tersebut diusulkan, bagaimana tingkat kebutuhannya, dan siapa yang dapat dikoordinasikan?",
        "metode": "Knowledge Base dan Rule-Based Inference",
        "pilar": "Prescriptive Analytics",
        "summary_cards": [
            {
                "label": "Kebutuhan Menonjol (≥1,0)",
                "value": f"{tier_counts['Menonjol'] + tier_counts['Sangat menonjol']}",
                "note": f"Menonjol: {tier_counts['Menonjol']} · Sangat menonjol: {tier_counts['Sangat menonjol']}",
            },
            {
                "label": "Perlu Perhatian (0,5–<1,0)",
                "value": f"{tier_counts['Perlu perhatian']}",
                "note": f"Dari total {total_rekom} usulan tahun {resolved_year}",
            },
            {
                "label": "Unit Koordinasi Terlibat",
                "value": f"{len(opd_set)} instansi",
                "note": "Berdasarkan kolom unit_koordinasi_usulan",
            },
            {
                "label": "Status Validasi Usulan",
                "value": "Bahan Peninjauan",
                "note": f"{rekom_peninjauan} usulan bertanda peninjauan profil",
            },
        ],
        "temuan_kunci": [
            f"Dari {total_rekom} usulan pada {resolved_year}, sebanyak {tier_counts['Menonjol']} berada pada tingkat Menonjol, {tier_counts['Sangat menonjol']} Sangat Menonjol, dan {tier_counts['Perlu perhatian']} Perlu Perhatian.",
            "Setiap usulan terikat langsung pada indikator pemicu, Z-Score, kode aturan Knowledge Base (ambang ≥ 0,5), usulan tindakan, dan instansi koordinasi.",
            "Usulan merupakan bahan pertimbangan teknis dan belum merupakan keputusan kebijakan resmi tanpa verifikasi instansi terkait.",
        ],
        "insight_dinas": "Instansi terkait dapat langsung memfilter tabel berdasarkan program atau unit koordinasi untuk memperoleh daftar kelurahan sasaran lengkap beserta alasan aturannya.",
        "arah_tindak_lanjut": "Pilih program atau OPD pada kontrol filter untuk mengurutkan kelurahan sasaran berdasarkan skor kebutuhan tertinggi.",
        "chart": {
            "type": "bar",
            "title": f"Distribusi Tingkat Perhatian Usulan Program Tahun {resolved_year}",
            "labels": ["Perlu perhatian (0,5–<1)", "Menonjol (1–<2)", "Sangat menonjol (≥2)"],
            "datasets": [
                {
                    "label": "Jumlah Usulan",
                    "data": [
                        tier_counts["Perlu perhatian"],
                        tier_counts["Menonjol"],
                        tier_counts["Sangat menonjol"],
                    ],
                    "color": "#f59e0b",
                    "colors": ["#f59e0b", "#ef4444", "#991b1b"],
                }
            ],
        },
        "secondary_chart": {
            "tier_counts": tier_counts,
            "program_list": sorted(prog_set),
            "opd_list": sorted(opd_set),
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "rule_id", "label": "Aturan"},
            {"key": "rekomendasi_program", "label": "Program"},
            {"key": "nama_indikator", "label": "Indikator Pemicu"},
            {"key": "skor_kebutuhan", "label": "Skor"},
            {"key": "unit_koordinasi_usulan", "label": "Koordinasi"},
            {"key": "status_rekomendasi", "label": "Status"},
        ],
        "tabel": p8_rows,
        "detail_teknis": {
            "aturan_knowledge_base": list(kb_map.values()),
            "alur_inferensi": [
                "Data indikator wilayah -> StandardScaler Z-Score",
                "Hitung Skor Kebutuhan Indikator (searah arah risiko)",
                "Evaluasi aturan Knowledge Base (ambang >= 0,5)",
                "Hasilkan usulan program, usulan tindakan, dan pihak koordinasi",
            ],
        },
    }

    # =========================================================================
    # P9: Prioritas Wilayah (TOPSIS)
    # =========================================================================
    sorted_topsis = sorted(curr_analisis, key=lambda r: int(r["peringkat_topsis"]))
    top10_rows = sorted_topsis[:10]
    top1 = sorted_topsis[0] if sorted_topsis else None
    rekom_top10_sum = sum(int(r["jumlah_rekomendasi"]) for r in top10_rows)

    p9_rows = [
        {
            "peringkat_topsis": int(r["peringkat_topsis"]),
            "kode_wilayah": str(r["kode_wilayah"]),
            "nama_wilayah": r["nama_wilayah"],
            "kecamatan": kec_by_kode.get(str(r["kode_wilayah"]), ""),
            "sektor_dominan": r["sektor_dominan"],
            "pendidikan": round(float(r["skor_kebutuhan_pendidikan"]), 4),
            "kesehatan": round(float(r["skor_kebutuhan_kesehatan"]), 4),
            "ekonomi": round(float(r["skor_kebutuhan_ekonomi"]), 4),
            "sosial": round(float(r["skor_kebutuhan_sosial"]), 4),
            "nilai_preferensi": round(float(r["nilai_preferensi"]), 4),
            "jumlah_rekomendasi": int(r["jumlah_rekomendasi"]),
            "perlu_tinjau_profil": bool(r.get("perlu_tinjau_profil")),
            "status_peninjauan": "Perlu ditinjau" if r.get("perlu_tinjau_profil") else "Normal",
            "kode_cluster": r["kode_cluster"],
        }
        for r in sorted_topsis
    ]

    p9 = {
        "id": "P9",
        "nomor": 9,
        "judul": "Prioritas Wilayah",
        "pertanyaan": "Kelurahan mana yang perlu diprioritaskan dalam penanganan kebutuhan multisektor, dan apa dasarnya?",
        "metode": "TOPSIS",
        "pilar": "Prescriptive Analytics",
        "summary_cards": [
            {
                "label": f"Prioritas #1 ({resolved_year})",
                "value": top1["nama_wilayah"] if top1 else "-",
                "note": f"Nilai preferensi {float(top1['nilai_preferensi']):.4f} · {top1['sektor_dominan']}" if top1 else "-",
            },
            {
                "label": "Cakupan Top 10",
                "value": "10/36 kelurahan",
                "note": f"Menampung {rekom_top10_sum} dari {total_rekom} usulan program",
            },
            {
                "label": "Kriteria Input TOPSIS",
                "value": "4 Skor Sektor",
                "note": "Pendidikan, Kesehatan, Ekonomi, Sosial (tanpa kemiskinan/cluster langsung)",
            },
            {
                "label": "Skenario Aktif",
                "value": skenario_bobot,
                "note": "Menjaga ranking 1–36 Kota Dumai saat difilter kecamatan",
            },
        ],
        "temuan_kunci": [
            f"{top1['nama_wilayah'] if top1 else '-'} menempati peringkat ke-1 TOPSIS tahun {resolved_year} (preferensi {float(top1['nilai_preferensi']):.4f}) karena tingginya skor gabungan di keempat sektor.",
            f"Sepuluh kelurahan prioritas teratas memuat {rekom_top10_sum} usulan program dari total {total_rekom} usulan.",
            "TOPSIS hanya menggunakan 4 skor kebutuhan sektor (bukan rasio kemiskinan maupun jumlah cluster secara langsung), sehingga tetap berjalan pada tahun 2026.",
        ],
        "insight_dinas": f"{top1['nama_wilayah'] if top1 else '-'} menunjukkan akumulasi kebutuhan multisektor paling tinggi pada skenario {skenario_bobot}.",
        "arah_tindak_lanjut": "Periksa rincian 4 skor sektor pada kelurahan prioritas dan simulasi perubahan bobot pada tab P10.",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": f"Sepuluh Wilayah Prioritas Teratas TOPSIS Tahun {resolved_year} ({skenario_bobot})",
            "labels": [f"#{int(r['peringkat_topsis'])} {r['nama_wilayah']}" for r in top10_rows],
            "datasets": [
                {
                    "label": "Nilai Preferensi TOPSIS",
                    "data": [round(float(r["nilai_preferensi"]), 4) for r in top10_rows],
                    "color": "#2563eb",
                }
            ],
        },
        "kolom_tabel": [
            {"key": "peringkat_topsis", "label": "Rank"},
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "pendidikan", "label": "Pendidikan"},
            {"key": "kesehatan", "label": "Kesehatan"},
            {"key": "ekonomi", "label": "Ekonomi"},
            {"key": "sosial", "label": "Sosial"},
            {"key": "nilai_preferensi", "label": "TOPSIS"},
            {"key": "jumlah_rekomendasi", "label": "Rekom."},
        ],
        "tabel": p9_rows,
        "detail_teknis": {
            "bobot_aktif": engine.topsis["bobot_skenario"].get(skenario_bobot, {}),
            "kriteria": ["skor_kebutuhan_pendidikan", "skor_kebutuhan_kesehatan", "skor_kebutuhan_ekonomi", "skor_kebutuhan_sosial"],
        },
    }

    # =========================================================================
    # P10: Simulasi Fokus Kebijakan (TOPSIS Sensitivity Analysis)
    # =========================================================================
    rank_df = pd.DataFrame(curr_ranking)
    scenarios = list(engine.topsis["bobot_skenario"].keys())
    base_sub = rank_df.loc[rank_df["skenario_bobot"] == "BOBOT_SETARA"].set_index("kode_wilayah")
    base_top10 = set(base_sub.loc[base_sub["peringkat_topsis"] <= 10].index)

    sensitivity_summary = []
    per_kel_ranks = {}
    for _, rr in rank_df.iterrows():
        kw = str(rr["kode_wilayah"])
        entry = per_kel_ranks.setdefault(
            kw,
            {
                "kode_wilayah": kw,
                "nama_wilayah": str(rr["nama_wilayah"]),
                "kecamatan": kec_by_kode.get(kw, ""),
                "ranks": {},
                "prefs": {},
            },
        )
        entry["ranks"][str(rr["skenario_bobot"])] = int(rr["peringkat_topsis"])
        entry["prefs"][str(rr["skenario_bobot"])] = round(float(rr["nilai_preferensi"]), 4)

    for scen in scenarios:
        sub_s = rank_df.loc[rank_df["skenario_bobot"] == scen].set_index("kode_wilayah")
        common = base_sub.index.intersection(sub_s.index)
        rho = float(stats.spearmanr(base_sub.loc[common, "peringkat_topsis"], sub_s.loc[common, "peringkat_topsis"])[0]) if len(common) >= 6 else 1.0
        scen_top10 = set(sub_s.loc[sub_s["peringkat_topsis"] <= 10].index)
        retained = len(base_top10.intersection(scen_top10))
        top1_s = sub_s.sort_values("peringkat_topsis").iloc[0]
        sensitivity_summary.append({
            "skenario": scen,
            "bobot": engine.topsis["bobot_skenario"][scen],
            "korelasi_vs_setara": round(rho, 4),
            "top10_bertahan": retained,
            "retensi_pct": round(retained * 10.0, 1),
            "prioritas_1": str(top1_s["nama_wilayah"]),
            "preferensi_1": round(float(top1_s["nilai_preferensi"]), 4),
        })

    p10_rows = []
    consistent_top10 = []
    for kw, item in per_kel_ranks.items():
        ranks_dict = item["ranks"]
        r_vals = list(ranks_dict.values())
        r_setara = ranks_dict.get("BOBOT_SETARA", 99)
        r_aktif = ranks_dict.get(skenario_bobot, r_setara)
        freq_top10 = sum(1 for rv in r_vals if rv <= 10)
        row_out = {
            "kode_wilayah": kw,
            "nama_wilayah": item["nama_wilayah"],
            "kecamatan": item["kecamatan"],
            "rank_setara": r_setara,
            "rank_skenario": r_aktif,
            "delta_rank": r_setara - r_aktif,
            "rank_pendidikan": ranks_dict.get("FOKUS_PENDIDIKAN", 99),
            "rank_kesehatan": ranks_dict.get("FOKUS_KESEHATAN", 99),
            "rank_ekonomi": ranks_dict.get("FOKUS_EKONOMI", 99),
            "rank_sosial": ranks_dict.get("FOKUS_SOSIAL", 99),
            "rank_terbaik": min(r_vals) if r_vals else 99,
            "rank_terburuk": max(r_vals) if r_vals else 99,
            "frekuensi_top_10": freq_top10,
            "selalu_top_10": freq_top10 == len(scenarios),
            "ranks_by_skenario": ranks_dict,
            "prefs_by_skenario": item["prefs"],
        }
        p10_rows.append(row_out)
        if row_out["selalu_top_10"]:
            consistent_top10.append(row_out)
    p10_rows.sort(key=lambda r: r["rank_setara"])
    consistent_top10.sort(key=lambda r: r["rank_setara"])

    most_sensitive = min(
        [s for s in sensitivity_summary if s["skenario"] != "BOBOT_SETARA"],
        key=lambda s: s["korelasi_vs_setara"],
        default={"skenario": "-", "korelasi_vs_setara": 1.0, "retensi_pct": 100.0},
    )

    p10 = {
        "id": "P10",
        "nomor": 10,
        "judul": "Simulasi Fokus Kebijakan",
        "pertanyaan": "Bagaimana prioritas wilayah berubah apabila fokus penanganan sektor diubah?",
        "metode": "TOPSIS Sensitivity Analysis",
        "pilar": "Prescriptive Analytics",
        "summary_cards": [
            {
                "label": "Skenario Tersedia",
                "value": "5 Skenario",
                "note": "Bobot setara (25%x4) vs 4 skenario fokus sektor (40%/20%)",
            },
            {
                "label": "Skenario Paling Sensitif",
                "value": most_sensitive["skenario"].replace("FOKUS_", ""),
                "note": f"Korelasi ranking {most_sensitive['korelasi_vs_setara']:.4f} · Retensi Top-10 {most_sensitive['retensi_pct']:.0f}%",
            },
            {
                "label": f"Selalu Top-10 ({resolved_year})",
                "value": f"{len(consistent_top10)} kelurahan",
                "note": ", ".join(c["nama_wilayah"] for c in consistent_top10[:3]) or "-",
            },
            {
                "label": "Kelurahan #1 (Setara)",
                "value": sensitivity_summary[0]["prioritas_1"] if sensitivity_summary else "-",
                "note": f"Preferensi {sensitivity_summary[0]['preferensi_1']:.4f}" if sensitivity_summary else "-",
            },
        ],
        "temuan_kunci": [
            f"Fokus {most_sensitive['skenario'].replace('FOKUS_', '')} menghasilkan perubahan susunan prioritas terbesar pada {resolved_year} (korelasi ranking {most_sensitive['korelasi_vs_setara']:.4f}, retensi Top-10 {most_sensitive['retensi_pct']:.0f}%).",
            f"Terdapat {len(consistent_top10)} kelurahan yang konsisten bertahan di Top-10 pada kelima skenario: {', '.join(c['nama_wilayah'] for c in consistent_top10) or '-'}.",
            "Konsistensi peringkat menunjukkan ketahanan kebutuhan multisektor lintas skenario, bukan jaminan otomatis efektivitas intervensi.",
        ],
        "insight_dinas": "Kelima kelurahan yang konsisten masuk Top-10 lintas skenario layak diprioritaskan dalam koordinasi lintas sektor.",
        "arah_tindak_lanjut": "Pilih salah satu skenario fokus sektor (Pendidikan, Kesehatan, Ekonomi, Sosial) di bawah untuk membandingkan pergeseran ranking 36 kelurahan.",
        "chart": {
            "type": "bar",
            "title": f"Retensi Top-10 (%) & Korelasi Peringkat terhadap Bobot Setara ({resolved_year})",
            "labels": [s["skenario"].replace("FOKUS_", "Fokus ").replace("BOBOT_SETARA", "Bobot Setara") for s in sensitivity_summary],
            "datasets": [
                {
                    "label": "Retensi Top-10 (%)",
                    "data": [s["retensi_pct"] for s in sensitivity_summary],
                    "color": "#7c3aed",
                }
            ],
        },
        "secondary_chart": {
            "sensitivity_summary": sensitivity_summary,
            "consistent_top10": consistent_top10,
            "bobot_skenario": engine.topsis["bobot_skenario"],
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "rank_setara", "label": "Setara"},
            {"key": "rank_pendidikan", "label": "Pend."},
            {"key": "rank_kesehatan", "label": "Kes."},
            {"key": "rank_ekonomi", "label": "Ekon."},
            {"key": "rank_sosial", "label": "Sos."},
            {"key": "frekuensi_top_10", "label": "Frek. Top-10"},
        ],
        "tabel": p10_rows,
        "detail_teknis": {
            "sensitivity_summary": sensitivity_summary,
            "consistent_top10": [c["nama_wilayah"] for c in consistent_top10],
        },
    }

    # =========================================================================
    # P11: Perkembangan Tahunan (Analisis Temporal)
    # =========================================================================
    yearly_summary = []
    temporal_matrix = {}
    for yr in sorted(results_by_year):
        res_y = results_by_year[yr]
        an_y = res_y["analisis"]
        df_y = dfs_by_year.get(yr)
        agg_pov = None
        if yr < 2026 and df_y is not None and "penduduk_kandidat" in df_y.columns and "kemiskinan_jiwa" in df_y.columns:
            tp = float(df_y["penduduk_kandidat"].sum())
            tk = float(df_y["kemiskinan_jiwa"].sum())
            agg_pov = round(tk / tp * 100.0, 4) if tp > 0 else None

        an_sorted_y = sorted(an_y, key=lambda r: int(r["peringkat_topsis"]))
        c1_y = sum(1 for r in an_y if r["kode_cluster"] == "C01")
        c2_y = sum(1 for r in an_y if r["kode_cluster"] == "C02")

        yearly_summary.append({
            "tahun": yr,
            "pendidikan": round(float(np.mean([r["skor_kebutuhan_pendidikan"] for r in an_y])), 4),
            "kesehatan": round(float(np.mean([r["skor_kebutuhan_kesehatan"] for r in an_y])), 4),
            "ekonomi": round(float(np.mean([r["skor_kebutuhan_ekonomi"] for r in an_y])), 4),
            "sosial": round(float(np.mean([r["skor_kebutuhan_sosial"] for r in an_y])), 4),
            "multisektor": round(float(np.mean([r["skor_kebutuhan_multisektor"] for r in an_y])), 4),
            "n_perlu_pendidikan": sum(1 for r in an_y if float(r["skor_kebutuhan_pendidikan"]) >= 0.5),
            "n_perlu_kesehatan": sum(1 for r in an_y if float(r["skor_kebutuhan_kesehatan"]) >= 0.5),
            "n_perlu_ekonomi": sum(1 for r in an_y if float(r["skor_kebutuhan_ekonomi"]) >= 0.5),
            "n_perlu_sosial": sum(1 for r in an_y if float(r["skor_kebutuhan_sosial"]) >= 0.5),
            "c01_count": c1_y,
            "c02_count": c2_y,
            "kemiskinan_agregat_pct": agg_pov,
            "kemiskinan_label": f"{agg_pov:.4f}%" if agg_pov is not None else "Ditahan",
            "jumlah_rekomendasi": len(res_y["rekomendasi"]),
            "prioritas_1": an_sorted_y[0]["nama_wilayah"] if an_sorted_y else "-",
            "preferensi_1": round(float(an_sorted_y[0]["nilai_preferensi"]), 4) if an_sorted_y else 0.0,
        })

        temporal_matrix[str(yr)] = {
            str(r["kode_wilayah"]): {
                "kode_wilayah": str(r["kode_wilayah"]),
                "nama_wilayah": r["nama_wilayah"],
                "kecamatan": kec_by_kode.get(str(r["kode_wilayah"]), ""),
                "pendidikan": round(float(r["skor_kebutuhan_pendidikan"]), 4),
                "kesehatan": round(float(r["skor_kebutuhan_kesehatan"]), 4),
                "ekonomi": round(float(r["skor_kebutuhan_ekonomi"]), 4),
                "sosial": round(float(r["skor_kebutuhan_sosial"]), 4),
                "multisektor": round(float(r["skor_kebutuhan_multisektor"]), 4),
                "kode_cluster": r["kode_cluster"],
                "peringkat_topsis": int(r["peringkat_topsis"]),
                "jumlah_rekomendasi": int(r["jumlah_rekomendasi"]),
            }
            for r in an_y
        }

    # Default delta table: tahun sebelumnya -> tahun terbaru (mis. 2025 -> 2026)
    avail_yrs_sorted = sorted(results_by_year.keys())
    yr_awal_def = avail_yrs_sorted[-2] if len(avail_yrs_sorted) >= 2 else avail_yrs_sorted[0]
    yr_akhir_def = avail_yrs_sorted[-1]
    p11_default_delta = []
    if str(yr_awal_def) in temporal_matrix and str(yr_akhir_def) in temporal_matrix:
        for kw, end_r in temporal_matrix[str(yr_akhir_def)].items():
            start_r = temporal_matrix[str(yr_awal_def)].get(kw, end_r)
            ds_mult = round(end_r["multisektor"] - start_r["multisektor"], 4)
            p11_default_delta.append({
                "kode_wilayah": kw,
                "nama_wilayah": end_r["nama_wilayah"],
                "kecamatan": end_r["kecamatan"],
                "skor_awal": start_r["multisektor"],
                "skor_akhir": end_r["multisektor"],
                "delta_skor": ds_mult,
                "cluster_transisi": f"{start_r['kode_cluster']} → {end_r['kode_cluster']}",
                "rank_awal": start_r["peringkat_topsis"],
                "rank_akhir": end_r["peringkat_topsis"],
                "delta_rank": start_r["peringkat_topsis"] - end_r["peringkat_topsis"],
                "rekom_awal": start_r["jumlah_rekomendasi"],
                "rekom_akhir": end_r["jumlah_rekomendasi"],
                "delta_rekom": end_r["jumlah_rekomendasi"] - start_r["jumlah_rekomendasi"],
            })
        p11_default_delta.sort(key=lambda r: -r["delta_skor"])

    last_y = yearly_summary[-1] if yearly_summary else {}
    prev_y = yearly_summary[-2] if len(yearly_summary) >= 2 else last_y
    delta_pend = round(last_y.get("pendidikan", 0.0) - prev_y.get("pendidikan", 0.0), 4)
    delta_ekon = round(last_y.get("ekonomi", 0.0) - prev_y.get("ekonomi", 0.0), 4)

    p11 = {
        "id": "P11",
        "nomor": 11,
        "judul": "Perkembangan Tahunan",
        "pertanyaan": "Wilayah dan sektor mana yang mengalami peningkatan atau penurunan kebutuhan dari tahun ke tahun?",
        "metode": "Analisis Temporal",
        "pilar": "Descriptive & Temporal Analytics",
        "summary_cards": [
            {
                "label": f"Pendidikan ({yr_awal_def}→{yr_akhir_def})",
                "value": f"{delta_pend:+.4f}",
                "note": f"Wilayah ≥0,5: {prev_y.get('n_perlu_pendidikan', 0)} → {last_y.get('n_perlu_pendidikan', 0)} kelurahan",
            },
            {
                "label": f"Ekonomi ({yr_awal_def}→{yr_akhir_def})",
                "value": f"{delta_ekon:+.4f}",
                "note": f"Wilayah ≥0,5: {prev_y.get('n_perlu_ekonomi', 0)} → {last_y.get('n_perlu_ekonomi', 0)} kelurahan",
            },
            {
                "label": f"Cluster C01/C02 ({yr_akhir_def})",
                "value": f"{last_y.get('c01_count', 0)} / {last_y.get('c02_count', 0)}",
                "note": "Perpindahan cluster tidak otomatis perubahan kesejahteraan",
            },
            {
                "label": f"Usulan Program ({yr_akhir_def})",
                "value": f"{last_y.get('jumlah_rekomendasi', 0)}",
                "note": f"Prioritas #1: {last_y.get('prioritas_1', '-')}",
            },
        ],
        "temuan_kunci": [
            f"Pada {yr_awal_def}→{yr_akhir_def}, kebutuhan Pendidikan berubah {delta_pend:+.4f} poin (wilayah ≥0,5: {prev_y.get('n_perlu_pendidikan', 0)}→{last_y.get('n_perlu_pendidikan', 0)}), sedangkan Ekonomi berubah {delta_ekon:+.4f} poin.",
            "Rasio kemiskinan agregat kota (SUM penduduk miskin / SUM penduduk kandidat) berbeda dari rata-rata sederhana 36 kelurahan.",
            "Penurunan skor kebutuhan atau perpindahan cluster antar tahun tidak otomatis menunjukkan keberhasilan atau kegagalan kebijakan tanpa evaluasi lapangan.",
        ],
        "insight_dinas": "Gunakan tabel perbandingan antar tahun untuk mengidentifikasi kelurahan dengan lonjakan kebutuhan tertinggi lalu periksa indikator pemicunya.",
        "arah_tindak_lanjut": "Pilih rentang Tahun Awal, Tahun Akhir, dan Sektor pada panel kontrol untuk melihat kelurahan dengan kenaikan kebutuhan terbesar.",
        "chart": {
            "type": "line",
            "title": "Perkembangan Rata-Rata Skor Kebutuhan Empat Sektor (2023–2026)",
            "labels": [str(y["tahun"]) for y in yearly_summary],
            "datasets": [
                {"label": "Pendidikan", "data": [y["pendidikan"] for y in yearly_summary], "color": "#2563eb"},
                {"label": "Kesehatan", "data": [y["kesehatan"] for y in yearly_summary], "color": "#10b981"},
                {"label": "Ekonomi", "data": [y["ekonomi"] for y in yearly_summary], "color": "#f59e0b"},
                {"label": "Sosial", "data": [y["sosial"] for y in yearly_summary], "color": "#ef4444"},
            ],
        },
        "secondary_chart": {
            "yearly_summary": yearly_summary,
            "temporal_matrix": temporal_matrix,
            "tahun_awal_default": yr_awal_def,
            "tahun_akhir_default": yr_akhir_def,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan"},
            {"key": "skor_awal", "label": f"Skor {yr_awal_def}"},
            {"key": "skor_akhir", "label": f"Skor {yr_akhir_def}"},
            {"key": "delta_skor", "label": "Perubahan (ΔS)"},
            {"key": "cluster_transisi", "label": "Cluster"},
            {"key": "rank_awal", "label": "Rank Awal"},
            {"key": "rank_akhir", "label": "Rank Akhir"},
            {"key": "delta_rank", "label": "ΔRank"},
        ],
        "tabel": p11_default_delta,
        "detail_teknis": {
            "yearly_summary": yearly_summary,
            "rumus_delta": "Delta S = S_akhir - S_awal; Delta Rank = Rank_awal - Rank_akhir (+ berarti naik prioritas)",
        },
    }

    # =========================================================================
    # P12: Sebaran Geografis (GIS & Thematic Mapping)
    # =========================================================================
    kec_agg = {}
    total_pop = 0.0
    for row in curr_analisis:
        kode = str(row["kode_wilayah"])
        kec = kec_by_kode.get(kode, kode[:6])
        raw_r = curr_df_map.get(kode, {})
        pop_v = float(raw_r.get("penduduk_kandidat") or 0.0)
        total_pop += pop_v
        ent = kec_agg.setdefault(
            kec,
            {
                "kecamatan": kec,
                "jumlah_kelurahan": 0,
                "penduduk": 0.0,
                "c01": 0,
                "c02": 0,
                "rekomendasi": 0,
                "multisektor_sum": 0.0,
                "pendidikan_sum": 0.0,
                "kesehatan_sum": 0.0,
                "ekonomi_sum": 0.0,
                "sosial_sum": 0.0,
                "peninjauan": 0,
                "kelurahan_prioritas": None,
                "best_rank": 999,
            },
        )
        ent["jumlah_kelurahan"] += 1
        ent["penduduk"] += pop_v
        if row["kode_cluster"] == "C01":
            ent["c01"] += 1
        else:
            ent["c02"] += 1
        ent["rekomendasi"] += int(row["jumlah_rekomendasi"])
        ent["multisektor_sum"] += float(row["skor_kebutuhan_multisektor"])
        ent["pendidikan_sum"] += float(row["skor_kebutuhan_pendidikan"])
        ent["kesehatan_sum"] += float(row["skor_kebutuhan_kesehatan"])
        ent["ekonomi_sum"] += float(row["skor_kebutuhan_ekonomi"])
        ent["sosial_sum"] += float(row["skor_kebutuhan_sosial"])
        if row.get("perlu_tinjau_profil"):
            ent["peninjauan"] += 1
        if int(row["peringkat_topsis"]) < ent["best_rank"]:
            ent["best_rank"] = int(row["peringkat_topsis"])
            ent["kelurahan_prioritas"] = f"#{int(row['peringkat_topsis'])} {row['nama_wilayah']}"

    kec_table = []
    for k, v in sorted(kec_agg.items(), key=lambda kv: kv[1]["best_rank"]):
        n = max(v["jumlah_kelurahan"], 1)
        kec_table.append({
            "kecamatan": k,
            "jumlah_kelurahan": v["jumlah_kelurahan"],
            "penduduk": int(round(v["penduduk"])),
            "c01_c02": f"{v['c01']} / {v['c02']}",
            "multisektor_avg": round(v["multisektor_sum"] / n, 4),
            "pendidikan_avg": round(v["pendidikan_sum"] / n, 4),
            "kesehatan_avg": round(v["kesehatan_sum"] / n, 4),
            "ekonomi_avg": round(v["ekonomi_sum"] / n, 4),
            "sosial_avg": round(v["sosial_sum"] / n, 4),
            "jumlah_rekomendasi": v["rekomendasi"],
            "peninjauan": v["peninjauan"],
            "kelurahan_prioritas": v["kelurahan_prioritas"],
        })

    map_layers = [
        {"key": "multisektor", "label": "Kebutuhan Multisektor"},
        {"key": "prioritas", "label": "Prioritas Wilayah (TOPSIS)"},
        {"key": "penduduk", "label": "Jumlah Penduduk"},
        {"key": "kemiskinan", "label": "Rasio Kemiskinan"},
        {"key": "estimasi_kemiskinan", "label": "Estimasi Kemiskinan"},
        {"key": "cluster", "label": "Cluster (C01/C02)"},
        {"key": "pendidikan", "label": "Kebutuhan Pendidikan"},
        {"key": "kesehatan", "label": "Kebutuhan Kesehatan"},
        {"key": "ekonomi", "label": "Kebutuhan Ekonomi"},
        {"key": "sosial", "label": "Kebutuhan Sosial"},
        {"key": "rekomendasi", "label": "Jumlah Usulan Program"},
        {"key": "peninjauan", "label": "Peninjauan Profil"},
    ]

    p12 = {
        "id": "P12",
        "nomor": 12,
        "judul": "Sebaran Geografis",
        "pertanyaan": "Bagaimana persebaran kondisi, permasalahan, kebutuhan, dan prioritas penanganan wilayah secara geografis?",
        "metode": "GIS dan Thematic Mapping",
        "pilar": "Spatial Analytics",
        "summary_cards": [
            {
                "label": "Cakupan Spasial",
                "value": f"{len(kec_table)} kecamatan · {len(curr_analisis)} kelurahan",
                "note": f"Penduduk kandidat {resolved_year}: {int(round(total_pop)):,}".replace(",", "."),
            },
            {
                "label": "Layer Peta Tersedia",
                "value": "12 Layer Tematik",
                "note": "Penduduk, kemiskinan, cluster, 4 sektor, TOPSIS, rekomendasi, peninjauan",
            },
            {
                "label": "Kecamatan Prioritas Utama",
                "value": kec_table[0]["kecamatan"] if kec_table else "-",
                "note": f"Kelurahan terbaik: {kec_table[0]['kelurahan_prioritas'] if kec_table else '-'}",
            },
            {
                "label": "Kelurahan Flag Peninjauan",
                "value": f"{flagged_count} kelurahan",
                "note": "Tersebar di poligon wilayah Kota Dumai",
            },
        ],
        "temuan_kunci": [
            f"Seluruh 36 kelurahan tersebar ke dalam {len(kec_table)} kecamatan dengan daftar kelurahan di samping peta otomatis mengikuti urutan layer aktif.",
            "Layer kemiskinan dan estimasi hanya tersedia hingga 2025 sesuai keterbatasan data target 2026 yang ditahan.",
            "Klik wilayah pada peta maupun daftar untuk memeriksa profil kebutuhan sektor, cluster, dan ringkasan rekomendasi wilayah.",
        ],
        "insight_dinas": "Peta tematik menjadi pintu masuk spasial untuk menghubungkan kondisi indikator, prioritas TOPSIS, dan usulan program antar wilayah bertetangga.",
        "arah_tindak_lanjut": "Pilih layer tematik pada kontrol peta lalu klik poligon kecamatan atau daftar kelurahan untuk meninjau profilnya.",
        "chart": {
            "type": "bar",
            "horizontal": True,
            "title": f"Rata-Rata Skor Multisektor per Kecamatan Tahun {resolved_year}",
            "labels": [k["kecamatan"] for k in kec_table],
            "datasets": [
                {
                    "label": "Rata-Rata Skor Multisektor",
                    "data": [k["multisektor_avg"] for k in kec_table],
                    "color": "#0284c7",
                }
            ],
        },
        "secondary_chart": {
            "map_layers": map_layers,
        },
        "kolom_tabel": [
            {"key": "kecamatan", "label": "Kecamatan"},
            {"key": "jumlah_kelurahan", "label": "Kelurahan"},
            {"key": "penduduk", "label": "Penduduk"},
            {"key": "c01_c02", "label": "C01 / C02"},
            {"key": "multisektor_avg", "label": "Multisektor"},
            {"key": "jumlah_rekomendasi", "label": "Usulan"},
            {"key": "kelurahan_prioritas", "label": "Prioritas Tertinggi"},
        ],
        "tabel": kec_table,
        "detail_teknis": {
            "layer_peta": map_layers,
            "kecamatan_rekap": kec_table,
            "catatan": "Model utama dibangun pada tingkat 36 kelurahan; tingkat kecamatan menyajikan rekapitulasi kelurahan.",
        },
    }

    return [p1, p2, p3, p4, p5, p6, p7, p8, p9, p10, p11, p12]
