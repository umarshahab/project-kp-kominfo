from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from django.urls import resolve
from rest_framework.test import APIRequestFactory, force_authenticate

from analysis.views import analysis_overview
from dashboard import insight_views, views as dashboard_views
from prediction.ml_service import get_situah_engine
from prediction.views import prediction_cluster


def _sample_kelurahan_df():
    engine = get_situah_engine()
    rows = []
    for idx, (kode, nama) in enumerate(sorted(engine.master.items())):
        high_need = idx < 12
        rows.append({
            "tahun": 2026,
            "kode_wilayah": kode,
            "nama_wilayah": nama,
            "tingkat_wilayah": "KELURAHAN",
            "kode_kecamatan": kode[:6],
            "kecamatan_induk": f"KECAMATAN {kode[:6]}",
            "pendidikan__rasio_putus_tercatat_pct": 1.45 if high_need else 0.70,
            "pendidikan__rasio_anak_tidak_sekolah_pct": 7.20 if high_need else 3.20,
            "kesehatan__cakupan_balita_terlayani_pct": 68.0 if high_need else 94.0,
            "kesehatan__cakupan_anc6_pct": 70.0 if high_need else 93.0,
            "kesehatan__cakupan_jkn_aktif_pct": 74.0 if high_need else 90.0,
            "kesehatan__cakupan_imunisasi_dasar_lengkap_pct": 69.0 if high_need else 79.0,
            "ekonomi__pendapatan_indikator_rp": 1_750_000.0 if high_need else 2_650_000.0,
            "ekonomi__rasio_pengeluaran_pendapatan_pct": 89.5 if high_need else 74.5,
            "sosial__total_terlantar_per_1000_penduduk": 6.6 if high_need else 3.2,
            "sosial__cakupan_layanan_terlantar_pct": 48.0 if high_need else 85.0,
            "sosial__disabilitas_tercatat_per_1000_penduduk": 45.0 if high_need else 5.0,
            "sosial__pekerja_sosial_per_10000_penduduk": 0.7 if high_need else 6.0,
            "rasio_kemiskinan_tahun_sebelumnya_pct": None,
            "riwayat_valid": False,
        })
    return pd.DataFrame(rows)


def _sample_imunisasi_df():
    rows = [
        {
            "kode_wilayah": f"14720{i}",
            "nama_wilayah": f"KECAMATAN {i}",
            "tingkat_wilayah": "KECAMATAN",
            "imunisasi_laki_laki": 100 + i * 5,
            "imunisasi_perempuan": 95 + i * 4,
            "total_bayi_terimunisasi": 195 + i * 9,
        }
        for i in range(1, 8)
    ]
    rows.append({
        "kode_wilayah": "1472",
        "nama_wilayah": "KOTA DUMAI",
        "tingkat_wilayah": "KOTA",
        "imunisasi_laki_laki": 800,
        "imunisasi_perempuan": 760,
        "total_bayi_terimunisasi": 1560,
    })
    return pd.DataFrame(rows)


class InsightAndPerformanceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(is_authenticated=True, is_active=True)

    def tearDown(self):
        cache.clear()

    def _auth_get(self, path, params=None):
        request = self.factory.get(path, params or {})
        force_authenticate(request, user=self.user)
        return request

    def test_insights_url_resolves_once(self):
        match = resolve("/api/insights/")
        self.assertEqual(match.url_name, "get-insights")

        from config import urls as root_urls

        insight_patterns = [
            pattern for pattern in root_urls.urlpatterns
            if str(pattern.pattern) == "api/insights/"
        ]
        self.assertEqual(len(insight_patterns), 1)

    def test_get_insights_runs_single_query_and_uses_cache(self):
        df = _sample_kelurahan_df()
        df_imu = _sample_imunisasi_df()
        kelurahan_calls = 0

        def fake_query(sql):
            nonlocal kelurahan_calls
            if "FROM wilayah w" in sql and "bantuan_sosial" in sql:
                kelurahan_calls += 1
                return df.copy()
            if "FROM imunisasi" in sql:
                return df_imu.copy()
            return pd.DataFrame()

        mock_agg = {
            "total": 12,
            "baru": 4,
            "tersimpan": 3,
            "diterapkan": 4,
            "diabaikan": 1,
        }

        with (
            patch("prediction.data_adapter.execute_query", side_effect=fake_query),
            patch(
                "prediction.data_adapter.get_master_kelurahan_codes",
                return_value=df["kode_wilayah"].astype(str).tolist(),
            ),
            patch("prediction.situah_compat.get_available_analysis_years", return_value=[2026]),
            patch("dashboard.models.Recommendation.objects.aggregate", return_value=mock_agg),
            patch("dashboard.insight_views.get_regional_data", return_value=[]),
        ):
            resp1 = insight_views.get_insights(self._auth_get("/api/insights/"))
            self.assertEqual(resp1.status_code, 200)
            self.assertEqual(kelurahan_calls, 1)
            self.assertEqual(resp1.data["jumlah_kelurahan"], 36)
            self.assertEqual(len(resp1.data["daftar_kelurahan"]), 36)
            self.assertEqual(len(resp1.data["profil_cluster"]), 2)
            self.assertGreaterEqual(len(resp1.data["perbandingan_indikator"]), 5)
            self.assertIn("ringkasan_outlier", resp1.data)
            self.assertIn("ringkasan_sektoral", resp1.data)
            self.assertIn("kpis", resp1.data)
            self.assertIn("sorotanUtama", resp1.data)
            self.assertIn("sintesisKebijakan", resp1.data)
            self.assertIn("temuanSektor", resp1.data)
            self.assertEqual(resp1.data["ringkasan_sektoral"]["rekomendasi_db"]["total"], 12)

            # Warm cache hit must not hit DB again
            resp2 = insight_views.get_insights(self._auth_get("/api/insights/"))
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(kelurahan_calls, 1)
            self.assertEqual(resp2.data, resp1.data)

            # Category filter reads from cached base payload without extra DB query
            resp_filtered = insight_views.get_insights(
                self._auth_get("/api/insights/", {"kategori": "Sosial"})
            )
            self.assertEqual(resp_filtered.status_code, 200)
            self.assertEqual(kelurahan_calls, 1)
            self.assertTrue(
                all("Sosial" in item["kategori"] for item in resp_filtered.data["temuanSektor"])
            )

            # Explicit refresh runs 1 kelurahan DB query again
            resp3 = insight_views.get_insights(
                self._auth_get("/api/insights/", {"refresh": "1"})
            )
            self.assertEqual(resp3.status_code, 200)
            self.assertEqual(kelurahan_calls, 2)

    def test_get_insights_empty_data_returns_422(self):
        with patch(
            "prediction.data_adapter.execute_query",
            return_value=pd.DataFrame(),
        ):
            resp = insight_views.get_insights(self._auth_get("/api/insights/"))
            self.assertEqual(resp.status_code, 422)
            self.assertFalse(resp.data["success"])

    def test_analysis_overview_deduplicates_queries_and_caches(self):
        df_kel = _sample_kelurahan_df()
        df_imu = _sample_imunisasi_df()
        call_count = 0

        def fake_query(sql):
            nonlocal call_count
            call_count += 1
            if "FROM imunisasi" in sql:
                return df_imu.copy()
            return df_kel.copy()

        with (
            patch("prediction.data_adapter.execute_query", side_effect=fake_query),
            patch(
                "prediction.data_adapter.get_master_kelurahan_codes",
                return_value=df_kel["kode_wilayah"].astype(str).tolist(),
            ),
            patch("prediction.situah_compat.get_available_analysis_years", return_value=[2026]),
            patch("analysis.views.get_available_analysis_years", return_value=[2026]),
            patch("analysis.views.get_available_data_years", return_value=[2026]),
            patch("analysis.views.get_regional_data", return_value=[]),
        ):
            resp1 = analysis_overview(self._auth_get("/api/analysis/overview/"))
            self.assertEqual(resp1.status_code, 200)
            self.assertEqual(call_count, 2)
            self.assertIn("profil_cluster", resp1.data)
            self.assertIn("dua_belas_pertanyaan", resp1.data)
            self.assertNotIn("enam_pertanyaan", resp1.data)
            self.assertNotIn("lima_pertanyaan", resp1.data)
            self.assertEqual(len(resp1.data["dua_belas_pertanyaan"]), 12)
            self.assertEqual(
                [q["id"] for q in resp1.data["dua_belas_pertanyaan"]],
                [f"P{i}" for i in range(1, 13)],
            )
            self.assertEqual(
                [q["metode"] for q in resp1.data["dua_belas_pertanyaan"]],
                [
                    "Pearson dan Spearman",
                    "Regression, Residual Learning dan Mean Change Baseline",
                    "K-Means, Hierarchical Ward, StandardScaler dan PCA",
                    "Cluster Profiling",
                    "Z-Score dan Need Scoring",
                    "Indicator Profiling",
                    "Rule-Based Recommendation",
                    "Knowledge Base dan Rule-Based Inference",
                    "TOPSIS",
                    "TOPSIS Sensitivity Analysis",
                    "Analisis Temporal",
                    "GIS dan Thematic Mapping",
                ],
            )
            for q in resp1.data["dua_belas_pertanyaan"]:
                self.assertIn("pilar", q)
                self.assertIn("temuan_kunci", q)
                self.assertIn("detail_teknis", q)
                self.assertIn("chart", q)
                self.assertIn("kolom_tabel", q)
                self.assertIn("tabel", q)

            resp2 = analysis_overview(self._auth_get("/api/analysis/overview/"))
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(call_count, 2)

    def test_prediction_cluster_runs_single_query_and_caches(self):
        df_kel = _sample_kelurahan_df()
        call_count = 0

        def fake_query(_sql):
            nonlocal call_count
            call_count += 1
            return df_kel.copy()

        with (
            patch("prediction.data_adapter.execute_query", side_effect=fake_query),
            patch(
                "prediction.data_adapter.get_master_kelurahan_codes",
                return_value=df_kel["kode_wilayah"].astype(str).tolist(),
            ),
            patch("prediction.views.get_available_analysis_years", return_value=[2026]),
        ):
            resp1 = prediction_cluster(self._auth_get("/api/prediction/cluster/"))
            self.assertEqual(resp1.status_code, 200)
            self.assertEqual(call_count, 1)

            resp2 = prediction_cluster(self._auth_get("/api/prediction/cluster/"))
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(call_count, 1)

    def test_dashboard_regional_data_single_query_and_cached(self):
        sample_rows = [
            {
                "kode_wilayah": "147201",
                "nama_wilayah": "Dumai Barat",
                "penduduk": 50000,
                "laki_laki": 25500,
                "perempuan": 24500,
                "pbi_jk": 4000,
                "pkh": 1000,
                "sembako": 1500,
                "disabilitas": 120,
                "tenaga_kerja_total": 48000,
                "belum_bekerja": 20000,
                "bekerja": 24000,
                "rumah_sakit_umum": 1,
                "rumah_sakit_khusus": 0,
                "puskesmas_rawat_inap": 1,
                "puskesmas_non_rawat_inap": 1,
                "klinik_pratama": 3,
                "posyandu": 20,
                "total_bayi_terimunisasi": 350,
                "jumlah_sekolah": 18,
                "jumlah_sekolah_sd_smp": 15,
                "peserta_didik": 6200,
                "ruang_baik": 100,
                "ruang_rusak": 80,
            }
        ]
        with patch("dashboard.views.fetch_all", return_value=sample_rows) as mocked_fetch:
            import json
            resp1 = dashboard_views.dashboard_summary(
                self._auth_get("/api/dashboard/summary")
            )
            self.assertEqual(resp1.status_code, 200)
            summary_payload = json.loads(resp1.content)
            edu_kpi = next((k for k in summary_payload["kpi"] if k["id"] == "pendidikan"), None)
            self.assertIsNotNone(edu_kpi)
            self.assertEqual(edu_kpi["title"], "Pendidikan (SD–SMP–SMA)")
            self.assertIn("SD–SMP–SMA", edu_kpi["changeLabel"])
            self.assertEqual(mocked_fetch.call_count, 1)

            resp2 = dashboard_views.dashboard_top_insight(
                self._auth_get("/api/dashboard/top-insight")
            )
            self.assertEqual(resp2.status_code, 200)
            self.assertEqual(mocked_fetch.call_count, 1)

            resp_map = dashboard_views.dashboard_map(
                self._auth_get("/api/dashboard/map")
            )
            self.assertEqual(resp_map.status_code, 200)
            self.assertEqual(mocked_fetch.call_count, 1)

    def test_infrastruktur_recommendation_includes_damaged_schools_and_percent(self):
        from dashboard.models import Recommendation
        from dashboard.recommendation_views import generate_rekomendasi_p6_engine
        from dashboard.serializers import RecommendationSerializer

        df_pend = pd.DataFrame([
            {
                "kode_wilayah": "147201",
                "nama_kecamatan": "DUMAI BARAT",
                "jumlah_sekolah": 3,
                "ruang_kelas_baik": 12,
                "rusak_ringan": 2,
                "rusak_sedang": 2,
                "rusak_berat": 2,
                "total_ruang_rusak": 6,
                "total_ruang_kelas": 18,
                "daftar_sekolah": [
                    {
                        "npsn": "10400001",
                        "nama_sekolah": "SDN 01 DUMAI BARAT",
                        "jenjang": "SD",
                        "ruang_kelas_baik": 8,
                        "rusak_ringan": 0,
                        "rusak_sedang": 0,
                        "rusak_berat": 0,
                        "total_ruang_rusak": 0,
                    },
                    {
                        "npsn": "10400002",
                        "nama_sekolah": "SMPN 02 DUMAI BARAT",
                        "jenjang": "SMP",
                        "ruang_kelas_baik": 2,
                        "rusak_ringan": 1,
                        "rusak_sedang": 1,
                        "rusak_berat": 2,
                        "total_ruang_rusak": 4,
                    },
                    {
                        "npsn": "10400003",
                        "nama_sekolah": "SDN 03 DUMAI BARAT",
                        "jenjang": "SD",
                        "ruang_kelas_baik": 2,
                        "rusak_ringan": 1,
                        "rusak_sedang": 1,
                        "rusak_berat": 0,
                        "total_ruang_rusak": 2,
                    },
                ],
            },
            *[
                {
                    "kode_wilayah": f"14720{i}",
                    "nama_kecamatan": f"KECAMATAN {i}",
                    "jumlah_sekolah": 1,
                    "ruang_kelas_baik": 10,
                    "rusak_ringan": 0,
                    "rusak_sedang": 0,
                    "rusak_berat": 0,
                    "total_ruang_rusak": 0,
                    "total_ruang_kelas": 10,
                    "daftar_sekolah": [],
                }
                for i in range(2, 8)
            ],
        ])

        df_ind = _sample_kelurahan_df()
        with (
            patch("prediction.data_adapter.execute_query", return_value=df_ind.copy()),
            patch("dashboard.recommendation_views.get_data_pendidikan_sd", return_value=df_pend),
        ):
            daftar, _ = generate_rekomendasi_p6_engine()

        pend_with_schools = [d for d in daftar if d["kategori"] == "Pendidikan" and d["detail_sekolah"]]
        self.assertGreaterEqual(len(pend_with_schools), 1)
        item = pend_with_schools[0]
        self.assertEqual(len(item["detail_sekolah"]), 2)
        self.assertEqual(item["detail_sekolah"][0]["nama_sekolah"], "SMPN 02 DUMAI BARAT")
        self.assertAlmostEqual(item["detail_sekolah"][0]["persen_rusak"], 66.67, places=2)
        self.assertEqual(item["detail_sekolah"][1]["nama_sekolah"], "SDN 03 DUMAI BARAT")
        self.assertAlmostEqual(item["detail_sekolah"][1]["persen_rusak"], 50.0, places=2)

        serializer = RecommendationSerializer(
            Recommendation(
                judul=item["judul"],
                deskripsi=item["deskripsi"],
                prioritas=item["prioritas"],
                kategori=item["kategori"],
                sektor=item["sektor"],
                lokasi=item["lokasi"],
                dampak=item["dampak"],
                target_waktu=item["target_waktu"],
                opd=item["opd"],
                detail_sekolah=item["detail_sekolah"],
            )
        )
        self.assertEqual(len(serializer.data["detailSekolah"]), 2)
        self.assertEqual(
            serializer.data["detailSekolah"][0]["persen_rusak"],
            66.67,
        )

    def test_reports_activity_and_system_logs_urls_and_permissions(self):
        from dashboard.audit_views import activity_log_list, system_logs_view
        from dashboard.report_views import report_list_create

        self.assertEqual(resolve("/api/reports/").func, report_list_create)
        self.assertEqual(resolve("/api/activity-logs/").func, activity_log_list)
        self.assertEqual(resolve("/api/system-logs/").func, system_logs_view)

        non_admin_user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_superuser=False,
            groups=SimpleNamespace(filter=lambda **_kwargs: SimpleNamespace(exists=lambda: False)),
        )
        req = self.factory.get("/api/system-logs/")
        force_authenticate(req, user=non_admin_user)
        resp = system_logs_view(req)
        self.assertEqual(resp.status_code, 403)

    def test_security_hardening_permissions_headers_and_login_ratelimit(self):
        import json
        from django.http import HttpResponse
        from config.middleware import SecurityHeadersMiddleware
        from data_management.views import ImportWilayahCSVAPIView, WilayahListAPIView
        from authentication.views import login_view

        anon_req = self.factory.get("/api/wilayah/")
        self.assertIn(WilayahListAPIView.as_view()(anon_req).status_code, (401, 403))

        anon_import = self.factory.post("/api/import/wilayah/")
        self.assertIn(ImportWilayahCSVAPIView.as_view()(anon_import).status_code, (401, 403))

        middleware = SecurityHeadersMiddleware(lambda _req: HttpResponse("ok"))
        auth_resp = middleware(self.factory.get("/api/auth/me/"))
        self.assertEqual(auth_resp["X-Content-Type-Options"], "nosniff")
        self.assertIn("geolocation=()", auth_resp["Permissions-Policy"])
        self.assertIn("no-store", auth_resp["Cache-Control"])

        with patch("django.contrib.auth.models.User.objects.filter") as mock_filter:
            mock_filter.return_value.first.return_value = None
            for idx in range(10):
                req = self.factory.post(
                    "/api/auth/login/",
                    data=json.dumps({"email": "brute@dumai.go.id", "password": "wrong"}),
                    content_type="application/json",
                )
                req._dont_enforce_csrf_checks = True
                r = login_view(req)
                self.assertEqual(r.status_code, 401, f"Attempt {idx}")

            blocked_req = self.factory.post(
                "/api/auth/login/",
                data=json.dumps({"email": "brute@dumai.go.id", "password": "wrong"}),
                content_type="application/json",
            )
            blocked_req._dont_enforce_csrf_checks = True
            blocked = login_view(blocked_req)
            self.assertEqual(blocked.status_code, 429)

    def test_geo_kecamatan_returns_feature_collection(self):
        resp = dashboard_views.geo_kecamatan(self._auth_get("/api/geo/kecamatan"))
        self.assertEqual(resp.status_code, 200)
        payload = resp.json() if hasattr(resp, "json") else __import__("json").loads(resp.content)
        self.assertEqual(payload.get("type"), "FeatureCollection")
        self.assertEqual(len(payload.get("features", [])), 7)

    def test_p6_engine_recommendations_match_analysis_p6(self):
        from dashboard.recommendation_views import generate_rekomendasi_p6_engine

        df_kel = _sample_kelurahan_df()
        with (
            patch("prediction.data_adapter.execute_query", return_value=df_kel.copy()),
            patch("dashboard.recommendation_views.get_data_pendidikan_sd", return_value=pd.DataFrame()),
        ):
            daftar, jumlah_kelurahan = generate_rekomendasi_p6_engine()

        self.assertGreaterEqual(len(daftar), 1)
        self.assertGreaterEqual(jumlah_kelurahan, 1)
        self.assertTrue(all(d["source_key"].startswith("SITUAH:") for d in daftar))
        self.assertTrue(all(d["sumber_analisis"] == "SITUAH_RULE_ENGINE_TOPSIS" for d in daftar))


