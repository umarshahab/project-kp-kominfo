
import logging
from io import BytesIO

from django.db import connection
from django.http import HttpResponse

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from dashboard.audit import record_activity
from dashboard.models import Recommendation
from dashboard.recommendation_views import jalankan_generator_rekomendasi
from prediction.data_adapter import get_latest_analysis_year
from prediction.ml_service import invalidate_situah_cache

from .views import CategoryPermission

logger = logging.getLogger(__name__)


def _resync_recommendations_after_delete():
    """Menyelaraskan kembali tabel Recommendation setelah penghapusan data di Data Table."""
    try:
        latest_ready = get_latest_analysis_year()
        if latest_ready is None:
            Recommendation.objects.filter(source_key__startswith="SITUAH:").delete()
            from dashboard.recommendation_views import _invalidate_recommendation_cache

            _invalidate_recommendation_cache()
            return {"success": True, "pruned_all": True}
        return jalankan_generator_rekomendasi(tahun=latest_ready)
    except Exception:
        logger.warning("Gagal menyelaraskan rekomendasi pasca-hapus data.", exc_info=True)
        return {"success": False}


# =========================================================
# REGISTRY DATASET
# Hanya tabel yang sudah tersedia di Supabase.
# Nama tabel tidak pernah diambil langsung dari request.
# =========================================================

