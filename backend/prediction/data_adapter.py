import json
import logging
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import time

from django.db import DatabaseError, close_old_connections, connection
from django.test.testcases import DatabaseOperationForbidden

logger = logging.getLogger(__name__)

# KONFIGURASI

JUMLAH_KELURAHAN = 36
JUMLAH_KECAMATAN = 7

FITUR_12_SITUAH = [
    "pendidikan__rasio_putus_tercatat_pct",
    "pendidikan__rasio_anak_tidak_sekolah_pct",
    "kesehatan__cakupan_balita_terlayani_pct",
    "kesehatan__cakupan_anc6_pct",
    "kesehatan__cakupan_jkn_aktif_pct",
    "kesehatan__cakupan_imunisasi_dasar_lengkap_pct",
    "ekonomi__pendapatan_indikator_rp",
    "ekonomi__rasio_pengeluaran_pendapatan_pct",
    "sosial__total_terlantar_per_1000_penduduk",
    "sosial__cakupan_layanan_terlantar_pct",
    "sosial__disabilitas_tercatat_per_1000_penduduk",
    "sosial__pekerja_sosial_per_10000_penduduk",
]

TARGET_KEMISKINAN_COL = "rasio_kemiskinan_aktual_pct"

# Daftar terpusat seluruh tabel sumber PostgreSQL yang membentuk 12 indikator + target kemiskinan.
DATA_YEAR_SOURCES = [
    ("public.putus_sekolah", "tahun"),
    ("public.pelayanan_kesehatan", "tahun"),
    ("public.imunisasi", "tahun"),
    ("public.pendapatan_penduduk", "tahun"),
    ("public.anak_lansia_terlantar", "tahun"),
    ("public.disabilitas", "tahun"),
    ("public.sarana_kesejahteraan_sosial", "tahun"),
    ("public.penduduk_jenis_kelamin", "tahun"),
    ("public.pertumbuhan_penduduk", "tahun"),
    ("public.bantuan_sosial", "tahun"),
]

# Aturan validasi rentang per indikator sesuai definisi, satuan, dan kebutuhan SituahEngine.
INDICATOR_VALIDATION_RULES = {
    "pendidikan__rasio_putus_tercatat_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Pendidikan",
        "label": "Rasio Putus Sekolah Tercatat",
        "tabel_sumber": "putus_sekolah",
    },
    "pendidikan__rasio_anak_tidak_sekolah_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Pendidikan",
        "label": "Rasio Anak Tidak Sekolah",
        "tabel_sumber": "putus_sekolah",
    },
    "kesehatan__cakupan_balita_terlayani_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Kesehatan",
        "label": "Cakupan Pelayanan Balita",
        "tabel_sumber": "pelayanan_kesehatan",
    },
    "kesehatan__cakupan_anc6_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Kesehatan",
        "label": "Cakupan ANC6",
        "tabel_sumber": "pelayanan_kesehatan",
    },
    "kesehatan__cakupan_jkn_aktif_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Kesehatan",
        "label": "Cakupan JKN Aktif",
        "tabel_sumber": "pelayanan_kesehatan",
    },
    "kesehatan__cakupan_imunisasi_dasar_lengkap_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Kesehatan",
        "label": "Cakupan Imunisasi Dasar Lengkap",
        "tabel_sumber": "imunisasi",
    },
    "ekonomi__pendapatan_indikator_rp": {
        "min": 0.0,
        "max": None,
        "allow_negative": False,
        "tipe": "nominal_rupiah",
        "satuan": "Rp",
        "sektor": "Ekonomi",
        "label": "Pendapatan per Kapita",
        "tabel_sumber": "pendapatan_penduduk",
    },
    "ekonomi__rasio_pengeluaran_pendapatan_pct": {
        "min": 0.0,
        "max": None,
        "allow_negative": False,
        "tipe": "rasio_persen",
        "satuan": "%",
        "sektor": "Ekonomi",
        "label": "Rasio Pengeluaran/Pendapatan",
        "tabel_sumber": "pendapatan_penduduk",
    },
    "sosial__total_terlantar_per_1000_penduduk": {
        "min": 0.0,
        "max": 1000.0,
        "allow_negative": False,
        "tipe": "rasio_per_1000",
        "satuan": "per 1.000",
        "sektor": "Sosial",
        "label": "Penduduk Terlantar per 1.000",
        "tabel_sumber": "anak_lansia_terlantar",
    },
    "sosial__cakupan_layanan_terlantar_pct": {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Sosial",
        "label": "Cakupan Pelayanan Terlantar",
        "tabel_sumber": "anak_lansia_terlantar",
    },
    "sosial__disabilitas_tercatat_per_1000_penduduk": {
        "min": 0.0,
        "max": 1000.0,
        "allow_negative": False,
        "tipe": "rasio_per_1000",
        "satuan": "per 1.000",
        "sektor": "Sosial",
        "label": "Disabilitas Tercatat per 1.000",
        "tabel_sumber": "disabilitas",
    },
    "sosial__pekerja_sosial_per_10000_penduduk": {
        "min": 0.0,
        "max": 10000.0,
        "allow_negative": False,
        "tipe": "rasio_per_10000",
        "satuan": "per 10.000",
        "sektor": "Sosial",
        "label": "Pekerja Sosial per 10.000",
        "tabel_sumber": "sarana_kesejahteraan_sosial",
    },
    TARGET_KEMISKINAN_COL: {
        "min": 0.0,
        "max": 100.0,
        "allow_negative": False,
        "tipe": "persentase",
        "satuan": "%",
        "sektor": "Kemiskinan",
        "label": "Rasio Kemiskinan Aktual",
        "tabel_sumber": "bantuan_sosial",
    },
}

# HELPER QUERY


_TRANSIENT_DB_ERROR_MARKERS = (
    "{:error, :timeout}",
    "authentication did not complete",
    "echeckouttimeout",
    "ssl connection has been closed",
    "server closed the connection",
    "connection not open",
    "terminating connection",
)


def _is_transient_connection_error(exc: Exception) -> bool:
    if isinstance(exc, DatabaseOperationForbidden):
        return False
    msg = str(exc).lower()
    cause = getattr(exc, "__cause__", None)
    cause_msg = str(cause).lower() if cause is not None else ""
    combined = f"{msg} {cause_msg}"
    return any(marker in combined for marker in _TRANSIENT_DB_ERROR_MARKERS)


def execute_query(sql, params=None):
    """
    Menjalankan SQL pada PostgreSQL dan mengembalikan hasil dalam DataFrame.
    Error koneksi/query dicatat di log server dan diteruskan agar tidak disamarkan sebagai DB kosong.
    """
    for attempt in range(2):
        try:
            with connection.cursor() as cursor:
                cursor.execute(sql, params)
                if cursor.description is None:
                    return pd.DataFrame()
                columns = [col[0] for col in cursor.description]
                rows = cursor.fetchall()
            return pd.DataFrame(rows, columns=columns)
        except DatabaseError as exc:
            if attempt == 0 and _is_transient_connection_error(exc):
                logger.warning("Koneksi PostgreSQL terputus sementara (%s), mencoba ulang query.", exc)
                try:
                    connection.close()
                    close_old_connections()
                except Exception:
                    pass
                time.sleep(0.25)
                continue
            logger.exception("Gagal mengeksekusi query PostgreSQL pada data_adapter.")
            raise
        except Exception:
            logger.exception("Kesalahan tak terduga saat mengakses PostgreSQL pada data_adapter.")
            raise


@lru_cache(maxsize=1)
def get_held_poverty_target_years():
    """
    Membaca daftar tahun yang target kemiskinannya ditahan dari parameter_sistem.json
    agar evaluasi historis tetap konsisten dan tahun baru di luar daftar tetap terbuka.
    """
    param_path = (
        Path(__file__).resolve().parent.parent
        / "ml_models"
        / "deployment"
        / "PARAMETERS"
        / "parameter_sistem.json"
    )
    if not param_path.exists():
        return set()
    try:
        data = json.loads(param_path.read_text(encoding="utf-8"))
        return {int(y) for y in data.get("tahun_target_ditahan", []) if y is not None}
    except Exception:
        logger.warning("Gagal membaca tahun_target_ditahan dari parameter_sistem.json.", exc_info=True)
        return set()


