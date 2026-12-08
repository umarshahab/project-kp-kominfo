import numpy as np
import pandas as pd

from django.db import connection

# KONFIGURASI

JUMLAH_KELURAHAN = 36
JUMLAH_KECAMATAN = 7

KOLOM_NUMERIK_KELURAHAN = [
    "bansos_pbi_jk",
    "bansos_pkh",
    "bansos_sembako",
    "disabilitas_grand_total",
    "penduduk_jumlah_penduduk",
]

KOLOM_WAJIB_KELURAHAN = [
    "kode_wilayah",
    "nama_sumber",
    "kecamatan_induk",
    *KOLOM_NUMERIK_KELURAHAN,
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


def get_data_kelurahan(tahun=None):
    """
    Mengambil data 36 kelurahan untuk kebutuhan model K-Means.

    Sumber:
    - wilayah
    - bantuan_sosial
    - disabilitas
    - penduduk_jenis_kelamin

    Hanya mengambil wilayah KELURAHAN pada satu tahun tertentu
    (default: tahun terbaru yang tersedia).
    Data kecamatan dan kota tidak dicampurkan.
    """
    b_year = _year_filter("b", tahun, "bantuan_sosial")
    d_year = _year_filter("d", tahun, "disabilitas")
    p_year = _year_filter("p", tahun, "penduduk_jenis_kelamin")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah AS nama_sumber,
            k.nama_wilayah AS kecamatan_induk,

            b.jumlah_pbi_jk AS bansos_pbi_jk,
            b.jumlah_bansos_pkh AS bansos_pkh,
            b.jumlah_bansos_sembako AS bansos_sembako,

            d.grand_total AS disabilitas_grand_total,

            p.jumlah AS penduduk_jumlah_penduduk

        FROM wilayah w

        INNER JOIN wilayah k
            ON k.kode_wilayah = LEFT(w.kode_wilayah, 6)
            AND k.tingkat_wilayah = 'KECAMATAN'

        LEFT JOIN bantuan_sosial b
            ON b.kode_wilayah = w.kode_wilayah
            AND {b_year}

        LEFT JOIN disabilitas d
            ON d.kode_wilayah = w.kode_wilayah
            AND {d_year}

        LEFT JOIN penduduk_jenis_kelamin p
            ON p.kode_wilayah = w.kode_wilayah
            AND {p_year}

        WHERE w.tingkat_wilayah = 'KELURAHAN'

        ORDER BY w.kode_wilayah
    """

    return execute_query(sql)

# DATA KECAMATAN

def get_data_kecamatan():
    """
    Mengambil identitas 7 kecamatan di Kota Dumai.

    Data indikator pendidikan belum dimasukkan karena
    tabel kerusakan sarana pendidikan masih kosong.
    """

    sql = """
        SELECT
            kode_wilayah,
            nama_wilayah AS nama_kecamatan

        FROM wilayah

        WHERE tingkat_wilayah = 'KECAMATAN'

        ORDER BY kode_wilayah
    """

    return execute_query(sql)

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

# VALIDASI DATA KELURAHAN

def get_data_kesiapan(df=None):
    """
    Memeriksa kelengkapan dan validitas dataset kelurahan
    sebelum digunakan oleh model K-Means.
    """

    df = get_data_kelurahan() if df is None else df.copy()

    if df.empty:
        return {
            "siap": False,
            "jumlah_kelurahan": 0,
            "jumlah_kecamatan": 0,
            "kolom_tidak_tersedia": KOLOM_WAJIB_KELURAHAN,
            "kolom_kosong": [],
            "nilai_tidak_valid": [],
            "kode_wilayah_duplikat": [],
            "pesan": "Data kelurahan belum tersedia.",
        }

    # 1. Pemeriksaan kolom

    missing_columns = [
        col
        for col in KOLOM_WAJIB_KELURAHAN
        if col not in df.columns
    ]

    if missing_columns:
        return {
            "siap": False,
            "jumlah_kelurahan": int(len(df)),
            "jumlah_kecamatan": 0,
            "kolom_tidak_tersedia": missing_columns,
            "kolom_kosong": [],
            "nilai_tidak_valid": [],
            "kode_wilayah_duplikat": [],
            "pesan": "Terdapat kolom wajib yang belum tersedia.",
        }

    # 2. Pemeriksaan nilai kosong

    empty_columns = [
        col
        for col in KOLOM_WAJIB_KELURAHAN
        if df[col].isna().any()
    ]

    # 3. Pemeriksaan kode wilayah

    df["kode_wilayah"] = df["kode_wilayah"].astype(str)

    duplicate_codes = (
        df.loc[
            df["kode_wilayah"].duplicated(keep=False),
            "kode_wilayah"
        ]
        .drop_duplicates()
        .tolist()
    )

    invalid_codes = df[
        ~df["kode_wilayah"].str.fullmatch(r"\d{10}")
    ]["kode_wilayah"].tolist()

    # 4. Pemeriksaan jumlah kecamatan

    jumlah_kecamatan = int(
        df["kecamatan_induk"].nunique()
    )

    # 5. Pemeriksaan nilai numerik

    invalid_values = []

    for col in KOLOM_NUMERIK_KELURAHAN:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

        values = df[col].to_numpy(dtype=float)
        invalid_mask = (
            ~np.isfinite(values)
            | (values < 0)
        )

        if invalid_mask.any():
            invalid_values.append(col)

    # Jumlah penduduk harus lebih besar dari nol.
    if (
        "penduduk_jumlah_penduduk" in df.columns
        and (
            df["penduduk_jumlah_penduduk"].dropna() <= 0
        ).any()
    ):
        if "penduduk_jumlah_penduduk" not in invalid_values:
            invalid_values.append("penduduk_jumlah_penduduk")

    # 6. Pemeriksaan jumlah data

    jumlah_kelurahan = int(len(df))

    jumlah_kelurahan_valid = (
        jumlah_kelurahan == JUMLAH_KELURAHAN
    )

    jumlah_kecamatan_valid = (
        jumlah_kecamatan == JUMLAH_KECAMATAN
    )

    # 7. Status kesiapan

    siap = all([
        jumlah_kelurahan_valid,
        jumlah_kecamatan_valid,
        not empty_columns,
        not invalid_values,
        not duplicate_codes,
        not invalid_codes,
    ])

    return {
        "siap": siap,

        "jumlah_kelurahan": jumlah_kelurahan,
        "jumlah_kecamatan": jumlah_kecamatan,

        "target_kelurahan": JUMLAH_KELURAHAN,
        "target_kecamatan": JUMLAH_KECAMATAN,

        "kolom_tidak_tersedia": [],
        "kolom_kosong": empty_columns,

        "nilai_tidak_valid": invalid_values,
        "kode_wilayah_duplikat": duplicate_codes,
        "kode_wilayah_tidak_valid": invalid_codes,

        "pesan": (
            "Data memenuhi pemeriksaan awal model K-Means."
            if siap
            else "Data belum memenuhi seluruh persyaratan model."
        ),
    }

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

# DATA SEKOLAH

def get_data_sekolah(tahun=None):
    """
    Mengambil data sekolah dan peserta didik pada satu tahun
    (default: tahun terbaru yang tersedia).
    """
    s_year = _year_filter("s", tahun, "public.sekolah")

    sql = f"""
        SELECT
            s.npsn,
            s.tahun,
            s.nama_satuan_pendidikan,

            s.bentuk_pendidikan,
            s.jenjang_pendidikan,
            s.status_sekolah,

            s.kode_wilayah,

            w.nama_wilayah,
            w.tingkat_wilayah,

            s.peserta_didik

        FROM public.sekolah s

        LEFT JOIN public.wilayah w
            ON w.kode_wilayah = s.kode_wilayah

        WHERE {s_year}

        ORDER BY
            s.kode_wilayah NULLS LAST,
            s.jenjang_pendidikan,
            s.nama_satuan_pendidikan
    """

    return execute_query(sql)

# DATA DISABILITAS

def get_data_disabilitas(tahun=None):
    """
    Mengambil data disabilitas pada tingkat kelurahan untuk satu tahun
    (default: tahun terbaru yang tersedia).
    """
    d_year = _year_filter("d", tahun, "public.disabilitas")

    sql = f"""
        SELECT
            w.kode_wilayah,
            w.nama_wilayah,

            k.kode_wilayah AS kode_kecamatan,
            k.nama_wilayah AS nama_kecamatan,

            d.tahun,
            d.disabilitas_fisik,
            d.disabilitas_ganda_multi,
            d.disabilitas_intelektual,
            d.disabilitas_mental,
            d.disabilitas_sensorik_netra,
            d.disabilitas_sensorik_rungu,
            d.disabilitas_sensorik_wicara,

            d.grand_total

        FROM public.wilayah w

        INNER JOIN public.wilayah k
            ON k.kode_wilayah = LEFT(w.kode_wilayah, 6)
            AND k.tingkat_wilayah = 'KECAMATAN'

        LEFT JOIN public.disabilitas d
            ON d.kode_wilayah = w.kode_wilayah
            AND {d_year}

        WHERE w.tingkat_wilayah = 'KELURAHAN'

        ORDER BY w.kode_wilayah
    """

    return execute_query(sql)

