"""
Generator 12 Pertanyaan Utama SITUAH v1.1.0 (Berorientasi Pengguna Dinas).
Prinsip: Data -> Informasi -> Insight -> Prioritas -> Rekomendasi Kebijakan.
Setiap pertanyaan menyediakan 3 tingkatan informasi:
1. Ringkasan (jawaban utama & temuan kunci)
2. Visualisasi (grafik & tabel pendukung)
3. Detail Analisis (indikator, metode, skor, parameter, evaluasi model)
"""

from functools import lru_cache
import json

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

from prediction.data_adapter import FITUR_12_SITUAH, get_data_indikator_kelurahan
from prediction.ml_service import get_situah_engine, run_situah_analysis


@lru_cache(maxsize=1)
def _load_parameter_sistem():
    engine = get_situah_engine()
    param_path = engine.root / "PARAMETERS" / "parameter_sistem.json"
    return json.loads(param_path.read_text(encoding="utf-8"))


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
            try:
                df_y = get_data_indikator_kelurahan(tahun=yr)
                if df_y is not None and len(df_y) == 36:
                    dfs_by_year[yr] = df_y
                    results_by_year[yr] = run_situah_analysis(
                        tahun=yr,
                        skenario_bobot=skenario_bobot,
                        df_indikator=df_y,
                    )
            except Exception:
                continue

    return dfs_by_year, results_by_year


