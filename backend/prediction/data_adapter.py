import numpy as np
import pandas as pd

from django.db import connection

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

# HELPER QUERY

def execute_query(sql):
    """
    Menjalankan SQL dan mengembalikan hasil dalam DataFrame.
    """

    with connection.cursor() as cursor:
        cursor.execute(sql)

        columns = [col[0] for col in cursor.description]
        rows = cursor.fetchall()

    return pd.DataFrame(rows, columns=columns)

# DATA KELURAHAN

def _year_filter(table_alias, tahun, table_name):
    """Mengembalikan ekspresi filter tahun tunggal yang aman bagi query SQL."""
    if tahun is not None:
        return f"{table_alias}.tahun = {int(tahun)}"
    return f"{table_alias}.tahun = COALESCE((SELECT MAX(tahun) FROM {table_name}), 2025)"


def _resolve_latest_year():
    sql = """
        SELECT COALESCE(MAX(tahun), 2026) AS tahun
        FROM public.penduduk_jenis_kelamin
    """
    df = execute_query(sql)
    if df is not None and not df.empty:
        val = pd.to_numeric(df["tahun"].iloc[0], errors="coerce")
        if pd.notna(val):
            return int(val)
    return 2026


def get_available_analysis_years():
    """Mengembalikan daftar tahun yang tersedia lengkap untuk SituahEngine."""
    sql = """
        SELECT DISTINCT tahun
        FROM public.penduduk_jenis_kelamin
        ORDER BY tahun
    """
    df = execute_query(sql)
    if df is None or df.empty or "tahun" not in df.columns:
        return [2023, 2024, 2025, 2026]
    return [int(y) for y in pd.to_numeric(df["tahun"], errors="coerce").dropna().tolist()]


def get_data_indikator_kelurahan(tahun=None):
    """
    Mengambil 12 fitur indikator terhitung untuk 36 kelurahan Kota Dumai
    pada satu tahun tertentu langsung dari tabel sektoral PostgreSQL
    dalam satu query tunggal untuk SituahEngine.
    """
    year_expr = (
        f"{int(tahun)}::integer"
        if tahun is not None
        else "COALESCE((SELECT MAX(tahun) FROM public.penduduk_jenis_kelamin), 2026)::integer"
    )

    sql = f"""
        WITH target AS (
            SELECT {year_expr} AS yr, ({year_expr} - 1) AS prev_yr
        )
        SELECT
            target.yr AS tahun,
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
                    WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 1000.0
                AS sosial__total_terlantar_per_1000_penduduk,
            (alt.total_terlayani::float / NULLIF(alt.total_terlantar, 0)) * 100.0
                AS sosial__cakupan_layanan_terlantar_pct,
            (dis.grand_total::float / NULLIF(
                CASE
                    WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 1000.0
                AS sosial__disabilitas_tercatat_per_1000_penduduk,
            (sks.jumlah_pekerja_sosial::float / NULLIF(
                CASE
                    WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                    ELSE pjk.jumlah
                END, 0
            )) * 10000.0
                AS sosial__pekerja_sosial_per_10000_penduduk,

            CASE
                WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                ELSE pjk.jumlah
            END::float AS penduduk_kandidat,
            bcurr.kemiskinan::float AS kemiskinan_jiwa,

            CASE
                WHEN target.yr < 2026 AND bcurr.kemiskinan IS NOT NULL AND (
                    CASE
                        WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                        ELSE pjk.jumlah
                    END
                ) > 0
                THEN (bcurr.kemiskinan::float / (
                    CASE
                        WHEN target.yr = 2025 THEN COALESCE(NULLIF(pp26.jumlah_202302, 0), pjk.jumlah)
                        ELSE pjk.jumlah
                    END
                )::float) * 100.0
                ELSE NULL
            END AS rasio_kemiskinan_aktual_pct,

            CASE
                WHEN target.yr = 2025 AND bprev.kemiskinan IS NOT NULL AND pprev.jumlah > 0
                THEN (bprev.kemiskinan::float / pprev.jumlah::float) * 100.0
                ELSE NULL
            END AS rasio_kemiskinan_tahun_sebelumnya_pct,

            CASE
                WHEN target.yr = 2025 AND bprev.kemiskinan IS NOT NULL AND pprev.jumlah > 0
                THEN TRUE
                ELSE FALSE
            END AS riwayat_valid

        FROM wilayah w
        CROSS JOIN target
        INNER JOIN wilayah k
            ON k.kode_wilayah = LEFT(w.kode_wilayah, 6)
            AND k.tingkat_wilayah = 'KECAMATAN'
        LEFT JOIN putus_sekolah ps
            ON ps.kode_wilayah = w.kode_wilayah AND ps.tahun = target.yr
        LEFT JOIN pelayanan_kesehatan pk
            ON pk.kode_wilayah = w.kode_wilayah AND pk.tahun = target.yr
        LEFT JOIN imunisasi imu
            ON imu.kode_wilayah = w.kode_wilayah AND imu.tahun = target.yr
        LEFT JOIN pendapatan_penduduk pend
            ON pend.kode_wilayah = w.kode_wilayah AND pend.tahun = target.yr
        LEFT JOIN anak_lansia_terlantar alt
            ON alt.kode_wilayah = w.kode_wilayah AND alt.tahun = target.yr
        LEFT JOIN disabilitas dis
            ON dis.kode_wilayah = w.kode_wilayah AND dis.tahun = target.yr
        LEFT JOIN sarana_kesejahteraan_sosial sks
            ON sks.kode_wilayah = w.kode_wilayah AND sks.tahun = target.yr
        LEFT JOIN penduduk_jenis_kelamin pjk
            ON pjk.kode_wilayah = w.kode_wilayah AND pjk.tahun = target.yr
        LEFT JOIN pertumbuhan_penduduk pp26
            ON pp26.kode_wilayah = w.kode_wilayah AND pp26.tahun = 2026 AND target.yr = 2025
        LEFT JOIN bantuan_sosial bcurr
            ON bcurr.kode_wilayah = w.kode_wilayah AND bcurr.tahun = target.yr
        LEFT JOIN bantuan_sosial bprev
            ON bprev.kode_wilayah = w.kode_wilayah AND bprev.tahun = target.prev_yr
        LEFT JOIN penduduk_jenis_kelamin pprev
            ON pprev.kode_wilayah = w.kode_wilayah AND pprev.tahun = target.prev_yr
        WHERE w.tingkat_wilayah = 'KELURAHAN'
        ORDER BY w.kode_wilayah
    """
    df = execute_query(sql)
    if df is not None and not df.empty and "kode_wilayah" in df.columns:
        df["kode_wilayah"] = df["kode_wilayah"].astype(str).str.strip()
        if "riwayat_valid" in df.columns:
            df["riwayat_valid"] = df["riwayat_valid"].astype(bool)
    return df


