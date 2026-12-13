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
from dashboard.recommendation_views import jalankan_generator_rekomendasi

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


def _norm_wilayah_name(raw_name):
    text = re.sub(r"\s+", " ", str(raw_name or "").strip().upper())
    for prefix in ("KELURAHAN ", "KEL. ", "KECAMATAN ", "KEC. ", "DESA "):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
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
    for key in ("kode_wilayah", "kode", "id_wilayah", "kode_kelurahan", "kode_kecamatan", "kode_desa"):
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
        ("wilayah", row_level),
        ("kelurahan", "KELURAHAN"),
        ("nama_kelurahan", "KELURAHAN"),
        ("desa", "KELURAHAN"),
        ("kecamatan", "KECAMATAN"),
        ("nama_kecamatan", "KECAMATAN"),
        ("kota", "KOTA"),
        ("daerah", row_level),
    ):
        raw_name = row_lower.get(col_name)
        if raw_name is None or str(raw_name).strip() == "":
            continue
        norm = _norm_wilayah_name(raw_name)
        if not norm:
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
    for k, v in raw_row.items():
        if k is None:
            continue
        key_l = str(k).strip().lower()
        row_lower[key_l] = v
        mapped = LABEL_TO_FIELD.get(key_l)
        if mapped and mapped not in row_lower:
            row_lower[mapped] = v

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
    Menyimpan (insert atau update) baris tervalidasi ke tabel PostgreSQL terkait.
    """
    if not rows:
        return 0

    dataset = DATASETS[dataset_key]
    table_name = dataset["table"]
    spec = DATASET_INPUT_SPECS[dataset_key]
    key_fields = spec["key_fields"]

    saved_count = 0
    with transaction.atomic():
        with connection.cursor() as cursor:
            for row in rows:
                if dataset_key == "pekerjaan_penduduk" and not row.get("nama_wilayah"):
                    cursor.execute(
                        'SELECT nama_wilayah FROM public."wilayah" WHERE kode_wilayah = %s LIMIT 1',
                        [row["kode_wilayah"]],
                    )
                    w_row = cursor.fetchone()
                    row = {**row, "nama_wilayah": w_row[0] if w_row else row["kode_wilayah"]}

                if dataset_key == "kerusakan_sarana_pendidikan":
                    npsn = row["npsn"]
                    row_tahun = row.get("tahun") or 2026
                    cursor.execute(
                        'SELECT 1 FROM public."sekolah" WHERE TRIM(npsn) = %s AND tahun = %s LIMIT 1',
                        [npsn, row_tahun],
                    )
                    if cursor.fetchone() is None:
                        bentuk = row.get("bentuk_pendidikan") or "SD"
                        jenjang = "SD" if "SD" in str(bentuk).upper() else str(bentuk)[:30]
                        cursor.execute(
                            """
                            INSERT INTO public."sekolah"
                                (npsn, tahun, nama_satuan_pendidikan, bentuk_pendidikan, status_sekolah, kode_wilayah, jenjang_pendidikan, peserta_didik)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            [
                                npsn,
                                row_tahun,
                                row["nama_satuan_pendidikan"],
                                bentuk,
                                row.get("status_sekolah") or "NEGERI",
                                row["kode_wilayah"],
                                jenjang,
                                0,
                            ],
                        )

                where_clause = " AND ".join(f'"{kf}" = %s' for kf in key_fields)
                where_params = [row[kf] for kf in key_fields]

                cursor.execute(
                    f'SELECT id FROM public."{table_name}" WHERE {where_clause} LIMIT 1',
                    where_params,
                )
                existing = cursor.fetchone()

                non_key_cols = [c for c in row.keys() if c not in key_fields]

                if existing and non_key_cols:
                    set_clause = ", ".join(f'"{col}" = %s' for col in non_key_cols)
                    update_params = [row[col] for col in non_key_cols] + [existing[0]]
                    cursor.execute(
                        f'UPDATE public."{table_name}" SET {set_clause} WHERE id = %s',
                        update_params,
                    )
                elif not existing:
                    cols = list(row.keys())
                    col_list = ", ".join(f'"{c}"' for c in cols)
                    placeholders = ", ".join(["%s"] * len(cols))
                    cursor.execute(
                        f'INSERT INTO public."{table_name}" ({col_list}) VALUES ({placeholders})',
                        [row[c] for c in cols],
                    )

                saved_count += 1

    return saved_count


def _sync_downstream_pipeline():
    """
    Membersihkan cache backend dan memperbarui rekomendasi lintas sektor
    agar Data Table, Analisis, Insight, dan Rekomendasi sinkron otomatis.
    """
    cache.clear()
    try:
        return jalankan_generator_rekomendasi()
    except Exception:
        logger.warning("Generator rekomendasi otomatis mengalami kendala.", exc_info=True)
        return {
            "success": False,
            "dibuat": 0,
            "diperbarui": 0,
            "jumlah_rekomendasi": 0,
        }


def _detect_dataset_key(headers, category_hint=""):
    header_set = set()
    for h in headers:
        if not h:
            continue
        hl = str(h).strip().lower()
        header_set.add(hl)
        if hl in LABEL_TO_FIELD:
            header_set.add(LABEL_TO_FIELD[hl])
    best_key = None
    best_score = -1

    for key, config in DATASETS.items():
        expected = {"kode_wilayah", *config["fields"]}
        overlap = len(header_set & expected)
        if category_hint and config["category"].lower() == category_hint.lower():
            overlap += 0.5
        if overlap > best_score:
            best_score = overlap
            best_key = key

    return best_key if best_score >= 1 else None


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
        wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        ws = wb.active
        all_rows = list(ws.iter_rows(values_only=True))
        if not all_rows:
            return [], [], "xlsx"
        headers = [str(cell).strip() if cell is not None else "" for cell in all_rows[0]]
        headers = [h for h in headers if h]
        rows = []
        for raw_row in all_rows[1:]:
            if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
                continue
            row_dict = {}
            for idx, col_name in enumerate(headers):
                row_dict[col_name] = raw_row[idx] if idx < len(raw_row) else None
            rows.append(row_dict)
        return headers, rows, "xlsx"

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

        dataset_config = DATASETS[dataset_key]
        expected_cols = {"kode_wilayah", *dataset_config["fields"]}
        header_lower = set()
        for h in headers:
            hl = h.lower()
            header_lower.add(hl)
            if hl in LABEL_TO_FIELD:
                header_lower.add(LABEL_TO_FIELD[hl])
        if any(
            alias in header_lower
            for alias in ("nama_wilayah", "wilayah", "kelurahan", "kecamatan", "desa", "kode")
        ):
            header_lower.add("kode_wilayah")
        matched_columns = len(header_lower & expected_cols)
        total_columns = len(expected_cols)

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
        for idx, raw_row in enumerate(raw_rows, start=2):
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

        total_rows = len(raw_rows)
        valid_count = len(parsed_rows)
        rejected_count = len(rejected_details)
        match_pct = round((valid_count / total_rows * 100), 1) if total_rows else 0.0

        preview_cols = list(raw_rows[0].keys())[:8]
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

        rec_summary = _sync_downstream_pipeline()

        record_activity(
            request,
            "memproses dataset ke database dan analisis",
            f"{upload_obj.name} ({saved_count} baris)",
            "Pengolahan Data",
        )

        return Response({
            "success": True,
            "message": "Data berhasil disimpan ke database dan disinkronkan ke seluruh modul.",
            "rows_saved": saved_count,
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
        rec_summary = _sync_downstream_pipeline()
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