DATASETS = {
    "sekolah": {
        "category": "Pendidikan",
        "label": "Data Sekolah",
        "table": "sekolah",
        "has_year": True,
        "fields": [
            "tahun",
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
            "jenjang_pendidikan",
            "peserta_didik_laki_laki",
            "peserta_didik_perempuan",
            "peserta_didik",
        ],
    },
    "kerusakan_sarana_pendidikan": {
        "category": "Pendidikan",
        "label": "Kerusakan Sarana Pendidikan",
        "table": "kerusakan_sarana_pendidikan",
        "has_year": True,
        "fields": [
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
            "tahun",
            "ruang_kelas_baik",
            "ruang_kelas_rusak_ringan",
            "ruang_kelas_rusak_sedang",
            "ruang_kelas_rusak_berat",
            "ruang_kelas_rusak_total",
            "ruang_perpus_baik",
            "ruang_perpus_rusak_ringan",
            "ruang_perpus_rusak_sedang",
            "ruang_perpus_rusak_berat",
            "ruang_perpus_rusak_total",
            "ruang_guru_baik",
            "ruang_guru_rusak_ringan",
            "ruang_guru_rusak_sedang",
            "ruang_guru_rusak_berat",
            "ruang_guru_rusak_total",
            "ruang_tu_baik",
            "ruang_tu_rusak_ringan",
            "ruang_tu_rusak_sedang",
            "ruang_tu_rusak_berat",
            "ruang_tu_rusak_total",
            "data_toilet",
        ],
    },
    "putus_sekolah": {
        "category": "Pendidikan",
        "label": "Anak Putus & Tidak Sekolah",
        "table": "putus_sekolah",
        "has_year": True,
        "fields": [
            "tahun",
            "siswa_awal_sd",
            "putus_sekolah_sd",
            "siswa_awal_smp",
            "putus_sekolah_smp",
            "siswa_awal_sma",
            "putus_sekolah_sma",
            "siswa_awal_smk",
            "putus_sekolah_smk",
            "total_putus_sekolah",
            "penduduk_usia_7_18",
            "anak_tidak_sekolah",
        ],
    },
    "tingkat_pendidikan": {
        "category": "Pendidikan",
        "label": "Tingkat Pendidikan Penduduk",
        "table": "tingkat_pendidikan",
        "has_year": True,
        "fields": [
            "tahun",
            "penduduk_usia_15_plus",
            "tidak_belum_sekolah",
            "belum_tamat_sd",
            "tamat_sd",
            "tamat_smp",
            "tamat_sma_smk",
            "diploma_i_ii",
            "diploma_iii",
            "diploma_iv_s1",
            "s2",
            "s3",
        ],
    },
    "fasilitas_kesehatan": {
        "category": "Kesehatan",
        "label": "Fasilitas Kesehatan",
        "table": "fasilitas_kesehatan",
        "has_year": True,
        "fields": [
            "tahun",
            "rumah_sakit_umum",
            "rumah_sakit_khusus",
            "puskesmas_rawat_inap",
            "puskesmas_non_rawat_inap",
            "klinik_pratama",
            "posyandu",
        ],
    },
    "imunisasi": {
        "category": "Kesehatan",
        "label": "Data Imunisasi",
        "table": "imunisasi",
        "has_year": True,
        "fields": [
            "tahun",
            "jumlah_bayi_laki_laki",
            "jumlah_bayi_perempuan",
            "jumlah_bayi",
            "imunisasi_laki_laki",
            "imunisasi_perempuan",
            "total_bayi_terimunisasi",
        ],
    },
    "pelayanan_kesehatan": {
        "category": "Kesehatan",
        "label": "Pelayanan Kesehatan",
        "table": "pelayanan_kesehatan",
        "has_year": True,
        "fields": [
            "tahun",
            "jumlah_penduduk",
            "jumlah_balita",
            "balita_terlayani",
            "jumlah_ibu_hamil",
            "ibu_hamil_anc6",
            "jumlah_lansia",
            "lansia_terlayani",
            "penduduk_skrining",
            "rawat_jalan",
            "rawat_inap",
            "peserta_jkn_aktif",
        ],
    },
    "penyakit": {
        "category": "Kesehatan",
        "label": "Data Penyakit",
        "table": "penyakit",
        "has_year": True,
        "fields": [
            "tahun",
            "nama_penyakit",
            "jumlah_laki_laki",
            "jumlah_perempuan",
            "total_kasus",
        ],
    },
    "bantuan_sosial": {
        "category": "Sosial",
        "label": "Bantuan Sosial & Kemiskinan",
        "table": "bantuan_sosial",
        "has_year": True,
        "fields": [
            "tahun",
            "jumlah_pbi_jk",
            "jumlah_bansos_pkh",
            "jumlah_bansos_sembako",
            "kemiskinan",
        ],
    },
    "disabilitas": {
        "category": "Sosial",
        "label": "Data Disabilitas",
        "table": "disabilitas",
        "has_year": True,
        "fields": [
            "tahun",
            "disabilitas_fisik",
            "disabilitas_ganda_multi",
            "disabilitas_intelektual",
            "disabilitas_mental",
            "disabilitas_sensorik_netra",
            "disabilitas_sensorik_rungu",
            "disabilitas_sensorik_wicara",
            "grand_total",
        ],
    },
    "sarana_kesejahteraan_sosial": {
        "category": "Sosial",
        "label": "Sarana Kesejahteraan Sosial",
        "table": "sarana_kesejahteraan_sosial",
        "has_year": True,
        "fields": [
            "tahun",
            "jumlah_panti_asuhan",
            "jumlah_panti_lansia",
            "jumlah_panti_rehabilitasi",
            "jumlah_lembaga_kesejahteraan_sosial",
            "jumlah_pekerja_sosial",
            "jumlah_relawan_sosial",
        ],
    },
    "anak_lansia_terlantar": {
        "category": "Sosial",
        "label": "Anak & Lansia Terlantar",
        "table": "anak_lansia_terlantar",
        "has_year": True,
        "fields": [
            "tahun",
            "anak_terlantar",
            "anak_terlantar_terlayani",
            "anak_terlantar_belum_terlayani",
            "lansia_terlantar",
            "lansia_terlantar_terlayani",
            "lansia_terlantar_belum_terlayani",
            "total_terlantar",
            "total_terlayani",
            "total_belum_terlayani",
        ],
    },
    "pendapatan_penduduk": {
        "category": "Kemiskinan",
        "label": "Pendapatan & Pengeluaran Penduduk",
        "table": "pendapatan_penduduk",
        "has_year": True,
        "fields": [
            "tahun",
            "jumlah_penduduk",
            "pendapatan_bulan",
            "pengeluaran_bulan",
        ],
    },
    "penduduk_jenis_kelamin": {
        "category": "Kependudukan",
        "label": "Penduduk Berdasarkan Jenis Kelamin",
        "table": "penduduk_jenis_kelamin",
        "has_year": True,
        "fields": [
            "tahun",
            "laki_laki",
            "perempuan",
            "jumlah",
        ],
    },
    "pertumbuhan_penduduk": {
        "category": "Kependudukan",
        "label": "Pertumbuhan Penduduk",
        "table": "pertumbuhan_penduduk",
        "has_year": True,
        "fields": [
            "tahun",
            "laki_laki_202302",
            "perempuan_202302",
            "jumlah_202302",
            "laki_laki_202401",
            "perempuan_202401",
            "jumlah_202401",
            "laju_pertumbuhan_laki",
            "laju_pertumbuhan_perempuan",
            "laju_pertumbuhan_total",
        ],
    },
    "pekerjaan_penduduk": {
        "category": "Kependudukan",
        "label": "Tenaga Kerja & Pekerjaan Penduduk",
        "table": "pekerjaan_penduduk",
        "has_year": True,
        "fields": [
            "tahun",
            "kategori_pekerjaan",
            "jumlah_laki_laki",
            "jumlah_perempuan",
            "jumlah",
        ],
    },
    "umur_penduduk": {
        "category": "Kependudukan",
        "label": "Penduduk Berdasarkan Kelompok Umur",
        "table": "umur_penduduk",
        "has_year": True,
        "fields": [
            "tahun",
            "kelompok_umur",
            "laki_laki",
            "perempuan",
            "jumlah",
        ],
    },
}