class MultiYearRecommendationSyncTests(TestCase):

    def setUp(self):
        cache.clear()
        self.factory = APIRequestFactory()
        self.user = SimpleNamespace(is_authenticated=True, is_active=True)

    def tearDown(self):
        cache.clear()

    def test_multi_year_recommendations_accumulate_filter_and_prune_deleted_year(self):
        from dashboard.models import Recommendation
        from dashboard.recommendation_views import (
            _prune_unready_recommendation_years,
            recommendation_list_create,
            simpan_rekomendasi,
        )

        rec_2026_keys = [
            f"SITUAH:2026-TEST-{i}" for i in range(1, 4)
        ]
        rec_2027_keys = [
            f"SITUAH:2027-TEST-{i}" for i in range(1, 4)
        ]
        Recommendation.objects.filter(
            source_key__in=[*rec_2026_keys, *rec_2027_keys]
        ).delete()

        try:
            simpan_rekomendasi(
                [
                    {
                        "source_key": k,
                        "judul": f"Program 2026 #{idx}",
                        "deskripsi": "Uji multi-tahun 2026",
                        "prioritas": "Tinggi",
                        "kategori": "Pendidikan",
                        "sektor": "Pendidikan",
                        "lokasi": "Bumi Ayu",
                        "target_waktu": "Tahun 2026 (Simulasi)",
                    }
                    for idx, k in enumerate(rec_2026_keys, start=1)
                ],
                prune_stale=True,
                tahun=2026,
            )

            # Simpan tahun 2027 dengan prune_stale=True tidak boleh menghapus data tahun 2026
            simpan_rekomendasi(
                [
                    {
                        "source_key": k,
                        "judul": f"Program 2027 #{idx}",
                        "deskripsi": "Uji multi-tahun 2027",
                        "prioritas": "Sedang",
                        "kategori": "Sosial",
                        "sektor": "Sosial",
                        "lokasi": "Bumi Ayu",
                        "target_waktu": "Tahun 2027 (Simulasi)",
                    }
                    for idx, k in enumerate(rec_2027_keys, start=1)
                ],
                prune_stale=True,
                tahun=2027,
            )

            self.assertEqual(
                Recommendation.objects.filter(source_key__in=rec_2026_keys).count(),
                3,
            )
            self.assertEqual(
                Recommendation.objects.filter(source_key__in=rec_2027_keys).count(),
                3,
            )

            cache.clear()
            req_all = self.factory.get("/api/recommendations/?q=Program 202")
            force_authenticate(req_all, user=self.user)
            resp_all = recommendation_list_create(req_all)
            self.assertEqual(resp_all.status_code, 200)
            self.assertEqual(resp_all.data["summary"]["total"], 6)
            self.assertIn(2027, resp_all.data["available_years"])
            self.assertIn(2026, resp_all.data["available_years"])

            req_2027 = self.factory.get("/api/recommendations/?q=Program 202&tahun=2027")
            force_authenticate(req_2027, user=self.user)
            resp_2027 = recommendation_list_create(req_2027)
            self.assertEqual(resp_2027.status_code, 200)
            self.assertEqual(resp_2027.data["summary"]["total"], 3)

            # Jika 2027 tidak lagi tersedia, hanya rekomendasi 2027 yang dipangkas sementara 2026 tetap ada
            with patch(
                "dashboard.recommendation_views.get_available_analysis_years",
                return_value=[2026],
            ):
                deleted = _prune_unready_recommendation_years()
            self.assertGreaterEqual(deleted, 3)
            self.assertEqual(
                Recommendation.objects.filter(source_key__in=rec_2027_keys).count(),
                0,
            )
            self.assertEqual(
                Recommendation.objects.filter(source_key__in=rec_2026_keys).count(),
                3,
            )
        finally:
            Recommendation.objects.filter(
                source_key__in=[*rec_2026_keys, *rec_2027_keys]
            ).delete()

    def test_recommendation_generate_syncs_all_ready_database_years(self):
        from dashboard.recommendation_views import recommendation_generate

        req = self.factory.post("/api/recommendations/generate/", {}, format="json")
        force_authenticate(req, user=self.user)

        def fake_gen(tahun=None, skenario_bobot="BOBOT_SETARA"):
            counts = {2023: 133, 2024: 112, 2025: 120, 2026: 109, 2027: 109}
            jml = counts.get(tahun, 0)
            return {
                "success": True,
                "jumlah_temuan_outlier": 36,
                "jumlah_rekomendasi": jml,
                "jumlah_rekomendasi_pendidikan": 1,
                "jumlah_rekomendasi_kesehatan": 1,
                "jumlah_rekomendasi_kemiskinan": 1,
                "jumlah_rekomendasi_sosial": 1,
                "dibuat": jml,
                "diperbarui": 0,
                "kesalahan": [],
            }

        with (
            patch(
                "dashboard.recommendation_views.get_available_analysis_years",
                return_value=[2023, 2024, 2025, 2026, 2027],
            ),
            patch(
                "dashboard.recommendation_views.jalankan_generator_rekomendasi",
                side_effect=fake_gen,
            ) as mock_gen,
            patch("dashboard.recommendation_views.record_activity"),
        ):
            resp = recommendation_generate(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["tahun_diproses"], [2023, 2024, 2025, 2026, 2027])
        self.assertEqual(resp.data["jumlah_rekomendasi"], 583)
        self.assertEqual([c.kwargs["tahun"] for c in mock_gen.call_args_list], [2023, 2024, 2025, 2026, 2027])