def get_data_kesiapan_situah(df=None, tahun=None):
    """Memeriksa kesiapan 12 fitur SituahEngine pada 36 kelurahan."""
    df = get_data_indikator_kelurahan(tahun=tahun) if df is None else df.copy()
    required = ["tahun", "kode_wilayah", *FITUR_12_SITUAH]

    if df is None or df.empty:
        return {
            "siap": False,
            "jumlah_kelurahan": 0,
            "kolom_tidak_tersedia": required,
            "kolom_kosong": [],
            "nilai_tidak_valid": [],
            "pesan": "Data indikator kelurahan belum tersedia.",
        }

    missing = [c for c in required if c not in df.columns]
    if missing:
        return {
            "siap": False,
            "jumlah_kelurahan": int(len(df)),
            "kolom_tidak_tersedia": missing,
            "kolom_kosong": [],
            "nilai_tidak_valid": [],
            "pesan": "Kolom indikator SituahEngine belum lengkap.",
        }

    empty_cols = [c for c in required if df[c].isna().any()]
    invalid_vals = []
    for col in FITUR_12_SITUAH:
        vals = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(vals).all():
            invalid_vals.append(col)

    dup_codes = df.loc[df["kode_wilayah"].astype(str).duplicated(keep=False), "kode_wilayah"].drop_duplicates().tolist()
    siap = (
        len(df) == JUMLAH_KELURAHAN
        and not empty_cols
        and not invalid_vals
        and not dup_codes
        and df["tahun"].nunique() == 1
    )
    return {
        "siap": siap,
        "tahun": int(df["tahun"].iloc[0]) if not df.empty else None,
        "jumlah_kelurahan": int(len(df)),
        "target_kelurahan": JUMLAH_KELURAHAN,
        "jumlah_fitur": len(FITUR_12_SITUAH),
        "kolom_tidak_tersedia": [],
        "kolom_kosong": empty_cols,
        "nilai_tidak_valid": invalid_vals,
        "kode_wilayah_duplikat": dup_codes,
        "pesan": (
            "Data 12 indikator memenuhi persyaratan SituahEngine."
            if siap
            else "Data indikator belum memenuhi seluruh persyaratan model."
        ),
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
                AND UPPER(TRIM(s.jenjang_pendidikan)) IN ('SD', 'SMP')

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