AVAILABLE_YEARS = [2028, 2027, 2026, 2025, 2024, 2023]

CATEGORY_NAMES = [
    "Pendidikan",
    "Kesehatan",
    "Sosial",
    "Kemiskinan",
    "Kependudukan",
]


FIELD_LABELS = {
    "nama_wilayah": "Nama Wilayah",
    "tingkat_wilayah": "Tingkat Wilayah",
    "kode_wilayah": "Kode Wilayah",
    "npsn": "NPSN",
    "nama_satuan_pendidikan": "Nama Satuan Pendidikan",
    "bentuk_pendidikan": "Bentuk Pendidikan",
    "status_sekolah": "Status Sekolah",
    "jenjang_pendidikan": "Jenjang Pendidikan",
    "peserta_didik_laki_laki": "Peserta Didik Laki-laki",
    "peserta_didik_perempuan": "Peserta Didik Perempuan",
    "peserta_didik": "Total Peserta Didik",
    "tahun": "Tahun",
    "rumah_sakit_umum": "Rumah Sakit Umum",
    "rumah_sakit_khusus": "Rumah Sakit Khusus",
    "puskesmas_rawat_inap": "Puskesmas Rawat Inap",
    "puskesmas_non_rawat_inap": "Puskesmas Non Rawat Inap",
    "klinik_pratama": "Klinik Pratama",
    "posyandu": "Posyandu",
    "jumlah_bayi_laki_laki": "Jumlah Bayi Sasaran Laki-laki",
    "jumlah_bayi_perempuan": "Jumlah Bayi Sasaran Perempuan",
    "jumlah_bayi": "Total Bayi Sasaran",
    "imunisasi_laki_laki": "Imunisasi Laki-laki",
    "imunisasi_perempuan": "Imunisasi Perempuan",
    "total_bayi_terimunisasi": "Total Bayi Terimunisasi",
    "nama_penyakit": "Nama Penyakit",
    "jumlah_laki_laki": "Jumlah Laki-laki",
    "jumlah_perempuan": "Jumlah Perempuan",
    "total_kasus": "Total Kasus",
    "jumlah_pbi_jk": "Jumlah PBI-JK",
    "jumlah_bansos_pkh": "Jumlah Bansos PKH",
    "jumlah_bansos_sembako": "Jumlah Bansos Sembako",
    "kemiskinan": "Jumlah Penduduk Miskin / Terdata",
    "disabilitas_fisik": "Disabilitas Fisik",
    "disabilitas_ganda_multi": "Disabilitas Ganda/Multi",
    "disabilitas_intelektual": "Disabilitas Intelektual",
    "disabilitas_mental": "Disabilitas Mental",
    "disabilitas_sensorik_netra": "Disabilitas Sensorik Netra",
    "disabilitas_sensorik_rungu": "Disabilitas Sensorik Rungu",
    "disabilitas_sensorik_wicara": "Disabilitas Sensorik Wicara",
    "grand_total": "Grand Total",
    "laki_laki": "Laki-laki",
    "perempuan": "Perempuan",
    "jumlah": "Jumlah",
    "laki_laki_202302": "Laki-laki Periode Awal",
    "perempuan_202302": "Perempuan Periode Awal",
    "jumlah_202302": "Jumlah Periode Awal",
    "laki_laki_202401": "Laki-laki Periode Akhir",
    "perempuan_202401": "Perempuan Periode Akhir",
    "jumlah_202401": "Jumlah Periode Akhir",
    "laju_pertumbuhan_laki": "Laju Pertumbuhan Laki-laki (%)",
    "laju_pertumbuhan_perempuan": "Laju Pertumbuhan Perempuan (%)",
    "laju_pertumbuhan_total": "Laju Pertumbuhan Total (%)",
    "kategori_pekerjaan": "Kategori Pekerjaan",
    "kelompok_umur": "Kelompok Umur",
    "jumlah_penduduk": "Jumlah Penduduk",
    "pendapatan_bulan": "Rata-rata Pendapatan/Bulan (Rp)",
    "pengeluaran_bulan": "Pengeluaran/Bulan (Rp)",
    "jumlah_balita": "Jumlah Balita",
    "balita_terlayani": "Balita Terlayani",
    "jumlah_ibu_hamil": "Jumlah Ibu Hamil",
    "ibu_hamil_anc6": "Ibu Hamil ANC 6x",
    "jumlah_lansia": "Jumlah Lansia",
    "lansia_terlayani": "Lansia Terlayani",
    "penduduk_skrining": "Penduduk Skrining Kesehatan",
    "rawat_jalan": "Kunjungan Rawat Jalan",
    "rawat_inap": "Kunjungan Rawat Inap",
    "peserta_jkn_aktif": "Peserta JKN Aktif",
    "siswa_awal_sd": "Siswa Awal SD",
    "putus_sekolah_sd": "Putus Sekolah SD",
    "siswa_awal_smp": "Siswa Awal SMP",
    "putus_sekolah_smp": "Putus Sekolah SMP",
    "siswa_awal_sma": "Siswa Awal SMA",
    "putus_sekolah_sma": "Putus Sekolah SMA",
    "siswa_awal_smk": "Siswa Awal SMK",
    "putus_sekolah_smk": "Putus Sekolah SMK",
    "total_putus_sekolah": "Total Putus Sekolah",
    "penduduk_usia_7_18": "Penduduk Usia 7–18 Tahun",
    "anak_tidak_sekolah": "Anak Tidak Sekolah",
    "penduduk_usia_15_plus": "Penduduk Usia 15+ Tahun",
    "tidak_belum_sekolah": "Tidak / Belum Sekolah",
    "belum_tamat_sd": "Belum Tamat SD",
    "tamat_sd": "Tamat SD",
    "tamat_smp": "Tamat SMP",
    "tamat_sma_smk": "Tamat SMA / SMK",
    "diploma_i_ii": "Diploma I / II",
    "diploma_iii": "Diploma III",
    "diploma_iv_s1": "Diploma IV / S1",
    "s2": "S2",
    "s3": "S3",
    "jumlah_panti_asuhan": "Jumlah Panti Asuhan",
    "jumlah_panti_lansia": "Jumlah Panti Lansia",
    "jumlah_panti_rehabilitasi": "Jumlah Panti Rehabilitasi",
    "jumlah_lembaga_kesejahteraan_sosial": "Lembaga Kesejahteraan Sosial",
    "jumlah_pekerja_sosial": "Jumlah Pekerja Sosial",
    "jumlah_relawan_sosial": "Jumlah Relawan Sosial",
    "anak_terlantar": "Anak Terlantar",
    "anak_terlantar_terlayani": "Anak Terlantar Terlayani",
    "anak_terlantar_belum_terlayani": "Anak Terlantar Belum Terlayani",
    "lansia_terlantar": "Lansia Terlantar",
    "lansia_terlantar_terlayani": "Lansia Terlantar Terlayani",
    "lansia_terlantar_belum_terlayani": "Lansia Terlantar Belum Terlayani",
    "total_terlantar": "Total Terlantar",
    "total_terlayani": "Total Terlayani",
    "total_belum_terlayani": "Total Belum Terlayani",
    "ruang_kelas_baik": "Ruang Kelas Baik",
    "ruang_kelas_rusak_ringan": "Ruang Kelas Rusak Ringan",
    "ruang_kelas_rusak_sedang": "Ruang Kelas Rusak Sedang",
    "ruang_kelas_rusak_berat": "Ruang Kelas Rusak Berat",
    "ruang_kelas_rusak_total": "Total Ruang Kelas Rusak",
    "ruang_perpus_baik": "Ruang Perpustakaan Baik",
    "ruang_perpus_rusak_ringan": "Ruang Perpustakaan Rusak Ringan",
    "ruang_perpus_rusak_sedang": "Ruang Perpustakaan Rusak Sedang",
    "ruang_perpus_rusak_berat": "Ruang Perpustakaan Rusak Berat",
    "ruang_perpus_rusak_total": "Total Ruang Perpustakaan Rusak",
    "ruang_guru_baik": "Ruang Guru Baik",
    "ruang_guru_rusak_ringan": "Ruang Guru Rusak Ringan",
    "ruang_guru_rusak_sedang": "Ruang Guru Rusak Sedang",
    "ruang_guru_rusak_berat": "Ruang Guru Rusak Berat",
    "ruang_guru_rusak_total": "Total Ruang Guru Rusak",
    "ruang_tu_baik": "Ruang TU Baik",
    "ruang_tu_rusak_ringan": "Ruang TU Rusak Ringan",
    "ruang_tu_rusak_sedang": "Ruang TU Rusak Sedang",
    "ruang_tu_rusak_berat": "Ruang TU Rusak Berat",
    "ruang_tu_rusak_total": "Total Ruang TU Rusak",
    "data_toilet": "Data Toilet",
}


