from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from django.core.cache import cache
from django.test import SimpleTestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory, force_authenticate

from prediction.data_adapter import FITUR_12_SITUAH
from prediction.ml_service import get_situah_engine, run_situah_analysis
from prediction.v1_views import (
    v1_analysis_tahunan,
    v1_analysis_wilayah,
    v1_health,
    v1_metadata,
    v1_predict,
    v1_wilayah,
)


def _sample_situah_indikator_df(tahun=2026):
    engine = get_situah_engine()
    rows = []
    for idx, (kode, nama) in enumerate(sorted(engine.master.items())):
        high_need = idx < 12
        row = {
            "tahun": tahun,
            "kode_wilayah": kode,
            "nama_wilayah": nama,
            "tingkat_wilayah": "KELURAHAN",
            "kode_kecamatan": kode[:6],
            "kecamatan_induk": f"KECAMATAN {kode[:6]}",
            "pendidikan__rasio_putus_tercatat_pct": 1.85 if high_need else 0.15,
            "pendidikan__rasio_anak_tidak_sekolah_pct": 5.4 if high_need else 0.75,
            "kesehatan__cakupan_balita_terlayani_pct": 61.5 if high_need else 93.0,
            "kesehatan__cakupan_anc6_pct": 58.0 if high_need else 91.5,
            "kesehatan__cakupan_jkn_aktif_pct": 54.0 if high_need else 89.0,
            "kesehatan__cakupan_imunisasi_dasar_lengkap_pct": 63.0 if high_need else 95.0,
            "ekonomi__pendapatan_indikator_rp": 2_450_000.0 if high_need else 4_850_000.0,
            "ekonomi__rasio_pengeluaran_pendapatan_pct": 88.5 if high_need else 62.0,
            "sosial__total_terlantar_per_1000_penduduk": 9.4 if high_need else 1.2,
            "sosial__cakupan_layanan_terlantar_pct": 42.0 if high_need else 86.0,
            "sosial__disabilitas_tercatat_per_1000_penduduk": 11.2 if high_need else 2.1,
            "sosial__pekerja_sosial_per_10000_penduduk": 1.1 if high_need else 4.8,
        }
        if tahun == 2025:
            row["rasio_kemiskinan_tahun_sebelumnya_pct"] = 17.5 if high_need else 4.4
            row["riwayat_valid"] = True
        else:
            row["rasio_kemiskinan_tahun_sebelumnya_pct"] = None
            row["riwayat_valid"] = False
        rows.append(row)
    return pd.DataFrame(rows)


class SituahEngineIntegrationTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(
            is_authenticated=True,
            username="tester",
            role="admin",
        )

    def test_v1_url_routing_resolves(self):
        self.assertEqual(resolve("/health").func, v1_health)
        self.assertEqual(resolve("/api/v1/health").func, v1_health)
        self.assertEqual(resolve("/api/v1/metadata").func, v1_metadata)
        self.assertEqual(resolve("/api/v1/wilayah").func, v1_wilayah)
        self.assertEqual(resolve("/api/v1/analysis/2026").func, v1_analysis_tahunan)
        self.assertEqual(
            resolve("/api/v1/analysis/2026/wilayah/1472071005").func,
            v1_analysis_wilayah,
        )
        self.assertEqual(resolve("/api/v1/predict").func, v1_predict)

    def test_situah_engine_loads_and_matches_manifest_features(self):
        engine = get_situah_engine()
        self.assertEqual(len(engine.fitur), 12)
        self.assertEqual(engine.fitur, FITUR_12_SITUAH)
        self.assertEqual(len(engine.master), 36)
        self.assertIn("BOBOT_SETARA", engine.topsis["bobot_skenario"])

    def test_v1_health_and_metadata_and_wilayah(self):
        req_health = self.factory.get("/health")
        res_health = v1_health(req_health)
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.data["nama_sistem"], "SITUAH")
        self.assertEqual(res_health.data["model_utama"], 5)
        self.assertEqual(res_health.data["jumlah_fitur"], 12)
        self.assertEqual(res_health.data["jumlah_kelurahan"], 36)

        master_codes = sorted(get_situah_engine().master.keys())
        with (
            patch(
                "prediction.v1_views.get_available_analysis_years",
                return_value=[2023, 2024, 2025, 2026],
            ),
            patch(
                "prediction.v1_views.get_available_data_years",
                return_value=[2023, 2024, 2025, 2026],
            ),
            patch(
                "prediction.data_adapter.get_master_kelurahan_codes",
                return_value=master_codes,
            ),
        ):
            req_meta = self.factory.get("/api/v1/metadata")
            force_authenticate(req_meta, user=self.user)
            res_meta = v1_metadata(req_meta)
            self.assertEqual(res_meta.status_code, 200)
            self.assertEqual(res_meta.data["versi_deployment"], "1.1.0")
            self.assertEqual(res_meta.data["tahun_tersedia"], [2023, 2024, 2025, 2026])
            self.assertEqual(res_meta.data["estimasi_tersedia_tahun"], [2025])

        req_wilayah = self.factory.get("/api/v1/wilayah")
        force_authenticate(req_wilayah, user=self.user)
        res_wilayah = v1_wilayah(req_wilayah)
        self.assertEqual(res_wilayah.status_code, 200)
        self.assertEqual(res_wilayah.data["jumlah_wilayah"], 36)
        self.assertEqual(len(res_wilayah.data["data"]), 36)

    def test_run_situah_analysis_2026_and_2025_estimation_contract(self):
        df_2026 = _sample_situah_indikator_df(2026)
        master_codes = sorted(get_situah_engine().master.keys())
        with patch(
            "prediction.data_adapter.get_master_kelurahan_codes",
            return_value=master_codes,
        ):
            out_2026 = run_situah_analysis(tahun=2026, df_indikator=df_2026, force_refresh=True)
        self.assertEqual(out_2026["metadata"]["jumlah_kelurahan"], 36)
        self.assertEqual(len(out_2026["analisis"]), 36)
        self.assertTrue(
            all(
                row["status_estimasi"] == "ESTIMASI_TIDAK_DIHASILKAN"
                and row["estimasi_kemiskinan_pct"] is None
                for row in out_2026["analisis"]
            )
        )

        df_2025 = _sample_situah_indikator_df(2025)
        with patch(
            "prediction.data_adapter.get_master_kelurahan_codes",
            return_value=master_codes,
        ):
            out_2025 = run_situah_analysis(tahun=2025, df_indikator=df_2025, force_refresh=True)
        self.assertTrue(
            all(
                row["status_estimasi"] == "ESTIMASI_EVALUASI_SIMULASI"
                and row["estimasi_kemiskinan_pct"] is not None
                for row in out_2025["analisis"]
            )
        )

    def test_v1_analysis_tahunan_and_wilayah_views(self):
        df_2026 = _sample_situah_indikator_df(2026)
        master_codes = sorted(get_situah_engine().master.keys())
        with (
            patch(
                "prediction.v1_views.get_available_analysis_years",
                return_value=[2023, 2024, 2025, 2026],
            ),
            patch(
                "prediction.data_adapter.get_master_kelurahan_codes",
                return_value=master_codes,
            ),
            patch(
                "prediction.data_adapter.get_data_indikator_kelurahan",
                return_value=df_2026,
            ),
        ):
            req = self.factory.get("/api/v1/analysis/2026?refresh=1")
            force_authenticate(req, user=self.user)
            res = v1_analysis_tahunan(req, tahun=2026)
            self.assertEqual(res.status_code, 200)
            self.assertEqual(len(res.data["analisis"]), 36)
            self.assertEqual(
                len(res.data["rekomendasi"]),
                res.data["metadata"]["jumlah_rekomendasi"],
            )
            self.assertGreater(len(res.data["rekomendasi"]), 0)

            req_bad_year = self.factory.get("/api/v1/analysis/2020")
            force_authenticate(req_bad_year, user=self.user)
            res_bad_year = v1_analysis_tahunan(req_bad_year, tahun=2020)
            self.assertEqual(res_bad_year.status_code, 404)

            req_bad_skenario = self.factory.get("/api/v1/analysis/2026?skenario_bobot=INVALID")
            force_authenticate(req_bad_skenario, user=self.user)
            res_bad_skenario = v1_analysis_tahunan(req_bad_skenario, tahun=2026)
            self.assertEqual(res_bad_skenario.status_code, 422)

            req_wil = self.factory.get("/api/v1/analysis/2026/wilayah/1472071005")
            force_authenticate(req_wil, user=self.user)
            res_wil = v1_analysis_wilayah(req_wil, tahun=2026, kode="1472071005")
            self.assertEqual(res_wil.status_code, 200)
            self.assertEqual(res_wil.data["kode_wilayah"], "1472071005")
            self.assertEqual(len(res_wil.data["analisis"]), 1)

            req_wil_404 = self.factory.get("/api/v1/analysis/2026/wilayah/9999999999")
            force_authenticate(req_wil_404, user=self.user)
            res_wil_404 = v1_analysis_wilayah(req_wil_404, tahun=2026, kode="9999999999")
            self.assertEqual(res_wil_404.status_code, 404)

    def test_v1_predict_valid_and_validation_errors(self):
        df_2026 = _sample_situah_indikator_df(2026)
        payload_rows = df_2026[["tahun", "kode_wilayah", "nama_wilayah", *FITUR_12_SITUAH]].to_dict(
            orient="records"
        )

        req_unvalidated = self.factory.post(
            "/api/v1/predict",
            {"input_tervalidasi": False, "data": payload_rows},
            format="json",
        )
        force_authenticate(req_unvalidated, user=self.user)
        res_unvalidated = v1_predict(req_unvalidated)
        self.assertEqual(res_unvalidated.status_code, 422)

        req_short = self.factory.post(
            "/api/v1/predict",
            {"input_tervalidasi": True, "data": payload_rows[:5]},
            format="json",
        )
        force_authenticate(req_short, user=self.user)
        res_short = v1_predict(req_short)
        self.assertEqual(res_short.status_code, 422)

        req_ok = self.factory.post(
            "/api/v1/predict",
            {"input_tervalidasi": True, "skenario_bobot": "BOBOT_SETARA", "data": payload_rows},
            format="json",
        )
        force_authenticate(req_ok, user=self.user)
        res_ok = v1_predict(req_ok)
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(len(res_ok.data["analisis"]), 36)
        self.assertEqual(len(res_ok.data["ranking_skenario"]), 180)


