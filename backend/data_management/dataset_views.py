import csv
import io
import logging
import re
from decimal import Decimal, InvalidOperation

from django.core.cache import cache
from django.db import connection, transaction
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from dashboard.audit import record_activity
from dashboard.recommendation_views import (
    jalankan_generator_rekomendasi,
    sync_all_ready_recommendations,
)
from prediction.data_adapter import (
    get_data_kesiapan_situah,
    get_dataset_completeness_summary,
)
from prediction.ml_service import (
    get_situah_engine,
    invalidate_situah_cache,
    run_situah_analysis,
)

from .data_table_views import DATASETS, FIELD_LABELS
from .models import Category, DatasetUpload, Wilayah


logger = logging.getLogger(__name__)


class DatasetProcessingPermission(BasePermission):
    """
    Admin, Operator, dan superuser dapat mengunggah, menginput, dan memproses data.
    Viewer hanya memiliki akses baca.
    """

    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.is_superuser:
            return True

        groups = set(user.groups.values_list("name", flat=True))
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return bool(groups & {"Admin", "Operator", "Viewer"})
        return bool(groups & {"Admin", "Operator"})


# Spesifikasi kolom & kunci upsert setiap dataset yang dipetakan ke tabel Postgres.
DATASET_INPUT_SPECS = {
    "bantuan_sosial": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "tahun",
            "jumlah_pbi_jk",
            "jumlah_bansos_pkh",
            "jumlah_bansos_sembako",
            "kemiskinan",
        ],
    },
    "pendapatan_penduduk": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "tahun",
            "jumlah_penduduk",
            "pendapatan_bulan",
            "pengeluaran_bulan",
        ],
    },
    "disabilitas": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KECAMATAN",
        "manual_fields": [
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
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
    "penduduk_jenis_kelamin": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "tahun",
            "laki_laki",
            "perempuan",
            "jumlah",
        ],
    },
    "pertumbuhan_penduduk": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [
            "laju_pertumbuhan_laki",
            "laju_pertumbuhan_perempuan",
            "laju_pertumbuhan_total",
        ],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
        "key_fields": ["kode_wilayah", "tahun", "kategori_pekerjaan"],
        "required_fields": ["kode_wilayah", "tahun", "kategori_pekerjaan"],
        "text_fields": ["kode_wilayah", "kategori_pekerjaan"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KECAMATAN",
        "manual_fields": [
            "tahun",
            "kategori_pekerjaan",
            "jumlah_laki_laki",
            "jumlah_perempuan",
            "jumlah",
        ],
    },
    "umur_penduduk": {
        "key_fields": ["kode_wilayah", "tahun", "kelompok_umur"],
        "required_fields": ["kode_wilayah", "tahun", "kelompok_umur"],
        "text_fields": ["kode_wilayah", "kelompok_umur"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "tahun",
            "kelompok_umur",
            "laki_laki",
            "perempuan",
            "jumlah",
        ],
    },
    "imunisasi": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "tahun",
            "jumlah_bayi_laki_laki",
            "jumlah_bayi_perempuan",
            "jumlah_bayi",
            "imunisasi_laki_laki",
            "imunisasi_perempuan",
            "total_bayi_terimunisasi",
        ],
    },
    "fasilitas_kesehatan": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KECAMATAN",
        "manual_fields": [
            "tahun",
            "rumah_sakit_umum",
            "rumah_sakit_khusus",
            "puskesmas_rawat_inap",
            "puskesmas_non_rawat_inap",
            "klinik_pratama",
            "posyandu",
        ],
    },
    "pelayanan_kesehatan": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
        "key_fields": ["kode_wilayah", "tahun", "nama_penyakit"],
        "required_fields": ["kode_wilayah", "nama_penyakit"],
        "text_fields": ["kode_wilayah", "nama_penyakit"],
        "decimal_fields": [],
        "wilayah_levels": ["KOTA", "KECAMATAN"],
        "default_wilayah_level": "KOTA",
        "manual_fields": [
            "tahun",
            "nama_penyakit",
            "jumlah_laki_laki",
            "jumlah_perempuan",
            "total_kasus",
        ],
    },
    "sekolah": {
        "key_fields": ["npsn", "tahun"],
        "required_fields": [
            "npsn",
            "nama_satuan_pendidikan",
            "jenjang_pendidikan",
            "kode_wilayah",
        ],
        "text_fields": [
            "kode_wilayah",
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
            "jenjang_pendidikan",
        ],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN"],
        "default_wilayah_level": "KECAMATAN",
        "manual_fields": [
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
        "key_fields": ["npsn", "tahun"],
        "required_fields": [
            "npsn",
            "nama_satuan_pendidikan",
            "kode_wilayah",
            "tahun",
        ],
        "text_fields": [
            "kode_wilayah",
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
        ],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
            "tahun",
            "ruang_kelas_baik",
            "ruang_kelas_rusak_ringan",
            "ruang_kelas_rusak_sedang",
            "ruang_kelas_rusak_berat",
            "ruang_perpus_baik",
            "ruang_perpus_rusak_ringan",
            "ruang_perpus_rusak_sedang",
            "ruang_perpus_rusak_berat",
            "ruang_guru_baik",
            "ruang_guru_rusak_ringan",
            "ruang_guru_rusak_sedang",
            "ruang_guru_rusak_berat",
            "ruang_tu_baik",
            "ruang_tu_rusak_ringan",
            "ruang_tu_rusak_sedang",
            "ruang_tu_rusak_berat",
            "data_toilet",
        ],
    },
    "putus_sekolah": {
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
        "key_fields": ["kode_wilayah", "tahun"],
        "required_fields": ["kode_wilayah"],
        "text_fields": ["kode_wilayah"],
        "decimal_fields": [],
        "wilayah_levels": ["KELURAHAN", "KECAMATAN", "KOTA"],
        "default_wilayah_level": "KELURAHAN",
        "manual_fields": [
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
}


def _format_size(num_bytes):
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def _time_ago(dt):
    if not dt:
        return "Baru saja"
    diff = timezone.now() - dt
    seconds = int(max(diff.total_seconds(), 0))
    if seconds < 60:
        return "Baru saja"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} menit lalu"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} jam lalu"
    return f"{hours // 24} hari lalu"


def _serialize_upload(item):
    return {
        "id": item.id,
        "name": item.name,
        "type": item.file_type,
        "size": item.size_label,
        "category": item.category,
        "datasetKey": item.dataset_key,
        "datasetLabel": DATASETS.get(item.dataset_key, {}).get("label", item.dataset_key),
        "uploader": item.uploader,
        "timeAgo": _time_ago(item.created_at),
        "status": item.status,
        "progress": item.progress,
        "rows": item.rows_count,
    }


def _to_int(val, *, field_name, allow_blank=True, default=0):
    if val is None or str(val).strip() == "":
        if allow_blank:
            return default
        raise ValueError(f"Kolom {field_name} wajib diisi.")
    text = str(val).strip().replace(" ", "")
    try:
        num = float(text)
    except ValueError:
        raise ValueError(f"Nilai '{val}' pada {field_name} bukan angka valid.")
    if not num.is_integer():
        raise ValueError(f"Nilai '{val}' pada {field_name} harus bilangan bulat.")
    ival = int(num)
    if ival < 0:
        raise ValueError(f"Nilai '{field_name}' tidak boleh negatif.")
    return ival


def _to_decimal(val, *, field_name):
    if val is None or str(val).strip() == "":
        return None
    text = str(val).strip().replace(",", ".")
    try:
        return float(Decimal(text))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Nilai '{val}' pada {field_name} bukan desimal valid.")


