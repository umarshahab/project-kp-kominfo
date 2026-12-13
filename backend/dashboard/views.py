import json
from math import sqrt
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated

REGIONAL_DATA_CACHE_KEY = "dashboard:regional_data:v5"
REGIONAL_DATA_CACHE_TTL = 120
DASHBOARD_WIDGET_CACHE_TTL = 300


def _dashboard_cache_version():
    try:
        from prediction.ml_service import get_situah_cache_version

        return get_situah_cache_version()
    except Exception:
        return 1


def fetch_all(sql, params=None):
    """Menjalankan query dan mengembalikan hasil dalam bentuk dictionary."""
    with connection.cursor() as cursor:
        cursor.execute(sql, params or [])
        columns = [column[0] for column in cursor.description]
        return [
            dict(zip(columns, row))
            for row in cursor.fetchall()
        ]


def number(value):
    return float(value or 0)


def _parse_year_param(tahun=None):
    """Mengembalikan integer tahun yang valid jika diberikan, atau None untuk tahun terbaru."""
    if tahun is not None and str(tahun).strip() != "":
        try:
            return int(str(tahun).strip())
        except (TypeError, ValueError):
            return None
    return None


def get_regional_data(tahun=None):
    """
    Mengambil agregat lintas sektor per kecamatan (7 kecamatan) dalam satu query CTE
    untuk tahun tertentu (default: tahun terbaru yang tersedia):
    - Kependudukan (penduduk_jenis_kelamin)
    - Bantuan Sosial (bantuan_sosial)
    - Disabilitas (disabilitas)
    - Tenaga Kerja (pekerjaan_penduduk)
    - Pendidikan SD–SMP–SMA (sekolah + kerusakan_sarana_pendidikan)
    - Fasilitas Kesehatan & Imunisasi (fasilitas_kesehatan + imunisasi)
    Sekaligus mengurutkan peringkat wilayah berdasarkan rasio penerima BANSOS.
    """
    parsed_year = _parse_year_param(tahun)
    cache_key = f"{REGIONAL_DATA_CACHE_KEY}:{parsed_year if parsed_year is not None else 'latest'}"

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    rows = fetch_all("""
        WITH target AS (
            SELECT COALESCE(
                %s::integer,
                (
                    SELECT p.tahun
                    FROM penduduk_jenis_kelamin p
                    WHERE EXISTS (
                        SELECT 1 FROM pendapatan_penduduk pp WHERE pp.tahun = p.tahun
                    )
                      AND EXISTS (
                        SELECT 1 FROM sekolah s WHERE s.tahun = p.tahun AND COALESCE(s.peserta_didik, 0) > 0
                    )
                    GROUP BY p.tahun
                    ORDER BY p.tahun DESC
                    LIMIT 1
                ),
                (SELECT MAX(tahun) FROM penduduk_jenis_kelamin),
                2026
            ) AS yr
        ),
        pop AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(jumlah), 0) AS penduduk,
                COALESCE(SUM(laki_laki), 0) AS laki_laki,
                COALESCE(SUM(perempuan), 0) AS perempuan
            FROM penduduk_jenis_kelamin, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        bansos AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(jumlah_pbi_jk), 0) AS pbi_jk,
                COALESCE(SUM(jumlah_bansos_pkh), 0) AS pkh,
                COALESCE(SUM(jumlah_bansos_sembako), 0) AS sembako
            FROM bantuan_sosial, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        disab AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(grand_total), 0) AS disabilitas
            FROM disabilitas, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        kerja AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(jumlah), 0) AS tenaga_kerja_total,
                COALESCE(SUM(CASE WHEN kategori_pekerjaan = 'Belum/Tidak Bekerja' THEN jumlah ELSE 0 END), 0) AS belum_bekerja,
                COALESCE(SUM(CASE WHEN kategori_pekerjaan NOT IN ('Belum/Tidak Bekerja', 'Pelajar/Mahasiswa', 'Pensiunan') THEN jumlah ELSE 0 END), 0) AS bekerja
            FROM pekerjaan_penduduk, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        health AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(rumah_sakit_umum), 0) AS rumah_sakit_umum,
                COALESCE(SUM(rumah_sakit_khusus), 0) AS rumah_sakit_khusus,
                COALESCE(SUM(puskesmas_rawat_inap), 0) AS puskesmas_rawat_inap,
                COALESCE(SUM(puskesmas_non_rawat_inap), 0) AS puskesmas_non_rawat_inap,
                COALESCE(SUM(klinik_pratama), 0) AS klinik_pratama,
                COALESCE(SUM(posyandu), 0) AS posyandu
            FROM fasilitas_kesehatan, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        imun AS (
            SELECT
                kode_wilayah,
                COALESCE(SUM(total_bayi_terimunisasi), 0) AS total_bayi_terimunisasi
            FROM imunisasi, target
            WHERE tahun = target.yr
            GROUP BY kode_wilayah
        ),
        school AS (
            SELECT
                LEFT(kode_wilayah, 6) AS kode_kecamatan,
                COUNT(*) FILTER (WHERE UPPER(TRIM(jenjang_pendidikan)) IN ('SD', 'SMP', 'SMA')) AS jumlah_sekolah,
                COUNT(*) FILTER (WHERE UPPER(TRIM(jenjang_pendidikan)) IN ('SD', 'SMP', 'SMA')) AS jumlah_sekolah_sd_smp,
                COALESCE(SUM(peserta_didik) FILTER (WHERE UPPER(TRIM(jenjang_pendidikan)) IN ('SD', 'SMP', 'SMA')), 0) AS peserta_didik
            FROM sekolah, target
            WHERE kode_wilayah IS NOT NULL
              AND tahun = target.yr
            GROUP BY LEFT(kode_wilayah, 6)
        ),
        kerusakan AS (
            SELECT
                LEFT(s.kode_wilayah, 6) AS kode_kecamatan,
                COALESCE(SUM(COALESCE(k.ruang_kelas_baik, 0)), 0) AS ruang_baik,
                COALESCE(SUM(
                    COALESCE(k.ruang_kelas_rusak_ringan, 0)
                    + COALESCE(k.ruang_kelas_rusak_sedang, 0)
                    + COALESCE(k.ruang_kelas_rusak_berat, 0)
                ), 0) AS ruang_rusak
            FROM kerusakan_sarana_pendidikan k
            CROSS JOIN target
            INNER JOIN sekolah s
                ON TRIM(s.npsn) = TRIM(k.npsn)
               AND s.tahun = k.tahun
            WHERE k.tahun = target.yr
              AND UPPER(TRIM(s.jenjang_pendidikan)) IN ('SD', 'SMP', 'SMA')
            GROUP BY LEFT(s.kode_wilayah, 6)
        )
        SELECT
            target.yr AS tahun,
            w.kode_wilayah,
            w.nama_wilayah,
            COALESCE(pop.penduduk, 0) AS penduduk,
            COALESCE(pop.laki_laki, 0) AS laki_laki,
            COALESCE(pop.perempuan, 0) AS perempuan,
            COALESCE(bansos.pbi_jk, 0) AS pbi_jk,
            COALESCE(bansos.pkh, 0) AS pkh,
            COALESCE(bansos.sembako, 0) AS sembako,
            COALESCE(disab.disabilitas, 0) AS disabilitas,
            COALESCE(kerja.tenaga_kerja_total, 0) AS tenaga_kerja_total,
            COALESCE(kerja.belum_bekerja, 0) AS belum_bekerja,
            COALESCE(kerja.bekerja, 0) AS bekerja,
            COALESCE(health.rumah_sakit_umum, 0) AS rumah_sakit_umum,
            COALESCE(health.rumah_sakit_khusus, 0) AS rumah_sakit_khusus,
            COALESCE(health.puskesmas_rawat_inap, 0) AS puskesmas_rawat_inap,
            COALESCE(health.puskesmas_non_rawat_inap, 0) AS puskesmas_non_rawat_inap,
            COALESCE(health.klinik_pratama, 0) AS klinik_pratama,
            COALESCE(health.posyandu, 0) AS posyandu,
            COALESCE(imun.total_bayi_terimunisasi, 0) AS total_bayi_terimunisasi,
            COALESCE(school.jumlah_sekolah, 0) AS jumlah_sekolah,
            COALESCE(school.jumlah_sekolah_sd_smp, 0) AS jumlah_sekolah_sd_smp,
            COALESCE(school.peserta_didik, 0) AS peserta_didik,
            COALESCE(kerusakan.ruang_baik, 0) AS ruang_baik,
            COALESCE(kerusakan.ruang_rusak, 0) AS ruang_rusak
        FROM wilayah w
        CROSS JOIN target
        LEFT JOIN pop ON pop.kode_wilayah = w.kode_wilayah
        LEFT JOIN bansos ON bansos.kode_wilayah = w.kode_wilayah
        LEFT JOIN disab ON disab.kode_wilayah = w.kode_wilayah
        LEFT JOIN kerja ON kerja.kode_wilayah = w.kode_wilayah
        LEFT JOIN health ON health.kode_wilayah = w.kode_wilayah
        LEFT JOIN imun ON imun.kode_wilayah = w.kode_wilayah
        LEFT JOIN school ON school.kode_kecamatan = w.kode_wilayah
        LEFT JOIN kerusakan ON kerusakan.kode_kecamatan = w.kode_wilayah
        WHERE w.tingkat_wilayah = 'KECAMATAN'
        ORDER BY w.nama_wilayah
    """, [parsed_year])

    result = []

    for item in rows:
        penduduk = number(item.get("penduduk"))
        pbi = number(item.get("pbi_jk"))
        pkh = number(item.get("pkh"))
        sembako = number(item.get("sembako"))
        disabilitas = number(item.get("disabilitas"))

        # Akumulasi penerima program, bukan individu unik.
        total_bansos = pbi + pkh + sembako
        rasio = (total_bansos / penduduk) * 100 if penduduk > 0 else 0
        disabilitas_per_1000 = (disabilitas / penduduk) * 1000 if penduduk > 0 else 0

        kerja_total = number(item.get("tenaga_kerja_total"))
        belum_bekerja = number(item.get("belum_bekerja"))
        bekerja = number(item.get("bekerja"))
        persen_belum_bekerja = (belum_bekerja / kerja_total) * 100 if kerja_total > 0 else 0
        persen_bekerja = (bekerja / kerja_total) * 100 if kerja_total > 0 else 0

        ruang_baik = number(item.get("ruang_baik"))
        ruang_rusak = number(item.get("ruang_rusak"))
        total_ruang = ruang_baik + ruang_rusak
        persen_rusak_sd_smp = (ruang_rusak / total_ruang) * 100 if total_ruang > 0 else 0

        total_fasilitas = sum([
            number(item.get("rumah_sakit_umum")),
            number(item.get("rumah_sakit_khusus")),
            number(item.get("puskesmas_rawat_inap")),
            number(item.get("puskesmas_non_rawat_inap")),
            number(item.get("klinik_pratama")),
            number(item.get("posyandu")),
        ])

        result.append({
            "tahun": int(item["tahun"]) if item.get("tahun") is not None else parsed_year,
            "kode_wilayah": item["kode_wilayah"],
            "id": item["nama_wilayah"].lower().replace(" ", "-"),
            "nama": item["nama_wilayah"],
            "penduduk": penduduk,
            "laki_laki": number(item.get("laki_laki")),
            "perempuan": number(item.get("perempuan")),
            "pbi_jk": pbi,
            "pkh": pkh,
            "sembako": sembako,
            "total_bansos": total_bansos,
            "miskin": total_bansos,
            "disabilitas": disabilitas,
            "disabilitas_per_1000": round(disabilitas_per_1000, 2),
            "persentase": round(rasio, 2),
            "rasio_penerima_bansos": round(rasio, 2),
            "tenaga_kerja_total": kerja_total,
            "belum_bekerja": belum_bekerja,
            "bekerja": bekerja,
            "persen_belum_bekerja": round(persen_belum_bekerja, 2),
            "persen_bekerja": round(persen_bekerja, 2),
            "jumlah_fasilitas_kesehatan": total_fasilitas,
            "total_bayi_terimunisasi": number(item.get("total_bayi_terimunisasi")),
            "jumlah_sekolah": number(item.get("jumlah_sekolah")),
            "jumlah_sekolah_sd_smp": number(item.get("jumlah_sekolah_sd_smp")),
            "peserta_didik": number(item.get("peserta_didik")),
            "ruang_rusak_sd_smp": ruang_rusak,
            "total_ruang_sd_smp": total_ruang,
            "persen_rusak_sd_smp": round(persen_rusak_sd_smp, 2),
        })

    # Urutkan peringkat wilayah berdasarkan rasio penerima BANSOS tertinggi.
    if result:
        ranked = sorted(
            result,
            key=lambda r: (-r["rasio_penerima_bansos"], -r["persen_belum_bekerja"]),
        )
        for rank_idx, row in enumerate(ranked, start=1):
            row["prioritas"] = rank_idx
            if rank_idx <= 2:
                row["kategori"] = "Tinggi"
            elif rank_idx <= 5:
                row["kategori"] = "Sedang"
            else:
                row["kategori"] = "Rendah"

    cache.set(cache_key, result, REGIONAL_DATA_CACHE_TTL)

    return result