class DataAdapterDynamicYearsAndValidationTests(SimpleTestCase):
    """Menguji seluruh 16 skenario deteksi tahun dinamis, validasi 12 indikator, dan regresi 2023–2026."""

    def setUp(self):
        cache.clear()
        self.engine = get_situah_engine()
        self.master_codes = sorted(self.engine.master.keys())

    def _valid_df(self, tahun=2027, with_target=True):
        df = _sample_situah_indikator_df(tahun)
        if with_target:
            df["rasio_kemiskinan_aktual_pct"] = [10.5 if i < 12 else 6.2 for i in range(len(df))]
            df["target_ditahan"] = False
        else:
            df["rasio_kemiskinan_aktual_pct"] = None
            df["target_ditahan"] = False
        return df

    def test_01_empty_database_returns_empty_years_and_none_latest(self):
        from prediction.data_adapter import (
            get_available_analysis_years,
            get_available_data_years,
            get_latest_analysis_year,
            validate_indicator_dataset,
        )

        with patch("prediction.data_adapter.execute_query", return_value=pd.DataFrame({"tahun": []})):
            self.assertEqual(get_available_data_years(), [])
            self.assertEqual(get_available_analysis_years(), [])
            self.assertIsNone(get_latest_analysis_year())

        empty_res = validate_indicator_dataset(pd.DataFrame(), tahun=2027, expected_codes=self.master_codes)
        self.assertEqual(empty_res["status"], "NO_DATA")
        self.assertFalse(empty_res["feature_ready"])
        self.assertFalse(empty_res["target_ready"])

    def test_02_partial_gender_only_2027_detected_as_data_year_not_analysis_ready(self):
        from prediction import data_adapter

        partial_df = self._valid_df(2027, with_target=False)
        for col in FITUR_12_SITUAH:
            partial_df[col] = None

        with patch(
            "prediction.data_adapter.execute_query",
            return_value=pd.DataFrame({"tahun": [2026, 2027]}),
        ):
            self.assertEqual(data_adapter.get_available_data_years(), [2026, 2027])

        with (
            patch("prediction.data_adapter.get_available_data_years", return_value=[2026, 2027]),
            patch("prediction.data_adapter.get_master_kelurahan_codes", return_value=self.master_codes),
            patch(
                "prediction.data_adapter.get_data_indikator_kelurahan",
                side_effect=lambda tahun=None: self._valid_df(2026) if tahun == 2026 else partial_df,
            ),
        ):
            self.assertEqual(data_adapter.get_available_analysis_years(), [2026])

    def test_03_complete_2027_automatically_ready_and_latest(self):
        from prediction.data_adapter import (
            get_available_analysis_years,
            get_latest_analysis_year,
        )

        with (
            patch("prediction.data_adapter.get_available_data_years", return_value=[2025, 2026, 2027]),
            patch("prediction.data_adapter.get_master_kelurahan_codes", return_value=self.master_codes),
            patch(
                "prediction.data_adapter.get_data_indikator_kelurahan",
                side_effect=lambda tahun=None: self._valid_df(tahun),
            ),
        ):
            self.assertEqual(get_available_analysis_years(), [2025, 2026, 2027])
            self.assertEqual(get_latest_analysis_year(), 2027)

    def test_04_missing_indicator_column_fails_validation(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027).drop(columns=["kesehatan__cakupan_anc6_pct"])
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INCOMPLETE")
        self.assertIn("kesehatan__cakupan_anc6_pct", res["missing_indicators"])

    def test_05_null_indicator_fails_while_valid_zero_passes(self):
        from prediction.data_adapter import validate_indicator_dataset

        # Valid zero value must pass
        df_zero = self._valid_df(2027)
        df_zero.loc[0, "sosial__pekerja_sosial_per_10000_penduduk"] = 0.0
        res_zero = validate_indicator_dataset(df_zero, tahun=2027, expected_codes=self.master_codes)
        self.assertTrue(res_zero["feature_ready"])

        # Explicit None/NULL must fail
        df_null = self._valid_df(2027)
        df_null.loc[0, "kesehatan__cakupan_jkn_aktif_pct"] = None
        res_null = validate_indicator_dataset(df_null, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res_null["feature_ready"])
        self.assertIn("kesehatan__cakupan_jkn_aktif_pct", res_null["null_summary"])

    def test_06_nan_indicator_fails_validation(self):
        import numpy as np
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027)
        df.loc[3, "ekonomi__pendapatan_indikator_rp"] = np.nan
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertIn("ekonomi__pendapatan_indikator_rp", res["missing_indicators"])

    def test_07_infinity_indicator_fails_as_invalid(self):
        import numpy as np
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027)
        df.loc[2, "ekonomi__rasio_pengeluaran_pendapatan_pct"] = np.inf
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INVALID")
        self.assertIn("ekonomi__rasio_pengeluaran_pendapatan_pct", res["invalid_indicators"])

    def test_08_only_35_kelurahan_fails_validation(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027).iloc[:35].copy()
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INCOMPLETE")
        self.assertEqual(len(res["missing_kelurahan"]), 1)

    def test_09_36_rows_with_duplicate_code_fails_as_invalid(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027).copy()
        df.loc[35, "kode_wilayah"] = df.loc[0, "kode_wilayah"]
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INVALID")
        self.assertEqual(res["duplicate_kelurahan"], [df.loc[0, "kode_wilayah"]])

    def test_10_unknown_kelurahan_code_not_in_master_fails(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027).copy()
        df.loc[0, "kode_wilayah"] = "9999999999"
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INVALID")
        self.assertEqual(res["unexpected_kelurahan"], ["9999999999"])
        self.assertEqual(len(res["missing_kelurahan"]), 1)

    def test_11_mixed_years_2026_and_2027_fails_validation(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027).copy()
        df.loc[0, "tahun"] = 2026
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res["feature_ready"])
        self.assertEqual(res["status"], "INVALID")

    def test_12_indicator_range_rules_respect_units_and_reject_invalid(self):
        from prediction.data_adapter import validate_indicator_dataset

        # Realistic >100 units (rupiah and disabilitas/1000 = 205.34) MUST pass
        df_ok = self._valid_df(2027)
        df_ok.loc[0, "sosial__disabilitas_tercatat_per_1000_penduduk"] = 205.34
        df_ok.loc[0, "ekonomi__pendapatan_indikator_rp"] = 2750000.0
        res_ok = validate_indicator_dataset(df_ok, tahun=2027, expected_codes=self.master_codes)
        self.assertTrue(res_ok["feature_ready"])

        # Coverage > 100% or negative value MUST fail
        df_bad = self._valid_df(2027)
        df_bad.loc[0, "kesehatan__cakupan_anc6_pct"] = 142.0
        df_bad.loc[1, "ekonomi__pendapatan_indikator_rp"] = -500.0
        res_bad = validate_indicator_dataset(df_bad, tahun=2027, expected_codes=self.master_codes)
        self.assertFalse(res_bad["feature_ready"])
        self.assertEqual(res_bad["status"], "INVALID")
        self.assertIn("kesehatan__cakupan_anc6_pct", res_bad["out_of_range_summary"])
        self.assertIn("ekonomi__pendapatan_indikator_rp", res_bad["out_of_range_summary"])

    def test_13_missing_target_still_allows_feature_inference(self):
        from prediction.data_adapter import validate_indicator_dataset

        df_no_target = self._valid_df(2027, with_target=False)
        res = validate_indicator_dataset(df_no_target, tahun=2027, expected_codes=self.master_codes)
        self.assertTrue(res["feature_ready"])
        self.assertFalse(res["target_ready"])
        self.assertEqual(res["status"], "TARGET_INCOMPLETE")

        with patch("prediction.data_adapter.get_master_kelurahan_codes", return_value=self.master_codes):
            out = run_situah_analysis(tahun=2027, df_indikator=df_no_target, force_refresh=True)
        self.assertEqual(len(out["analisis"]), 36)
        self.assertFalse(out["metadata"]["target_ready"])

    def test_14_valid_target_sets_target_ready_and_status_ready(self):
        from prediction.data_adapter import validate_indicator_dataset

        df = self._valid_df(2027, with_target=True)
        res = validate_indicator_dataset(df, tahun=2027, expected_codes=self.master_codes)
        self.assertTrue(res["feature_ready"])
        self.assertTrue(res["target_ready"])
        self.assertEqual(res["status"], "READY")

    def test_15_year_2028_auto_detected_and_analyzable(self):
        from prediction.data_adapter import (
            get_available_analysis_years,
            get_latest_analysis_year,
        )

        df_2028 = self._valid_df(2028, with_target=True)
        with (
            patch("prediction.data_adapter.get_available_data_years", return_value=[2026, 2027, 2028]),
            patch("prediction.data_adapter.get_master_kelurahan_codes", return_value=self.master_codes),
            patch(
                "prediction.data_adapter.get_data_indikator_kelurahan",
                side_effect=lambda tahun=None: self._valid_df(tahun) if tahun != 2028 else df_2028,
            ),
        ):
            self.assertEqual(get_available_analysis_years(), [2026, 2027, 2028])
            self.assertEqual(get_latest_analysis_year(), 2028)

            out_2028 = run_situah_analysis(tahun=2028, df_indikator=df_2028, force_refresh=True)
            self.assertEqual(out_2028["metadata"]["tahun"], 2028)
            self.assertEqual(len(out_2028["analisis"]), 36)

    def test_16_database_connection_error_propagates_not_masked_as_empty(self):
        from django.db import OperationalError
        from prediction.data_adapter import execute_query, get_available_data_years

        with patch("prediction.data_adapter.connection") as mock_conn:
            mock_conn.cursor.side_effect = OperationalError("DB unreachable")
            with self.assertRaises(OperationalError):
                get_available_data_years()

        # Transient Supavisor pooler timeout retries once cleanly
        mock_cursor = type(
            "FakeCursor",
            (),
            {
                "description": [("tahun",)],
                "execute": lambda self, sql, params=None: None,
                "fetchall": lambda self: [(2026,)],
                "__enter__": lambda self: self,
                "__exit__": lambda self, *args: False,
            },
        )()
        mock_cm_err = type(
            "FailCM",
            (),
            {
                "__enter__": lambda self: (_ for _ in ()).throw(
                    OperationalError("Failed to connect to database: {:error, :timeout}")
                ),
                "__exit__": lambda self, *args: False,
            },
        )()
        with (
            patch("prediction.data_adapter.connection") as mock_conn,
            patch("prediction.data_adapter.time.sleep") as mock_sleep,
        ):
            mock_conn.cursor.side_effect = [mock_cm_err, mock_cursor]
            df_retry = execute_query("SELECT 2026 AS tahun")
        self.assertEqual(df_retry["tahun"].tolist(), [2026])
        mock_sleep.assert_called_once()