def _compute_derived_fields(dataset_key, record):
    if dataset_key == "disabilitas" and record.get("grand_total") is None:
        parts = [
            record.get("disabilitas_fisik") or 0,
            record.get("disabilitas_ganda_multi") or 0,
            record.get("disabilitas_intelektual") or 0,
            record.get("disabilitas_mental") or 0,
            record.get("disabilitas_sensorik_netra") or 0,
            record.get("disabilitas_sensorik_rungu") or 0,
            record.get("disabilitas_sensorik_wicara") or 0,
        ]
        record["grand_total"] = sum(parts)
    elif dataset_key == "penduduk_jenis_kelamin" and record.get("jumlah") is None:
        record["jumlah"] = (record.get("laki_laki") or 0) + (record.get("perempuan") or 0)
    elif dataset_key == "pekerjaan_penduduk" and record.get("jumlah") is None:
        record["jumlah"] = (record.get("jumlah_laki_laki") or 0) + (record.get("jumlah_perempuan") or 0)
    elif dataset_key == "umur_penduduk" and record.get("jumlah") is None:
        record["jumlah"] = (record.get("laki_laki") or 0) + (record.get("perempuan") or 0)
    elif dataset_key == "sekolah" and record.get("peserta_didik") is None:
        record["peserta_didik"] = (
            (record.get("peserta_didik_laki_laki") or 0)
            + (record.get("peserta_didik_perempuan") or 0)
        )
    elif dataset_key == "putus_sekolah" and record.get("total_putus_sekolah") is None:
        record["total_putus_sekolah"] = (
            (record.get("putus_sekolah_sd") or 0)
            + (record.get("putus_sekolah_smp") or 0)
            + (record.get("putus_sekolah_sma") or 0)
            + (record.get("putus_sekolah_smk") or 0)
        )
    elif dataset_key == "anak_lansia_terlantar":
        if record.get("anak_terlantar") is None:
            record["anak_terlantar"] = (record.get("anak_terlantar_terlayani") or 0) + (record.get("anak_terlantar_belum_terlayani") or 0)
        if record.get("lansia_terlantar") is None:
            record["lansia_terlantar"] = (record.get("lansia_terlantar_terlayani") or 0) + (record.get("lansia_terlantar_belum_terlayani") or 0)
        if record.get("total_terlantar") is None:
            record["total_terlantar"] = (record.get("anak_terlantar") or 0) + (record.get("lansia_terlantar") or 0)
        if record.get("total_terlayani") is None:
            record["total_terlayani"] = (record.get("anak_terlantar_terlayani") or 0) + (record.get("lansia_terlantar_terlayani") or 0)
        if record.get("total_belum_terlayani") is None:
            record["total_belum_terlayani"] = (record.get("anak_terlantar_belum_terlayani") or 0) + (record.get("lansia_terlantar_belum_terlayani") or 0)
    elif dataset_key == "pertumbuhan_penduduk":
        if record.get("jumlah_202302") is None:
            record["jumlah_202302"] = (
                (record.get("laki_laki_202302") or 0)
                + (record.get("perempuan_202302") or 0)
            )
        if record.get("jumlah_202401") is None:
            record["jumlah_202401"] = (
                (record.get("laki_laki_202401") or 0)
                + (record.get("perempuan_202401") or 0)
            )
    elif dataset_key == "imunisasi":
        if record.get("jumlah_bayi") is None:
            record["jumlah_bayi"] = (
                (record.get("jumlah_bayi_laki_laki") or 0)
                + (record.get("jumlah_bayi_perempuan") or 0)
            )
        if record.get("total_bayi_terimunisasi") is None:
            record["total_bayi_terimunisasi"] = (
                (record.get("imunisasi_laki_laki") or 0)
                + (record.get("imunisasi_perempuan") or 0)
            )
    elif dataset_key == "penyakit" and record.get("total_kasus") is None:
        record["total_kasus"] = (
            (record.get("jumlah_laki_laki") or 0)
            + (record.get("jumlah_perempuan") or 0)
        )
    elif dataset_key == "kerusakan_sarana_pendidikan":
        for prefix in ("ruang_kelas", "ruang_perpus", "ruang_guru", "ruang_tu"):
            total_key = f"{prefix}_rusak_total"
            if record.get(total_key) is None:
                record[total_key] = (
                    (record.get(f"{prefix}_rusak_ringan") or 0)
                    + (record.get(f"{prefix}_rusak_sedang") or 0)
                    + (record.get(f"{prefix}_rusak_berat") or 0)
                )
    return record


LABEL_TO_FIELD = {
    str(label).strip().lower(): field_key
    for field_key, label in FIELD_LABELS.items()
}

HEADER_ALIASES = {
    **LABEL_TO_FIELD,
    # Format laporan Excel Imunisasi Dasar Lengkap (multi-row header)
    "jumlah bayi - l": "jumlah_bayi_laki_laki",
    "jumlah bayi l": "jumlah_bayi_laki_laki",
    "jumlah bayi (l)": "jumlah_bayi_laki_laki",
    "jumlah bayi laki-laki": "jumlah_bayi_laki_laki",
    "jumlah bayi laki - laki": "jumlah_bayi_laki_laki",
    "jumlah bayi - p": "jumlah_bayi_perempuan",
    "jumlah bayi p": "jumlah_bayi_perempuan",
    "jumlah bayi (p)": "jumlah_bayi_perempuan",
    "jumlah bayi perempuan": "jumlah_bayi_perempuan",
    "jumlah bayi - l+p": "jumlah_bayi",
    "jumlah bayi l+p": "jumlah_bayi",
    "jumlah bayi (l+p)": "jumlah_bayi",
    "jumlah bayi": "jumlah_bayi",
    "imunisasi dasar lengkap - l": "imunisasi_laki_laki",
    "imunisasi dasar lengkap l": "imunisasi_laki_laki",
    "imunisasi dasar lengkap (l)": "imunisasi_laki_laki",
    "imunisasi dasar lengkap (idl) - l": "imunisasi_laki_laki",
    "idl - l": "imunisasi_laki_laki",
    "imunisasi l": "imunisasi_laki_laki",
    "imunisasi dasar lengkap - p": "imunisasi_perempuan",
    "imunisasi dasar lengkap p": "imunisasi_perempuan",
    "imunisasi dasar lengkap (p)": "imunisasi_perempuan",
    "imunisasi dasar lengkap (idl) - p": "imunisasi_perempuan",
    "idl - p": "imunisasi_perempuan",
    "imunisasi p": "imunisasi_perempuan",
    "imunisasi dasar lengkap - l+p": "total_bayi_terimunisasi",
    "imunisasi dasar lengkap l+p": "total_bayi_terimunisasi",
    "imunisasi dasar lengkap (l+p)": "total_bayi_terimunisasi",
    "imunisasi dasar lengkap (idl) - l+p": "total_bayi_terimunisasi",
    "idl - l+p": "total_bayi_terimunisasi",
    "imunisasi l+p": "total_bayi_terimunisasi",
    "imunisasi dasar lengkap": "total_bayi_terimunisasi",
    "ruang kelas rusak total": "ruang_kelas_rusak_total",
    # Pendapatan & Pengeluaran
    "rata_rata_pendapatan_per_kapita_bulan_rp": "pendapatan_bulan",
    "rata-rata pendapatan per kapita bulan rp": "pendapatan_bulan",
    "pendapatan_per_kapita_bulan_rp": "pendapatan_bulan",
    "rata_rata_pendapatan_bulan_rp": "pendapatan_bulan",
    "pengeluaran_per_kapita_bulan_rp": "pengeluaran_bulan",
    "pengeluaran_bulan_rp": "pengeluaran_bulan",
    # Fasilitas Kesehatan
    "jumlah rumah sakit umum": "rumah_sakit_umum",
    "jumlah rumah sakit khusus": "rumah_sakit_khusus",
    "jumlah puskesmas rawat inap": "puskesmas_rawat_inap",
    "jumlah puskesmas non rawat inap": "puskesmas_non_rawat_inap",
    "jumlah klinik pratama": "klinik_pratama",
    "jumlah posyandu": "posyandu",
    # Pertumbuhan Penduduk
    "kode wil": "kode_wilayah",
    "kode_wil": "kode_wilayah",
    "nama_wil": "nama_wilayah",
    "nama wil": "nama_wilayah",
    "lk_lpp": "laju_pertumbuhan_laki",
    "pr_lpp": "laju_pertumbuhan_perempuan",
    "jml_lpp": "laju_pertumbuhan_total",
}

DATASET_SPECIFIC_HEADER_ALIASES = {
    "sekolah": {
        "laki-laki": "peserta_didik_laki_laki",
        "laki laki": "peserta_didik_laki_laki",
        "perempuan": "peserta_didik_perempuan",
        "total": "peserta_didik",
    },
}