def get_dataset_columns(dataset):
    keys = [
        "nama_wilayah",
        "tingkat_wilayah",
        "kode_wilayah",
        *dataset["fields"],
    ]

    return [
        {
            "key": key,
            "label": FIELD_LABELS.get(
                key,
                key.replace("_", " ").title(),
            ),
        }
        for key in keys
    ]


def get_dataset_rows(dataset_key, params):
    dataset = DATASETS[dataset_key]
    table_name = dataset["table"]

    # Nama tabel berasal dari registry statis, bukan request user.
    sql = f"""
        SELECT
            data.*,
            wilayah.nama_wilayah,
            wilayah.tingkat_wilayah
        FROM "{table_name}" AS data
        LEFT JOIN "wilayah" AS wilayah
            ON data.kode_wilayah = wilayah.kode_wilayah
    """

    query_params = []

    if dataset["has_year"]:
        year = params.get("tahun")

        if year:
            try:
                year = int(year)
            except (TypeError, ValueError):
                raise ValueError("Parameter tahun harus berupa angka.")

            sql += " WHERE data.tahun = %s"
            query_params.append(year)

        sql += """
            ORDER BY data.tahun DESC, wilayah.nama_wilayah NULLS LAST, data.id
        """
    else:
        sql += """
            ORDER BY wilayah.nama_wilayah NULLS LAST, data.id
        """

    with connection.cursor() as cursor:
        cursor.execute(sql, query_params)
        field_names = [column[0] for column in cursor.description]
        rows = [
            dict(zip(field_names, row))
            for row in cursor.fetchall()
        ]

    # Pencarian dilakukan pada hasil data yang sudah diambil.
    search = (params.get("q") or "").strip().lower()

    if search:
        rows = [
            row
            for row in rows
            if any(
                search in str(value).lower()
                for value in row.values()
                if value is not None
            )
        ]

    return dataset, rows


