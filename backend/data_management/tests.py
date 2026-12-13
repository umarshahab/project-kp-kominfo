from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase
from rest_framework.test import APIRequestFactory, force_authenticate

from . import dataset_views


class DatasetProcessingPipelineTests(SimpleTestCase):
    def setUp(self):
        self.factory = APIRequestFactory()
        self.admin_user = SimpleNamespace(
            is_authenticated=True,
            is_active=True,
            is_superuser=True,
            first_name="Admin",
            username="admin",
        )

    def _auth_post(self, path, data, format_type="json"):
        req = self.factory.post(path, data, format=format_type)
        force_authenticate(req, user=self.admin_user)
        return req

    def _auth_get(self, path):
        req = self.factory.get(path)
        force_authenticate(req, user=self.admin_user)
        return req

    def test_manual_input_validates_upserts_and_syncs_pipeline(self):
        req = self._auth_post(
            "/api/datasets/manual/",
            {
                "dataset": "bantuan_sosial",
                "data": {
                    "kode_wilayah": "1472011006",
                    "jumlah_pbi_jk": "4300",
                    "jumlah_bansos_pkh": "350",
                    "jumlah_bansos_sembako": "610",
                },
            },
        )

        mock_upload = SimpleNamespace(
            id=10,
            name="Input Manual - Bantuan Sosial (1472011006)",
            file_type="manual",
            size_label="1 baris",
            category="Sosial",
            dataset_key="bantuan_sosial",
            uploader="Admin",
            status="success",
            progress=100,
            rows_count=1,
            created_at=None,
        )

        with (
            patch(
                "data_management.dataset_views.Wilayah.objects.values_list",
                return_value=["1472011006"],
            ),
            patch("data_management.dataset_views._upsert_rows_into_db", return_value=1) as mock_upsert,
            patch(
                "data_management.dataset_views._sync_downstream_pipeline",
                return_value={"success": True, "jumlah_rekomendasi": 24, "dibuat": 1, "diperbarui": 23},
            ) as mock_sync,
            patch(
                "data_management.dataset_views.DatasetUpload.objects.create",
                return_value=mock_upload,
            ),
        ):
            resp = dataset_views.DatasetManualInputAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.data["success"])
        self.assertEqual(resp.data["rows_saved"], 1)
        self.assertEqual(resp.data["recommendations"]["jumlah_rekomendasi"], 24)
        mock_upsert.assert_called_once()
        mock_sync.assert_called_once()

    def test_manual_input_rejects_unknown_kode_wilayah(self):
        req = self._auth_post(
            "/api/datasets/manual/",
            {
                "dataset": "bantuan_sosial",
                "data": {
                    "kode_wilayah": "9999999999",
                    "jumlah_pbi_jk": 100,
                },
            },
        )
        with patch(
            "data_management.dataset_views.Wilayah.objects.values_list",
            return_value=["1472011006"],
        ):
            resp = dataset_views.DatasetManualInputAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 400)
        self.assertIn("kode_wilayah", resp.data["detail"])

    def test_csv_upload_parses_schema_and_processes_to_db(self):
        csv_bytes = (
            "kode_wilayah,jumlah_pbi_jk,jumlah_bansos_pkh,jumlah_bansos_sembako\n"
            "1472011006,4310,355,612\n"
            "0000000000,10,10,10\n"
        ).encode("utf-8")

        uploaded = SimpleUploadedFile("bansos_update.csv", csv_bytes, content_type="text/csv")
        req_upload = self.factory.post(
            "/api/datasets/upload",
            {"file": uploaded, "category": "Sosial", "dataset": "bantuan_sosial"},
            format="multipart",
        )
        force_authenticate(req_upload, user=self.admin_user)

        created_holder = {}

        def fake_create(**kwargs):
            obj = SimpleNamespace(id=77, created_at=None, save=MagicMock(), **kwargs)
            created_holder["obj"] = obj
            return obj

        with (
            patch(
                "data_management.dataset_views.Wilayah.objects.values_list",
                return_value=["1472011006"],
            ),
            patch("data_management.dataset_views.DatasetUpload.objects.create", side_effect=fake_create),
        ):
            resp_upload = dataset_views.DatasetUploadAPIView.as_view()(req_upload)

        self.assertEqual(resp_upload.status_code, 201)
        self.assertEqual(resp_upload.data["rows"], 1)
        self.assertEqual(resp_upload.data["status"], "ready")
        report = created_holder["obj"].match_report_json
        self.assertEqual(report["validRows"], 1)
        self.assertEqual(report["rejectedRows"], 1)

        req_process = self._auth_post("/api/datasets/77/process", {})
        with (
            patch("data_management.dataset_views.DatasetUpload.objects.get", return_value=created_holder["obj"]),
            patch("data_management.dataset_views._upsert_rows_into_db", return_value=1) as mock_upsert,
            patch("data_management.dataset_views.Category.objects.filter") as mock_cat_filter,
            patch("data_management.dataset_views.DatasetUpload.objects.filter") as mock_upload_filter,
            patch(
                "data_management.dataset_views._sync_downstream_pipeline",
                return_value={"success": True, "jumlah_rekomendasi": 24, "dibuat": 0, "diperbarui": 24},
            ) as mock_sync,
        ):
            mock_upload_filter.return_value.count.return_value = 1
            mock_cat_filter.return_value.update.return_value = 1
            resp_proc = dataset_views.DatasetProcessAPIView.as_view()(req_process, pk=77)

        self.assertEqual(resp_proc.status_code, 200)
        self.assertTrue(resp_proc.data["success"])
        self.assertEqual(resp_proc.data["rows_saved"], 1)
        mock_upsert.assert_called_once()
        mock_sync.assert_called_once()

    def test_derived_fields_computed_automatically_for_kerusakan_sd(self):
        cleaned = dataset_views._normalize_and_validate_row(
            "kerusakan_sarana_pendidikan",
            {
                "kode_wilayah": "1472011006",
                "npsn": "10404999",
                "nama_satuan_pendidikan": "SDN BARU DUMAI",
                "bentuk_pendidikan": "SD",
                "status_sekolah": "NEGERI",
                "tahun": "2025",
                "ruang_kelas_baik": "6",
                "ruang_kelas_rusak_ringan": "2",
                "ruang_kelas_rusak_sedang": "1",
                "ruang_kelas_rusak_berat": "1",
            },
            {"1472011006"},
        )
        self.assertEqual(cleaned["ruang_kelas_rusak_total"], 4)
        self.assertEqual(cleaned["tahun"], 2025)

    def test_data_table_excludes_status_pernikahan_and_exposes_all_schemas(self):
        from data_management.data_table_views import DATASETS, DataTableDatasetAPIView

        req = self._auth_get("/api/data/datasets/")
        resp = DataTableDatasetAPIView.as_view()(req)
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("Infrastruktur", resp.data["categories"])
        ds_map = {item["key"]: item for item in resp.data["datasets"]}
        self.assertNotIn("status_pernikahan", ds_map)
        self.assertIn("pendapatan_penduduk", ds_map)
        self.assertIn("umur_penduduk", ds_map)
        self.assertIn("pelayanan_kesehatan", ds_map)
        self.assertIn("putus_sekolah", ds_map)
        self.assertIn("tingkat_pendidikan", ds_map)
        self.assertIn("sarana_kesejahteraan_sosial", ds_map)
        self.assertIn("anak_lansia_terlantar", ds_map)
        self.assertTrue(all(item["has_year"] for item in resp.data["datasets"]))

        with patch("data_management.dataset_views.Wilayah.objects.order_by") as mock_wilayah:
            mock_wilayah.return_value.values.return_value = []
            schema_resp = dataset_views.DatasetSchemaAPIView.as_view()(
                self._auth_get("/api/datasets/schema/")
            )
        self.assertEqual(schema_resp.status_code, 200)
        schema_keys = {s["key"] for s in schema_resp.data["schemas"]}
        self.assertEqual(schema_keys, set(DATASETS.keys()))

    def test_data_table_delete_year_invalidates_cache_and_prunes_recommendations(self):
        from data_management.data_table_views import DataTableDeleteAPIView

        req = self._auth_post(
            "/api/data/delete/",
            {"dataset": "disabilitas", "tahun": 2027},
        )
        mock_cursor = MagicMock()
        mock_cursor.rowcount = 44
        mock_cm = MagicMock()
        mock_cm.__enter__.return_value = mock_cursor
        mock_cm.__exit__.return_value = False

        with (
            patch("data_management.data_table_views.connection") as mock_conn,
            patch("data_management.data_table_views.invalidate_situah_cache") as mock_inv,
            patch("data_management.data_table_views.get_latest_analysis_year", return_value=2026),
            patch(
                "data_management.data_table_views.jalankan_generator_rekomendasi",
                return_value={"success": True, "jumlah_rekomendasi": 109},
            ) as mock_gen,
        ):
            mock_conn.cursor.return_value = mock_cm
            resp = DataTableDeleteAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["deleted_count"], 44)
        self.assertTrue(resp.data["recommendations_synced"])
        mock_inv.assert_called_once_with(tahun=2027)
        mock_gen.assert_called_once()

    def test_data_table_delete_rejects_full_table_wipe_without_year(self):
        from data_management.data_table_views import DataTableDeleteAPIView

        req = self._auth_post(
            "/api/data/delete/",
            {"dataset": "disabilitas", "scope": "dataset"},
        )
        resp = DataTableDeleteAPIView.as_view()(req)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("tahun", resp.data["detail"])

    def test_run_analysis_passes_tahun_and_uses_bulk_recommendation_sync(self):
        from types import SimpleNamespace
        from dashboard.recommendation_views import simpan_rekomendasi

        req = self._auth_post(
            "/api/datasets/run-analysis",
            {"tahun": 2026, "skenario_bobot": "BOBOT_SETARA"},
        )
        with (
            patch(
                "data_management.dataset_views.get_data_kesiapan_situah",
                return_value={"tahun": 2026, "feature_ready": True, "target_ready": False},
            ),
            patch("data_management.dataset_views.invalidate_situah_cache") as mock_inv,
            patch(
                "data_management.dataset_views.run_situah_analysis",
                return_value={"analisis": [{"kode_wilayah": "1"}] * 36, "rekomendasi": [{"id": 1}] * 109},
            ),
            patch(
                "data_management.dataset_views.jalankan_generator_rekomendasi",
                return_value={"success": True, "jumlah_rekomendasi": 109, "dibuat": 109, "diperbarui": 0},
            ) as mock_rec,
            patch("data_management.dataset_views.record_activity"),
        ):
            resp = dataset_views.DatasetRunAnalysisAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["success"])
        self.assertEqual(resp.data["jumlah_rekomendasi"], 109)
        mock_inv.assert_called_once_with(tahun=2026)
        mock_rec.assert_called_once_with(tahun=2026, skenario_bobot="BOBOT_SETARA")

        existing_obj = SimpleNamespace(source_key="SITUAH:2026-1", status="diterapkan", judul="Old")
        with (
            patch("dashboard.recommendation_views.Recommendation.objects.filter") as mock_filter,
            patch("dashboard.recommendation_views.Recommendation.objects.bulk_create") as mock_create,
            patch("dashboard.recommendation_views.Recommendation.objects.bulk_update") as mock_update,
        ):
            mock_filter.return_value = [existing_obj]
            summary = simpan_rekomendasi(
                [
                    {"source_key": "SITUAH:2026-1", "judul": "Updated", "deskripsi": "d1"},
                    {"source_key": "SITUAH:2026-2", "judul": "New", "deskripsi": "d2"},
                ],
                prune_stale=False,
            )

        self.assertEqual(summary, {"dibuat": 1, "diperbarui": 1})
        self.assertEqual(existing_obj.status, "diterapkan")
        self.assertEqual(existing_obj.judul, "Updated")
        mock_create.assert_called_once()
        mock_update.assert_called_once()

    def test_run_analysis_surfaces_recommendation_sync_failure(self):
        req = self._auth_post(
            "/api/datasets/run-analysis",
            {"tahun": 2026, "skenario_bobot": "BOBOT_SETARA"},
        )
        with (
            patch(
                "data_management.dataset_views.get_data_kesiapan_situah",
                return_value={"tahun": 2026, "feature_ready": True, "target_ready": False},
            ),
            patch("data_management.dataset_views.invalidate_situah_cache"),
            patch(
                "data_management.dataset_views.run_situah_analysis",
                return_value={"analisis": [{"kode_wilayah": "1"}] * 36, "rekomendasi": []},
            ),
            patch(
                "data_management.dataset_views.jalankan_generator_rekomendasi",
                return_value={"success": False, "detail": "Data indikator SITUAH belum siap."},
            ),
        ):
            resp = dataset_views.DatasetRunAnalysisAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 500)
        self.assertFalse(resp.data["success"])
        self.assertIn("belum siap", resp.data["detail"])

    def test_imunisasi_merged_excel_headers_and_zero_column_guard(self):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append(["NO", "KECAMATAN", "PUSKESMAS", "JUMLAH BAYI", None, None, "IMUNISASI DASAR LENGKAP", None, None])
        ws.append([None, None, None, "L", "P", "L+P", "L", "P", "L+P"])
        ws.merge_cells("A1:A2")
        ws.merge_cells("B1:B2")
        ws.merge_cells("C1:C2")
        ws.merge_cells("D1:F1")
        ws.merge_cells("G1:I1")
        ws.append([1, "DUMAI BARAT", "Area layanan PANGKALAN SESAI", 129, 135, 264, 97, 97, 194])
        ws.append([None, "KOTA DUMAI", "TOTAL", 3909, 3786, 7695, 2891, 2726, 5617])
        buf = BytesIO()
        wb.save(buf)

        uploaded = SimpleUploadedFile(
            "Imunisasi_2027.xlsx",
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        req = self.factory.post(
            "/api/datasets/upload",
            {"file": uploaded, "category": "Kesehatan", "tahun": "2027"},
            format="multipart",
        )
        force_authenticate(req, user=self.admin_user)

        created_holder = {}

        def fake_create(**kwargs):
            obj = SimpleNamespace(id=88, created_at=None, **kwargs)
            created_holder["obj"] = obj
            return obj

        wilayah_rows = [
            {"kode_wilayah": "1472011003", "nama_wilayah": "PANGKALAN SESAI", "tingkat_wilayah": "KELURAHAN"},
            {"kode_wilayah": "147201", "nama_wilayah": "DUMAI BARAT", "tingkat_wilayah": "KECAMATAN"},
            {"kode_wilayah": "1472", "nama_wilayah": "KOTA DUMAI", "tingkat_wilayah": "KOTA"},
        ]
        with (
            patch(
                "data_management.dataset_views.Wilayah.objects.values_list",
                return_value=["1472011003", "147201", "1472"],
            ),
            patch(
                "data_management.dataset_views.Wilayah.objects.values",
                return_value=wilayah_rows,
            ),
            patch("data_management.dataset_views.DatasetUpload.objects.create", side_effect=fake_create),
        ):
            resp = dataset_views.DatasetUploadAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(created_holder["obj"].dataset_key, "imunisasi")
        self.assertEqual(resp.data["rows"], 2)
        parsed = created_holder["obj"].parsed_rows_json
        self.assertEqual(parsed[0]["kode_wilayah"], "1472011003")
        self.assertEqual(parsed[0]["jumlah_bayi_laki_laki"], 129)
        self.assertEqual(parsed[0]["jumlah_bayi"], 264)
        self.assertEqual(parsed[0]["imunisasi_laki_laki"], 97)
        self.assertEqual(parsed[0]["total_bayi_terimunisasi"], 194)
        self.assertEqual(parsed[1]["kode_wilayah"], "1472")
        self.assertEqual(parsed[1]["total_bayi_terimunisasi"], 5617)

        # Uploading mismatched columns with forced dataset must return 400 instead of writing zeros
        bad_csv = SimpleUploadedFile("wrong.csv", b"kode_wilayah,kolom_asal\n1472011003,10\n", content_type="text/csv")
        req_bad = self.factory.post(
            "/api/datasets/upload",
            {"file": bad_csv, "category": "Kesehatan", "dataset": "imunisasi", "tahun": "2027"},
            format="multipart",
        )
        force_authenticate(req_bad, user=self.admin_user)
        resp_bad = dataset_views.DatasetUploadAPIView.as_view()(req_bad)
        self.assertEqual(resp_bad.status_code, 400)
        self.assertIn("0 kolom indikator terbaca", resp_bad.data["detail"])

    def test_kerusakan_skips_total_footer_row_and_preserves_rusak_total(self):
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.append([
            "Nama Satuan Pendidikan", "NPSN", "Bentuk Pendidikan", "Status Sekolah",
            "Alamat", "Desa", "Kecamatan", "Kabupaten/Kota",
            "Ruang Kelas Baik", "Ruang Kelas Rusak Ringan", "Ruang Kelas Rusak Sedang",
            "Ruang Kelas Rusak Berat", "Ruang Kelas Rusak Total",
        ])
        ws.append([
            "SD NEGERI 001 BINTAN", "10404366", "SD", "Negeri",
            "Jl. Bintan", "Bintan", "Dumai Kota", "Kota Dumai",
            5, 0, 3, 4, 1,
        ])
        ws.append([
            "SD NEGERI 014 SIMPANG TETAP DARUL IHSAN DUMAI", "10494332", "SD", "Negeri",
            "Jl. Budi Dharma", "Simpang Tetap Darul Ihsan", "Dumai Barat", "Kota Dumai",
            4, 0, 2, 5, 1,
        ])
        ws.append(["TOTAL", None, None, None, None, None, None, None, 9, 0, 5, 9, 2])
        buf = BytesIO()
        wb.save(buf)

        uploaded = SimpleUploadedFile(
            "KerusakanKelasSD_2027.xlsx",
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        req = self.factory.post(
            "/api/datasets/upload",
            {"file": uploaded, "category": "Pendidikan", "tahun": "2027"},
            format="multipart",
        )
        force_authenticate(req, user=self.admin_user)

        created_holder = {}

        def fake_create(**kwargs):
            obj = SimpleNamespace(id=99, created_at=None, **kwargs)
            created_holder["obj"] = obj
            return obj

        wilayah_rows = [
            {"kode_wilayah": "1472061004", "nama_wilayah": "BINTAN", "tingkat_wilayah": "KELURAHAN"},
            {"kode_wilayah": "1472011008", "nama_wilayah": "SIMPANG TETAP DARUL ICHSAN", "tingkat_wilayah": "KELURAHAN"},
            {"kode_wilayah": "147206", "nama_wilayah": "DUMAI KOTA", "tingkat_wilayah": "KECAMATAN"},
            {"kode_wilayah": "147201", "nama_wilayah": "DUMAI BARAT", "tingkat_wilayah": "KECAMATAN"},
        ]
        with (
            patch(
                "data_management.dataset_views.Wilayah.objects.values_list",
                return_value=["1472061004", "1472011008", "147206", "147201"],
            ),
            patch(
                "data_management.dataset_views.Wilayah.objects.values",
                return_value=wilayah_rows,
            ),
            patch("data_management.dataset_views.DatasetUpload.objects.create", side_effect=fake_create),
        ):
            resp = dataset_views.DatasetUploadAPIView.as_view()(req)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows"], 2)
        self.assertEqual(created_holder["obj"].match_report_json["rejectedRows"], 0)
        parsed = created_holder["obj"].parsed_rows_json
        self.assertEqual(parsed[0]["ruang_kelas_rusak_total"], 1)
        self.assertEqual(parsed[1]["kode_wilayah"], "1472011008")

    def test_wide_and_alias_2027_formats_upload_cleanly(self):
        wilayah_rows = [
            {"kode_wilayah": "1472", "nama_wilayah": "KOTA DUMAI", "tingkat_wilayah": "KOTA"},
            {"kode_wilayah": "147206", "nama_wilayah": "DUMAI KOTA", "tingkat_wilayah": "KECAMATAN"},
        ]

        def _upload_csv(name, csv_text, category):
            f = SimpleUploadedFile(name, csv_text.encode("utf-8"), content_type="text/csv")
            req = self.factory.post(
                "/api/datasets/upload",
                {"file": f, "category": category, "tahun": "2027"},
                format="multipart",
            )
            force_authenticate(req, user=self.admin_user)
            holder = {}

            def fake_create(**kwargs):
                obj = SimpleNamespace(id=101, created_at=None, **kwargs)
                holder["obj"] = obj
                return obj

            with (
                patch("data_management.dataset_views.Wilayah.objects.values_list", return_value=["1472", "147206"]),
                patch("data_management.dataset_views.Wilayah.objects.values", return_value=wilayah_rows),
                patch("data_management.dataset_views.DatasetUpload.objects.create", side_effect=fake_create),
            ):
                resp = dataset_views.DatasetUploadAPIView.as_view()(req)
            return resp, holder.get("obj")

        # 1. Pendapatan_2027 must detect pendapatan_penduduk (not pelayanan_kesehatan) & keep values
        r_pend, obj_pend = _upload_csv(
            "Pendapatan_2027.csv",
            "kode_wilayah,nama_wilayah,jumlah_penduduk,rata_rata_pendapatan_per_kapita_bulan_rp,pengeluaran_per_kapita_bulan_rp\n"
            "1472,KOTA DUMAI,398673,2211359,1823537\n",
            "Kemiskinan",
        )
        self.assertEqual(r_pend.status_code, 201)
        self.assertEqual(obj_pend.dataset_key, "pendapatan_penduduk")
        self.assertEqual(obj_pend.parsed_rows_json[0]["pendapatan_bulan"], 2211359)
        self.assertEqual(obj_pend.parsed_rows_json[0]["pengeluaran_bulan"], 1823537)

        # 2. Faskes_2027 with "Jumlah ..." aliases
        r_faskes, obj_faskes = _upload_csv(
            "Faskes_2027.csv",
            "wilayah,Jumlah Rumah Sakit Umum,Jumlah Rumah Sakit Khusus,Jumlah Puskesmas Rawat Inap,Jumlah Puskesmas Non Rawat Inap,Jumlah Klinik Pratama,Jumlah Posyandu\n"
            "KOTA DUMAI,8,2,3,2,74,251\n",
            "Kesehatan",
        )
        self.assertEqual(r_faskes.status_code, 201)
        self.assertEqual(obj_faskes.dataset_key, "fasilitas_kesehatan")
        self.assertEqual(obj_faskes.parsed_rows_json[0]["rumah_sakit_umum"], 8)
        self.assertEqual(obj_faskes.parsed_rows_json[0]["posyandu"], 251)

        # 3. LajuPertumbuhanPdd_2027 dynamic year pair + percent scaling
        r_lpp, obj_lpp = _upload_csv(
            "LajuPertumbuhanPdd_2027.csv",
            "KODE WIL,NAMA_WIL,LK_2026,PR_2026,JML_2026,LK_2027,PR_2027,JML_2027,LK_LPP,PR_LPP,JML_LPP\n"
            "1472,KOTA DUMAI,201762,189446,391208,205511,193162,398673,0.018581,0.019615,0.019082\n",
            "Kependudukan",
        )
        self.assertEqual(r_lpp.status_code, 201)
        self.assertEqual(obj_lpp.dataset_key, "pertumbuhan_penduduk")
        self.assertEqual(obj_lpp.parsed_rows_json[0]["jumlah_202302"], 391208)
        self.assertEqual(obj_lpp.parsed_rows_json[0]["jumlah_202401"], 398673)
        self.assertAlmostEqual(float(obj_lpp.parsed_rows_json[0]["laju_pertumbuhan_total"]), 1.9082, places=3)

        # 4. Wide JumlahPdd_Kerja -> long pekerjaan_penduduk
        r_kerja, obj_kerja = _upload_csv(
            "JumlahPdd_Kerja_2027.csv",
            "KODE,WILAYAH,BELUM/TIDAK BEKERJA LK,BELUM/TIDAK BEKERJA PR,BELUM/TIDAK BEKERJA JML,WIRASWASTA LK,WIRASWASTA PR,WIRASWASTA JML,NELAYAN LK,NELAYAN PR,NELAYAN JML\n"
            "1472,KOTA DUMAI,10,20,30,40,50,90,5,5,10\n",
            "Kependudukan",
        )
        self.assertEqual(r_kerja.status_code, 201)
        self.assertEqual(obj_kerja.dataset_key, "pekerjaan_penduduk")
        self.assertEqual(r_kerja.data["rows"], 3)
        self.assertEqual(obj_kerja.parsed_rows_json[0]["kategori_pekerjaan"], "Belum/Tidak Bekerja")
        self.assertEqual(obj_kerja.parsed_rows_json[0]["jumlah"], 30)

        # 5. Wide JumlahPdd_Umur -> long umur_penduduk
        r_umur, obj_umur = _upload_csv(
            "JumlahPdd_Umur_2027.csv",
            "Kode,Wilayah,L 00-04,P 00-04,JML 00-04,L 05-09,P 05-09,JML 05-09,L 75+,P 75+,JML 75+\n"
            "1472,KOTA DUMAI,100,110,210,200,220,420,50,60,110\n",
            "Kependudukan",
        )
        self.assertEqual(r_umur.status_code, 201)
        self.assertEqual(obj_umur.dataset_key, "umur_penduduk")
        self.assertEqual(r_umur.data["rows"], 3)
        self.assertEqual(obj_umur.parsed_rows_json[2]["kelompok_umur"], "75+")
        self.assertEqual(obj_umur.parsed_rows_json[2]["jumlah"], 110)

        # 6. Sekolah Rekapitulasi derives jenjang_pendidikan from Bentuk Pendidikan & maps Laki-Laki/Perempuan/Total
        r_sek, obj_sek = _upload_csv(
            "Rekapitulasi_SD_2027.csv",
            "No,Nama Satuan Pendidikan,NPSN,Bentuk Pendidikan,Status Sekolah,Kecamatan,Laki-Laki,Perempuan,Total\n"
            "1,SD NEGERI 001 BINTAN,10404366,SD,Negeri,Dumai Kota,140,153,293\n"
            ",TOTAL,,,,,,140,153,293\n",
            "Pendidikan",
        )
        self.assertEqual(r_sek.status_code, 201)
        self.assertEqual(obj_sek.dataset_key, "sekolah")
        self.assertEqual(r_sek.data["rows"], 1)
        self.assertEqual(obj_sek.parsed_rows_json[0]["jenjang_pendidikan"], "SD")
        self.assertEqual(obj_sek.parsed_rows_json[0]["peserta_didik"], 293)