PEKERJAAN_CANONICAL = {
    "AGAMA DAN KEPERCAYAAN": "Agama dan Kepercayaan",
    "APARATUR/PEJABAT NEGARA": "Aparatur/Pejabat Negara",
    "BELUM/TIDAK BEKERJA": "Belum/Tidak Bekerja",
    "LAINNYA": "Lainnya",
    "NELAYAN": "Nelayan",
    "PELAJAR/MAHASISWA": "Pelajar/Mahasiswa",
    "PENSIUNAN": "Pensiunan",
    "PERTANIAN/PETERNAKAN": "Pertanian/Peternakan",
    "TENAGA KESEHATAN": "Tenaga Kesehatan",
    "TENAGA PENGAJAR": "Tenaga Pengajar",
    "WIRASWASTA": "Wiraswasta",
}

WILAYAH_HEADER_ALIASES = (
    "nama_wilayah",
    "wilayah",
    "kelurahan",
    "kecamatan",
    "desa",
    "kode",
    "kode wil",
    "kode_wil",
    "nama_wil",
    "nama wil",
    "puskesmas",
    "area layanan",
    "area_layanan",
)


def _norm_wilayah_name(raw_name):
    text = re.sub(r"\s+", " ", str(raw_name or "").strip().upper())
    for prefix in (
        "AREA LAYANAN PUSKESMAS ",
        "AREA LAYANAN ",
        "WILAYAH KERJA ",
        "PUSKESMAS ",
        "KELURAHAN ",
        "KEL. ",
        "KECAMATAN ",
        "KEC. ",
        "DESA ",
    ):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    if text == "SIMPANG TETAP DARUL IHSAN":
        return "SIMPANG TETAP DARUL ICHSAN"
    return text


def _build_wilayah_lookup():
    by_level_name = {}
    by_name = {}
    for w in Wilayah.objects.values("kode_wilayah", "nama_wilayah", "tingkat_wilayah"):
        kode = str(w["kode_wilayah"]).strip()
        lvl = str(w["tingkat_wilayah"] or "").strip().upper()
        norm = _norm_wilayah_name(w["nama_wilayah"])
        if not norm:
            continue
        by_level_name[(lvl, norm)] = kode
        by_name.setdefault(norm, []).append((lvl, kode))
        if norm.startswith("KOTA "):
            short = norm[5:].strip()
            by_level_name[(lvl, short)] = kode
            by_name.setdefault(short, []).append((lvl, kode))
    return {"by_level_name": by_level_name, "by_name": by_name}


def _resolve_kode_wilayah(row_lower, valid_wilayah_codes, wilayah_lookup, default_level="KELURAHAN", used_codes=None):
    for key in ("kode_wilayah", "kode", "kode wil", "kode_wil", "id_wilayah", "kode_kelurahan", "kode_kecamatan", "kode_desa"):
        raw = row_lower.get(key)
        if raw is not None and str(raw).strip() != "":
            code = str(raw).strip()
            if code.endswith(".0"):
                code = code[:-2]
            if code in valid_wilayah_codes:
                return code
            if key == "kode_wilayah":
                return None

    if callable(wilayah_lookup):
        wilayah_lookup = wilayah_lookup()
    if not wilayah_lookup:
        return None

    by_level = wilayah_lookup["by_level_name"]
    by_name = wilayah_lookup["by_name"]
    row_level = str(
        row_lower.get("tingkat_wilayah")
        or row_lower.get("tingkat")
        or row_lower.get("level")
        or ""
    ).strip().upper()

    for col_name, hint_level in (
        ("nama_wilayah", row_level),
        ("nama_wil", row_level),
        ("nama wil", row_level),
        ("wilayah", row_level),
        ("kelurahan", "KELURAHAN"),
        ("nama_kelurahan", "KELURAHAN"),
        ("desa", "KELURAHAN"),
        ("puskesmas", "KELURAHAN"),
        ("area layanan", "KELURAHAN"),
        ("area_layanan", "KELURAHAN"),
        ("kecamatan", "KECAMATAN"),
        ("nama_kecamatan", "KECAMATAN"),
        ("kota", "KOTA"),
        ("daerah", row_level),
    ):
        raw_name = row_lower.get(col_name)
        if raw_name is None or str(raw_name).strip() == "":
            continue
        norm = _norm_wilayah_name(raw_name)
        if not norm or norm in {"TOTAL", "JUMLAH", "REKAP", "ALL", "-"}:
            continue
        if hint_level and (hint_level, norm) in by_level:
            return by_level[(hint_level, norm)]
        candidates = by_name.get(norm) or []
        if len(candidates) == 1:
            return candidates[0][1]
        if len(candidates) > 1:
            if used_codes is not None:
                unused = [c for c in candidates if c[1] not in used_codes]
                if len(unused) == 1:
                    return unused[0][1]
                if unused:
                    for lvl, kode in unused:
                        if lvl == default_level:
                            return kode
                    return unused[0][1]
            for lvl, kode in candidates:
                if lvl == default_level:
                    return kode
            return candidates[0][1]
    return None


def _normalize_and_validate_row(
    dataset_key,
    raw_row,
    valid_wilayah_codes,
    wilayah_lookup=None,
    used_codes=None,
):
    dataset = DATASETS[dataset_key]
    spec = DATASET_INPUT_SPECS[dataset_key]

    allowed_cols = ["kode_wilayah", *dataset["fields"]]
    if dataset_key == "kerusakan_sarana_pendidikan":
        allowed_cols = [
            "kode_wilayah",
            "npsn",
            "nama_satuan_pendidikan",
            "bentuk_pendidikan",
            "status_sekolah",
            "tahun",
            *[f for f in dataset["fields"] if f not in {
                "npsn", "nama_satuan_pendidikan", "bentuk_pendidikan", "status_sekolah", "tahun"
            }],
        ]
    elif dataset_key == "sekolah":
        allowed_cols = ["kode_wilayah", *dataset["fields"]]

    cleaned = {}
    row_lower = {}
    ds_aliases = DATASET_SPECIFIC_HEADER_ALIASES.get(dataset_key, {})
    for k, v in raw_row.items():
        if k is None:
            continue
        key_l = re.sub(r"\s+", " ", str(k).strip().lower())
        row_lower[key_l] = v
        mapped = ds_aliases.get(key_l) or HEADER_ALIASES.get(key_l)
        if mapped and mapped not in row_lower:
            row_lower[mapped] = v

    if dataset_key == "sekolah" and not str(row_lower.get("jenjang_pendidikan") or "").strip():
        bentuk = str(row_lower.get("bentuk_pendidikan") or "").strip().upper()
        if bentuk:
            row_lower["jenjang_pendidikan"] = bentuk

    resolved_kode = _resolve_kode_wilayah(
        row_lower,
        valid_wilayah_codes,
        wilayah_lookup,
        default_level=spec.get("default_wilayah_level", "KELURAHAN"),
        used_codes=used_codes,
    )
    if resolved_kode:
        row_lower["kode_wilayah"] = resolved_kode
        if used_codes is not None:
            used_codes.add(resolved_kode)

    for field in spec["required_fields"]:
        val = row_lower.get(field)
        if val is None or str(val).strip() == "":
            if field == "kode_wilayah":
                raise ValueError(
                    "Kolom 'kode_wilayah' kosong dan nama wilayah tidak dikenali di master wilayah."
                )
            raise ValueError(f"Kolom wajib '{field}' kosong.")

    text_fields = set(spec["text_fields"])
    decimal_fields = set(spec["decimal_fields"])

    for col in allowed_cols:
        raw_val = row_lower.get(col)
        if col in text_fields:
            text = "" if raw_val is None else str(raw_val).strip()
            if col == "kode_wilayah":
                if text.endswith(".0"):
                    text = text[:-2]
                if text not in valid_wilayah_codes:
                    raise ValueError(f"kode_wilayah '{text}' tidak terdaftar di tabel wilayah.")
            if text == "" and col not in spec["required_fields"]:
                cleaned[col] = None
            else:
                cleaned[col] = text
        elif col in decimal_fields:
            cleaned[col] = _to_decimal(raw_val, field_name=col)
        else:
            is_total_auto = col in {
                "grand_total",
                "jumlah",
                "jumlah_202302",
                "jumlah_202401",
                "total_bayi_terimunisasi",
                "jumlah_bayi",
                "total_kasus",
                "peserta_didik",
                "total_putus_sekolah",
                "total_terlantar",
                "total_terlayani",
                "total_belum_terlayani",
                "ruang_kelas_rusak_total",
                "ruang_perpus_rusak_total",
                "ruang_guru_rusak_total",
                "ruang_tu_rusak_total",
            }
            if col == "tahun" and (raw_val is None or str(raw_val).strip() == ""):
                cleaned[col] = 2026
            elif is_total_auto and (raw_val is None or str(raw_val).strip() == ""):
                cleaned[col] = None
            elif col in spec["required_fields"]:
                cleaned[col] = _to_int(raw_val, field_name=col, allow_blank=False)
            else:
                cleaned[col] = _to_int(raw_val, field_name=col, allow_blank=True, default=0)

    return _compute_derived_fields(dataset_key, cleaned)