def get_master_kelurahan_codes():
    """Mengambil 36 kode_wilayah resmi tingkat KELURAHAN dari master wilayah PostgreSQL."""
    sql = """
        SELECT CAST(kode_wilayah AS VARCHAR) AS kode_wilayah
        FROM public.wilayah
        WHERE tingkat_wilayah = 'KELURAHAN'
        ORDER BY kode_wilayah
    """
    df = execute_query(sql)
    if df is None or df.empty or "kode_wilayah" not in df.columns:
        return []
    return [str(c).strip() for c in df["kode_wilayah"].dropna().tolist() if str(c).strip()]


# DATA KELURAHAN


def _year_filter(table_alias, tahun, table_name):
    """Mengembalikan ekspresi filter tahun tunggal yang aman bagi query SQL."""
    if tahun is not None:
        return f"{table_alias}.tahun = {int(tahun)}"
    return f"{table_alias}.tahun = (SELECT MAX(tahun) FROM {table_name})"


def get_available_data_years():
    """
    Mengambil seluruh tahun yang benar-benar ditemukan pada seluruh tabel sumber data SITUAH.
    Mengembalikan list kosong [] apabila database belum memiliki data.
    """
    union_queries = [
        f"SELECT DISTINCT tahun FROM {table_name} WHERE {year_col} IS NOT NULL"
        for table_name, year_col in DATA_YEAR_SOURCES
    ]
    sql = f"""
        SELECT DISTINCT tahun
        FROM (
            {" UNION ".join(union_queries)}
        ) AS combined_years
        WHERE tahun IS NOT NULL
        ORDER BY tahun ASC
    """
    df = execute_query(sql)
    if df is None or df.empty or "tahun" not in df.columns:
        return []
    years = pd.to_numeric(df["tahun"], errors="coerce").dropna().astype(int).tolist()
    return sorted(set(years))


def get_available_analysis_years():
    """
    Mengembalikan hanya tahun yang memenuhi seluruh persyaratan kesiapan
    12 indikator SITUAH pada 36 kelurahan resmi Kota Dumai.
    """
    data_years = get_available_data_years()
    if not data_years:
        return []

    expected_codes = get_master_kelurahan_codes()
    ready_years = []
    for yr in data_years:
        df_year = get_data_indikator_kelurahan(tahun=yr)
        validation = validate_indicator_dataset(
            df_year,
            tahun=yr,
            expected_codes=expected_codes,
        )
        if validation["feature_ready"]:
            ready_years.append(int(yr))
    return sorted(ready_years)


def get_latest_analysis_year():
    """
    Mengambil tahun terbaru yang benar-benar siap dianalisis.
    Mengembalikan None jika belum ada tahun yang memenuhi persyaratan model.
    """
    ready_years = get_available_analysis_years()
    if not ready_years:
        return None
    return max(ready_years)


def _resolve_latest_year():
    """Resolver kompatibilitas menuju tahun analisis terbaru dari database (tanpa hardcode)."""
    latest = get_latest_analysis_year()
    if latest is not None:
        return latest
    data_years = get_available_data_years()
    return data_years[-1] if data_years else None


def get_data_indikator_kelurahan(tahun=None):
    """
    Mengambil 12 fitur indikator terhitung untuk 36 kelurahan Kota Dumai
    pada satu tahun tertentu langsung dari tabel sektoral PostgreSQL
    dalam satu query tunggal untuk SituahEngine.
    """
    held_years = get_held_poverty_target_years()
    if tahun is not None:
        yr_sql = f"{int(tahun)}::integer"
    else:
        yr_sql = """COALESCE(
            (
                SELECT ready_yr
                FROM (
                    SELECT tahun AS ready_yr FROM public.penduduk_jenis_kelamin WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.putus_sekolah WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.pelayanan_kesehatan WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.imunisasi WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.pendapatan_penduduk WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.anak_lansia_terlantar WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.disabilitas WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                    INTERSECT
                    SELECT tahun AS ready_yr FROM public.sarana_kesejahteraan_sosial WHERE tahun IS NOT NULL GROUP BY tahun HAVING COUNT(DISTINCT kode_wilayah) >= 36
                ) AS ready_years
                ORDER BY ready_yr DESC
                LIMIT 1
            ),
            (SELECT MAX(tahun) FROM public.penduduk_jenis_kelamin)
        )::integer"""

    sql = f"""
        WITH target AS (
            SELECT {yr_sql} AS yr
        ),
        target_years AS (
            SELECT yr, (yr - 1) AS prev_yr
            FROM target
            WHERE yr IS NOT NULL
        )
        SELECT
            ty.yr AS tahun,
            CAST(w.kode_wilayah AS VARCHAR) AS kode_wilayah,
            w.nama_wilayah AS nama_wilayah,
            k.nama_wilayah AS kecamatan_induk,

            (ps.total_putus_sekolah::float / NULLIF(
                (ps.siswa_awal_sd + ps.siswa_awal_smp + ps.siswa_awal_sma + ps.siswa_awal_smk), 0
            )) * 100.0 AS pendidikan__rasio_putus_tercatat_pct,
            (ps.anak_tidak_sekolah::float / NULLIF(ps.penduduk_usia_7_18, 0)) * 100.0
                AS pendidikan__rasio_anak_tidak_sekolah_pct,

            (pk.balita_terlayani::float / NULLIF(pk.jumlah_balita, 0)) * 100.0
                AS kesehatan__cakupan_balita_terlayani_pct,
            (pk.ibu_hamil_anc6::float / NULLIF(pk.jumlah_ibu_hamil, 0)) * 100.0
                AS kesehatan__cakupan_anc6_pct,
            (pk.peserta_jkn_aktif::float / NULLIF(pk.jumlah_penduduk, 0)) * 100.0
                AS kesehatan__cakupan_jkn_aktif_pct,
            (imu.total_bayi_terimunisasi::float / NULLIF(imu.jumlah_bayi, 0)) * 100.0
                AS kesehatan__cakupan_imunisasi_dasar_lengkap_pct,

            pend.pendapatan_bulan::float AS ekonomi__pendapatan_indikator_rp,
            (pend.pengeluaran_bulan::float / NULLIF(pend.pendapatan_bulan, 0)) * 100.0
                AS ekonomi__rasio_pengeluaran_pendapatan_pct,

            (alt.total_terlantar::float / NULLIF(
                CASE
                    WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 1000.0
                AS sosial__total_terlantar_per_1000_penduduk,
            (alt.total_terlayani::float / NULLIF(alt.total_terlantar, 0)) * 100.0
                AS sosial__cakupan_layanan_terlantar_pct,
            (dis.grand_total::float / NULLIF(
                CASE
                    WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 1000.0
                AS sosial__disabilitas_tercatat_per_1000_penduduk,
            (sks.jumlah_pekerja_sosial::float / NULLIF(
                CASE
                    WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 10000.0
                AS sosial__pekerja_sosial_per_10000_penduduk,

            CASE
                WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                ELSE pjk.jumlah
            END::float AS penduduk_kandidat,
            bcurr.kemiskinan::float AS kemiskinan_jiwa,

            CASE
                WHEN bcurr.kemiskinan IS NOT NULL AND (
                    CASE
                        WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                        ELSE pjk.jumlah
                    END
                ) > 0
                THEN (bcurr.kemiskinan::float / (
                    CASE
                        WHEN ty.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                        ELSE pjk.jumlah
                    END
                )::float) * 100.0
                ELSE NULL
            END AS rasio_kemiskinan_aktual_pct,

            CASE
                WHEN bprev.kemiskinan IS NOT NULL AND pprev.jumlah > 0
                THEN (bprev.kemiskinan::float / pprev.jumlah::float) * 100.0
                ELSE NULL
            END AS rasio_kemiskinan_tahun_sebelumnya_pct,

            CASE
                WHEN bprev.kemiskinan IS NOT NULL AND pprev.jumlah > 0
                THEN TRUE
                ELSE FALSE
            END AS riwayat_valid

        FROM wilayah w
        CROSS JOIN target_years ty
        INNER JOIN wilayah k
            ON k.kode_wilayah = LEFT(w.kode_wilayah, 6)
            AND k.tingkat_wilayah = 'KECAMATAN'
        LEFT JOIN putus_sekolah ps
            ON ps.kode_wilayah = w.kode_wilayah AND ps.tahun = ty.yr
        LEFT JOIN pelayanan_kesehatan pk
            ON pk.kode_wilayah = w.kode_wilayah AND pk.tahun = ty.yr
        LEFT JOIN imunisasi imu
            ON imu.kode_wilayah = w.kode_wilayah AND imu.tahun = ty.yr
        LEFT JOIN pendapatan_penduduk pend
            ON pend.kode_wilayah = w.kode_wilayah AND pend.tahun = ty.yr
        LEFT JOIN anak_lansia_terlantar alt
            ON alt.kode_wilayah = w.kode_wilayah AND alt.tahun = ty.yr
        LEFT JOIN disabilitas dis
            ON dis.kode_wilayah = w.kode_wilayah AND dis.tahun = ty.yr
        LEFT JOIN sarana_kesejahteraan_sosial sks
            ON sks.kode_wilayah = w.kode_wilayah AND sks.tahun = ty.yr
        LEFT JOIN penduduk_jenis_kelamin pjk
            ON pjk.kode_wilayah = w.kode_wilayah AND pjk.tahun = ty.yr
        LEFT JOIN pertumbuhan_penduduk pp26
            ON pp26.kode_wilayah = w.kode_wilayah AND pp26.tahun = 2026 AND ty.yr = 2025
        LEFT JOIN bantuan_sosial bcurr
            ON bcurr.kode_wilayah = w.kode_wilayah AND bcurr.tahun = ty.yr
        LEFT JOIN bantuan_sosial bprev
            ON bprev.kode_wilayah = w.kode_wilayah AND bprev.tahun = ty.prev_yr
        LEFT JOIN penduduk_jenis_kelamin pprev
            ON pprev.kode_wilayah = w.kode_wilayah AND pprev.tahun = ty.prev_yr
        WHERE w.tingkat_wilayah = 'KELURAHAN'
        ORDER BY w.kode_wilayah
    """
    df = execute_query(sql)
    if df is not None and not df.empty:
        if "kode_wilayah" in df.columns:
            df["kode_wilayah"] = df["kode_wilayah"].astype(str).str.strip()
        if "riwayat_valid" in df.columns:
            df["riwayat_valid"] = df["riwayat_valid"].astype(bool)

        inferred_year = int(tahun) if tahun is not None else (
            int(pd.to_numeric(df["tahun"].iloc[0], errors="coerce"))
            if "tahun" in df.columns and pd.notna(pd.to_numeric(df["tahun"].iloc[0], errors="coerce"))
            else None
        )
        is_held = inferred_year is not None and inferred_year in held_years
        df["target_ditahan"] = is_held
        if is_held and TARGET_KEMISKINAN_COL in df.columns:
            df[TARGET_KEMISKINAN_COL] = np.nan
    return df


