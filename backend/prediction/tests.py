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

        with patch(
            "prediction.v1_views.get_available_analysis_years",
            return_value=[2023, 2024, 2025, 2026],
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
        with (
            patch(
                "prediction.v1_views.get_available_analysis_years",
                return_value=[2023, 2024, 2025, 2026],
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