def _upsert_rows_into_db(dataset_key, rows):
    """
    Menyimpan (insert atau update) baris tervalidasi ke tabel PostgreSQL terkait secara batch.
    """
    if not rows:
        return 0

    dataset = DATASETS[dataset_key]
    table_name = dataset["table"]
    spec = DATASET_INPUT_SPECS[dataset_key]
    key_fields = spec["key_fields"]

    def _norm_key_tuple(row_dict):
        vals = []
        for kf in key_fields:
            v = row_dict.get(kf)
            if kf in ("npsn", "kode_wilayah", "kategori_pekerjaan", "kelompok_umur", "nama_penyakit"):
                vals.append(str(v or "").strip())
            else:
                vals.append(v)
        return tuple(vals)

    # Deduplikasi in-memory berdasarkan key_fields (ambil baris terbaru bila ada duplikat)
    deduped_map = {}
    for row in rows:
        deduped_map[_norm_key_tuple(row)] = row
    unique_rows = list(deduped_map.values())

    with transaction.atomic():
        with connection.cursor() as cursor:
            if dataset_key == "pekerjaan_penduduk":
                cursor.execute('SELECT kode_wilayah, nama_wilayah FROM public."wilayah"')
                wilayah_name_map = {str(k).strip(): str(n) for k, n in cursor.fetchall()}
                unique_rows = [
                    {**r, "nama_wilayah": wilayah_name_map.get(str(r["kode_wilayah"]).strip(), r["kode_wilayah"])}
                    if not r.get("nama_wilayah")
                    else r
                    for r in unique_rows
                ]

            if dataset_key == "kerusakan_sarana_pendidikan":
                tahun_list = sorted({int(r.get("tahun") or 2026) for r in unique_rows})
                cursor.execute(
                    'SELECT TRIM(npsn), tahun FROM public."sekolah" WHERE tahun = ANY(%s)',
                    [tahun_list],
                )
                existing_sekolah = {(str(n).strip(), int(t)) for n, t in cursor.fetchall()}
                missing_sekolah_params = []
                for row in unique_rows:
                    npsn = str(row["npsn"]).strip()
                    row_tahun = int(row.get("tahun") or 2026)
                    if (npsn, row_tahun) not in existing_sekolah:
                        existing_sekolah.add((npsn, row_tahun))
                        bentuk = row.get("bentuk_pendidikan") or "SD"
                        jenjang = "SD" if "SD" in str(bentuk).upper() else str(bentuk)[:30]
                        missing_sekolah_params.append((
                            npsn,
                            row_tahun,
                            row["nama_satuan_pendidikan"],
                            bentuk,
                            row.get("status_sekolah") or "NEGERI",
                            row["kode_wilayah"],
                            jenjang,
                            0,
                        ))
                if missing_sekolah_params:
                    cursor.executemany(
                        """
                        INSERT INTO public."sekolah"
                            (npsn, tahun, nama_satuan_pendidikan, bentuk_pendidikan, status_sekolah, kode_wilayah, jenjang_pendidikan, peserta_didik)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        missing_sekolah_params,
                    )

            key_select_cols = ", ".join(f'"{kf}"' for kf in key_fields)
            if "tahun" in key_fields:
                tahun_vals = sorted({int(r["tahun"]) for r in unique_rows if r.get("tahun") is not None})
                cursor.execute(
                    f'SELECT id, {key_select_cols} FROM public."{table_name}" WHERE "tahun" = ANY(%s)',
                    [tahun_vals],
                )
            else:
                cursor.execute(f'SELECT id, {key_select_cols} FROM public."{table_name}"')

            existing_by_key = {}
            for db_row in cursor.fetchall():
                rec_id = db_row[0]
                k_vals = []
                for kf, val in zip(key_fields, db_row[1:]):
                    if kf in ("npsn", "kode_wilayah", "kategori_pekerjaan", "kelompok_umur", "nama_penyakit"):
                        k_vals.append(str(val or "").strip())
                    else:
                        k_vals.append(val)
                existing_by_key[tuple(k_vals)] = rec_id

            all_cols = list(unique_rows[0].keys())
            non_key_cols = [c for c in all_cols if c not in key_fields]
            update_params = []
            insert_params = []

            for row in unique_rows:
                rec_id = existing_by_key.get(_norm_key_tuple(row))
                if rec_id is not None and non_key_cols:
                    update_params.append([row.get(col) for col in non_key_cols] + [rec_id])
                elif rec_id is None:
                    insert_params.append([row.get(col) for col in all_cols])

            if update_params and non_key_cols:
                set_clause = ", ".join(f'"{col}" = %s' for col in non_key_cols)
                cursor.executemany(
                    f'UPDATE public."{table_name}" SET {set_clause} WHERE id = %s',
                    update_params,
                )

            if insert_params:
                col_list = ", ".join(f'"{c}"' for c in all_cols)
                placeholders = ", ".join(["%s"] * len(all_cols))
                cursor.executemany(
                    f'INSERT INTO public."{table_name}" ({col_list}) VALUES ({placeholders})',
                    insert_params,
                )

    return len(unique_rows)


def _sync_downstream_pipeline(tahun=None, run_models=False):
    """
    Membersihkan dan menginvalidasi cache SITUAH serta memeriksa kesiapan tahun terdampak.
    Pemrosesan penuh model ML hanya dijalankan ketika data lengkap atau dipicu eksplisit.
    """
    invalidate_situah_cache(tahun=tahun)
    readiness = None
    if tahun is not None:
        try:
            readiness = get_data_kesiapan_situah(tahun=tahun)
        except Exception:
            logger.warning("Gagal memeriksa kesiapan tahun=%s pasca-upload.", tahun, exc_info=True)

    if not run_models:
        return {
            "success": True,
            "deferred": True,
            "status_analisis": (
                "siap_dijalankan"
                if (readiness and readiness.get("feature_ready"))
                else "menunggu_kelengkapan"
            ),
            "dibuat": 0,
            "diperbarui": 0,
            "jumlah_rekomendasi": 0,
            "readiness": readiness,
        }

    if readiness is not None and not readiness.get("feature_ready"):
        return {
            "success": False,
            "deferred": True,
            "status_analisis": "menunggu_kelengkapan",
            "dibuat": 0,
            "diperbarui": 0,
            "jumlah_rekomendasi": 0,
            "readiness": readiness,
        }

    try:
        res = (
            sync_all_ready_recommendations()
            if tahun is None
            else jalankan_generator_rekomendasi(tahun=tahun)
        )
        res["readiness"] = readiness
        return res
    except Exception:
        logger.warning("Generator rekomendasi otomatis mengalami kendala.", exc_info=True)
        return {
            "success": False,
            "dibuat": 0,
            "diperbarui": 0,
            "jumlah_rekomendasi": 0,
            "readiness": readiness,
        }


def _is_summary_footer_row(raw_row):
    row_lower_preview = {
        re.sub(r"\s+", " ", str(k).strip().lower()): ("" if v is None else str(v).strip())
        for k, v in raw_row.items()
        if k is not None
    }
    id_cols = (
        "kode_wilayah", "kode", "kode wil", "kode_wil", "id_wilayah", "npsn",
        "kecamatan", "nama_kecamatan", "desa", "kelurahan",
        "nama_kelurahan", "kota", "kabupaten/kota", "kabupaten",
    )
    label_cols = (
        "nama_satuan_pendidikan", "nama satuan pendidikan", "nama_wilayah",
        "nama_wil", "nama wil", "wilayah", "puskesmas", "nama", "no",
    )
    has_any_id = any(row_lower_preview.get(c) for c in id_cols)
    has_total_label = any(
        row_lower_preview.get(c, "").upper() in {"TOTAL", "JUMLAH", "GRAND TOTAL", "SUBTOTAL", "REKAP"}
        for c in label_cols
    )
    return not has_any_id and has_total_label


def _transform_uploaded_dataset(dataset_key, headers, raw_rows):
    """
    Menyesuaikan struktur wide-format (pekerjaan, umur) dan kolom tahun dinamis (pertumbuhan)
    agar cocok dengan skema tabel long PostgreSQL.
    """
    header_norms = {re.sub(r"\s+", " ", str(h).strip().lower()) for h in headers if h}

    if dataset_key == "pekerjaan_penduduk" and "kategori_pekerjaan" not in header_norms:
        cat_cols = {}
        passthrough_cols = []
        for h in headers:
            hn = re.sub(r"\s+", " ", str(h).strip())
            m = re.match(r"^(.+?)\s+(LK|PR|JML)$", hn, re.I)
            if m:
                cat_raw = re.sub(r"\s+", " ", m.group(1).strip().upper())
                suffix = m.group(2).upper()
                field_map = {"LK": "jumlah_laki_laki", "PR": "jumlah_perempuan", "JML": "jumlah"}
                cat_cols.setdefault(cat_raw, {})[field_map[suffix]] = h
            else:
                passthrough_cols.append(h)

        if len(cat_cols) >= 2:
            long_rows = []
            for r in raw_rows:
                if _is_summary_footer_row(r):
                    continue
                base = {c: r.get(c) for c in passthrough_cols}
                for cat_upper, col_map in cat_cols.items():
                    canon = PEKERJAAN_CANONICAL.get(cat_upper, cat_upper.title())
                    long_rows.append({
                        **base,
                        "kategori_pekerjaan": canon,
                        "jumlah_laki_laki": r.get(col_map.get("jumlah_laki_laki")) if col_map.get("jumlah_laki_laki") else None,
                        "jumlah_perempuan": r.get(col_map.get("jumlah_perempuan")) if col_map.get("jumlah_perempuan") else None,
                        "jumlah": r.get(col_map.get("jumlah")) if col_map.get("jumlah") else None,
                    })
            new_headers = [*passthrough_cols, "kategori_pekerjaan", "jumlah_laki_laki", "jumlah_perempuan", "jumlah"]
            return new_headers, long_rows

    if dataset_key == "umur_penduduk" and "kelompok_umur" not in header_norms:
        age_cols = {}
        passthrough_cols = []
        for h in headers:
            hn = re.sub(r"\s+", " ", str(h).strip())
            m = re.match(r"^(L|P|JML)\s+((?:\d{2}-\d{2})|\d{2}\+)$", hn, re.I)
            if m:
                prefix = m.group(1).upper()
                age_grp = m.group(2)
                field_map = {"L": "laki_laki", "P": "perempuan", "JML": "jumlah"}
                age_cols.setdefault(age_grp, {})[field_map[prefix]] = h
            else:
                passthrough_cols.append(h)

        if len(age_cols) >= 2:
            long_rows = []
            for r in raw_rows:
                if _is_summary_footer_row(r):
                    continue
                base = {c: r.get(c) for c in passthrough_cols}
                for age_grp, col_map in age_cols.items():
                    long_rows.append({
                        **base,
                        "kelompok_umur": age_grp,
                        "laki_laki": r.get(col_map.get("laki_laki")) if col_map.get("laki_laki") else None,
                        "perempuan": r.get(col_map.get("perempuan")) if col_map.get("perempuan") else None,
                        "jumlah": r.get(col_map.get("jumlah")) if col_map.get("jumlah") else None,
                    })
            new_headers = [*passthrough_cols, "kelompok_umur", "laki_laki", "perempuan", "jumlah"]
            return new_headers, long_rows

    if dataset_key == "pertumbuhan_penduduk" and "laki_laki_202302" not in header_norms:
        year_col_groups = {}
        for h in headers:
            hn = re.sub(r"\s+", " ", str(h).strip())
            m = re.match(r"^(LK|PR|JML)_(\d{4})$", hn, re.I)
            if m:
                prefix = m.group(1).upper()
                yr = int(m.group(2))
                year_col_groups.setdefault(yr, {})[prefix] = h

        if len(year_col_groups) >= 2:
            sorted_yrs = sorted(year_col_groups.keys())
            prev_cols = year_col_groups[sorted_yrs[-2]]
            curr_cols = year_col_groups[sorted_yrs[-1]]
            remapped_rows = []
            for r in raw_rows:
                nr = dict(r)
                if prev_cols.get("LK"):
                    nr["laki_laki_202302"] = r.get(prev_cols["LK"])
                if prev_cols.get("PR"):
                    nr["perempuan_202302"] = r.get(prev_cols["PR"])
                if prev_cols.get("JML"):
                    nr["jumlah_202302"] = r.get(prev_cols["JML"])
                if curr_cols.get("LK"):
                    nr["laki_laki_202401"] = r.get(curr_cols["LK"])
                if curr_cols.get("PR"):
                    nr["perempuan_202401"] = r.get(curr_cols["PR"])
                if curr_cols.get("JML"):
                    nr["jumlah_202401"] = r.get(curr_cols["JML"])

                # Skala persentase di DB tersimpan sebagai persen (misal 1.8581 bukan 0.018581)
                for src_key, dst_key, prev_c, curr_c in (
                    ("LK_LPP", "laju_pertumbuhan_laki", prev_cols.get("LK"), curr_cols.get("LK")),
                    ("PR_LPP", "laju_pertumbuhan_perempuan", prev_cols.get("PR"), curr_cols.get("PR")),
                    ("JML_LPP", "laju_pertumbuhan_total", prev_cols.get("JML"), curr_cols.get("JML")),
                ):
                    raw_lpp = None
                    for k_orig, v_orig in r.items():
                        if k_orig and str(k_orig).strip().upper() == src_key:
                            raw_lpp = v_orig
                            break
                    if raw_lpp is not None and str(raw_lpp).strip() != "":
                        try:
                            val = float(str(raw_lpp).replace("%", "").strip())
                            prev_v = float(r.get(prev_c) or 0) if prev_c else 0.0
                            curr_v = float(r.get(curr_c) or 0) if curr_c else 0.0
                            if prev_v > 0:
                                expected_ratio = (curr_v - prev_v) / prev_v
                                if abs(val) < 0.5 and abs(val - expected_ratio) < 0.02:
                                    val = round(val * 100.0, 4)
                            nr[dst_key] = val
                        except (TypeError, ValueError):
                            pass
                remapped_rows.append(nr)

            extra_headers = [
                "laki_laki_202302", "perempuan_202302", "jumlah_202302",
                "laki_laki_202401", "perempuan_202401", "jumlah_202401",
            ]
            new_headers = list(dict.fromkeys([*headers, *extra_headers]))
            return new_headers, remapped_rows

    return headers, raw_rows


def _detect_dataset_key(headers, category_hint=""):
    raw_headers = [re.sub(r"\s+", " ", str(h).strip()) for h in headers if h]
    header_set = set()
    for h in raw_headers:
        hl = h.lower()
        header_set.add(hl)
        if hl in HEADER_ALIASES:
            header_set.add(HEADER_ALIASES[hl])

    # Deteksi otomatis wide-format atau kolom tahun dinamis
    kerja_cats = {
        re.match(r"^(.+?)\s+(?:LK|PR|JML)$", h, re.I).group(1).strip().upper()
        for h in raw_headers
        if re.match(r"^(.+?)\s+(?:LK|PR|JML)$", h, re.I)
    }
    if len(kerja_cats) >= 3 and len(kerja_cats & set(PEKERJAAN_CANONICAL.keys())) >= 2:
        return "pekerjaan_penduduk"

    umur_grps = {
        m.group(1)
        for h in raw_headers
        if (m := re.match(r"^(?:L|P|JML)\s+((?:\d{2}-\d{2})|\d{2}\+)$", h, re.I))
    }
    if len(umur_grps) >= 3:
        return "umur_penduduk"

    pertumbuhan_yrs = {
        int(m.group(1))
        for h in raw_headers
        if (m := re.match(r"^(?:LK|PR|JML)_(\d{4})$", h, re.I))
    }
    if len(pertumbuhan_yrs) >= 2 and ({"laju_pertumbuhan_laki", "laju_pertumbuhan_total"} & header_set):
        return "pertumbuhan_penduduk"

    best_key = None
    best_score = (-1.0, -1.0)

    for key, config in DATASETS.items():
        ds_aliases = DATASET_SPECIFIC_HEADER_ALIASES.get(key, {})
        key_header_set = set(header_set)
        for h in raw_headers:
            hl = h.lower()
            if hl in ds_aliases:
                key_header_set.add(ds_aliases[hl])
        expected = {"kode_wilayah", *config["fields"]}
        raw_overlap = len(key_header_set & expected)
        if raw_overlap == 0:
            continue
        score_main = float(raw_overlap)
        if category_hint and config["category"].lower() == category_hint.lower():
            score_main += 0.5
        ratio = raw_overlap / max(1, len(expected))
        candidate_score = (score_main, ratio)
        if candidate_score > best_score:
            best_score = candidate_score
            best_key = key

    return best_key if best_score[0] >= 1 else None


def _parse_uploaded_file(uploaded_file):
    filename = uploaded_file.name.lower()
    raw_bytes = uploaded_file.read()

    if filename.endswith(".csv"):
        try:
            text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1")
        reader = csv.DictReader(io.StringIO(text))
        headers = [h.strip() for h in (reader.fieldnames or []) if h]
        rows = [
            {str(k).strip(): v for k, v in row.items() if k is not None}
            for row in reader
            if any(str(v or "").strip() for v in row.values())
        ]
        return headers, rows, "csv"

    if filename.endswith(".xlsx") or filename.endswith(".xls"):
        wb = load_workbook(io.BytesIO(raw_bytes), data_only=True)
        try:
            ws = wb.active
            all_rows = list(ws.iter_rows(values_only=True))
            if not all_rows:
                return [], [], "xlsx"

            max_cols = max((len(r) for r in all_rows), default=0)
            row1_merged_labels = {}
            vertical_row1_cols = set()
            has_horizontal_row1_merge = False

            for rng in ws.merged_cells.ranges:
                if rng.min_row == 1:
                    top_val = ws.cell(1, rng.min_col).value
                    top_str = str(top_val).strip() if top_val is not None else ""
                    if rng.max_col > rng.min_col:
                        has_horizontal_row1_merge = True
                        for c in range(rng.min_col, rng.max_col + 1):
                            row1_merged_labels[c] = top_str
                    elif rng.max_row >= 2 and rng.min_col == rng.max_col:
                        vertical_row1_cols.add(rng.min_col)
                        row1_merged_labels[rng.min_col] = top_str

            subheader_tokens = {"l", "p", "l+p", "% l", "% p", "% l+p", "lk", "pr", "jumlah", "%"}
            row2_cells = all_rows[1] if len(all_rows) >= 2 else ()
            row2_sub_hits = sum(
                1
                for cell in row2_cells
                if cell is not None and re.sub(r"\s+", " ", str(cell).strip().lower()) in subheader_tokens
            )
            is_multi_row_header = len(all_rows) >= 2 and (has_horizontal_row1_merge or row2_sub_hits >= 2)

            if is_multi_row_header:
                raw_headers = []
                last_group = ""
                for col_idx in range(max_cols):
                    c = col_idx + 1
                    r1_raw = row1_merged_labels.get(c)
                    if r1_raw is None:
                        r1_cell = all_rows[0][col_idx] if col_idx < len(all_rows[0]) else None
                        r1_raw = str(r1_cell).strip() if r1_cell is not None else ""
                    if r1_raw:
                        last_group = r1_raw
                    r2_cell = row2_cells[col_idx] if col_idx < len(row2_cells) else None
                    r2_str = str(r2_cell).strip() if r2_cell is not None else ""

                    if c in vertical_row1_cols or not r2_str:
                        raw_headers.append(r1_raw)
                    else:
                        group_name = r1_raw or last_group
                        if group_name and r2_str.lower() != group_name.lower():
                            raw_headers.append(f"{group_name} - {r2_str}")
                        else:
                            raw_headers.append(group_name or r2_str)
                data_rows = all_rows[2:]
            else:
                raw_headers = [
                    str(cell).strip() if cell is not None else ""
                    for cell in all_rows[0]
                ]
                data_rows = all_rows[1:]

            indexed_headers = [(idx, h) for idx, h in enumerate(raw_headers) if h]
            headers = [h for _, h in indexed_headers]
            rows = []
            for raw_row in data_rows:
                if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
                    continue
                row_dict = {}
                for idx, col_name in indexed_headers:
                    row_dict[col_name] = raw_row[idx] if idx < len(raw_row) else None
                rows.append(row_dict)
            return headers, rows, "xlsx"
        finally:
            wb.close()

    raise ValueError("Format berkas harus .csv atau .xlsx.")


class DatasetSchemaAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def get(self, request):
        wilayah_rows = list(
            Wilayah.objects.order_by("tingkat_wilayah", "nama_wilayah").values(
                "kode_wilayah",
                "nama_wilayah",
                "tingkat_wilayah",
            )
        )

        schemas = []
        for key, config in DATASETS.items():
            spec = DATASET_INPUT_SPECS[key]
            fields = [
                {
                    "key": field_key,
                    "label": FIELD_LABELS.get(field_key, field_key.replace("_", " ").title()),
                    "type": (
                        "text"
                        if field_key in spec["text_fields"]
                        else "decimal"
                        if field_key in spec["decimal_fields"]
                        else "integer"
                    ),
                    "required": field_key in spec["required_fields"],
                }
                for field_key in spec["manual_fields"]
            ]
            schemas.append({
                "key": key,
                "label": config["label"],
                "category": config["category"],
                "has_year": config["has_year"],
                "wilayah_levels": spec["wilayah_levels"],
                "default_wilayah_level": spec["default_wilayah_level"],
                "key_fields": spec["key_fields"],
                "template_columns": ["kode_wilayah", *spec["manual_fields"]],
                "fields": fields,
            })

        return Response({
            "schemas": schemas,
            "wilayah": wilayah_rows,
        })


class DatasetListAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def get(self, request):
        uploads = DatasetUpload.objects.all()[:50]
        return Response({
            "results": [_serialize_upload(item) for item in uploads],
        })


class DatasetUploadAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]
    parser_classes = [MultiPartParser, FormParser]

    MAX_FILE_SIZE = 15 * 1024 * 1024

    def post(self, request):
        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return Response(
                {"detail": "Unggah berkas CSV atau Excel menggunakan field 'file'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if uploaded_file.size > self.MAX_FILE_SIZE:
            return Response(
                {"detail": "Ukuran berkas melebihi batas 15 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        category_hint = (request.data.get("category") or "").strip()
        requested_dataset = (request.data.get("dataset") or "").strip()
        raw_tahun = (request.data.get("tahun") or "").strip()
        target_year = None
        if raw_tahun:
            try:
                parsed_year = int(raw_tahun)
                if 2000 <= parsed_year <= 2100:
                    target_year = parsed_year
                else:
                    return Response(
                        {"detail": "Tahun data harus berada antara 2000 hingga 2100."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
            except ValueError:
                return Response(
                    {"detail": "Parameter tahun tidak valid."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            headers, raw_rows, file_type = _parse_uploaded_file(uploaded_file)
        except Exception as exc:
            return Response(
                {"detail": f"Gagal membaca berkas: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not headers or not raw_rows:
            return Response(
                {"detail": "Berkas kosong atau tidak memiliki header dan baris data."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        dataset_key = (
            requested_dataset
            if requested_dataset in DATASETS
            else _detect_dataset_key(headers, category_hint=category_hint)
        )

        if not dataset_key or dataset_key not in DATASETS:
            return Response(
                {
                    "detail": (
                        "Kolom berkas tidak cocok dengan skema tabel manapun. "
                        "Silakan pilih Dataset Target atau unduh template CSV."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        headers, raw_rows = _transform_uploaded_dataset(dataset_key, headers, raw_rows)

        dataset_config = DATASETS[dataset_key]
        ds_aliases = DATASET_SPECIFIC_HEADER_ALIASES.get(dataset_key, {})
        expected_cols = {"kode_wilayah", *dataset_config["fields"]}
        header_lower = set()
        for h in headers:
            hl = re.sub(r"\s+", " ", str(h).strip().lower())
            header_lower.add(hl)
            if hl in ds_aliases:
                header_lower.add(ds_aliases[hl])
            if hl in HEADER_ALIASES:
                header_lower.add(HEADER_ALIASES[hl])
        if dataset_key == "sekolah" and (
            "bentuk_pendidikan" in header_lower or "bentuk pendidikan" in header_lower
        ):
            header_lower.add("jenjang_pendidikan")
        if target_year is not None and dataset_config.get("has_year") and "tahun" in expected_cols:
            header_lower.add("tahun")
        if any(alias in header_lower for alias in WILAYAH_HEADER_ALIASES):
            header_lower.add("kode_wilayah")
        matched_columns = len(header_lower & expected_cols)
        total_columns = len(expected_cols)

        metric_expected = expected_cols - {"kode_wilayah", "tahun"}
        if metric_expected and len(header_lower & metric_expected) == 0:
            return Response(
                {
                    "detail": (
                        f"Header berkas tidak cocok dengan kolom indikator pada skema {dataset_config['label']} "
                        f"(0 kolom indikator terbaca). Periksa nama header atau unduh template agar data tidak tersimpan sebagai angka 0."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_wilayah_codes = set(
            Wilayah.objects.values_list("kode_wilayah", flat=True)
        )
        _lookup_cache = {}

        def _lazy_wilayah_lookup():
            if "data" not in _lookup_cache:
                _lookup_cache["data"] = _build_wilayah_lookup()
            return _lookup_cache["data"]

        used_codes = set()

        parsed_rows = []
        rejected_details = []
        processed_row_count = 0
        for idx, raw_row in enumerate(raw_rows, start=2):
            if _is_summary_footer_row(raw_row):
                continue

            processed_row_count += 1
            row_input = (
                {**raw_row, "tahun": target_year}
                if (target_year is not None and dataset_config.get("has_year"))
                else raw_row
            )
            try:
                parsed_rows.append(
                    _normalize_and_validate_row(
                        dataset_key,
                        row_input,
                        valid_wilayah_codes,
                        wilayah_lookup=_lazy_wilayah_lookup,
                        used_codes=used_codes,
                    )
                )
            except ValueError as exc:
                rejected_details.append({
                    "baris": idx,
                    "error": str(exc),
                })

        total_rows = processed_row_count
        valid_count = len(parsed_rows)
        rejected_count = len(rejected_details)
        match_pct = round((valid_count / total_rows * 100), 1) if total_rows else 0.0

        all_raw_cols = list(raw_rows[0].keys())
        prioritized_cols = [
            col
            for col in all_raw_cols
            if (
                re.sub(r"\s+", " ", str(col).strip().lower()) in expected_cols
                or HEADER_ALIASES.get(re.sub(r"\s+", " ", str(col).strip().lower())) in expected_cols
                or re.sub(r"\s+", " ", str(col).strip().lower()) in WILAYAH_HEADER_ALIASES
            )
        ]
        preview_cols = prioritized_cols[:8] if prioritized_cols else all_raw_cols[:8]
        for col in all_raw_cols:
            if len(preview_cols) >= 8:
                break
            if col not in preview_cols:
                preview_cols.append(col)
        preview_rows = [
            {col: raw_row.get(col) for col in preview_cols}
            for raw_row in raw_rows[:5]
        ]

        match_report = {
            "matchedColumns": matched_columns,
            "totalColumns": total_columns,
            "validRows": valid_count,
            "rejectedRows": rejected_count,
            "matchPercentage": match_pct,
            "rejectedDetails": rejected_details[:20],
            "note": (
                f"{rejected_count} baris ditolak: {rejected_details[0]['error']}"
                if rejected_details
                else f"Seluruh {valid_count} baris valid dan siap disimpan ke tabel {dataset_config['label']}."
            ),
        }

        uploader_name = (
            request.user.first_name.strip()
            or request.user.username
            or "Admin"
        )

        upload_obj = DatasetUpload.objects.create(
            name=uploaded_file.name,
            file_type=file_type,
            size_label=_format_size(uploaded_file.size),
            category=dataset_config["category"],
            dataset_key=dataset_key,
            uploader=uploader_name,
            status="ready" if valid_count > 0 else "error",
            progress=100,
            rows_count=valid_count,
            preview_json={
                "columns": preview_cols,
                "rows": preview_rows,
            },
            match_report_json=match_report,
            parsed_rows_json=parsed_rows,
        )

        record_activity(
            request,
            "mengunggah berkas dataset baru",
            upload_obj.name,
            "Pengolahan Data",
        )

        return Response(_serialize_upload(upload_obj), status=status.HTTP_201_CREATED)


class DatasetManualInputAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]
    parser_classes = [JSONParser]

    def post(self, request):
        dataset_key = (request.data.get("dataset") or "").strip()
        raw_values = request.data.get("data") or {}

        if dataset_key not in DATASETS:
            return Response(
                {"detail": "Dataset target tidak valid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(raw_values, dict):
            return Response(
                {"detail": "Format payload data tidak valid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        valid_wilayah_codes = set(
            Wilayah.objects.values_list("kode_wilayah", flat=True)
        )

        try:
            normalized = _normalize_and_validate_row(
                dataset_key,
                raw_values,
                valid_wilayah_codes,
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        saved_count = _upsert_rows_into_db(dataset_key, [normalized])
        rec_summary = _sync_downstream_pipeline()

        dataset_config = DATASETS[dataset_key]
        uploader_name = (
            request.user.first_name.strip()
            or request.user.username
            or "Admin"
        )

        preview_cols = list(normalized.keys())[:8]
        upload_obj = DatasetUpload.objects.create(
            name=f"Input Manual - {dataset_config['label']} ({normalized.get('kode_wilayah') or normalized.get('npsn')})",
            file_type="manual",
            size_label="1 baris",
            category=dataset_config["category"],
            dataset_key=dataset_key,
            uploader=uploader_name,
            status="success",
            progress=100,
            rows_count=saved_count,
            preview_json={
                "columns": preview_cols,
                "rows": [{c: normalized.get(c) for c in preview_cols}],
            },
            match_report_json={
                "matchedColumns": len(normalized),
                "totalColumns": len(normalized),
                "validRows": 1,
                "rejectedRows": 0,
                "matchPercentage": 100.0,
                "rejectedDetails": [],
                "note": f"Data manual tersimpan ke tabel {dataset_config['label']} dan seluruh modul analitik telah diperbarui.",
            },
            parsed_rows_json=[normalized],
        )

        record_activity(
            request,
            "menginput data sektoral secara manual",
            upload_obj.name,
            "Pengolahan Data",
        )

        return Response(
            {
                "success": True,
                "message": "Data baru berhasil disimpan dan disinkronkan ke Data Table, Analisis, Insight, dan Rekomendasi.",
                "dataset": _serialize_upload(upload_obj),
                "rows_saved": saved_count,
                "recommendations": rec_summary,
            },
            status=status.HTTP_201_CREATED,
        )


class DatasetPreviewAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def get(self, request, pk):
        try:
            upload_obj = DatasetUpload.objects.get(pk=pk)
        except DatasetUpload.DoesNotExist:
            return Response(
                {"detail": "Berkas dataset tidak ditemukan."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(upload_obj.preview_json or {"columns": [], "rows": []})


class DatasetMatchReportAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def get(self, request, pk):
        try:
            upload_obj = DatasetUpload.objects.get(pk=pk)
        except DatasetUpload.DoesNotExist:
            return Response(
                {"detail": "Berkas dataset tidak ditemukan."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(upload_obj.match_report_json or {})


class DatasetProcessAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def post(self, request, pk):
        try:
            upload_obj = DatasetUpload.objects.get(pk=pk)
        except DatasetUpload.DoesNotExist:
            return Response(
                {"detail": "Berkas dataset tidak ditemukan."},
                status=status.HTTP_404_NOT_FOUND,
            )

        rows = upload_obj.parsed_rows_json or []
        if not rows:
            return Response(
                {"detail": "Tidak ada baris valid untuk disimpan ke database."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            saved_count = _upsert_rows_into_db(upload_obj.dataset_key, rows)
            upload_obj.status = "success"
            upload_obj.progress = 100
            upload_obj.rows_count = saved_count
            upload_obj.save(update_fields=["status", "progress", "rows_count", "updated_at"])

            Category.objects.filter(name=upload_obj.category).update(
                total_files=DatasetUpload.objects.filter(
                    category=upload_obj.category,
                    status="success",
                ).count()
            )

            affected_years = sorted({int(r["tahun"]) for r in rows if r.get("tahun") is not None})
            affected_year = affected_years[-1] if len(affected_years) == 1 else None
            rec_summary = _sync_downstream_pipeline(tahun=affected_year, run_models=False)

            record_activity(
                request,
                "memproses dataset ke database",
                f"{upload_obj.name} ({saved_count} baris)",
                "Pengolahan Data",
            )
        except Exception as exc:
            logger.exception("Gagal memproses dataset id=%s (%s) ke PostgreSQL.", pk, upload_obj.dataset_key)
            err_lower = str(exc).lower()
            is_timeout = any(
                tok in err_lower
                for tok in ("timeout", "connection", "echeckouttimeout", "authentication did not complete")
            )
            return Response(
                {
                    "success": False,
                    "detail": (
                        "Koneksi ke database timeout saat menyimpan data. Silakan coba klik Proses & Simpan Data kembali."
                        if is_timeout
                        else f"Gagal menyimpan dataset ke database: {exc}"
                    ),
                },
                status=(
                    status.HTTP_503_SERVICE_UNAVAILABLE
                    if is_timeout
                    else status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )

        readiness_info = rec_summary.get("readiness") if isinstance(rec_summary, dict) else None
        status_note = (
            "Data berhasil disimpan ke database; 12 indikator tahun tersebut siap dijalankan pada menu Manajemen Dataset."
            if (readiness_info and readiness_info.get("feature_ready"))
            else "Data berhasil disimpan ke database tanpa mengganggu analisis tahun sebelumnya. Model menunggu kelengkapan indikator sektor lainnya."
        )

        return Response({
            "success": True,
            "message": status_note,
            "rows_saved": saved_count,
            "tahun_terdampak": affected_years,
            "dataset": _serialize_upload(upload_obj),
            "recommendations": rec_summary,
        })


class DatasetDeleteAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def delete(self, request, pk):
        try:
            upload_obj = DatasetUpload.objects.get(pk=pk)
        except DatasetUpload.DoesNotExist:
            return Response(
                {"detail": "Berkas dataset tidak ditemukan."},
                status=status.HTTP_404_NOT_FOUND,
            )
        deleted_name = upload_obj.name
        upload_obj.delete()
        record_activity(
            request,
            "menghapus berkas dataset dari antrean",
            deleted_name,
            "Pengolahan Data",
        )
        return Response({"success": True, "detail": "Berkas berhasil dihapus."})


class DatasetSyncSidatinAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def post(self, request):
        rec_summary = _sync_downstream_pipeline(run_models=True)
        record_activity(
            request,
            "menyinkronkan data sektoral SIDATIN & model analisis",
            f"{rec_summary.get('jumlah_rekomendasi', 0)} rekomendasi",
            "Pengolahan Data",
        )
        return Response({
            "success": True,
            "syncedRecords": rec_summary.get("jumlah_rekomendasi", 0),
            "recommendations": rec_summary,
        })


class DatasetCompletenessAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def get(self, request):
        raw_tahun = request.query_params.get("tahun")
        tahun = None
        if raw_tahun not in (None, ""):
            try:
                tahun = int(str(raw_tahun).strip())
            except (TypeError, ValueError):
                return Response(
                    {"success": False, "detail": "Parameter tahun harus berupa angka bulat."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            summary = get_dataset_completeness_summary(tahun=tahun)
            return Response({"success": True, **summary})
        except Exception:
            logger.exception("Gagal memuat ringkasan kelengkapan dataset SITUAH.")
            return Response(
                {"success": False, "detail": "Gagal memeriksa kelengkapan data di PostgreSQL."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class DatasetRunAnalysisAPIView(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [DatasetProcessingPermission]

    def post(self, request):
        raw_tahun = request.data.get("tahun")
        skenario_bobot = str(request.data.get("skenario_bobot") or "BOBOT_SETARA").strip()
        if raw_tahun in (None, ""):
            return Response(
                {"success": False, "detail": "Tahun analisis wajib dipilih."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            tahun = int(str(raw_tahun).strip())
        except (TypeError, ValueError):
            return Response(
                {"success": False, "detail": "Tahun harus berupa angka bulat."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        engine = get_situah_engine()
        if skenario_bobot not in engine.topsis["bobot_skenario"]:
            return Response(
                {"success": False, "detail": f"Skenario bobot tidak tersedia: {skenario_bobot}"},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        try:
            readiness = get_data_kesiapan_situah(tahun=tahun)
            if not readiness.get("feature_ready"):
                return Response(
                    {
                        "success": False,
                        "detail": readiness.get("pesan") or "Dataset belum lengkap untuk pemrosesan model.",
                        "readiness": readiness,
                    },
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            invalidate_situah_cache(tahun=tahun)
            analysis_out = run_situah_analysis(
                tahun=tahun,
                skenario_bobot=skenario_bobot,
                force_refresh=True,
            )
            rec_summary = jalankan_generator_rekomendasi(
                tahun=tahun,
                skenario_bobot=skenario_bobot,
            )
            if not rec_summary.get("success", True):
                return Response(
                    {
                        "success": False,
                        "detail": rec_summary.get("detail") or "Gagal menyinkronkan rekomendasi ke database.",
                        "recommendations": rec_summary,
                    },
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            record_activity(
                request,
                "menjalankan pemrosesan model multisektor SITUAH",
                f"Tahun {tahun} ({len(analysis_out.get('analisis', []))} kelurahan)",
                "Pengolahan Data",
            )
            return Response({
                "success": True,
                "tahun": tahun,
                "skenario_bobot": skenario_bobot,
                "message": f"Analisis multisektor SITUAH tahun {tahun} berhasil dijalankan pada {len(analysis_out.get('analisis', []))} kelurahan.",
                "jumlah_kelurahan": len(analysis_out.get("analisis", [])),
                "jumlah_rekomendasi": len(analysis_out.get("rekomendasi", [])),
                "recommendations": rec_summary,
                "readiness": readiness,
            })
        except ValueError as exc:
            return Response(
                {"success": False, "detail": str(exc)},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except Exception as exc:
            logger.exception("Gagal menjalankan pemrosesan model multisektor tahun=%s.", tahun)
            err_lower = str(exc).lower()
            is_db_conn = any(
                tok in err_lower
                for tok in ("timeout", "connection", "echeckouttimeout", "authentication did not complete")
            )
            return Response(
                {
                    "success": False,
                    "detail": (
                        "Koneksi ke database PostgreSQL/Supabase sedang timeout. Silakan coba jalankan ulang analisis beberapa saat lagi."
                        if is_db_conn
                        else f"Terjadi kesalahan saat menjalankan model multisektor: {exc}"
                    ),
                },
                status=(
                    status.HTTP_503_SERVICE_UNAVAILABLE
                    if is_db_conn
                    else status.HTTP_500_INTERNAL_SERVER_ERROR
                ),
            )