def validate_indicator_dataset(df, tahun=None, expected_codes=None):
    """
    Validasi menyeluruh dataset 12 indikator SITUAH (terpisah dari validasi target kemiskinan).

    Memeriksa:
    - Kelengkapan fitur (FITUR_12_SITUAH).
    - Jumlah wilayah (36 kelurahan resmi dari master PostgreSQL).
    - Konsistensi & ketiadaan duplikasi (kode_wilayah, tahun).
    - Konsistensi tahun tunggal.
    - Nilai NULL/NaN vs angka 0 yang sah.
    - Nilai non-numerik dan nonfinite (+inf/-inf).
    - Rentang nilai per indikator (INDICATOR_VALIDATION_RULES).
    - Validasi target kemiskinan terpisah (target_ready).
    """
    if df is None or df.empty:
        logger.info("Validasi SITUAH: tahun=%s status=NO_DATA (dataframe kosong).", tahun)
        return {
            "tahun": int(tahun) if tahun is not None else None,
            "status": "NO_DATA",
            "feature_ready": False,
            "target_ready": False,
            "siap": False,
            "expected_kelurahan": JUMLAH_KELURAHAN,
            "actual_kelurahan": 0,
            "missing_kelurahan": [],
            "unexpected_kelurahan": [],
            "duplicate_kelurahan": [],
            "missing_indicators": [*FITUR_12_SITUAH],
            "invalid_indicators": [],
            "null_summary": {},
            "nonfinite_summary": {},
            "out_of_range_summary": {},
            "target_ditahan": False,
            "validation_errors": ["Data indikator kelurahan tidak ditemukan."],
            "pesan": "Data indikator kelurahan belum tersedia.",
        }

    work_df = df.copy()
    validation_errors = []
    required = ["tahun", "kode_wilayah", *FITUR_12_SITUAH]
    missing_cols = [c for c in required if c not in work_df.columns]
    missing_indicators = [f for f in FITUR_12_SITUAH if f not in work_df.columns]

    resolved_year = int(tahun) if tahun is not None else None
    if resolved_year is None and "tahun" in work_df.columns:
        yrs = pd.to_numeric(work_df["tahun"], errors="coerce").dropna().astype(int).unique().tolist()
        if len(yrs) == 1:
            resolved_year = int(yrs[0])

    # 1. Validasi kolom wajib
    if missing_cols:
        validation_errors.append(f"Kolom wajib belum tersedia: {', '.join(missing_indicators or missing_cols)}.")

    # 2. Validasi konsistensi tahun
    year_inconsistent = False
    if "tahun" in work_df.columns:
        raw_years = pd.to_numeric(work_df["tahun"], errors="coerce")
        if raw_years.isna().any() or not (raw_years == np.floor(raw_years)).all():
            year_inconsistent = True
            validation_errors.append("Terdapat nilai tahun yang kosong atau tidak valid.")
        else:
            unique_years = sorted({int(y) for y in raw_years.tolist()})
            if len(unique_years) != 1:
                year_inconsistent = True
                validation_errors.append(f"Dataset mencampur beberapa tahun: {unique_years}.")
            elif tahun is not None and unique_years[0] != int(tahun):
                year_inconsistent = True
                validation_errors.append(
                    f"Tahun dataset {unique_years[0]} tidak sesuai tahun yang diminta ({int(tahun)})."
                )

    # 3. Validasi 36 kelurahan & master wilayah
    if expected_codes is None:
        master_list = get_master_kelurahan_codes()
    else:
        master_list = [str(c).strip() for c in expected_codes if str(c).strip()]
    expected_set = set(master_list)
    expected_count = len(expected_set) if expected_set else JUMLAH_KELURAHAN

    actual_codes_series = (
        work_df["kode_wilayah"].fillna("").astype(str).str.strip()
        if "kode_wilayah" in work_df.columns
        else pd.Series([], dtype=str)
    )
    actual_set = {c for c in actual_codes_series.tolist() if c}
    missing_kelurahan = sorted(expected_set - actual_set) if expected_set else []
    unexpected_kelurahan = sorted(actual_set - expected_set) if expected_set else []

    if "kode_wilayah" in work_df.columns and "tahun" in work_df.columns:
        dup_mask = work_df.assign(_kw=actual_codes_series).duplicated(subset=["_kw", "tahun"], keep=False)
        dup_codes = sorted({c for c in actual_codes_series[dup_mask].tolist() if c})
    elif "kode_wilayah" in work_df.columns:
        dup_mask = actual_codes_series.duplicated(keep=False)
        dup_codes = sorted({c for c in actual_codes_series[dup_mask].tolist() if c})
    else:
        dup_codes = []

    if dup_codes:
        validation_errors.append(f"Terdapat kode kelurahan duplikat: {', '.join(dup_codes[:5])}.")
    if len(expected_set) != JUMLAH_KELURAHAN:
        validation_errors.append(f"Master kelurahan PostgreSQL berisi {len(expected_set)} wilayah (harus {JUMLAH_KELURAHAN}).")
    if missing_kelurahan:
        validation_errors.append(
            f"Sebanyak {len(missing_kelurahan)} kelurahan resmi belum tersedia ({', '.join(missing_kelurahan[:5])})."
        )
    if unexpected_kelurahan:
        validation_errors.append(
            f"Terdapat {len(unexpected_kelurahan)} kode kelurahan di luar master wilayah ({', '.join(unexpected_kelurahan[:5])})."
        )
    if len(work_df) != JUMLAH_KELURAHAN and not dup_codes and not missing_kelurahan and not unexpected_kelurahan:
        validation_errors.append(f"Jumlah baris kelurahan {len(work_df)}, harus tepat {JUMLAH_KELURAHAN}.")

    # 4. Validasi NULL/NaN, numerik, nonfinite, dan rentang nilai per indikator
    null_summary = {}
    nonfinite_summary = {}
    out_of_range_summary = {}
    invalid_indicators_set = set()

    present_features = [f for f in FITUR_12_SITUAH if f in work_df.columns]
    for feat in present_features:
        raw_series = work_df[feat]
        raw_null_count = int(raw_series.isna().sum())
        if raw_null_count > 0:
            null_summary[feat] = raw_null_count

        numeric_series = pd.to_numeric(raw_series, errors="coerce")
        non_null_mask = ~raw_series.isna()
        coerced_nan_count = int((non_null_mask & numeric_series.isna()).sum())

        arr = numeric_series.to_numpy(dtype=float)
        inf_count = int(np.isinf(arr).sum())
        nonfinite_total = coerced_nan_count + inf_count
        if nonfinite_total > 0:
            nonfinite_summary[feat] = nonfinite_total
            invalid_indicators_set.add(feat)

        rule = INDICATOR_VALIDATION_RULES.get(feat, {})
        valid_num_mask = numeric_series.notna() & np.isfinite(arr)
        valid_vals = numeric_series[valid_num_mask]
        out_count = 0
        if rule.get("min") is not None:
            out_count += int((valid_vals < float(rule["min"])).sum())
        if rule.get("max") is not None:
            out_count += int((valid_vals > float(rule["max"])).sum())
        if out_count > 0:
            out_of_range_summary[feat] = out_count
            invalid_indicators_set.add(feat)

    if null_summary:
        null_labels = [
            f"{INDICATOR_VALIDATION_RULES.get(f, {}).get('label', f)} (tabel {INDICATOR_VALIDATION_RULES.get(f, {}).get('tabel_sumber', '-')})"
            for f in list(null_summary.keys())[:3]
        ]
        validation_errors.append(
            f"{len(null_summary)} indikator masih memiliki nilai kosong (NULL/NaN): {', '.join(null_labels)}."
        )
    if nonfinite_summary:
        nonfinite_labels = [
            INDICATOR_VALIDATION_RULES.get(f, {}).get("label", f)
            for f in list(nonfinite_summary.keys())[:3]
        ]
        validation_errors.append(
            f"{len(nonfinite_summary)} indikator mengandung nilai non-numerik atau infinity ({', '.join(nonfinite_labels)})."
        )
    if out_of_range_summary:
        oor_labels = [
            INDICATOR_VALIDATION_RULES.get(f, {}).get("label", f)
            for f in list(out_of_range_summary.keys())[:3]
        ]
        validation_errors.append(
            f"{len(out_of_range_summary)} indikator memiliki nilai di luar rentang definisi ({', '.join(oor_labels)})."
        )

    # 5. Validasi terpisah untuk target kemiskinan
    held_years = get_held_poverty_target_years()
    target_held = bool(
        (resolved_year is not None and resolved_year in held_years)
        or (
            "target_ditahan" in work_df.columns
            and bool(work_df["target_ditahan"].fillna(False).any())
        )
    )
    target_ready = False
    if not target_held and TARGET_KEMISKINAN_COL in work_df.columns and not year_inconsistent and not dup_codes:
        t_raw = work_df[TARGET_KEMISKINAN_COL]
        t_num = pd.to_numeric(t_raw, errors="coerce")
        t_arr = t_num.to_numpy(dtype=float)
        t_rule = INDICATOR_VALIDATION_RULES[TARGET_KEMISKINAN_COL]
        target_ready = bool(
            len(work_df) == JUMLAH_KELURAHAN
            and len(actual_set) == JUMLAH_KELURAHAN
            and not missing_kelurahan
            and not unexpected_kelurahan
            and int(t_raw.isna().sum()) == 0
            and bool(np.isfinite(t_arr).all())
            and bool((t_num >= float(t_rule["min"])).all())
            and bool((t_num <= float(t_rule["max"])).all())
        )

    feature_ready = (
        not missing_cols
        and not year_inconsistent
        and len(expected_set) == JUMLAH_KELURAHAN
        and len(work_df) == JUMLAH_KELURAHAN
        and len(actual_set) == JUMLAH_KELURAHAN
        and not missing_kelurahan
        and not unexpected_kelurahan
        and not dup_codes
        and not null_summary
        and not nonfinite_summary
        and not out_of_range_summary
    )

    has_invalid_error = bool(
        year_inconsistent
        or dup_codes
        or unexpected_kelurahan
        or nonfinite_summary
        or out_of_range_summary
    )
    if feature_ready:
        status_code = "READY" if target_ready else "TARGET_INCOMPLETE"
    elif has_invalid_error:
        status_code = "INVALID"
    else:
        status_code = "INCOMPLETE"

    invalid_indicators = sorted(invalid_indicators_set)
    incomplete_indicators = sorted(set(missing_indicators) | set(null_summary.keys()))

    if feature_ready and target_ready:
        pesan = "Data 12 indikator dan target kemiskinan memenuhi seluruh persyaratan SituahEngine."
    elif feature_ready:
        pesan = (
            "Data 12 indikator memenuhi persyaratan SituahEngine; "
            "target kemiskinan belum tersedia/ditahan."
        )
    else:
        pesan = validation_errors[0] if validation_errors else "Data indikator belum memenuhi persyaratan model."

    logger.info(
        "Validasi SITUAH: tahun=%s kelurahan=%s/%s status=%s feature_ready=%s target_ready=%s null=%s invalid=%s dup=%s",
        resolved_year,
        len(actual_set),
        expected_count,
        status_code,
        feature_ready,
        target_ready,
        list(null_summary.keys()),
        invalid_indicators,
        dup_codes,
    )

    return {
        "tahun": resolved_year,
        "status": status_code,
        "feature_ready": feature_ready,
        "target_ready": target_ready,
        "target_ditahan": target_held,
        "siap": feature_ready,
        "expected_kelurahan": expected_count,
        "actual_kelurahan": len(actual_set),
        "jumlah_kelurahan": int(len(work_df)),
        "target_kelurahan": JUMLAH_KELURAHAN,
        "jumlah_fitur": len(FITUR_12_SITUAH),
        "missing_kelurahan": missing_kelurahan,
        "unexpected_kelurahan": unexpected_kelurahan,
        "duplicate_kelurahan": dup_codes,
        "kode_wilayah_duplikat": dup_codes,
        "missing_indicators": incomplete_indicators,
        "kolom_tidak_tersedia": missing_cols,
        "kolom_kosong": sorted(null_summary.keys()),
        "invalid_indicators": invalid_indicators,
        "nilai_tidak_valid": invalid_indicators,
        "null_summary": null_summary,
        "nonfinite_summary": nonfinite_summary,
        "out_of_range_summary": out_of_range_summary,
        "validation_errors": validation_errors,
        "pesan": pesan,
    }