class Regression2023To2026Tests(SimpleTestCase):
    def test_historical_2023_to_2026_regression_and_target_hold_contract(self):
        from prediction.data_adapter import (
            get_available_analysis_years,
            get_held_poverty_target_years,
            validate_indicator_dataset,
        )

        master_codes = sorted(get_situah_engine().master.keys())
        self.assertIn(2026, get_held_poverty_target_years())

        def fake_hist(tahun=None):
            df = _sample_situah_indikator_df(tahun)
            if tahun < 2026:
                df["rasio_kemiskinan_aktual_pct"] = [11.2 if i < 12 else 5.8 for i in range(len(df))]
                df["target_ditahan"] = False
            else:
                df["rasio_kemiskinan_aktual_pct"] = None
                df["target_ditahan"] = True
            return df

        with (
            patch("prediction.data_adapter.get_available_data_years", return_value=[2023, 2024, 2025, 2026]),
            patch("prediction.data_adapter.get_master_kelurahan_codes", return_value=master_codes),
            patch("prediction.data_adapter.get_data_indikator_kelurahan", side_effect=fake_hist),
        ):
            ready = get_available_analysis_years()
            self.assertEqual(ready, [2023, 2024, 2025, 2026])
            for yr in (2023, 2024, 2025, 2026):
                r_yr = validate_indicator_dataset(fake_hist(yr), tahun=yr, expected_codes=master_codes)
                self.assertTrue(r_yr["feature_ready"])
                self.assertEqual(r_yr["actual_kelurahan"], 36)
                if yr < 2026:
                    self.assertTrue(r_yr["target_ready"])
                    self.assertEqual(r_yr["status"], "READY")
                else:
                    self.assertTrue(r_yr["target_ditahan"])
                    self.assertFalse(r_yr["target_ready"])
                    self.assertEqual(r_yr["status"], "TARGET_INCOMPLETE")

            out_26 = run_situah_analysis(tahun=2026, df_indikator=fake_hist(2026), force_refresh=True)
            self.assertEqual(len(out_26["analisis"]), 36)
            self.assertEqual(len(out_26["rekomendasi"]) > 0, True)
