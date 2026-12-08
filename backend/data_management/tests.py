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