def get_data_kesiapan_situah(df=None, tahun=None):
    """Memeriksa kesiapan 12 fitur SituahEngine pada 36 kelurahan (backward-compatible)."""
    target_df = get_data_indikator_kelurahan(tahun=tahun) if df is None else df.copy()
    return validate_indicator_dataset(target_df, tahun=tahun)


def get_dataset_completeness_summary(tahun=None):
    """
    Menghasilkan ringkasan progres kelengkapan 13 indikator tahunan (12 fitur + 1 target)
    serta kesiapan masing-masing model analisis SITUAH untuk halaman Manajemen Dataset.
    """
    data_years = get_available_data_years()
    analysis_years = get_available_analysis_years()
    latest_analysis = max(analysis_years) if analysis_years else None

    if tahun is not None:
        target_year = int(tahun)
    elif data_years:
        target_year = data_years[-1]
    else:
        target_year = None

    df_year = get_data_indikator_kelurahan(tahun=target_year) if target_year is not None else pd.DataFrame()
    readiness = validate_indicator_dataset(df_year, tahun=target_year)

    sector_order = ["Pendidikan", "Kesehatan", "Ekonomi", "Sosial", "Kemiskinan"]
    all_keys = [*FITUR_12_SITUAH, TARGET_KEMISKINAN_COL]
    expected_kel = readiness.get("expected_kelurahan") or JUMLAH_KELURAHAN

    dataset_sector_specs = [
        (
            "Pendidikan",
            [
                {
                    "key": "putus_sekolah",
                    "label": "Anak Putus & Tidak Sekolah",
                    "tabel": "putus_sekolah",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Putus Sekolah, Anak Tidak Sekolah",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "sekolah",
                    "label": "Data Sekolah",
                    "tabel": "sekolah",
                    "level": "KECAMATAN",
                    "unit_label": "kec.",
                    "indikator_terkait": "Statistik Satuan Pendidikan & Peserta Didik",
                    "is_model_primary": False,
                    "is_target": False,
                },
                {
                    "key": "kerusakan_sarana_pendidikan",
                    "label": "Kerusakan Sarana Pendidikan",
                    "tabel": "kerusakan_sarana_pendidikan",
                    "level": "KECAMATAN",
                    "unit_label": "kec.",
                    "indikator_terkait": "Rincian Sekolah SD–SMP–SMA Rusak",
                    "is_model_primary": False,
                    "is_target": False,
                },
                {
                    "key": "tingkat_pendidikan",
                    "label": "Tingkat Pendidikan Penduduk",
                    "tabel": "tingkat_pendidikan",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Profil Pendidikan Penduduk Usia 15+",
                    "is_model_primary": False,
                    "is_target": False,
                },
            ],
        ),
        (
            "Kesehatan",
            [
                {
                    "key": "pelayanan_kesehatan",
                    "label": "Pelayanan Kesehatan",
                    "tabel": "pelayanan_kesehatan",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Pelayanan Balita, ANC6, JKN Aktif",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "imunisasi",
                    "label": "Data Imunisasi",
                    "tabel": "imunisasi",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Imunisasi Dasar Lengkap",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "fasilitas_kesehatan",
                    "label": "Fasilitas Kesehatan",
                    "tabel": "fasilitas_kesehatan",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Sebaran RS, Puskesmas, Klinik & Posyandu",
                    "is_model_primary": False,
                    "is_target": False,
                },
            ],
        ),
        (
            "Sosial",
            [
                {
                    "key": "anak_lansia_terlantar",
                    "label": "Anak & Lansia Terlantar",
                    "tabel": "anak_lansia_terlantar",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Penduduk Terlantar, Pelayanan Terlantar",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "disabilitas",
                    "label": "Data Disabilitas",
                    "tabel": "disabilitas",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Disabilitas Tercatat",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "sarana_kesejahteraan_sosial",
                    "label": "Sarana Kesejahteraan Sosial",
                    "tabel": "sarana_kesejahteraan_sosial",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Pekerja Sosial",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "bantuan_sosial",
                    "label": "Bantuan Sosial & Kemiskinan",
                    "tabel": "bantuan_sosial",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "PBI-JK, PKH, Sembako & Target Kemiskinan",
                    "is_model_primary": False,
                    "is_target": True,
                },
            ],
        ),
        (
            "Kemiskinan",
            [
                {
                    "key": "pendapatan_penduduk",
                    "label": "Pendapatan & Pengeluaran Penduduk",
                    "tabel": "pendapatan_penduduk",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Pendapatan per Kapita, Rasio Pengeluaran",
                    "is_model_primary": True,
                    "is_target": False,
                },
            ],
        ),
        (
            "Kependudukan",
            [
                {
                    "key": "penduduk_jenis_kelamin",
                    "label": "Penduduk Berdasarkan Jenis Kelamin",
                    "tabel": "penduduk_jenis_kelamin",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Denominator Penduduk Model Multisektor",
                    "is_model_primary": True,
                    "is_target": False,
                },
                {
                    "key": "pertumbuhan_penduduk",
                    "label": "Pertumbuhan Penduduk",
                    "tabel": "pertumbuhan_penduduk",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Laju Pertumbuhan Penduduk Tahunan",
                    "is_model_primary": False,
                    "is_target": False,
                },
                {
                    "key": "pekerjaan_penduduk",
                    "label": "Tenaga Kerja & Pekerjaan Penduduk",
                    "tabel": "pekerjaan_penduduk",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Struktur Pekerjaan & Ketenagakerjaan",
                    "is_model_primary": False,
                    "is_target": False,
                },
                {
                    "key": "umur_penduduk",
                    "label": "Penduduk Berdasarkan Kelompok Umur",
                    "tabel": "umur_penduduk",
                    "level": "KELURAHAN",
                    "unit_label": "kel.",
                    "indikator_terkait": "Distribusi Penduduk per Kelompok Umur",
                    "is_model_primary": False,
                    "is_target": False,
                },
            ],
        ),
    ]

    raw_kel_counts = {}
    unit_counts_by_table = {}
    if target_year is not None:
        table_level_pairs = [
            (ds["tabel"], ds["level"])
            for _, ds_list in dataset_sector_specs
            for ds in ds_list
        ]
        try:
            union_cnt_sql = " UNION ALL ".join(
                [
                    f"""
                    SELECT
                        '{tbl}' AS tbl,
                        '{lvl}' AS lvl,
                        COUNT(DISTINCT CASE
                            WHEN '{lvl}' = 'KECAMATAN' THEN LEFT(t.kode_wilayah, 6)
                            ELSE t.kode_wilayah
                        END) AS unit_cnt
                    FROM public."{tbl}" t
                    INNER JOIN public.wilayah w
                        ON (
                            ('{lvl}' = 'KECAMATAN' AND w.kode_wilayah = LEFT(t.kode_wilayah, 6))
                            OR ('{lvl}' <> 'KECAMATAN' AND w.kode_wilayah = t.kode_wilayah)
                        )
                        AND w.tingkat_wilayah = '{lvl}'
                    WHERE t.tahun = {int(target_year)}
                      {("AND COALESCE(t.peserta_didik, 0) > 0" if tbl == "sekolah" else "")}
                    """
                    for tbl, lvl in table_level_pairs
                ]
            )
            cnt_df = execute_query(union_cnt_sql)
            if cnt_df is not None and not cnt_df.empty:
                for _, row in cnt_df.iterrows():
                    tbl_name = str(row["tbl"])
                    cnt_val = int(row["unit_cnt"])
                    unit_counts_by_table[tbl_name] = cnt_val
                    if str(row.get("lvl", "")) == "KELURAHAN":
                        raw_kel_counts[tbl_name] = cnt_val
        except Exception:
            logger.warning("Gagal mengambil hitungan wilayah per tabel sumber untuk tahun=%s.", target_year, exc_info=True)

    target_by_level = {
        "KELURAHAN": expected_kel,
        "KECAMATAN": 7,
        "KOTA": 1,
    }

    invalid_tables = {}
    for feat, null_cnt in (readiness.get("null_summary") or {}).items():
        tbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("tabel_sumber")
        lbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("label", feat)
        if tbl:
            invalid_tables.setdefault(tbl, []).append(f"{lbl} kosong/NULL pada {null_cnt} kel.")
    for feat, oor_cnt in (readiness.get("out_of_range_summary") or {}).items():
        tbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("tabel_sumber")
        lbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("label", feat)
        if tbl:
            invalid_tables.setdefault(tbl, []).append(f"{lbl} di luar rentang pada {oor_cnt} kel.")
    for feat in (readiness.get("invalid_indicators") or []):
        tbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("tabel_sumber")
        lbl = INDICATOR_VALIDATION_RULES.get(feat, {}).get("label", feat)
        if tbl and not invalid_tables.get(tbl):
            invalid_tables.setdefault(tbl, []).append(f"{lbl} bernilai tidak valid")

    dataset_progress = []
    available_datasets_count = 0
    available_primary_datasets = 0
    total_datasets_count = 0
    total_primary_datasets = 0
    for sec_name, ds_list in dataset_sector_specs:
        ds_items = []
        sec_ds_avail = 0
        for ds in ds_list:
            total_datasets_count += 1
            if ds["is_model_primary"]:
                total_primary_datasets += 1
            unit_cnt = unit_counts_by_table.get(ds["tabel"], 0)
            target_unit = target_by_level.get(ds["level"], expected_kel)
            is_target_held = ds["is_target"] and readiness.get("target_ditahan", False)
            table_issues = invalid_tables.get(ds["tabel"], []) if unit_cnt >= target_unit else []
            has_invalid_values = bool(table_issues)
            is_ds_avail = (unit_cnt >= target_unit) and not has_invalid_values
            if is_ds_avail:
                sec_ds_avail += 1
                available_datasets_count += 1
                if ds["is_model_primary"]:
                    available_primary_datasets += 1
            ds_items.append({
                "key": ds["key"],
                "label": ds["label"],
                "tabel": ds["tabel"],
                "level": ds["level"],
                "unit_label": ds["unit_label"],
                "indikator_terkait": ds["indikator_terkait"],
                "is_model_primary": ds["is_model_primary"],
                "is_target": ds["is_target"],
                "tersedia": is_ds_avail,
                "has_invalid_values": has_invalid_values,
                "catatan_validasi": (
                    f"{'; '.join(table_issues)}. Unggah ulang berkas terbaru agar nilai indikator terisi."
                    if has_invalid_values
                    else None
                ),
                "kelurahan_terisi": unit_cnt,
                "target_kelurahan": target_unit,
                "unit_terisi": unit_cnt,
                "target_unit": target_unit,
                "ditahan": is_target_held,
                "raw_kelurahan_terisi": unit_cnt,
            })
        dataset_progress.append({
            "sektor": sec_name,
            "tersedia": sec_ds_avail,
            "total": len(ds_list),
            "lengkap": sec_ds_avail == len(ds_list) and len(ds_list) > 0,
            "datasets": ds_items,
        })

    sectors = []
    available_indicators_count = 0
    for sec in sector_order:
        sec_keys = [
            k for k in all_keys
            if INDICATOR_VALIDATION_RULES.get(k, {}).get("sektor") == sec
        ]
        items = []
        sec_avail = 0
        for feat in sec_keys:
            rule = INDICATOR_VALIDATION_RULES[feat]
            if df_year is not None and not df_year.empty and feat in df_year.columns:
                raw_s = df_year[feat]
                num_s = pd.to_numeric(raw_s, errors="coerce")
                valid_mask = raw_s.notna() & num_s.notna() & np.isfinite(num_s.to_numpy(dtype=float))
                if rule.get("min") is not None:
                    valid_mask = valid_mask & (num_s >= float(rule["min"]))
                if rule.get("max") is not None:
                    valid_mask = valid_mask & (num_s <= float(rule["max"]))
                filled_count = int(valid_mask.sum())
            else:
                filled_count = 0

            is_target_held = feat == TARGET_KEMISKINAN_COL and readiness.get("target_ditahan", False)
            is_avail = (filled_count == expected_kel) and not is_target_held
            raw_cnt = raw_kel_counts.get(rule["tabel_sumber"], 0)
            pjk_cnt = raw_kel_counts.get("penduduk_jenis_kelamin", 0)
            if is_avail:
                sec_avail += 1
                available_indicators_count += 1

            items.append({
                "fitur": feat,
                "label": rule["label"],
                "satuan": rule["satuan"],
                "tabel_sumber": rule["tabel_sumber"],
                "tersedia": is_avail,
                "raw_source_tersedia": raw_cnt >= expected_kel,
                "raw_kelurahan_terisi": raw_cnt,
                "penduduk_tersedia": pjk_cnt >= expected_kel,
                "kelurahan_terisi": 0 if is_target_held else filled_count,
                "target_kelurahan": expected_kel,
                "ditahan": is_target_held,
            })

        sectors.append({
            "sektor": sec,
            "tersedia": sec_avail,
            "total": len(sec_keys),
            "lengkap": sec_avail == len(sec_keys) and len(sec_keys) > 0,
            "indikator": items,
        })

    available_feature_count = sum(
        1
        for sec in sectors
        if sec["sektor"] != "Kemiskinan"
        for it in sec["indikator"]
        if it["tersedia"]
    )
    missing_primary_count = len(FITUR_12_SITUAH) - available_feature_count
    feature_ready = bool(readiness.get("feature_ready"))
    target_ready = bool(readiness.get("target_ready"))

    kesiapan_analisis = [
        {
            "key": "statistik_deskriptif",
            "nama": "Statistik Deskriptif",
            "butuh_lengkap": False,
            "siap": available_datasets_count >= 1 or available_indicators_count >= 1,
            "status": (
                "Kandidat siap"
                if (available_datasets_count >= 1 or available_indicators_count >= 1)
                else "Menunggu data"
            ),
        },
        {
            "key": "korelasi_parsial",
            "nama": "Korelasi Parsial",
            "butuh_lengkap": False,
            "siap": available_feature_count >= 2,
            "status": "Kandidat siap" if available_feature_count >= 2 else "Menunggu data",
        },
        {
            "key": "correlation_matrix_lengkap",
            "nama": "Correlation Matrix Lengkap",
            "butuh_lengkap": True,
            "siap": feature_ready and target_ready,
            "status": "Siap dijalankan" if (feature_ready and target_ready) else "Menunggu data",
        },
        {
            "key": "kmeans_clustering",
            "nama": "K-Means Clustering",
            "butuh_lengkap": True,
            "siap": feature_ready,
            "status": "Siap dijalankan" if feature_ready else "Menunggu data",
        },
        {
            "key": "cluster_profiling",
            "nama": "Cluster Profiling",
            "butuh_lengkap": True,
            "siap": feature_ready,
            "status": "Siap dijalankan" if feature_ready else "Menunggu data",
        },
        {
            "key": "rule_based_recommendation",
            "nama": "Rule-Based Recommendation",
            "butuh_lengkap": True,
            "siap": feature_ready,
            "status": "Siap dijalankan" if feature_ready else "Menunggu data",
        },
        {
            "key": "topsis",
            "nama": "TOPSIS",
            "butuh_lengkap": True,
            "siap": feature_ready,
            "status": "Siap dijalankan" if feature_ready else "Menunggu data",
        },
    ]

    return {
        "tahun": target_year,
        "available_data_years": data_years,
        "available_analysis_years": analysis_years,
        "latest_analysis_year": latest_analysis,
        "jumlah_indikator_tersedia": available_indicators_count,
        "jumlah_indikator_total": len(all_keys),
        "jumlah_fitur_utama_tersedia": available_feature_count,
        "jumlah_fitur_utama_kurang": max(0, missing_primary_count),
        "persentase_kelengkapan": round((available_indicators_count / len(all_keys)) * 100.0, 1),
        "jumlah_dataset_tersedia": available_datasets_count,
        "jumlah_dataset_total": total_datasets_count,
        "jumlah_dataset_utama_tersedia": available_primary_datasets,
        "jumlah_dataset_utama_kurang": max(0, total_primary_datasets - available_primary_datasets),
        "persentase_kelengkapan_dataset": round(
            (available_datasets_count / max(1, total_datasets_count)) * 100.0, 1
        ),
        "dataset_progress": dataset_progress,
        "sektor_progress": sectors,
        "kesiapan_analisis": kesiapan_analisis,
        "readiness": readiness,
    }