def build_dua_belas_pertanyaan(
    *,
    resolved_year,
    tahun_tersedia,
    skenario_bobot,
    df_ind,
    result,
    kec_by_kode,
):
    """Membangun 12 pertanyaan utama SITUAH berorientasi pengambilan keputusan dinas."""
    engine = get_situah_engine()
    param_sys = _load_parameter_sistem()

    analisis_rows = result["analisis"]
    indikator_rows = result["indikator"]
    rekom_rows = result["rekomendasi"]
    ranking_skenario_rows = result["ranking_skenario"]

    df_an = pd.DataFrame(analisis_rows)
    df_ind_long = pd.DataFrame(indikator_rows)
    df_rek = pd.DataFrame(rekom_rows)
    df_rank_all = pd.DataFrame(ranking_skenario_rows)
    df_an["kecamatan"] = df_an["kode_wilayah"].map(lambda k: kec_by_kode.get(str(k), ""))

    dfs_by_year, results_by_year = _collect_multiyear_context(
        resolved_year=resolved_year,
        tahun_tersedia=tahun_tersedia,
        skenario_bobot=skenario_bobot,
        current_df=df_ind,
        current_result=result,
    )

    valid_target_years = set(param_sys.get("tahun_target_valid", [2023, 2024, 2025]))

    # =========================================================================
    # P1: Kondisi & Perkembangan Kemiskinan serta Kesejahteraan (Descriptive)
    # =========================================================================
    p1_tabel = []
    for yr in sorted(results_by_year.keys()):
        an_y = pd.DataFrame(results_by_year[yr]["analisis"])
        df_y = dfs_by_year.get(yr)
        pend_rp = (
            round(float(pd.to_numeric(df_y["ekonomi__pendapatan_indikator_rp"], errors="coerce").mean()), 0)
            if df_y is not None and "ekonomi__pendapatan_indikator_rp" in df_y.columns
            else 0.0
        )
        ats_pct = (
            round(float(pd.to_numeric(df_y["pendidikan__rasio_anak_tidak_sekolah_pct"], errors="coerce").mean()), 2)
            if df_y is not None and "pendidikan__rasio_anak_tidak_sekolah_pct" in df_y.columns
            else 0.0
        )
        jkn_pct = (
            round(float(pd.to_numeric(df_y["kesehatan__cakupan_jkn_aktif_pct"], errors="coerce").mean()), 2)
            if df_y is not None and "kesehatan__cakupan_jkn_aktif_pct" in df_y.columns
            else 0.0
        )
        if (
            yr in valid_target_years
            and df_y is not None
            and "rasio_kemiskinan_aktual_pct" in df_y.columns
            and df_y["rasio_kemiskinan_aktual_pct"].notna().any()
        ):
            kemiskinan_str = f"{float(df_y['rasio_kemiskinan_aktual_pct'].mean()):.2f}%"
        else:
            kemiskinan_str = "Ditahan (Verifikasi)"

        p1_tabel.append({
            "tahun": yr,
            "kemiskinan_rata": kemiskinan_str,
            "pendapatan_rata": f"Rp {int(pend_rp):,}".replace(",", "."),
            "anak_tidak_sekolah": f"{ats_pct:.2f}%",
            "jkn_aktif": f"{jkn_pct:.2f}%",
            "skor_multisektor": round(float(an_y["skor_kebutuhan_multisektor"].mean()), 3),
            "usulan_rekomendasi": len(results_by_year[yr]["rekomendasi"]),
        })

    top1_curr = analisis_rows[0] if analisis_rows else None
    pend_curr = (
        float(pd.to_numeric(df_ind["ekonomi__pendapatan_indikator_rp"], errors="coerce").mean())
        if df_ind is not None and "ekonomi__pendapatan_indikator_rp" in df_ind.columns
        else 0.0
    )
    need_edu_cnt = int((df_an["skor_kebutuhan_pendidikan"] >= 0.5).sum())

    q1 = {
        "id": "P1",
        "nomor": 1,
        "pilar": "Descriptive Analytics",
        "tab_label": "1. Kondisi Wilayah",
        "judul": f"Kondisi & Perkembangan Kemiskinan serta Kesejahteraan ({resolved_year})",
        "pertanyaan": "Bagaimana kondisi dan perkembangan kemiskinan serta kesejahteraan masyarakat di Kota Dumai?",
        "metode": "Statistik deskriptif dan analisis temporal",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Pada tahun {resolved_year}, evaluasi 36 kelurahan di 7 kecamatan menghasilkan {len(rekom_rows)} usulan program "
            f"lintas 4 sektor dengan rata-rata pendapatan indikator Rp {int(pend_curr):,}".replace(",", ".")
            + f". {top1_curr['nama_wilayah'] if top1_curr else '-'} menempati prioritas penanganan pertama, "
            f"dan {need_edu_cnt} kelurahan membutuhkan perhatian sektor pendidikan. "
            + ("Data kemiskinan tahun 2026 perlu diverifikasi sehingga target kemiskinan 2026 ditahan." if resolved_year == 2026 else "")
        ),
        "temuan_kunci": [
            f"{top1_curr['nama_wilayah'] if top1_curr else '-'} menjadi prioritas pertama berdasarkan pemeringkatan kebutuhan multisektor.",
            f"{need_edu_cnt} dari 36 kelurahan membutuhkan perhatian pendidikan (skor sektor >= 0,50).",
            f"Rata-rata skor kebutuhan multisektor kota tercatat {float(df_an['skor_kebutuhan_multisektor'].mean()):.3f} dengan {len(rekom_rows)} usulan intervensi.",
        ],
        "catatan": "Data berstatus simulasi teknis. Target kemiskinan tahun 2026 ditahan untuk verifikasi instansi terkait.",
        "metrik_kartu": {
            "label": "Rata-rata Skor Multisektor",
            "value": f"{float(df_an['skor_kebutuhan_multisektor'].mean()):.3f}",
        },
        "chart": {
            "labels": [f"Tahun {r['tahun']}" for r in p1_tabel],
            "values": [r["skor_multisektor"] for r in p1_tabel],
            "unitLabel": "Rata-rata Skor Kebutuhan Multisektor Tahunan",
            "unit": "Skor",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "tahun", "label": "Tahun", "align": "left"},
            {"key": "kemiskinan_rata", "label": "Rata-rata Kemiskinan", "align": "right"},
            {"key": "pendapatan_rata", "label": "Pendapatan Indikator", "align": "right"},
            {"key": "anak_tidak_sekolah", "label": "Anak Tdk Sekolah", "align": "right"},
            {"key": "jkn_aktif", "label": "Cakupan JKN Aktif", "align": "right"},
            {"key": "skor_multisektor", "label": "Skor Multisektor", "align": "right"},
            {"key": "usulan_rekomendasi", "label": "Usulan Program", "align": "right"},
        ],
        "tabel": p1_tabel,
        "detail_teknis": [
            {"label": "Cakupan Observasi", "nilai": f"36 kelurahan × {len(p1_tabel)} tahun ({p1_tabel[0]['tahun']}–{p1_tabel[-1]['tahun']})"},
            {"label": "Metode Deskriptif", "nilai": "Mean, median, rentang antar-tahun & skor kebutuhan multisektor"},
            {"label": "Status Target 2026", "nilai": "Ditahan (target_2026_diimputasi = False)"},
        ],
    }

    # =========================================================================
    # P2: Indikator yang Paling Berkaitan dengan Kemiskinan (Pearson & Spearman)
    # =========================================================================
    corr_df = None
    corr_scope = f"tahun {resolved_year}"
    if (
        resolved_year in valid_target_years
        and df_ind is not None
        and "rasio_kemiskinan_aktual_pct" in df_ind.columns
        and df_ind["rasio_kemiskinan_aktual_pct"].notna().sum() >= 10
    ):
        corr_df = df_ind.dropna(subset=["rasio_kemiskinan_aktual_pct"]).copy()
        target_s = pd.to_numeric(corr_df["rasio_kemiskinan_aktual_pct"], errors="coerce")
        corr_scope = f"tahun {resolved_year} (N={len(corr_df)} kelurahan)"
    else:
        ref_frames = [
            d for y, d in sorted(dfs_by_year.items())
            if y in valid_target_years
            and "rasio_kemiskinan_aktual_pct" in d.columns
            and d["rasio_kemiskinan_aktual_pct"].notna().any()
        ]
        if ref_frames:
            corr_df = pd.concat(ref_frames, ignore_index=True).dropna(
                subset=["rasio_kemiskinan_aktual_pct"]
            )
            target_s = pd.to_numeric(corr_df["rasio_kemiskinan_aktual_pct"], errors="coerce")
            corr_scope = f"panel referensi 2023–2025 (N={len(corr_df)} observasi)"
        elif df_ind is not None and not df_ind.empty:
            corr_df = df_ind.merge(
                df_an[["kode_wilayah", "skor_kebutuhan_ekonomi"]],
                on="kode_wilayah",
                how="left",
            )
            target_s = pd.to_numeric(corr_df["skor_kebutuhan_ekonomi"], errors="coerce")
            corr_scope = f"proksi ekonomi {resolved_year}"
        else:
            corr_df = pd.DataFrame()
            target_s = pd.Series(dtype=float)

    p2_raw = []
    pvals = []
    for feat in FITUR_12_SITUAH:
        kamus_row = engine.kamus.loc[feat]
        if not corr_df.empty and feat in corr_df.columns and len(target_s) >= 3:
            x = pd.to_numeric(corr_df[feat], errors="coerce")
            if x.nunique() > 1 and target_s.nunique() > 1:
                pr, pp = stats.pearsonr(x, target_s)
                sr, sp = stats.spearmanr(x, target_s)
            else:
                pr, pp, sr, sp = 0.0, 1.0, 0.0, 1.0
        else:
            pr, pp, sr, sp = 0.0, 1.0, 0.0, 1.0
        pvals.append(float(sp))
        p2_raw.append({
            "fitur": feat,
            "indikator": str(kamus_row["nama_indikator"]),
            "sektor": str(kamus_row["sektor"]),
            "pearson_r": round(float(pr), 4),
            "spearman_rho": round(float(sr), 4),
            "spearman_p": round(float(sp), 4),
        })

    bh_vals = _benjamini_hochberg(pvals)
    p2_tabel = []
    sig_count = 0
    for item, q_bh in zip(p2_raw, bh_vals):
        is_sig = q_bh < 0.05
        if is_sig:
            sig_count += 1
        p2_tabel.append({
            **item,
            "p_bh": round(float(q_bh), 4),
            "arah_kekuatan": _corr_strength_label(item["spearman_rho"]),
            "signifikansi": "Signifikan (FDR < 0,05)" if is_sig else "Belum Signifikan",
        })
    p2_tabel.sort(key=lambda r: abs(r["spearman_rho"]), reverse=True)
    top_ind = p2_tabel[0] if p2_tabel else None

    # Ringkasan tingkat sektor (rata-rata |korelasi| atau representasi sektor)
    sector_abs = {}
    for sek in ("Ekonomi", "Sosial", "Kesehatan", "Pendidikan"):
        vals = [r["spearman_rho"] for r in p2_tabel if r["sektor"] == sek]
        best = max(vals, key=lambda v: abs(v)) if vals else 0.0
        sector_abs[sek] = round(float(best), 4)
    top_sek_name = max(sector_abs.items(), key=lambda kv: abs(kv[1]))[0]

    q2 = {
        "id": "P2",
        "nomor": 2,
        "pilar": "Diagnostic Analytics",
        "tab_label": "2. Kaitan Indikator",
        "judul": "Indikator Multisektor yang Paling Berkaitan dengan Kemiskinan",
        "pertanyaan": "Indikator pendidikan, kesehatan, ekonomi, dan sosial apa yang paling berkaitan dengan kemiskinan?",
        "metode": "Pearson dan Spearman",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Sektor {top_sek_name} memiliki hubungan relatif tertinggi dengan kemiskinan pada {corr_scope}, "
            f"meskipun kekuatan korelasinya masih tergolong lemah. "
            + (
                f"Pada tingkat indikator, {top_ind['indikator']} ({top_ind['sektor']}) mencatat korelasi "
                f"terbesar (Spearman ρ = {top_ind['spearman_rho']:+.4f}; Pearson r = {top_ind['pearson_r']:+.4f})."
                if top_ind else ""
            )
        ),
        "temuan_kunci": [
            f"Sektor dengan korelasi relatif tertinggi: {top_sek_name} ({sector_abs[top_sek_name]:+.4f}).",
            f"Indikator yang perlu dikaji lebih lanjut: {top_ind['indikator']} (ρ = {top_ind['spearman_rho']:+.4f})." if top_ind else "Evaluasi 12 indikator lintas 4 sektor.",
            f"{sig_count} dari 12 indikator signifikan secara statistik setelah koreksi Benjamini-Hochberg (FDR < 0,05).",
        ],
        "catatan": "Hasil korelasi tidak membuktikan bahwa suatu indikator menyebabkan kemiskinan.",
        "metrik_kartu": {
            "label": "Sektor Relatif Tertinggi",
            "value": f"{top_sek_name} ({abs(sector_abs[top_sek_name]):.3f})",
        },
        "chart": {
            "labels": [r["indikator"] for r in p2_tabel],
            "values": [round(abs(r["spearman_rho"]), 4) for r in p2_tabel],
            "unitLabel": "|Korelasi Spearman| terhadap Kemiskinan",
            "unit": "ρ",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "indikator", "label": "Indikator", "align": "left"},
            {"key": "sektor", "label": "Sektor", "align": "left", "type": "badge"},
            {"key": "arah_kekuatan", "label": "Interpretasi Hubungan", "align": "left"},
            {"key": "spearman_rho", "label": "Spearman ρ", "align": "right", "type": "corr"},
            {"key": "pearson_r", "label": "Pearson r", "align": "right", "type": "corr"},
            {"key": "p_bh", "label": "p-BH", "align": "right", "type": "pvalue"},
            {"key": "signifikansi", "label": "Signifikansi", "align": "left", "type": "badge"},
        ],
        "tabel": p2_tabel,
        "detail_teknis": [
            {"label": "Uji Korelasi", "nilai": "Pearson (linier) & Spearman rank (monotonik) + koreksi FDR Benjamini-Hochberg"},
            {"label": "Cakupan Data Uji", "nilai": corr_scope},
            {"label": "Korelasi Sektor Terbaik", "nilai": " · ".join(f"{k}: {v:+.4f}" for k, v in sector_abs.items())},
        ],
    }

    # =========================================================================
    # P3: Estimasi Kemiskinan & Keandalan Model (Predictive Analytics)
    # =========================================================================
    est_meta = param_sys.get("parameter_estimasi", {})
    test_meta = est_meta.get("testing", {})
    param_base = est_meta.get("parameter", {})
    lag_comp = est_meta.get("model_pembanding", {})

    base_mae = float(test_meta.get("MAE", 0.4979))
    base_rmse = float(test_meta.get("RMSE", 0.6536))
    base_r2 = float(test_meta.get("R2", 0.9707))
    base_r2_chg = float(test_meta.get("R2_perubahan", -0.0023))
    mean_delta = float(param_base.get("mean_delta_pp", -0.2748))

    p3_tabel = [
        {
            "model": "Mean Change Baseline (Model Utama)",
            "fitur": "Riwayat Kemiskinan t-1 + Mean Delta",
            "mae": round(base_mae, 4),
            "rmse": round(base_rmse, 4),
            "r2": round(base_r2, 4),
            "status_deployment": "Digunakan (regression.pkl)",
        }
    ]

    if {2023, 2024, 2025}.issubset(dfs_by_year.keys()):
        d23 = dfs_by_year[2023].sort_values("kode_wilayah").reset_index(drop=True)
        d24 = dfs_by_year[2024].sort_values("kode_wilayah").reset_index(drop=True)
        d25 = dfs_by_year[2025].sort_values("kode_wilayah").reset_index(drop=True)
        y23 = pd.to_numeric(d23["rasio_kemiskinan_aktual_pct"], errors="coerce").to_numpy()
        y24 = pd.to_numeric(d24["rasio_kemiskinan_aktual_pct"], errors="coerce").to_numpy()
        y25 = pd.to_numeric(d25["rasio_kemiskinan_aktual_pct"], errors="coerce").to_numpy()

        if np.isfinite(y23).all() and np.isfinite(y24).all() and np.isfinite(y25).all():
            pred_lag = float(lag_comp.get("intercept", -0.1561)) + float(lag_comp.get("koefisien_lag", 0.9896)) * y24
            p3_tabel.append({
                "model": "Lag-Only Linear Regression",
                "fitur": "Riwayat Kemiskinan t-1",
                "mae": round(float(mean_absolute_error(y25, pred_lag)), 4),
                "rmse": round(float(np.sqrt(mean_squared_error(y25, pred_lag))), 4),
                "r2": round(float(r2_score(y25, pred_lag)), 4),
                "status_deployment": "Pembanding Baseline",
            })

            X_tr_lag = np.column_stack([d24[FITUR_12_SITUAH].to_numpy(dtype=float), y23])
            X_te_lag = np.column_stack([d25[FITUR_12_SITUAH].to_numpy(dtype=float), y24])
            sc_lag = StandardScaler().fit(X_tr_lag)
            ols_lag = LinearRegression().fit(sc_lag.transform(X_tr_lag), y24)
            pred_ol = ols_lag.predict(sc_lag.transform(X_te_lag))
            p3_tabel.append({
                "model": "Multiple Linear Regression + Lag",
                "fitur": "12 Indikator + Riwayat t-1",
                "mae": round(float(mean_absolute_error(y25, pred_ol)), 4),
                "rmse": round(float(np.sqrt(mean_squared_error(y25, pred_ol))), 4),
                "r2": round(float(r2_score(y25, pred_ol)), 4),
                "status_deployment": "Eksperimen",
            })

    est_2025_rows = results_by_year.get(2025, {}).get("analisis", [])

    q3 = {
        "id": "P3",
        "nomor": 3,
        "pilar": "Predictive Analytics",
        "tab_label": "3. Estimasi Kemiskinan",
        "judul": "Evaluasi Estimasi Tingkat Kemiskinan Historis",
        "pertanyaan": "Bagaimana estimasi tingkat kemiskinan berdasarkan data historis, dan seberapa andal hasil estimasi tersebut?",
        "metode": "Mean Change Baseline dan regresi",
        "jenis": "AI + Perhitungan",
        "ringkasan": (
            f"Pada evaluasi tahun 2025 (36 kelurahan), Mean Change Baseline mencatat rata-rata kesalahan absolut (MAE) "
            f"{base_mae:.4f} poin persentase dengan R² level {base_r2:.4f}. Riwayat kemiskinan menjadi dasar estimasi "
            f"yang lebih andal pada pengujian ini dibandingkan penambahan 12 indikator multisektor. "
            f"Estimasi tahun 2026 belum ditampilkan karena target kemiskinan 2026 ditahan untuk verifikasi data."
        ),
        "temuan_kunci": [
            f"Rata-rata kesalahan absolut (MAE) evaluasi 2025 adalah {base_mae:.4f} poin persentase (RMSE {base_rmse:.4f}).",
            "Riwayat kemiskinan t-1 lebih stabil dibanding model regresi multisektor pada ukuran sampel 36 kelurahan.",
            "Estimasi tahun 2026 tidak dihasilkan karena data kemiskinan 2026 ditahan dan R² perubahan masih negatif (-0,0023).",
        ],
        "catatan": "Model belum menunjukkan kemampuan yang baik dalam mengestimasi perubahan kemiskinan (R² perubahan = -0,0023), sehingga hanya digunakan sebagai evaluasi historis tahun 2025.",
        "metrik_kartu": {
            "label": "MAE Evaluasi 2025",
            "value": f"{base_mae:.4f} pp",
        },
        "chart": {
            "labels": [r["model"].replace(" (Model Utama)", "") for r in p3_tabel],
            "values": [r["mae"] for r in p3_tabel],
            "unitLabel": "Rata-rata Kesalahan Absolut / MAE (Semakin Kecil Semakin Baik)",
            "unit": "pp",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "model", "label": "Metode Estimasi", "align": "left"},
            {"key": "fitur", "label": "Dasar Fitur", "align": "left"},
            {"key": "mae", "label": "MAE (pp)", "align": "right"},
            {"key": "rmse", "label": "RMSE (pp)", "align": "right"},
            {"key": "r2", "label": "R² Level", "align": "right", "type": "corr"},
            {"key": "status_deployment", "label": "Status", "align": "left", "type": "badge"},
        ],
        "tabel": p3_tabel,
        "kesimpulan_sections": [
            {
                "bagian": f"Evaluasi 2025 · {r['nama_wilayah']}",
                "kesimpulan": f"Estimasi kemiskinan {float(r['estimasi_kemiskinan_pct']):.2f}% (Prioritas TOPSIS #{r['peringkat_topsis']}).",
            }
            for r in est_2025_rows[:4]
            if r.get("estimasi_kemiskinan_pct") is not None
        ],
        "detail_teknis": [
            {"label": "Formula Mean Change Baseline", "nilai": f"estimasi_pct = riwayat_pct + ({mean_delta:+.4f} pp)"},
            {"label": "Evaluasi Level vs Perubahan", "nilai": f"R² level = {base_r2:.4f} | R² perubahan = {base_r2_chg:.4f}"},
            {"label": "Status Tahun 2026", "nilai": "ESTIMASI_TIDAK_DIHASILKAN (target 2026 ditahan)"},
        ],
    }

    # =========================================================================
    # P4: Pengelompokan Wilayah dengan Karakteristik Serupa (K-Means)
    # =========================================================================
    clust_meta = param_sys.get("parameter_clustering", {})
    sil_ref = float(clust_meta.get("silhouette_referensi", 0.1032))
    ari_ref = float(clust_meta.get("ARI_stabilitas_mean", 0.7408))

    p4_tabel = []
    for kec_name, grp in df_an.groupby("kecamatan"):
        c01_names = sorted(grp.loc[grp["kode_cluster"] == "C01", "nama_wilayah"].tolist())
        c02_names = sorted(grp.loc[grp["kode_cluster"] == "C02", "nama_wilayah"].tolist())
        p4_tabel.append({
            "kecamatan": kec_name,
            "jumlah_kelurahan": int(len(grp)),
            "c01": len(c01_names),
            "c02": len(c02_names),
            "anggota_c01": ", ".join(c01_names) if c01_names else "-",
            "dominan": "Kelompok C01" if len(c01_names) >= len(c02_names) else "Kelompok C02",
        })
    p4_tabel.sort(key=lambda r: (-r["c01"], r["kecamatan"]))

    total_c01 = int((df_an["kode_cluster"] == "C01").sum())
    total_c02 = int((df_an["kode_cluster"] == "C02").sum())

    q4 = {
        "id": "P4",
        "nomor": 4,
        "pilar": "Diagnostic Analytics",
        "tab_label": "4. Pengelompokan",
        "judul": f"Pengelompokan Wilayah dengan Karakteristik Serupa ({resolved_year})",
        "pertanyaan": "Wilayah mana saja yang memiliki kesamaan karakteristik dan permasalahan sosial ekonomi?",
        "metode": "K-Means Clustering",
        "jenis": "AI",
        "ringkasan": (
            f"Pada tahun {resolved_year}, 36 kelurahan terbagi ke dalam 2 kelompok karakteristik sosial ekonomi: "
            f"Kelompok C01 ({total_c01} kelurahan) dan Kelompok C02 ({total_c02} kelurahan). "
            f"Pengelompokan ini membantu dinas mengenali wilayah dengan pola permasalahan serupa untuk pendekatan penanganan yang terarah."
        ),
        "temuan_kunci": [
            f"Kelompok C01 beranggotakan {total_c01} kelurahan ({total_c01 / 36 * 100:.1f}%).",
            f"Kelompok C02 beranggotakan {total_c02} kelurahan ({total_c02 / 36 * 100:.1f}%).",
            "Pemisahan kedua kelompok bersifat eksploratif dengan batas pemisahan yang masih lemah.",
        ],
        "catatan": "Kelompok C01 dan C02 bukan peringkat kesejahteraan atau tingkat kemiskinan, melainkan kemiripan pola 12 indikator multisektor.",
        "metrik_kartu": {
            "label": "Anggota C01 / C02",
            "value": f"{total_c01} / {total_c02} Kel",
        },
        "chart": {
            "labels": [r["kecamatan"] for r in p4_tabel],
            "values": [r["c01"] for r in p4_tabel],
            "unitLabel": "Jumlah Kelurahan Kelompok C01 per Kecamatan",
            "unit": "Kelurahan",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "kecamatan", "label": "Kecamatan", "align": "left"},
            {"key": "jumlah_kelurahan", "label": "Kelurahan", "align": "right"},
            {"key": "c01", "label": "Kelompok C01", "align": "right"},
            {"key": "c02", "label": "Kelompok C02", "align": "right"},
            {"key": "dominan", "label": "Dominan", "align": "left", "type": "badge"},
            {"key": "anggota_c01", "label": "Daftar Kelurahan di Kelompok C01", "align": "left"},
        ],
        "tabel": p4_tabel,
        "detail_teknis": [
            {"label": "Algoritma & Fitur", "nilai": "StandardScaler + KMeans (K=2) pada 12 indikator berbobot sektor setara"},
            {"label": "Evaluasi Model", "nilai": f"Silhouette = {sil_ref:.4f} (LEMAH) | Stabilitas ARI = {ari_ref:.4f}"},
            {"label": "Pembanding Clustering", "nilai": "Hierarchical Ward sebagai evaluasi pembanding"},
        ],
    }

    # =========================================================================
    # P5: Karakteristik, Potensi Relatif & Permasalahan Utama Kelompok (Profiling)
    # =========================================================================
    grp_c01 = df_an[df_an["kode_cluster"] == "C01"]
    grp_c02 = df_an[df_an["kode_cluster"] == "C02"]

    p5_tabel = []
    for col, label, sek in [
        ("skor_kebutuhan_pendidikan", "Kebutuhan Pendidikan", "Pendidikan"),
        ("skor_kebutuhan_kesehatan", "Kebutuhan Kesehatan", "Kesehatan"),
        ("skor_kebutuhan_ekonomi", "Kebutuhan Ekonomi", "Ekonomi"),
        ("skor_kebutuhan_sosial", "Kebutuhan Sosial", "Sosial"),
        ("skor_kebutuhan_multisektor", "Kebutuhan Multisektor", "Multisektor"),
    ]:
        m1 = float(grp_c01[col].mean()) if not grp_c01.empty else 0.0
        m2 = float(grp_c02[col].mean()) if not grp_c02.empty else 0.0
        mk = float(df_an[col].mean())
        p5_tabel.append({
            "dimensi": label,
            "sektor": sek,
            "rata_c01": round(m1, 3),
            "rata_c02": round(m2, 3),
            "rata_kota": round(mk, 3),
            "kelompok_menonjol": "Kelompok C01" if m1 >= m2 else "Kelompok C02",
        })

    if df_ind is not None and not df_ind.empty:
        c01_codes = set(grp_c01["kode_wilayah"].astype(str))
        c02_codes = set(grp_c02["kode_wilayah"].astype(str))
        ind_c01 = df_ind[df_ind["kode_wilayah"].astype(str).isin(c01_codes)]
        ind_c02 = df_ind[df_ind["kode_wilayah"].astype(str).isin(c02_codes)]
        for feat in FITUR_12_SITUAH:
            kamus_row = engine.kamus.loc[feat]
            arah = int(kamus_row["arah_kebutuhan"])
            m1 = float(ind_c01[feat].mean()) if not ind_c01.empty else 0.0
            m2 = float(ind_c02[feat].mean()) if not ind_c02.empty else 0.0
            mk = float(df_ind[feat].mean())
            higher = ("Kelompok C01" if m1 > m2 else "Kelompok C02") if arah > 0 else ("Kelompok C01" if m1 < m2 else "Kelompok C02")
            p5_tabel.append({
                "dimensi": f"{kamus_row['nama_indikator']} ({kamus_row['satuan']})",
                "sektor": str(kamus_row["sektor"]),
                "rata_c01": round(m1, 2),
                "rata_c02": round(m2, 2),
                "rata_kota": round(mk, 2),
                "kelompok_menonjol": higher,
            })

    c01_sec = {s: float(grp_c01[f"skor_kebutuhan_{s.lower()}"].mean()) if not grp_c01.empty else 0.0 for s in ("Pendidikan", "Kesehatan", "Ekonomi", "Sosial")}
    c02_sec = {s: float(grp_c02[f"skor_kebutuhan_{s.lower()}"].mean()) if not grp_c02.empty else 0.0 for s in ("Pendidikan", "Kesehatan", "Ekonomi", "Sosial")}
    c01_dom = max(c01_sec.items(), key=lambda kv: kv[1])[0]
    c02_dom = max(c02_sec.items(), key=lambda kv: kv[1])[0]

    q5 = {
        "id": "P5",
        "nomor": 5,
        "pilar": "Diagnostic Analytics",
        "tab_label": "5. Profil Kelompok",
        "judul": f"Karakteristik, Potensi Relatif & Kebutuhan Kelompok ({resolved_year})",
        "pertanyaan": "Apa karakteristik, potensi relatif, dan permasalahan utama setiap kelompok wilayah?",
        "metode": "Cluster Profiling",
        "jenis": "AI + Perhitungan",
        "ringkasan": (
            f"Kelompok C01 ({total_c01} kelurahan) memiliki pendapatan per kapita relatif lebih rendah dan tekanan anak tidak sekolah "
            f"lebih tinggi dengan kebutuhan dominan pada sektor {c01_dom}. Sebaliknya, Kelompok C02 ({total_c02} kelurahan) "
            f"memiliki pendapatan relatif lebih tinggi dengan kebutuhan rata-rata tertinggi pada sektor {c02_dom}."
        ),
        "temuan_kunci": [
            f"Kelompok C01 ({total_c01} kel): kebutuhan dominan {c01_dom} (skor {c01_sec[c01_dom]:.3f}).",
            f"Kelompok C02 ({total_c02} kel): kebutuhan tertinggi {c02_dom} (skor {c02_sec[c02_dom]:.3f}).",
            f"Rata-rata skor multisektor C01 = {p5_tabel[4]['rata_c01']:.3f} vs C02 = {p5_tabel[4]['rata_c02']:.3f}.",
        ],
        "catatan": "Profil kelompok disusun dari rata-rata skor kebutuhan sektor dan nilai satuan asli indikator; pemisahan cluster masih lemah (Silhouette = 0,103).",
        "metrik_kartu": {
            "label": "Kebutuhan Dominan C01 / C02",
            "value": f"{c01_dom} / {c02_dom}",
        },
        "chart": {
            "labels": [r["dimensi"].replace("Kebutuhan ", "") for r in p5_tabel[:5]],
            "values": [max(r["rata_c01"], r["rata_c02"]) for r in p5_tabel[:5]],
            "unitLabel": "Skor Kebutuhan Tertinggi Antar Kelompok Wilayah",
            "unit": "Skor",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "dimensi", "label": "Dimensi / Indikator", "align": "left"},
            {"key": "sektor", "label": "Sektor", "align": "left", "type": "badge"},
            {"key": "rata_c01", "label": "Rata-rata C01", "align": "right"},
            {"key": "rata_c02", "label": "Rata-rata C02", "align": "right"},
            {"key": "rata_kota", "label": "Rata-rata Kota", "align": "right"},
            {"key": "kelompok_menonjol", "label": "Kebutuhan Lebih Tinggi", "align": "left", "type": "badge"},
        ],
        "tabel": p5_tabel,
        "detail_teknis": [
            {"label": "Sektor C01", "nilai": " · ".join(f"{k}: {v:.3f}" for k, v in c01_sec.items())},
            {"label": "Sektor C02", "nilai": " · ".join(f"{k}: {v:.3f}" for k, v in c02_sec.items())},
            {"label": "Kualitas Pemisahan", "nilai": f"Silhouette {sil_ref:.4f} (LEMAH) · ARI {ari_ref:.4f}"},
        ],
    }

    # =========================================================================
    # P6: Sektor & Indikator yang Paling Membutuhkan Perhatian (Z-Score)
    # =========================================================================
    dom_counts = df_an["sektor_dominan"].value_counts().to_dict()
    top_dom_sek = max(dom_counts.items(), key=lambda kv: kv[1])[0] if dom_counts else "-"

    p6_tabel = []
    for _, row in df_an.sort_values("skor_kebutuhan_multisektor", ascending=False).iterrows():
        kode = str(row["kode_wilayah"])
        sub_ind = df_ind_long[
            (df_ind_long["kode_wilayah"].astype(str) == kode)
            & (df_ind_long["skor_kebutuhan"].notna())
        ].sort_values("skor_kebutuhan", ascending=False)
        top_ind_txt = (
            f"{sub_ind.iloc[0]['nama_indikator']} ({float(sub_ind.iloc[0]['skor_kebutuhan']):.2f})"
            if not sub_ind.empty
            else "-"
        )
        p6_tabel.append({
            "nama_wilayah": str(row["nama_wilayah"]),
            "kecamatan": kec_by_kode.get(kode, ""),
            "sektor_dominan": str(row["sektor_dominan"]),
            "indikator_puncak": top_ind_txt,
            "pendidikan": round(float(row["skor_kebutuhan_pendidikan"]), 3),
            "kesehatan": round(float(row["skor_kebutuhan_kesehatan"]), 3),
            "ekonomi": round(float(row["skor_kebutuhan_ekonomi"]), 3),
            "sosial": round(float(row["skor_kebutuhan_sosial"]), 3),
            "multisektor": round(float(row["skor_kebutuhan_multisektor"]), 3),
        })

    q6 = {
        "id": "P6",
        "nomor": 6,
        "pilar": "Diagnostic Analytics",
        "tab_label": "6. Kebutuhan Sektor",
        "judul": f"Sektor & Indikator yang Membutuhkan Perhatian per Wilayah ({resolved_year})",
        "pertanyaan": "Sektor dan indikator apa yang paling membutuhkan perhatian pada setiap wilayah?",
        "metode": "Z-Score dan Indicator Profiling",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Berdasarkan Z-Score terarah dan Indicator Profiling tahun {resolved_year}, sektor {top_dom_sek} "
            f"paling sering menjadi kebutuhan dominan ({dom_counts.get(top_dom_sek, 0)} kelurahan). "
            + (
                f"Pada wilayah puncak {p6_tabel[0]['nama_wilayah']}, indikator pemicu tertinggi adalah {p6_tabel[0]['indikator_puncak']}."
                if p6_tabel else ""
            )
        ),
        "temuan_kunci": [
            "Sebaran sektor dominan: " + ", ".join(f"{s} ({dom_counts.get(s, 0)} kel)" for s in ("Kesehatan", "Pendidikan", "Sosial", "Ekonomi")) + ".",
            f"Wilayah dengan tekanan kebutuhan multisektor tertinggi: {p6_tabel[0]['nama_wilayah']} (skor {p6_tabel[0]['multisektor']:.3f})." if p6_tabel else "-",
            f"{int(df_an['flag_z_ekstrem'].sum())} kelurahan terdeteksi memiliki lonjakan Z-Score ekstrem (|Z| > 3) untuk peninjauan profil.",
        ],
        "catatan": "Skor kebutuhan dihitung sebagai max(0, arah × Z-Score) sehingga hanya menyoroti deviasi ke arah bermasalah.",
        "metrik_kartu": {
            "label": "Sektor Dominan Terbanyak",
            "value": f"{top_dom_sek} ({dom_counts.get(top_dom_sek, 0)})",
        },
        "chart": {
            "labels": ["Pendidikan", "Kesehatan", "Ekonomi", "Sosial"],
            "values": [int(dom_counts.get(s, 0)) for s in ("Pendidikan", "Kesehatan", "Ekonomi", "Sosial")],
            "unitLabel": "Jumlah Kelurahan dengan Sektor Kebutuhan Dominan",
            "unit": "Kelurahan",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan", "align": "left"},
            {"key": "kecamatan", "label": "Kecamatan", "align": "left"},
            {"key": "sektor_dominan", "label": "Sektor Dominan", "align": "left", "type": "badge"},
            {"key": "indikator_puncak", "label": "Indikator Utama (Skor)", "align": "left"},
            {"key": "pendidikan", "label": "Pend.", "align": "right"},
            {"key": "kesehatan", "label": "Kes.", "align": "right"},
            {"key": "ekonomi", "label": "Ekon.", "align": "right"},
            {"key": "sosial", "label": "Sos.", "align": "right"},
            {"key": "multisektor", "label": "Multisektor", "align": "right"},
        ],
        "tabel": p6_tabel,
        "detail_teknis": [
            {"label": "Formula Skor Indikator", "nilai": "skor = max(0, arah_kebutuhan × Z_Score)"},
            {"label": "Ambang Kategori", "nilai": "<0,5 Monitoring | >=0,5 Perlu Perhatian | >=1,0 Menonjol | >=2,0 Sangat Menonjol"},
        ],
    }

    # =========================================================================
    # P7: Perubahan Kebutuhan & Karakteristik dari Tahun ke Tahun (Temporal)
    # =========================================================================
    p7_tabel = []
    years_sorted = sorted(results_by_year.keys())
    if len(years_sorted) >= 2:
        first_y, last_y = years_sorted[0], years_sorted[-1]
        an_first = {str(r["kode_wilayah"]): r for r in results_by_year[first_y]["analisis"]}
        an_last = {str(r["kode_wilayah"]): r for r in results_by_year[last_y]["analisis"]}
        for kode, r_last in an_last.items():
            r_first = an_first.get(kode, r_last)
            delta_skor = float(r_last["skor_kebutuhan_multisektor"]) - float(r_first["skor_kebutuhan_multisektor"])
            delta_rank = int(r_first["peringkat_topsis"]) - int(r_last["peringkat_topsis"])
            p7_tabel.append({
                "nama_wilayah": str(r_last["nama_wilayah"]),
                "kecamatan": kec_by_kode.get(kode, ""),
                "klaster_awal": str(r_first["kode_cluster"]),
                "klaster_akhir": str(r_last["kode_cluster"]),
                "rank_awal": f"#{int(r_first['peringkat_topsis'])}",
                "rank_akhir": f"#{int(r_last['peringkat_topsis'])}",
                "perubahan_rank": f"+{delta_rank}" if delta_rank > 0 else str(delta_rank),
                "delta_skor": round(delta_skor, 3),
                "arah_tren": "Tekanan Meningkat" if delta_skor > 0.05 else ("Membaik" if delta_skor < -0.05 else "Stabil"),
            })
        p7_tabel.sort(key=lambda r: -r["delta_skor"])
        yr_span = f"{first_y}–{last_y}"
    else:
        yr_span = str(resolved_year)
        for r in analisis_rows:
            p7_tabel.append({
                "nama_wilayah": str(r["nama_wilayah"]),
                "kecamatan": kec_by_kode.get(str(r["kode_wilayah"]), ""),
                "klaster_awal": str(r["kode_cluster"]),
                "klaster_akhir": str(r["kode_cluster"]),
                "rank_awal": f"#{int(r['peringkat_topsis'])}",
                "rank_akhir": f"#{int(r['peringkat_topsis'])}",
                "perubahan_rank": "0",
                "delta_skor": 0.0,
                "arah_tren": "Baseline Tunggal",
            })

    naik_cnt = sum(1 for r in p7_tabel if r["arah_tren"] == "Tekanan Meningkat")
    turun_cnt = sum(1 for r in p7_tabel if r["arah_tren"] == "Membaik")

    q7 = {
        "id": "P7",
        "nomor": 7,
        "pilar": "Diagnostic Analytics",
        "tab_label": "7. Perubahan Tahunan",
        "judul": f"Perubahan Kebutuhan & Karakteristik Wilayah ({yr_span})",
        "pertanyaan": "Bagaimana perubahan kebutuhan dan karakteristik setiap wilayah dari tahun ke tahun?",
        "metode": "Analisis temporal",
        "jenis": "AI + Perhitungan",
        "ringkasan": (
            f"Perbandingan periode {yr_span} menunjukkan {naik_cnt} kelurahan mengalami peningkatan tekanan kebutuhan multisektor, "
            f"{turun_cnt} kelurahan membaik, dan {len(p7_tabel) - naik_cnt - turun_cnt} kelurahan relatif stabil. "
            + (
                f"Kenaikan kebutuhan terbesar tercatat di {p7_tabel[0]['nama_wilayah']} ({p7_tabel[0]['delta_skor']:+.3f})."
                if p7_tabel else ""
            )
        ),
        "temuan_kunci": [
            f"{naik_cnt} kelurahan mengalami kenaikan skor kebutuhan multisektor pada periode {yr_span}.",
            f"{turun_cnt} kelurahan mencatat penurunan tekanan kebutuhan multisektor.",
            "Perubahan peringkat TOPSIS dan perpindahan kelompok C01/C02 membantu memantau efektivitas program.",
        ],
        "catatan": "Analisis temporal menggunakan standar scaler dan centroid referensi yang konsisten agar antar-tahun dapat dibandingkan secara adil.",
        "metrik_kartu": {
            "label": f"Dinamika ({yr_span})",
            "value": f"{naik_cnt} Naik · {turun_cnt} Turun",
        },
        "chart": {
            "labels": [r["nama_wilayah"] for r in p7_tabel[:10]],
            "values": [r["delta_skor"] for r in p7_tabel[:10]],
            "unitLabel": f"Perubahan Skor Kebutuhan Multisektor ({yr_span})",
            "unit": "Δ Skor",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan", "align": "left"},
            {"key": "kecamatan", "label": "Kecamatan", "align": "left"},
            {"key": "klaster_awal", "label": "Klaster Awal", "align": "left", "type": "badge"},
            {"key": "klaster_akhir", "label": "Klaster Akhir", "align": "left", "type": "badge"},
            {"key": "rank_awal", "label": "Rank Awal", "align": "right"},
            {"key": "rank_akhir", "label": "Rank Akhir", "align": "right"},
            {"key": "delta_skor", "label": "Δ Skor", "align": "right"},
            {"key": "arah_tren", "label": "Tren", "align": "left", "type": "badge"},
        ],
        "tabel": p7_tabel,
        "detail_teknis": [
            {"label": "Periode Pembanding", "nilai": yr_span},
            {"label": "Metode Pelacakan", "nilai": "Perbandingan skor multisektor, posisi klaster C01/C02, dan peringkat TOPSIS"},
        ],
    }

    # =========================================================================
    # P8: Wilayah Prioritas Penanganan & Dasar Penentuannya (TOPSIS)
    # =========================================================================
    p8_sorted = sorted(analisis_rows, key=lambda r: int(r["peringkat_topsis"]))
    p8_tabel = [
        {
            "peringkat": int(r["peringkat_topsis"]),
            "nama_wilayah": str(r["nama_wilayah"]),
            "kecamatan": kec_by_kode.get(str(r["kode_wilayah"]), ""),
            "sektor_dominan": str(r["sektor_dominan"]),
            "jumlah_rekomendasi": int(r["jumlah_rekomendasi"]),
            "nilai_preferensi": round(float(r["nilai_preferensi"]), 4),
            "kode_cluster": str(r["kode_cluster"]),
            "status_prioritas": "Top 10 Prioritas" if bool(r["masuk_top_10"]) else "Non-Top 10",
        }
        for r in p8_sorted
    ]
    top3_str = ", ".join(
        f"#{r['peringkat']} {r['nama_wilayah']} ({r['nilai_preferensi']:.4f})"
        for r in p8_tabel[:3]
    )

    q8 = {
        "id": "P8",
        "nomor": 8,
        "pilar": "Prescriptive Analytics",
        "tab_label": "8. Prioritas Wilayah",
        "judul": f"Prioritas Penanganan Wilayah & Dasar Penentuannya ({resolved_year})",
        "pertanyaan": "Wilayah mana yang perlu mendapatkan prioritas penanganan, dan apa dasar penentuannya?",
        "metode": "TOPSIS",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Pada skenario {skenario_bobot} tahun {resolved_year}, tiga kelurahan prioritas utama adalah {top3_str}. "
            f"Peringkat ditentukan dari gabungan 4 skor kebutuhan sektor (Pendidikan, Kesehatan, Ekonomi, Sosial), bukan hanya angka kemiskinan."
        ),
        "temuan_kunci": [
            f"Prioritas #1: {p8_tabel[0]['nama_wilayah']} (preferensi {p8_tabel[0]['nilai_preferensi']:.4f}, sektor dominan {p8_tabel[0]['sektor_dominan']}, {p8_tabel[0]['jumlah_rekomendasi']} usulan program)." if p8_tabel else "-",
            "10 kelurahan teratas dikategorikan sebagai Top 10 Prioritas untuk fokus peninjauan lintas OPD.",
            "Dasar penilaian berasal dari kedekatan relatif terhadap solusi ideal kebutuhan multisektor.",
        ],
        "catatan": "Pemeringkatan TOPSIS adalah alat bantu penentuan prioritas simulasi teknis dan tetap memerlukan validasi instansi.",
        "metrik_kartu": {
            "label": "Prioritas #1 TOPSIS",
            "value": p8_tabel[0]["nama_wilayah"] if p8_tabel else "-",
        },
        "chart": {
            "labels": [f"#{r['peringkat']} {r['nama_wilayah']}" for r in p8_tabel[:10]],
            "values": [r["nilai_preferensi"] for r in p8_tabel[:10]],
            "unitLabel": f"Skor Preferensi TOPSIS Top-10 ({skenario_bobot})",
            "unit": "Preferensi",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "peringkat", "label": "Rank", "align": "right"},
            {"key": "nama_wilayah", "label": "Kelurahan", "align": "left"},
            {"key": "kecamatan", "label": "Kecamatan", "align": "left"},
            {"key": "sektor_dominan", "label": "Sektor Dominan", "align": "left", "type": "badge"},
            {"key": "jumlah_rekomendasi", "label": "Usulan Program", "align": "right"},
            {"key": "nilai_preferensi", "label": "Preferensi", "align": "right"},
            {"key": "kode_cluster", "label": "Klaster", "align": "left", "type": "badge"},
            {"key": "status_prioritas", "label": "Status", "align": "left", "type": "badge"},
        ],
        "tabel": p8_tabel,
        "detail_teknis": [
            {"label": "Kriteria TOPSIS", "nilai": "4 skor kebutuhan sektor (Pendidikan, Kesehatan, Ekonomi, Sosial)"},
            {"label": "Skenario Aktif", "nilai": skenario_bobot},
        ],
    }

    # =========================================================================
    # P9: Perubahan Prioritas jika Fokus Sektor Diubah (Sensitivity Analysis)
    # =========================================================================
    scen_keys = [
        "BOBOT_SETARA",
        "FOKUS_PENDIDIKAN",
        "FOKUS_KESEHATAN",
        "FOKUS_EKONOMI",
        "FOKUS_SOSIAL",
    ]
    p9_tabel = []
    robust_top10_count = 0
    if not df_rank_all.empty:
        for kode, grp in df_rank_all.groupby("kode_wilayah"):
            nama = str(engine.master.get(str(kode), kode))
            ranks_map = {str(r["skenario_bobot"]): int(r["peringkat_topsis"]) for _, r in grp.iterrows()}
            rank_vals = [ranks_map[s] for s in scen_keys if s in ranks_map]
            top10_freq = sum(1 for rv in rank_vals if rv <= 10)
            if top10_freq == len(scen_keys):
                robust_top10_count += 1
            rentang = (max(rank_vals) - min(rank_vals)) if rank_vals else 0
            avg_rank = float(np.mean(rank_vals)) if rank_vals else 99.0
            p9_tabel.append({
                "nama_wilayah": nama,
                "setara": f"#{ranks_map.get('BOBOT_SETARA', '-')}",
                "pendidikan": f"#{ranks_map.get('FOKUS_PENDIDIKAN', '-')}",
                "kesehatan": f"#{ranks_map.get('FOKUS_KESEHATAN', '-')}",
                "ekonomi": f"#{ranks_map.get('FOKUS_EKONOMI', '-')}",
                "sosial": f"#{ranks_map.get('FOKUS_SOSIAL', '-')}",
                "rentang_rank": rentang,
                "konsistensi_top10": f"{top10_freq}/5 Skenario",
                "_avg_rank": avg_rank,
            })
        p9_tabel.sort(key=lambda r: (r["_avg_rank"], r["nama_wilayah"]))

    q9 = {
        "id": "P9",
        "nomor": 9,
        "pilar": "Prescriptive Analytics",
        "tab_label": "9. Simulasi Fokus",
        "judul": f"Simulasi Perubahan Fokus Sektor Terhadap Prioritas ({resolved_year})",
        "pertanyaan": "Bagaimana prioritas wilayah berubah apabila pemerintah menentukan fokus sektor tertentu?",
        "metode": "TOPSIS Sensitivity Analysis",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Simulasi 5 skenario bobot kebijakan (Bobot Setara 25% vs Fokus 40% pada Pendidikan, Kesehatan, Ekonomi, atau Sosial) "
            f"menunjukkan {robust_top10_count} kelurahan selalu bertahan di Top-10 prioritas pada seluruh skenario. "
            f"Fitur ini membantu dinas membandingkan arah kebijakan tanpa menganggap satu skenario bobot sebagai keputusan mutlak."
        ),
        "temuan_kunci": [
            f"{robust_top10_count} kelurahan konsisten masuk Top-10 di 5/5 skenario fokus kebijakan.",
            "Kelurahan dengan rentang perubahan peringkat (RentangΔ) kecil memiliki urgensi penanganan paling stabil.",
            "Gunakan dropdown 'Bobot TOPSIS' di panel kiri untuk mensimulasikan fokus sektor pilihan pemerintah.",
        ],
        "catatan": "Sensitivitas menguji stabilitas prioritas ketika bobot sektor utama dinaikkan dari 25% menjadi 40%.",
        "metrik_kartu": {
            "label": "Konsisten Top-10 (5/5)",
            "value": f"{robust_top10_count} Kelurahan",
        },
        "chart": {
            "labels": [r["nama_wilayah"] for r in p9_tabel[:12]],
            "values": [round(37.0 - r["_avg_rank"], 2) for r in p9_tabel[:12]],
            "unitLabel": "Konsistensi Prioritas Lintas 5 Skenario (37 - Rata-rata Rank)",
            "unit": "Poin",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "nama_wilayah", "label": "Kelurahan", "align": "left"},
            {"key": "setara", "label": "Setara", "align": "right"},
            {"key": "pendidikan", "label": "Fokus Pend.", "align": "right"},
            {"key": "kesehatan", "label": "Fokus Kes.", "align": "right"},
            {"key": "ekonomi", "label": "Fokus Ekon.", "align": "right"},
            {"key": "sosial", "label": "Fokus Sos.", "align": "right"},
            {"key": "rentang_rank", "label": "RentangΔ", "align": "right"},
            {"key": "konsistensi_top10", "label": "Konsistensi Top-10", "align": "left", "type": "badge"},
        ],
        "tabel": [{k: v for k, v in r.items() if not k.startswith("_")} for r in p9_tabel],
        "detail_teknis": [
            {"label": "Bobot Setara", "nilai": "25% Pendidikan · 25% Kesehatan · 25% Ekonomi · 25% Sosial"},
            {"label": "Bobot Fokus Sektor", "nilai": "40% Sektor Fokus · 20% masing-masing 3 sektor lainnya"},
        ],
    }

    # =========================================================================
    # P10: Program / Intervensi yang Diusulkan per Wilayah (Rule-Based)
    # =========================================================================
    p10_tabel = []
    for _, k_row in engine.knowledge.iterrows():
        rid = str(k_row["rule_id"])
        matched = sorted(
            [r for r in rekom_rows if str(r.get("rule_id")) == rid],
            key=lambda x: int(x.get("peringkat_topsis") or 99),
        )
        p10_tabel.append({
            "rule_id": rid,
            "sektor": str(k_row["sektor"]),
            "program": str(k_row["rekomendasi_program"]),
            "jumlah_kelurahan": len(matched),
            "prioritas_sasaran": ", ".join(r["nama_wilayah"] for r in matched[:3]) if matched else "-",
            "unit_koordinasi": str(k_row["unit_koordinasi_usulan"]),
        })
    p10_tabel.sort(key=lambda r: (-r["jumlah_kelurahan"], r["rule_id"]))
    kel_with_rec = len({r["kode_wilayah"] for r in rekom_rows})
    sec_rec_counts = df_rek["sektor"].value_counts().to_dict() if not df_rek.empty else {}
    top_sec_rec = max(sec_rec_counts.items(), key=lambda kv: kv[1]) if sec_rec_counts else ("-", 0)

    q10 = {
        "id": "P10",
        "nomor": 10,
        "pilar": "Prescriptive Analytics",
        "tab_label": "10. Usulan Program",
        "judul": f"Usulan Program & Intervensi Sesuai Kebutuhan Wilayah ({resolved_year})",
        "pertanyaan": "Program atau intervensi apa yang dapat diusulkan sesuai kebutuhan setiap wilayah?",
        "metode": "Rule-Based Recommendation",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Sistem mengusulkan {len(rekom_rows)} intervensi program di {kel_with_rec} kelurahan pada tahun {resolved_year}. "
            f"Sektor {top_sec_rec[0]} mencatat usulan program terbanyak ({top_sec_rec[1]} dari {len(rekom_rows)} rekomendasi), "
            + (
                f"dengan program paling sering terpicu adalah {p10_tabel[0]['program']} ({p10_tabel[0]['jumlah_kelurahan']} kelurahan)."
                if p10_tabel else ""
            )
        ),
        "temuan_kunci": [
            f"Sektor {top_sec_rec[0]} menghasilkan {top_sec_rec[1]} dari {len(rekom_rows)} usulan rekomendasi.",
            f"Seluruh rekomendasi dipetakan otomatis ke 10 program intervensi sektoral pada {kel_with_rec} kelurahan.",
            "Rekomendasi merupakan usulan bahan pertimbangan dan dapat ditinjau di halaman Smart Recommendation.",
        ],
        "catatan": "Aturan rekomendasi dipicu apabila skor kebutuhan indikator >= 0,50 dan belum merupakan keputusan kebijakan final.",
        "metrik_kartu": {
            "label": "Total Usulan Program",
            "value": f"{len(rekom_rows)} Usulan",
        },
        "chart": {
            "labels": [f"{r['rule_id']} • {r['program'][:24]}" for r in p10_tabel],
            "values": [r["jumlah_kelurahan"] for r in p10_tabel],
            "unitLabel": "Jumlah Kelurahan Sasaran per Program",
            "unit": "Kelurahan",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "rule_id", "label": "Kode", "align": "left", "type": "badge"},
            {"key": "sektor", "label": "Sektor", "align": "left", "type": "badge"},
            {"key": "program", "label": "Program Intervensi", "align": "left"},
            {"key": "jumlah_kelurahan", "label": "Kelurahan Sasaran", "align": "right"},
            {"key": "prioritas_sasaran", "label": "Sasaran Prioritas Teratas", "align": "left"},
            {"key": "unit_koordinasi", "label": "Pihak Dikoordinasikan", "align": "left"},
        ],
        "tabel": p10_tabel,
        "detail_teknis": [
            {"label": "Ambang Pemicu Rule", "nilai": "skor_kebutuhan >= 0,50 (pada 10 indikator operasional)"},
            {"label": "Distribusi Sektor", "nilai": " · ".join(f"{k}: {v}" for k, v in sec_rec_counts.items())},
        ],
    }

    # =========================================================================
    # P11: Dasar Rekomendasi, Tingkat Kebutuhan, Tindakan & Koordinasi (KB)
    # =========================================================================
    level_order = ["SANGAT_MENONJOL", "MENONJOL", "PERLU_PERHATIAN"]
    level_counts = df_rek["tingkat_perhatian"].value_counts().to_dict() if not df_rek.empty else {}

    p11_sorted = sorted(
        rekom_rows,
        key=lambda r: (-float(r.get("skor_kebutuhan") or 0.0), int(r.get("peringkat_topsis") or 99)),
    )[:25]
    p11_tabel = [
        {
            "lokasi": str(r["nama_wilayah"]),
            "program": f"{r['rule_id']} • {r['rekomendasi_program']}",
            "tingkat_kebutuhan": str(r["tingkat_perhatian"]),
            "dasar_analisis": f"{r['alasan_rekomendasi']} (Skor {float(r['skor_kebutuhan']):.2f} >= 0,50)",
            "usulan_tindakan": str(r["usulan_tindakan"]),
            "koordinasi": str(r["unit_koordinasi_usulan"]),
        }
        for r in p11_sorted
    ]

    q11 = {
        "id": "P11",
        "nomor": 11,
        "pilar": "Prescriptive Analytics",
        "tab_label": "11. Dasar & Koordinasi",
        "judul": f"Dasar Rekomendasi, Tingkat Kebutuhan, Tindakan & Koordinasi ({resolved_year})",
        "pertanyaan": "Apa dasar rekomendasi, tingkat kebutuhan, usulan tindakan, dan pihak yang dapat dikoordinasikan?",
        "metode": "Knowledge Base dan Rule-Based Inference",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Setiap usulan dilengkapi dasar analisis indikator, tingkat kebutuhan ({level_counts.get('SANGAT_MENONJOL', 0)} Sangat Menonjol, "
            f"{level_counts.get('MENONJOL', 0)} Menonjol, {level_counts.get('PERLU_PERHATIAN', 0)} Perlu Perhatian), "
            f"usulan tindakan dari Knowledge Base, serta OPD/instansi yang dapat dikoordinasikan."
        ),
        "temuan_kunci": [
            f"{level_counts.get('SANGAT_MENONJOL', 0)} usulan berstatus SANGAT_MENONJOL (skor kebutuhan >= 2,00).",
            f"{level_counts.get('MENONJOL', 0)} usulan berstatus MENONJOL (skor 1,00–1,99) untuk prioritas tindak lanjut OPD.",
            "Setiap usulan berstatus 'Untuk Peninjauan' dan membutuhkan verifikasi data lapangan oleh instansi terkait.",
        ],
        "catatan": "Usulan tindakan dan daftar unit koordinasi diambil langsung dari Knowledge Base resmi model SITUAH.",
        "metrik_kartu": {
            "label": "Sangat Menonjol (>=2,0)",
            "value": f"{level_counts.get('SANGAT_MENONJOL', 0)} Usulan",
        },
        "chart": {
            "labels": ["Sangat Menonjol (>=2,0)", "Menonjol (1,0–1,99)", "Perlu Perhatian (0,5–0,99)"],
            "values": [int(level_counts.get(k, 0)) for k in level_order],
            "unitLabel": "Jumlah Rekomendasi Menurut Tingkat Kebutuhan",
            "unit": "Usulan",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "lokasi", "label": "Lokasi", "align": "left"},
            {"key": "program", "label": "Program Usulan", "align": "left"},
            {"key": "tingkat_kebutuhan", "label": "Tingkat Kebutuhan", "align": "left", "type": "badge"},
            {"key": "dasar_analisis", "label": "Dasar Analisis", "align": "left"},
            {"key": "usulan_tindakan", "label": "Usulan Tindak Lanjut", "align": "left"},
            {"key": "koordinasi", "label": "Pihak Dikoordinasikan", "align": "left"},
        ],
        "tabel": p11_tabel,
        "detail_teknis": [
            {"label": "Sumber Pengetahuan", "nilai": "PARAMETERS/knowledge_base.json (10 aturan R-P01 s.d. R-S03)"},
            {"label": "Status Validasi Default", "nilai": "Usulan untuk peninjauan instansi terkait"},
        ],
    }

    # =========================================================================
    # P12: Persebaran Geografis Kondisi, Kebutuhan & Prioritas (GIS Mapping)
    # =========================================================================
    p12_tabel = []
    for kec_name, grp in df_an.groupby("kecamatan"):
        grp_sorted = grp.sort_values("peringkat_topsis")
        top_kel = grp_sorted.iloc[0]
        c01_n = int((grp["kode_cluster"] == "C01").sum())
        c02_n = int((grp["kode_cluster"] == "C02").sum())
        top10_n = int((grp["peringkat_topsis"] <= 10).sum())
        dom_sec = grp["sektor_dominan"].value_counts().index[0]
        rec_sum = int(grp["jumlah_rekomendasi"].sum())

        p12_tabel.append({
            "kecamatan": kec_name,
            "jumlah_kelurahan": int(len(grp)),
            "sebaran_klaster": f"{c01_n} C01 / {c02_n} C02",
            "kelurahan_top10": top10_n,
            "rata_preferensi": round(float(grp["nilai_preferensi"].mean()), 4),
            "sektor_dominan": str(dom_sec),
            "total_rekomendasi": rec_sum,
            "kelurahan_prioritas": f"{top_kel['nama_wilayah']} (#{int(top_kel['peringkat_topsis'])})",
        })

    p12_tabel.sort(key=lambda r: (-r["rata_preferensi"], -r["kelurahan_top10"]))
    top_geo = p12_tabel[0] if p12_tabel else None

    q12 = {
        "id": "P12",
        "nomor": 12,
        "pilar": "Spatial Analytics",
        "tab_label": "12. Sebaran Geografis",
        "judul": f"Persebaran Kondisi, Kebutuhan & Prioritas Geografis ({resolved_year})",
        "pertanyaan": "Bagaimana persebaran kondisi, permasalahan, kebutuhan, dan prioritas penanganan wilayah secara geografis?",
        "metode": "GIS dan Thematic Mapping",
        "jenis": "Perhitungan",
        "ringkasan": (
            f"Pemetaan spasial 36 kelurahan ke dalam 7 kecamatan Kota Dumai tahun {resolved_year} menunjukkan "
            + (
                f"konsentrasi prioritas tertinggi berada di Kecamatan {top_geo['kecamatan']} "
                f"(rata-rata preferensi TOPSIS {top_geo['rata_preferensi']:.4f}, {top_geo['kelurahan_top10']} kelurahan Top-10, "
                f"dipimpin oleh {top_geo['kelurahan_prioritas']})."
                if top_geo else "variasi spasial kebutuhan antar-kecamatan."
            )
        ),
        "temuan_kunci": [
            f"Kecamatan prioritas tertinggi: {top_geo['kecamatan']} (preferensi rata-rata {top_geo['rata_preferensi']:.4f})." if top_geo else "-",
            f"Total {sum(r['kelurahan_top10'] for r in p12_tabel)} wilayah Top-10 tersebar pada kecamatan dengan tekanan multisektor terbesar.",
            "Visualisasi peta tematik interaktif tersedia pada Dashboard utama untuk mengeksplorasi detail tiap wilayah.",
        ],
        "catatan": "Agregasi spasial merangkum 36 kelurahan menjadi 7 kecamatan sesuai batas administratif GeoJSON Kota Dumai.",
        "metrik_kartu": {
            "label": "Kecamatan Prioritas #1",
            "value": top_geo["kecamatan"] if top_geo else "-",
        },
        "chart": {
            "labels": [r["kecamatan"] for r in p12_tabel],
            "values": [r["rata_preferensi"] for r in p12_tabel],
            "unitLabel": "Rata-rata Preferensi Prioritas TOPSIS per Kecamatan",
            "unit": "Preferensi",
            "units": None,
        },
        "kolom_tabel": [
            {"key": "kecamatan", "label": "Kecamatan", "align": "left"},
            {"key": "jumlah_kelurahan", "label": "Kelurahan", "align": "right"},
            {"key": "sebaran_klaster", "label": "Sebaran C01 / C02", "align": "left", "type": "badge"},
            {"key": "kelurahan_top10", "label": "Top-10 TOPSIS", "align": "right"},
            {"key": "rata_preferensi", "label": "Rata-rata Preferensi", "align": "right"},
            {"key": "sektor_dominan", "label": "Sektor Dominan", "align": "left", "type": "badge"},
            {"key": "total_rekomendasi", "label": "Total Rekom.", "align": "right"},
            {"key": "kelurahan_prioritas", "label": "Kelurahan Puncak", "align": "left"},
        ],
        "tabel": p12_tabel,
        "detail_teknis": [
            {"label": "Cakupan Spasial", "nilai": "7 Kecamatan · 36 Kelurahan Kota Dumai"},
            {"label": "Layer Peta", "nilai": "Penduduk, Kemiskinan, Klaster, Skor Kebutuhan Sektor, Prioritas TOPSIS & Rekomendasi"},
        ],
    }

    return [q1, q2, q3, q4, q5, q6, q7, q8, q9, q10, q11, q12]