def pearson_correlation(x_values, y_values):
    """Menghitung korelasi Pearson tanpa library tambahan."""
    if len(x_values) < 2 or len(y_values) < 2:
        return 0

    x_mean = sum(x_values) / len(x_values)
    y_mean = sum(y_values) / len(y_values)

    numerator = sum(
        (x - x_mean) * (y - y_mean)
        for x, y in zip(x_values, y_values)
    )

    x_denominator = sqrt(sum((x - x_mean) ** 2 for x in x_values))
    y_denominator = sqrt(sum((y - y_mean) ** 2 for y in y_values))

    denominator = x_denominator * y_denominator

    if denominator == 0:
        return 0

    return numerator / denominator


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_summary(request):
    tahun = request.GET.get("tahun")
    parsed_year_val = _parse_year_param(tahun)
    cache_key = f"dashboard:summary:v5:v{_dashboard_cache_version()}:{parsed_year_val or 'latest'}"
    cached_summary = cache.get(cache_key)
    if cached_summary is not None:
        return JsonResponse(cached_summary)

    data = get_regional_data(tahun=tahun)

    total_penduduk = sum(row["penduduk"] for row in data)
    total_pbi = sum(row["pbi_jk"] for row in data)
    total_pkh = sum(row["pkh"] for row in data)
    total_sembako = sum(row["sembako"] for row in data)
    total_bansos = total_pbi + total_pkh + total_sembako
    total_fasilitas = sum(row["jumlah_fasilitas_kesehatan"] for row in data)
    total_sekolah = sum(row["jumlah_sekolah"] for row in data)
    total_peserta_didik = sum(row["peserta_didik"] for row in data)
    total_kerja = sum(row["tenaga_kerja_total"] for row in data)
    total_bekerja = sum(row["bekerja"] for row in data)
    total_belum_bekerja = sum(row["belum_bekerja"] for row in data)
    persen_bekerja = (total_bekerja / total_kerja * 100) if total_kerja > 0 else 0
    persen_belum_bekerja = (total_belum_bekerja / total_kerja * 100) if total_kerja > 0 else 0
    total_ruang_rusak = sum(row["ruang_rusak_sd_smp"] for row in data)
    total_ruang = sum(row["total_ruang_sd_smp"] for row in data)
    persen_rusak_sd_smp = (total_ruang_rusak / total_ruang * 100) if total_ruang > 0 else 0

    resolved_year = (
        parsed_year_val
        if parsed_year_val is not None
        else (next((r.get("tahun") for r in data if r.get("tahun") is not None), None) or 2026)
    )

    payload = {
        "tahun": resolved_year,
        "kpi": [
            {
                "id": "bansos",
                "icon": "users",
                "color": "rose",
                "title": "Penerima Bansos",
                "value": f"{int(total_bansos):,}".replace(",", "."),
                "change": f"{(total_bansos / total_penduduk * 100):.1f}%".replace(".", ",") if total_penduduk else None,
                "changeType": "neutral",
                "changeLabel": "PBI-JK, PKH & Sembako",
            },
            {
                "id": "pendidikan",
                "icon": "book-open",
                "color": "blue",
                "title": "Pendidikan (SD–SMP–SMA)",
                "value": f"{int(total_peserta_didik):,}".replace(",", "."),
                "change": f"{persen_rusak_sd_smp:.1f}%".replace(".", ","),
                "changeType": "negative" if persen_rusak_sd_smp > 50 else "neutral",
                "changeLabel": f"Ruang kelas SD–SMP–SMA rusak ({int(total_sekolah)} sekolah)",
            },
            {
                "id": "tenaga-kerja",
                "icon": "briefcase",
                "color": "emerald",
                "title": "Tenaga Kerja",
                "value": f"{persen_bekerja:.1f}%".replace(".", ","),
                "change": f"{int(total_bekerja):,}".replace(",", "."),
                "changeType": "positive",
                "changeLabel": f"Bekerja • {persen_belum_bekerja:.1f}%".replace(".", ",") + " belum/tidak bekerja",
            },
            {
                "id": "kesehatan",
                "icon": "heart",
                "color": "amber",
                "title": "Kesehatan",
                "value": f"{int(total_fasilitas):,}".replace(",", "."),
                "change": f"{len(data)} Kec",
                "changeType": "neutral",
                "changeLabel": "Total fasilitas kesehatan aktif",
            },
        ],
        "total_penduduk": total_penduduk,
        "total_penerima_pbi_jk": total_pbi,
        "total_penerima_pkh": total_pkh,
        "total_penerima_sembako": total_sembako,
        "total_fasilitas_kesehatan": total_fasilitas,
        "total_sekolah": total_sekolah,
        "total_tenaga_kerja_bekerja": total_bekerja,
        "total_tenaga_kerja_belum_bekerja": total_belum_bekerja,
        "persen_bekerja": round(persen_bekerja, 2),
        "persen_belum_bekerja": round(persen_belum_bekerja, 2),
        "jumlah_kecamatan": len(data),
    }
    if data:
        cache.set(cache_key, payload, REGIONAL_DATA_CACHE_TTL)
    return JsonResponse(payload)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_trend(request):
    parsed_year = _parse_year_param(request.GET.get("tahun"))
    cache_key = f"dashboard:trend:v5:v{_dashboard_cache_version()}:{parsed_year or 'latest'}"
    cached_trend = cache.get(cache_key)
    if cached_trend is not None:
        return JsonResponse(cached_trend)

    years_list = [2023, 2024, 2025, 2026]
    data_latest = get_regional_data(tahun=parsed_year)

    yearly_bansos = []
    yearly_sd = []
    yearly_kerja = []
    for yr in years_list:
        yr_rows = data_latest if (parsed_year == yr) else get_regional_data(tahun=yr)
        if yr_rows:
            tot_pop = sum(r["penduduk"] for r in yr_rows)
            tot_ban = sum(r["total_bansos"] for r in yr_rows)
            tot_rusak = sum(r["ruang_rusak_sd_smp"] for r in yr_rows)
            tot_ruang = sum(r["total_ruang_sd_smp"] for r in yr_rows)
            tot_belum = sum(r["belum_bekerja"] for r in yr_rows)
            tot_kerja = sum(r["tenaga_kerja_total"] for r in yr_rows)
            yearly_bansos.append(round((tot_ban / tot_pop * 100) if tot_pop > 0 else 0, 2))
            yearly_sd.append(round((tot_rusak / tot_ruang * 100) if tot_ruang > 0 else 0, 2))
            yearly_kerja.append(round((tot_belum / tot_kerja * 100) if tot_kerja > 0 else 0, 2))
        else:
            yearly_bansos.append(0.0)
            yearly_sd.append(0.0)
            yearly_kerja.append(0.0)

    pop_rows = fetch_all("""
        SELECT
            COALESCE(SUM(p.jumlah_202302), 0) AS penduduk_202302,
            COALESCE(SUM(p.jumlah_202401), 0) AS penduduk_202401
        FROM pertumbuhan_penduduk p
        INNER JOIN wilayah w ON w.kode_wilayah = p.kode_wilayah
        WHERE w.tingkat_wilayah = 'KELURAHAN'
          AND p.tahun = COALESCE(%s::integer, (SELECT MAX(tahun) FROM pertumbuhan_penduduk))
    """, [parsed_year])
    pop_row = pop_rows[0] if pop_rows else {}
    total_2023 = number(pop_row.get("penduduk_202302"))
    total_2024 = number(pop_row.get("penduduk_202401"))
    pop_pct = ((total_2024 - total_2023) / total_2023 * 100) if total_2023 > 0 else 0
    total_imun = sum(r["total_bayi_terimunisasi"] for r in data_latest)

    latest_bansos = yearly_bansos[-1] if yearly_bansos else 0
    latest_sd = yearly_sd[-1] if yearly_sd else 0
    latest_kerja = yearly_kerja[-1] if yearly_kerja else 0

    payload = {
        "years": [str(y) for y in years_list],
        "series": [
            {
                "name": "Rasio Bansos (%)",
                "data": yearly_bansos,
                "color": "#2160A6",
            },
            {
                "name": "Kerusakan SD–SMP–SMA (%)",
                "data": yearly_sd,
                "color": "#F59E0B",
            },
            {
                "name": "Belum/Tidak Bekerja (%)",
                "data": yearly_kerja,
                "color": "#10B981",
            },
        ],
        "summary": [
            {
                "name": "Rasio Bansos (%)",
                "color": "#2160A6",
                "colorLabel": "Garis Biru",
                "direction": "up" if len(yearly_bansos) >= 2 and yearly_bansos[-1] >= yearly_bansos[0] else "down",
                "label": f"2026: {latest_bansos:.1f}% dari penduduk".replace(".", ","),
            },
            {
                "name": "Kerusakan SD–SMP–SMA (%)",
                "color": "#F59E0B",
                "colorLabel": "Garis Kuning",
                "direction": "up" if len(yearly_sd) >= 2 and yearly_sd[-1] >= yearly_sd[0] else "down",
                "label": f"2026: rusak {latest_sd:.1f}%".replace(".", ","),
            },
            {
                "name": "Belum/Tidak Bekerja (%)",
                "color": "#10B981",
                "colorLabel": "Garis Hijau",
                "direction": "up" if len(yearly_kerja) >= 2 and yearly_kerja[-1] >= yearly_kerja[0] else "down",
                "label": f"2026: {latest_kerja:.1f}% tenaga kerja".replace(".", ","),
            },
        ],
        "total_2023": total_2023,
        "total_2024": total_2024,
        "pop_pct": round(pop_pct, 2),
        "total_imunisasi": int(total_imun),
    }
    cache.set(cache_key, payload, DASHBOARD_WIDGET_CACHE_TTL)
    return JsonResponse(payload)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_correlation(request):
    cache_ver = _dashboard_cache_version()
    cache_key = f"dashboard:correlation:v5:v{cache_ver}"
    cached_corr = cache.get(cache_key)
    if cached_corr is not None:
        return JsonResponse(cached_corr)

    try:
        from prediction.situah_compat import build_situah_analysis_overview_payload, fetch_situah_indikator

        overview_cache_key = f"analysis:overview:v6:v{cache_ver}:2025:BOBOT_SETARA"
        overview = cache.get(overview_cache_key)
        if overview is None:
            df_ind = fetch_situah_indikator(tahun=2025)
            if df_ind is not None and len(df_ind) == 36:
                overview = build_situah_analysis_overview_payload(tahun=2025, df_ind=df_ind)
                cache.set(overview_cache_key, overview, 60)

        if overview:
            q1 = next((q for q in overview.get("dua_belas_pertanyaan", []) if q.get("id") == "P1"), None)
            if q1 and q1.get("tabel"):
                top_rows = q1["tabel"][:5]
                matrix = [
                    {
                        "variable": f"{r['indikator']} ({r['sektor']})",
                        "score": f"{float(r['spearman_rho']):+.3f}",
                        "numeric_score": round(float(r["spearman_rho"]), 3),
                    }
                    for r in top_rows
                ]
                highest = matrix[0]
                payload = {
                    "matrix": matrix,
                    "highest": {
                        **highest,
                        "description": (
                            "Korelasi Spearman indikator multisektor terhadap rasio kemiskinan (panel referensi SITUAH 2023–2025). "
                            "Korelasi tidak membuktikan hubungan sebab-akibat."
                        ),
                    },
                }
                cache.set(cache_key, payload, DASHBOARD_WIDGET_CACHE_TTL)
                return JsonResponse(payload)
    except Exception:
        pass

    data = get_regional_data()
    variables = {
        "Pendidikan (Rusak SD–SMP–SMA)": [row["persen_rusak_sd_smp"] for row in data],
        "Tenaga Kerja (Belum Bekerja)": [row["persen_belum_bekerja"] for row in data],
        "Kesehatan (Faskes)": [row["jumlah_fasilitas_kesehatan"] for row in data],
        "Jumlah Penduduk": [row["penduduk"] for row in data],
    }
    target = [row["rasio_penerima_bansos"] for row in data]
    matrix = []
    for name, values in variables.items():
        score = pearson_correlation(values, target)
        matrix.append({
            "variable": name,
            "score": f"{score:+.2f}",
            "numeric_score": round(score, 3),
        })

    highest = max(matrix, key=lambda item: abs(item["numeric_score"])) if matrix else {
        "variable": "Belum tersedia",
        "score": "0.00",
        "numeric_score": 0,
    }
    return JsonResponse({
        "matrix": matrix,
        "highest": {
            **highest,
            "description": (
                "Korelasi Pearson antar-kecamatan terhadap rasio pencatatan penerima BANSOS. "
                "Menunjukkan hubungan statistik, bukan hubungan sebab-akibat."
            ),
        },
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_top_insight(request):
    parsed_year = _parse_year_param(request.GET.get("tahun")) or 2026
    cache_key = f"dashboard:top_insight:v5:v{_dashboard_cache_version()}:{parsed_year}"
    cached_insight = cache.get(cache_key)
    if cached_insight is not None:
        return JsonResponse(cached_insight)

    try:
        from prediction.ml_service import run_situah_analysis

        res = run_situah_analysis(tahun=parsed_year)
        analisis = res.get("analisis", [])
        if analisis:
            top1 = analisis[0]
            c01_n = sum(1 for r in analisis if r.get("kode_cluster") == "C01")
            c02_n = sum(1 for r in analisis if r.get("kode_cluster") == "C02")
            total_rek = len(res.get("rekomendasi", []))
            payload = {
                "title": f"Top Insight {parsed_year} • Prioritas #1 TOPSIS: {top1['nama_wilayah']}",
                "text": (
                    f"{top1['nama_wilayah']} menempati peringkat #1 prioritas kebutuhan multisektor "
                    f"(nilai preferensi TOPSIS {float(top1['nilai_preferensi']):.4f}, sektor dominan {top1['sektor_dominan']}, "
                    f"{top1['jumlah_rekomendasi']} usulan program). Model SITUAH v1.1.0 mengelompokkan 36 kelurahan ke "
                    f"C01 ({c01_n} kelurahan) dan C02 ({c02_n} kelurahan) dengan total {total_rek} usulan program lintas sektor."
                ),
            }
            cache.set(cache_key, payload, REGIONAL_DATA_CACHE_TTL)
            return JsonResponse(payload)
    except Exception:
        pass

    data = get_regional_data()
    if not data:
        return JsonResponse({
            "title": "Data belum tersedia",
            "text": "Belum ada data sektoral pada tingkat kecamatan yang dapat dibandingkan.",
        })

    top_wilayah = min(data, key=lambda row: row["prioritas"])
    return JsonResponse({
        "title": f"Top Insight • Rasio BANSOS Tertinggi: {top_wilayah['nama']}",
        "text": (
            f"Kecamatan {top_wilayah['nama']} memiliki rasio pencatatan BANSOS tertinggi ({top_wilayah['rasio_penerima_bansos']:.1f}%), "
            f"proporsi belum/tidak bekerja {top_wilayah['persen_belum_bekerja']:.1f}%, dan kerusakan SD–SMP–SMA {top_wilayah['persen_rusak_sd_smp']:.1f}%."
        ),
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_recommendations(request):
    cached_recs = cache.get("dashboard:recommendations_top3")
    if cached_recs is not None:
        return JsonResponse(cached_recs, safe=False)

    try:
        from dashboard.models import Recommendation

        top_recs = list(
            Recommendation.objects.filter(source_key__startswith="SITUAH:")
            .order_by("prioritas", "id")[:3]
        )
        if top_recs:
            payload = [
                {
                    "number": idx + 1,
                    "title": rec.judul,
                    "description": f"{rec.lokasi} • {rec.sektor} • OPD: {rec.opd}",
                }
                for idx, rec in enumerate(top_recs)
            ]
            cache.set("dashboard:recommendations_top3", payload, REGIONAL_DATA_CACHE_TTL)
            return JsonResponse(payload, safe=False)
    except Exception:
        pass

    data = get_regional_data()
    if not data:
        return JsonResponse([], safe=False)

    top_kerja = max(data, key=lambda row: row["persen_belum_bekerja"])
    top_sd = max(data, key=lambda row: row["persen_rusak_sd_smp"])
    top_bansos = max(data, key=lambda row: row["rasio_penerima_bansos"])

    recommendations = [
        {
            "number": 1,
            "title": "Perluas peluang ketenagakerjaan",
            "description": (
                f"Prioritaskan pelatihan kerja dan penyerapan tenaga kerja di {top_kerja['nama']} "
                f"(proporsi belum/tidak bekerja {top_kerja['persen_belum_bekerja']:.1f}%)."
            ),
        },
        {
            "number": 2,
            "title": "Perkuat rehabilitasi sarana SD–SMP–SMA",
            "description": (
                f"Verifikasi kondisi ruang kelas SD–SMP–SMA di {top_sd['nama']} "
                f"(tingkat kerusakan {top_sd['persen_rusak_sd_smp']:.1f}%) bersama Dinas Pendidikan."
            ),
        },
        {
            "number": 3,
            "title": "Validasi data bansos & layanan kesehatan",
            "description": (
                f"Evaluasi pencatatan PBI-JK, PKH, dan Sembako di {top_bansos['nama']} "
                f"(rasio {top_bansos['rasio_penerima_bansos']:.1f}%) serta pemantauan kesehatan kota."
            ),
        },
    ]

    return JsonResponse(recommendations, safe=False)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_map(request):
    parsed_year = _parse_year_param(request.GET.get("tahun"))
    data = get_regional_data(tahun=parsed_year)

    return JsonResponse({
        "tahun": parsed_year or 2026,
        "wilayah": data,
        "indikator": "rasio_penerima_bansos",
        "keterangan": (
            "Peta sebaran rasio penerima BANSOS (PBI-JK, PKH, Sembako) terhadap jumlah penduduk "
            "beserta proporsi tenaga kerja (belum/tidak bekerja), kerusakan SD–SMP–SMA, dan disabilitas per kecamatan."
        ),
    })


GEO_CACHE_KEY = "dashboard:geo_kecamatan:v3"


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def geo_kecamatan(request):
    """Menyajikan batas wilayah GeoJSON 7 kecamatan Kota Dumai."""
    cached = cache.get(GEO_CACHE_KEY)
    if cached is not None:
        return JsonResponse(cached)

    candidates = [
        Path(settings.BASE_DIR).parent / "frontend" / "public" / "geo" / "dumai-kecamatan.geojson",
        Path(settings.BASE_DIR) / "static" / "geo" / "dumai-kecamatan.geojson",
    ]
    geojson_path = next((p for p in candidates if p.exists()), None)
    if geojson_path is None:
        return JsonResponse(
            {"detail": "Berkas GeoJSON kecamatan Kota Dumai tidak ditemukan."},
            status=404,
        )

    with geojson_path.open("r", encoding="utf-8") as fp:
        data = json.load(fp)

    cache.set(GEO_CACHE_KEY, data, timeout=3600)
    return JsonResponse(data)