# DATA KERUSAKAN SARANA PENDIDIKAN SD-SMP

def get_data_pendidikan_sd_smp(tahun=None):
    """
    Mengambil agregat kerusakan ruang kelas SD dan SMP
    berdasarkan 7 kecamatan di Kota Dumai pada satu tahun
    (default: tahun terbaru yang tersedia).
    """
    k_year = _year_filter("k", tahun, "public.kerusakan_sarana_pendidikan")

    sql = f"""
        WITH detail_sekolah AS (
            SELECT
                LEFT(s.kode_wilayah, 6) AS kode_kecamatan,
                TRIM(k.npsn) AS npsn,
                MAX(TRIM(s.nama_satuan_pendidikan)) AS nama_sekolah,
                MAX(UPPER(TRIM(s.jenjang_pendidikan))) AS jenjang,

                SUM(COALESCE(k.ruang_kelas_baik, 0))
                    AS ruang_kelas_baik,

                SUM(COALESCE(k.ruang_kelas_rusak_ringan, 0))
                    AS rusak_ringan,

                SUM(COALESCE(k.ruang_kelas_rusak_sedang, 0))
                    AS rusak_sedang,

                SUM(COALESCE(k.ruang_kelas_rusak_berat, 0))
                    AS rusak_berat

            FROM public.kerusakan_sarana_pendidikan k

            INNER JOIN public.sekolah s
                ON TRIM(s.npsn) = TRIM(k.npsn)
                AND s.tahun = k.tahun

            WHERE
                {k_year}
                AND UPPER(TRIM(s.jenjang_pendidikan)) IN ('SD', 'SMP', 'SMA')

            GROUP BY
                LEFT(s.kode_wilayah, 6),
                TRIM(k.npsn)
        ),

        agregat_pendidikan AS (
            SELECT
                kode_kecamatan,

                COUNT(*) AS jumlah_sekolah,

                SUM(ruang_kelas_baik) AS ruang_kelas_baik,
                SUM(rusak_ringan) AS rusak_ringan,
                SUM(rusak_sedang) AS rusak_sedang,
                SUM(rusak_berat) AS rusak_berat,

                SUM(
                    rusak_ringan + rusak_sedang + rusak_berat
                ) AS total_ruang_rusak,

                SUM(
                    ruang_kelas_baik
                    + rusak_ringan
                    + rusak_sedang
                    + rusak_berat
                ) AS total_ruang_kelas,

                JSONB_AGG(
                    JSONB_BUILD_OBJECT(
                        'npsn', npsn,
                        'nama_sekolah', nama_sekolah,
                        'jenjang', jenjang,
                        'ruang_kelas_baik', ruang_kelas_baik,
                        'rusak_ringan', rusak_ringan,
                        'rusak_sedang', rusak_sedang,
                        'rusak_berat', rusak_berat,
                        'total_ruang_rusak',
                            rusak_ringan + rusak_sedang + rusak_berat,
                        'total_ruang_kelas',
                            ruang_kelas_baik + rusak_ringan + rusak_sedang + rusak_berat,
                        'persen_rusak',
                            CASE
                                WHEN (ruang_kelas_baik + rusak_ringan + rusak_sedang + rusak_berat) > 0
                                THEN ROUND(
                                    ((rusak_ringan + rusak_sedang + rusak_berat)::numeric * 100.0)
                                    / (ruang_kelas_baik + rusak_ringan + rusak_sedang + rusak_berat),
                                    2
                                )
                                ELSE 0
                            END
                    )
                    ORDER BY nama_sekolah
                ) AS daftar_sekolah

            FROM detail_sekolah
            GROUP BY kode_kecamatan
        )

        SELECT
            w.kode_wilayah,
            w.nama_wilayah AS nama_kecamatan,

            COALESCE(a.jumlah_sekolah, 0) AS jumlah_sekolah,

            COALESCE(a.ruang_kelas_baik, 0) AS ruang_kelas_baik,
            COALESCE(a.rusak_ringan, 0) AS rusak_ringan,
            COALESCE(a.rusak_sedang, 0) AS rusak_sedang,
            COALESCE(a.rusak_berat, 0) AS rusak_berat,

            COALESCE(a.total_ruang_rusak, 0) AS total_ruang_rusak,
            COALESCE(a.total_ruang_kelas, 0) AS total_ruang_kelas,

            COALESCE(
                a.daftar_sekolah,
                '[]'::jsonb
            ) AS daftar_sekolah,

            ROUND(
                100.0 * COALESCE(a.total_ruang_rusak, 0)
                /
                NULLIF(COALESCE(a.total_ruang_kelas, 0), 0),
                2
            ) AS pendidikan_sd_persen_ruang_rusak

        FROM public.wilayah w

        LEFT JOIN agregat_pendidikan a
            ON a.kode_kecamatan = w.kode_wilayah

        WHERE w.tingkat_wilayah = 'KECAMATAN'

        ORDER BY w.kode_wilayah
    """

    return execute_query(sql)