class DataTablePermissionMixin:
    authentication_classes = [SessionAuthentication]
    permission_classes = [CategoryPermission]


class DataTableDatasetAPIView(
    DataTablePermissionMixin,
    APIView,
):
    def get(self, request):
        category_filter = request.query_params.get("category")

        datasets = []

        for key, item in DATASETS.items():
            if category_filter and item["category"] != category_filter:
                continue

            datasets.append({
                "key": key,
                "label": item["label"],
                "category": item["category"],
                "has_year": item["has_year"],
            })

        return Response({
            "categories": CATEGORY_NAMES,
            "available_years": AVAILABLE_YEARS,
            "datasets": datasets,
        })


class DataTableAPIView(
    DataTablePermissionMixin,
    APIView,
):
    def get(self, request):
        dataset_key = request.query_params.get("dataset")

        if not dataset_key:
            return Response(
                {"detail": "Parameter dataset wajib diisi."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if dataset_key not in DATASETS:
            return Response(
                {"detail": "Dataset tidak ditemukan."},
                status=status.HTTP_404_NOT_FOUND,
            )

        dataset_config = DATASETS[dataset_key]
        category_filter = request.query_params.get("category")

        if (
            category_filter
            and category_filter != dataset_config["category"]
        ):
            return Response(
                {"detail": "Dataset tidak termasuk kategori tersebut."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            dataset, rows = get_dataset_rows(
                dataset_key,
                request.query_params,
            )
        except ValueError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        unique_regions = {
            row.get("kode_wilayah")
            for row in rows
            if row.get("kode_wilayah")
        }

        return Response({
            "category": dataset["category"],
            "dataset": dataset_key,
            "dataset_label": dataset["label"],
            "columns": get_dataset_columns(dataset),
            "results": rows,
            "count": len(rows),
            "summary": {
                "total_records": len(rows),
                "wilayah_terdata": len(unique_regions),
            },
            "has_year": dataset["has_year"],
            "available_years": AVAILABLE_YEARS,
        })


class DataTableExportAPIView(
    DataTablePermissionMixin,
    APIView,
):
    def get(self, request):
        dataset_key = request.query_params.get("dataset")

        if not dataset_key or dataset_key not in DATASETS:
            return Response(
                {"detail": "Dataset tidak valid atau belum dipilih."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dataset_config = DATASETS[dataset_key]
        category_filter = request.query_params.get("category")

        if (
            category_filter
            and category_filter != dataset_config["category"]
        ):
            return Response(
                {"detail": "Dataset tidak termasuk kategori tersebut."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            dataset, rows = get_dataset_rows(
                dataset_key,
                request.query_params,
            )
        except ValueError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        columns = get_dataset_columns(dataset)

        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Data"

        headers = [column["label"] for column in columns]
        worksheet.append(headers)

        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill(
                fill_type="solid",
                fgColor="1F4E78",
            )
            cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
            )

        for row in rows:
            worksheet.append([
                row.get(column["key"])
                for column in columns
            ])

        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = worksheet.dimensions

        for column_cells in worksheet.columns:
            column_letter = column_cells[0].column_letter
            max_length = max(
                len(str(cell.value or ""))
                for cell in column_cells
            )
            worksheet.column_dimensions[column_letter].width = min(
                max(max_length + 2, 12),
                40,
            )

        output = BytesIO()
        workbook.save(output)
        output.seek(0)

        filename = f"{dataset_key}.xlsx"

        record_activity(
            request,
            "mengekspor tabel data ke Excel",
            f"{dataset['label']} ({filename})",
            "Pengolahan Data",
        )

        response = HttpResponse(
            output.getvalue(),
            content_type=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
        )
        response["Content-Disposition"] = (
            f'attachment; filename="{filename}"'
        )

        return response


class DataTableDeleteAPIView(
    DataTablePermissionMixin,
    APIView,
):
    """Hapus baris tertentu (row_id) atau seluruh data tahun tertentu pada tabel dataset."""

    def _can_delete(self, user):
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        return user.groups.filter(name__in=["Admin", "Operator"]).exists()

    def post(self, request):
        if not self._can_delete(request.user):
            return Response(
                {"detail": "Hanya Admin atau Operator yang dapat menghapus data tabel."},
                status=status.HTTP_403_FORBIDDEN,
            )

        dataset_key = (request.data.get("dataset") or "").strip()
        if not dataset_key or dataset_key not in DATASETS:
            return Response(
                {"detail": "Dataset tidak valid atau tidak ditemukan."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dataset = DATASETS[dataset_key]
        table_name = dataset["table"]
        row_id = request.data.get("row_id")
        tahun = request.data.get("tahun")
        scope = (request.data.get("scope") or "").strip()

        if scope == "dataset" and (tahun is None or str(tahun).strip() == ""):
            confirm_all_years = bool(request.data.get("confirm_all_years") is True)
            if dataset.get("has_year") and not confirm_all_years:
                return Response(
                    {
                        "detail": (
                            "Penghapusan seluruh tabel tanpa filter tahun ditolak demi keamanan data historis. "
                            "Sertakan parameter 'tahun' untuk menghapus data pada tahun tertentu saja."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )
            with connection.cursor() as cursor:
                cursor.execute(f'DELETE FROM public."{table_name}"')
                deleted = cursor.rowcount
            invalidate_situah_cache()
            rec_sync = _resync_recommendations_after_delete()
            record_activity(
                request,
                "menghapus seluruh data pada dataset",
                f"{dataset['label']} ({deleted} baris)",
                "Data Tabel",
            )
            return Response({
                "success": True,
                "deleted_count": deleted,
                "recommendations_synced": bool(rec_sync.get("success")),
                "message": f"Seluruh {deleted} baris data pada {dataset['label']} berhasil dihapus dan rekomendasi disinkronkan.",
            })

        if row_id is not None and str(row_id).strip() != "":
            try:
                row_id_int = int(row_id)
            except (TypeError, ValueError):
                return Response(
                    {"detail": "ID baris harus berupa angka."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            with connection.cursor() as cursor:
                cursor.execute(
                    f'DELETE FROM public."{table_name}" WHERE id = %s',
                    [row_id_int],
                )
                deleted = cursor.rowcount
            if deleted == 0:
                return Response(
                    {"detail": "Data baris tidak ditemukan atau sudah terhapus."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            invalidate_situah_cache()
            rec_sync = _resync_recommendations_after_delete()
            record_activity(
                request,
                "menghapus data tabel sektoral",
                f"{dataset['label']} (ID #{row_id_int})",
                "Data Tabel",
            )
            return Response({
                "success": True,
                "deleted_count": deleted,
                "recommendations_synced": bool(rec_sync.get("success")),
                "message": f"1 baris data pada {dataset['label']} berhasil dihapus dan rekomendasi disinkronkan.",
            })

        if dataset.get("has_year") and tahun is not None and str(tahun).strip() != "":
            try:
                tahun_int = int(tahun)
            except (TypeError, ValueError):
                return Response(
                    {"detail": "Parameter tahun tidak valid."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            with connection.cursor() as cursor:
                cursor.execute(
                    f'DELETE FROM public."{table_name}" WHERE tahun = %s',
                    [tahun_int],
                )
                deleted = cursor.rowcount
            invalidate_situah_cache(tahun=tahun_int)
            rec_sync = _resync_recommendations_after_delete()
            record_activity(
                request,
                "menghapus data tabel per tahun",
                f"{dataset['label']} Tahun {tahun_int} ({deleted} baris)",
                "Data Tabel",
            )
            return Response({
                "success": True,
                "deleted_count": deleted,
                "recommendations_synced": bool(rec_sync.get("success")),
                "message": f"{deleted} baris data {dataset['label']} tahun {tahun_int} berhasil dihapus dan rekomendasi disinkronkan.",
            })

        return Response(
            {"detail": "Sertakan 'row_id' atau 'tahun' untuk menghapus data."},
            status=status.HTTP_400_BAD_REQUEST,
        )