def get_data_pendidikan_sd():
    """Alias kompatibilitas yang mengembalikan data kerusakan SD-SMP."""
    return get_data_pendidikan_sd_smp()


# DATA TENAGA KERJA (PEKERJAAN PENDUDUK)

def get_data_tenaga_kerja(tahun=None):
    """
    Mengambil agregat ketenagakerjaan dari tabel pekerjaan_penduduk
    untuk tingkat KECAMATAN dan KELURAHAN pada satu tahun.
    """
    p_year = _year_filter("p", tahun, "public.pekerjaan_penduduk")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,
            w.tingkat_wilayah,
            COALESCE(MAX(p.tahun), 2026) AS tahun,
            COALESCE(SUM(p.jumlah), 0) AS total_penduduk_kerja,
            COALESCE(SUM(CASE WHEN p.kategori_pekerjaan = 'Belum/Tidak Bekerja' THEN p.jumlah ELSE 0 END), 0) AS belum_bekerja,
            COALESCE(SUM(CASE WHEN p.kategori_pekerjaan IN ('Pelajar/Mahasiswa', 'Pensiunan') THEN p.jumlah ELSE 0 END), 0) AS non_angkatan_lain,
            COALESCE(SUM(CASE WHEN p.kategori_pekerjaan NOT IN ('Belum/Tidak Bekerja', 'Pelajar/Mahasiswa', 'Pensiunan') THEN p.jumlah ELSE 0 END), 0) AS bekerja
        FROM public.wilayah w
        LEFT JOIN public.pekerjaan_penduduk p
            ON p.kode_wilayah = w.kode_wilayah
            AND {p_year}
        WHERE w.tingkat_wilayah IN ('KECAMATAN', 'KELURAHAN', 'KOTA')
        GROUP BY w.kode_wilayah, w.nama_wilayah, w.tingkat_wilayah
        ORDER BY w.tingkat_wilayah, w.kode_wilayah
    """

    return execute_query(sql)


def get_data_kategori_pekerjaan_kota(tahun=None):
    """Mengambil rincian kategori pekerjaan penduduk tingkat Kota Dumai pada satu tahun."""
    p_year = _year_filter("p", tahun, "public.pekerjaan_penduduk")

    sql = f"""
        SELECT
            p.kategori_pekerjaan,
            COALESCE(SUM(p.jumlah_laki_laki), 0) AS jumlah_laki_laki,
            COALESCE(SUM(p.jumlah_perempuan), 0) AS jumlah_perempuan,
            COALESCE(SUM(p.jumlah), 0) AS jumlah
        FROM public.pekerjaan_penduduk p
        WHERE p.kode_wilayah = '1472'
          AND {p_year}
        GROUP BY p.kategori_pekerjaan
        ORDER BY jumlah DESC
    """

    return execute_query(sql)

# DATA IMUNISASI 

def get_data_imunisasi(tahun=None):
    """
    Mengambil data imunisasi berdasarkan wilayah pada satu tahun.

    Cakupan:
    - 7 kecamatan
    - 1 agregat Kota Dumai

    Data ini tidak digabungkan ke dataset K-Means kelurahan.

    Catatan:
    Jumlah bayi terimunisasi bukan persentase IDL.
    Persentase membutuhkan data jumlah sasaran bayi.
    """
    i_year = _year_filter("i", tahun, "imunisasi")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,
            w.tingkat_wilayah,

            i.imunisasi_laki_laki,
            i.imunisasi_perempuan,
            i.total_bayi_terimunisasi

        FROM imunisasi i

        INNER JOIN wilayah w
            ON w.kode_wilayah = i.kode_wilayah

        WHERE w.tingkat_wilayah IN ('KECAMATAN', 'KOTA')
          AND {i_year}

        ORDER BY
            CASE
                WHEN w.tingkat_wilayah = 'KECAMATAN' THEN 1
                WHEN w.tingkat_wilayah = 'KOTA' THEN 2
                ELSE 3
            END,
            w.kode_wilayah
    """

    return execute_query(sql)

# DATA FASILITAS KESEHATAN

def get_data_fasilitas_kesehatan(tahun=None):
    """
    Mengambil data fasilitas kesehatan berdasarkan wilayah pada satu tahun.

    Cakupan:
    - 7 kecamatan
    - 1 agregat Kota Dumai

    Sumber:
    - fasilitas_kesehatan
    - wilayah

    Data digunakan untuk pemetaan persebaran fasilitas.
    Tidak digunakan untuk menghitung kecukupan fasilitas
    karena dataset tidak menyediakan denominator penduduk.
    """
    f_year = _year_filter("f", tahun, "public.fasilitas_kesehatan")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,
            w.tingkat_wilayah,

            f.rumah_sakit_umum,
            f.rumah_sakit_khusus,
            f.puskesmas_rawat_inap,
            f.puskesmas_non_rawat_inap,
            f.klinik_pratama,
            f.posyandu

        FROM public.fasilitas_kesehatan f

        INNER JOIN public.wilayah w
            ON w.kode_wilayah = f.kode_wilayah

        WHERE w.tingkat_wilayah IN (
            'KECAMATAN',
            'KOTA'
        )
          AND {f_year}

        ORDER BY
            CASE
                WHEN w.tingkat_wilayah = 'KECAMATAN'
                    THEN 1
                WHEN w.tingkat_wilayah = 'KOTA'
                    THEN 2
                ELSE 3
            END,
            w.kode_wilayah
    """

    return execute_query(sql)

# VALIDASI DATA IMUNISASI

def get_data_kesiapan_imunisasi(df=None):
    """
    Memeriksa kesiapan data imunisasi.

    Target:
    - 7 kecamatan
    - 1 agregat kota

    Tidak menghitung persentase IDL karena data sasaran bayi
    belum tersedia.
    """

    df = get_data_imunisasi() if df is None else df.copy()

    required_columns = [
        "kode_wilayah",
        "nama_wilayah",
        "tingkat_wilayah",
        "imunisasi_laki_laki",
        "imunisasi_perempuan",
        "total_bayi_terimunisasi",
    ]

    if df.empty:
        return {
            "siap": False,
            "jumlah_kecamatan": 0,
            "jumlah_kota": 0,
            "pesan": "Data imunisasi belum tersedia.",
        }

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        return {
            "siap": False,
            "jumlah_kecamatan": 0,
            "jumlah_kota": 0,
            "kolom_tidak_tersedia": missing_columns,
            "pesan": "Kolom data imunisasi belum lengkap.",
        }

    numeric_columns = [
        "imunisasi_laki_laki",
        "imunisasi_perempuan",
        "total_bayi_terimunisasi",
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    jumlah_kecamatan = int(
        (df["tingkat_wilayah"] == "KECAMATAN").sum()
    )

    jumlah_kota = int(
        (df["tingkat_wilayah"] == "KOTA").sum()
    )

    nilai_kosong = bool(
        df[required_columns].isna().any().any()
    )

    kode_duplikat = bool(
        df["kode_wilayah"].astype(str).duplicated().any()
    )

    nilai_negatif = bool(
        (df[numeric_columns] < 0).any().any()
    )

    siap = all([
        jumlah_kecamatan == JUMLAH_KECAMATAN,
        jumlah_kota == 1,
        len(df) == JUMLAH_KECAMATAN + 1,
        not nilai_kosong,
        not kode_duplikat,
        not nilai_negatif,
    ])

    return {
        "siap": siap,
        "jumlah_kecamatan": jumlah_kecamatan,
        "jumlah_kota": jumlah_kota,
        "jumlah_baris": int(len(df)),
        "persentase_idl_tersedia": False,
        "pesan": (
            "Data imunisasi tersedia untuk 7 kecamatan dan Kota Dumai. "
            "Persentase IDL belum dapat dihitung karena data sasaran bayi "
            "belum tersedia."
            if siap
            else "Data imunisasi belum memenuhi pemeriksaan awal."
        ),
    }

# DATA PENYAKIT

def get_data_penyakit(tahun=None):
    """
    Mengambil data penyakit tingkat Kota Dumai.

    Data saat ini tersedia pada tingkat kota,
    bukan per kecamatan atau kelurahan.

    Tidak menghitung prevalensi karena denominator
    penduduk berisiko dan periode kasus belum tersedia.
    """
    p_year = _year_filter("p", tahun, "public.penyakit")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,
            w.tingkat_wilayah,

            p.nama_penyakit,
            p.jumlah_laki_laki,
            p.jumlah_perempuan,
            p.total_kasus

        FROM public.penyakit p

        INNER JOIN public.wilayah w
            ON w.kode_wilayah = p.kode_wilayah

        WHERE w.tingkat_wilayah = 'KOTA'
          AND {p_year}

        ORDER BY
            p.total_kasus DESC NULLS LAST,
            p.nama_penyakit
    """

    return execute_query(sql)

# DATA PERTUMBUHAN PENDUDUK

def get_data_pertumbuhan_penduduk(tahun=None):
    """
    Mengambil data pertumbuhan penduduk pada tingkat kelurahan
    untuk satu tahun (default: tahun terbaru yang tersedia).
    """
    p_year = _year_filter("p", tahun, "public.pertumbuhan_penduduk")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,

            k.kode_wilayah AS kode_kecamatan,
            k.nama_wilayah AS nama_kecamatan,

            p.tahun,
            p.jumlah_202302,
            p.jumlah_202401,

            p.laki_laki_202302,
            p.perempuan_202302,

            p.laki_laki_202401,
            p.perempuan_202401,

            p.laju_pertumbuhan_laki,
            p.laju_pertumbuhan_perempuan,
            p.laju_pertumbuhan_total,

            CASE
                WHEN p.jumlah_202302 > 0
                    AND p.jumlah_202401 IS NOT NULL
                THEN ROUND(
                    (
                        (
                            p.jumlah_202401::numeric
                            - p.jumlah_202302::numeric
                        )
                        / p.jumlah_202302::numeric
                    ) * 100,
                    4
                )
                ELSE NULL
            END AS perubahan_penduduk_persen

        FROM public.wilayah w

        INNER JOIN public.wilayah k
            ON k.kode_wilayah = LEFT(w.kode_wilayah, 6)
            AND k.tingkat_wilayah = 'KECAMATAN'

        INNER JOIN public.pertumbuhan_penduduk p
            ON p.kode_wilayah = w.kode_wilayah
            AND {p_year}

        WHERE w.tingkat_wilayah = 'KELURAHAN'

        ORDER BY w.kode_wilayah
    """

    return execute_query(sql)


