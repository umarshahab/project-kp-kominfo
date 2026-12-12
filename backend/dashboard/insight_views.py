import logging

import pandas as pd

from django.core.cache import cache
from django.db.models import Count, Q
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from prediction.data_adapter import (
    get_data_fasilitas_kesehatan,
    get_data_imunisasi,
    get_data_kesiapan_situah,
    get_data_pendidikan_sd_smp,
    get_data_penyakit,
    get_data_pertumbuhan_penduduk,
    get_data_tenaga_kerja,
)
from prediction.ml_service import get_situah_engine
from prediction.situah_compat import (
    build_situah_insights_payload,
    fetch_situah_indikator,
)

from .models import Recommendation
from .views import get_regional_data


logger = logging.getLogger(__name__)

INSIGHT_CACHE_KEY = "dashboard:insights:situah:v6"
INSIGHT_CACHE_TTL = 60


def _angka(nilai, desimal=2):
    """Mengubah nilai numerik menjadi tipe float Python."""
    return round(float(nilai), desimal)


def _ambil_ringkasan_pendidikan_sd():
    """Mengambil analisis gap kerusakan ruang kelas SD–SMP per kecamatan."""
    try:
        df_sd = get_data_pendidikan_sd_smp()
        if df_sd is None or df_sd.empty:
            return {"tersedia": False, "kecamatan": []}

        work = df_sd.copy()
        work["total_ruang_rusak"] = pd.to_numeric(work["total_ruang_rusak"], errors="coerce").fillna(0)
        work["total_ruang_kelas"] = pd.to_numeric(work["total_ruang_kelas"], errors="coerce").fillna(0)
        work["pendidikan_sd_persen_ruang_rusak"] = (
            pd.to_numeric(work["pendidikan_sd_persen_ruang_rusak"], errors="coerce").fillna(0.0)
        )

        total_rusak_kota = int(work["total_ruang_rusak"].sum())
        total_kelas_kota = int(work["total_ruang_kelas"].sum())
        persen_kota = _angka(
            (100.0 * total_rusak_kota / total_kelas_kota) if total_kelas_kota > 0 else 0.0
        )

        work = work.sort_values(
            ["pendidikan_sd_persen_ruang_rusak", "total_ruang_rusak"],
            ascending=[False, False],
        ).reset_index(drop=True)

        kecamatan = []
        for idx, row in enumerate(work.itertuples(index=False), start=1):
            persen_kec = _angka(row.pendidikan_sd_persen_ruang_rusak)
            gap_pp = _angka(persen_kec - persen_kota)
            kecamatan.append({
                "nama_kecamatan": str(row.nama_kecamatan),
                "jumlah_sekolah": int(row.jumlah_sekolah),
                "total_ruang_rusak": int(row.total_ruang_rusak),
                "total_ruang_kelas": int(row.total_ruang_kelas),
                "rusak_berat": int(row.rusak_berat),
                "persen_rusak": persen_kec,
                "gap_pp": gap_pp,
                "di_atas_rata_kota": bool(gap_pp > 0),
                "peringkat": idx,
            })

        di_atas_kota = [k for k in kecamatan if k["di_atas_rata_kota"]]
        return {
            "tersedia": True,
            "persen_rusak_kota": persen_kota,
            "total_ruang_rusak": total_rusak_kota,
            "total_ruang_kelas": total_kelas_kota,
            "jumlah_kecamatan_di_atas_kota": len(di_atas_kota),
            "kecamatan": kecamatan,
        }
    except Exception:
        logger.warning("Ringkasan pendidikan SD tidak tersedia untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_kesehatan():
    """Mengambil ringkasan imunisasi, fasilitas kesehatan, dan penyakit dari database."""
    hasil = {
        "tersedia": False,
        "total_bayi_terimunisasi": 0,
        "imunisasi_kecamatan": [],
        "total_fasilitas_kesehatan": 0,
        "rincian_fasilitas": {},
        "penyakit_tertinggi": [],
    }

    try:
        df_imu = get_data_imunisasi()
        if df_imu is not None and not df_imu.empty and "tingkat_wilayah" in df_imu.columns:
            kec_imu = df_imu[df_imu["tingkat_wilayah"] == "KECAMATAN"].copy()
            kota_imu = df_imu[df_imu["tingkat_wilayah"] == "KOTA"]
            if not kota_imu.empty:
                hasil["total_bayi_terimunisasi"] = int(
                    pd.to_numeric(kota_imu["total_bayi_terimunisasi"], errors="coerce").fillna(0).sum()
                )
            else:
                hasil["total_bayi_terimunisasi"] = int(
                    pd.to_numeric(kec_imu["total_bayi_terimunisasi"], errors="coerce").fillna(0).sum()
                )

            hasil["imunisasi_kecamatan"] = [
                {
                    "nama_kecamatan": str(row.nama_wilayah),
                    "laki_laki": int(row.imunisasi_laki_laki or 0),
                    "perempuan": int(row.imunisasi_perempuan or 0),
                    "total_bayi": int(row.total_bayi_terimunisasi or 0),
                }
                for row in kec_imu.sort_values("total_bayi_terimunisasi", ascending=False).itertuples(index=False)
            ]
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data imunisasi gagal dimuat untuk insight.", exc_info=True)

    try:
        df_faskes = get_data_fasilitas_kesehatan()
        if df_faskes is not None and not df_faskes.empty and "tingkat_wilayah" in df_faskes.columns:
            sumber = df_faskes[df_faskes["tingkat_wilayah"] == "KOTA"]
            if sumber.empty:
                sumber = df_faskes[df_faskes["tingkat_wilayah"] == "KECAMATAN"]
            kolom_faskes = [
                "rumah_sakit_umum",
                "rumah_sakit_khusus",
                "puskesmas_rawat_inap",
                "puskesmas_non_rawat_inap",
                "klinik_pratama",
                "posyandu",
            ]
            rincian = {
                kol: int(pd.to_numeric(sumber[kol], errors="coerce").fillna(0).sum())
                for kol in kolom_faskes
                if kol in sumber.columns
            }
            hasil["rincian_fasilitas"] = rincian
            hasil["total_fasilitas_kesehatan"] = sum(rincian.values())
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data fasilitas kesehatan gagal dimuat untuk insight.", exc_info=True)

    try:
        df_penyakit = get_data_penyakit()
        if df_penyakit is not None and not df_penyakit.empty and "nama_penyakit" in df_penyakit.columns:
            spesifik = df_penyakit[
                ~df_penyakit["nama_penyakit"].astype(str).str.lower().str.contains("penyakit lain")
            ].head(5)
            hasil["penyakit_tertinggi"] = [
                {
                    "nama_penyakit": str(row.nama_penyakit),
                    "total_kasus": int(row.total_kasus or 0),
                    "laki_laki": int(row.jumlah_laki_laki or 0),
                    "perempuan": int(row.jumlah_perempuan or 0),
                }
                for row in spesifik.itertuples(index=False)
            ]
            hasil["tersedia"] = True
    except Exception:
        logger.warning("Data penyakit gagal dimuat untuk insight.", exc_info=True)

    return hasil


def _ambil_ringkasan_kependudukan():
    """Mengambil ringkasan perubahan penduduk antar periode."""
    try:
        df_pert = get_data_pertumbuhan_penduduk()
        required = {"nama_kecamatan", "jumlah_202302", "jumlah_202401"}
        if df_pert is None or df_pert.empty or not required.issubset(df_pert.columns):
            return {"tersedia": False, "kecamatan": []}

        df = df_pert.copy()
        df["jumlah_202302"] = pd.to_numeric(df["jumlah_202302"], errors="coerce").fillna(0)
        df["jumlah_202401"] = pd.to_numeric(df["jumlah_202401"], errors="coerce").fillna(0)

        total_2023 = int(df["jumlah_202302"].sum())
        total_2024 = int(df["jumlah_202401"].sum())
        selisih = total_2024 - total_2023
        persen = _angka((selisih / total_2023 * 100) if total_2023 > 0 else 0)

        grouped = (
            df.groupby("nama_kecamatan", as_index=False)[["jumlah_202302", "jumlah_202401"]]
            .sum()
        )
        grouped["selisih"] = grouped["jumlah_202401"] - grouped["jumlah_202302"]
        grouped["persen"] = grouped.apply(
            lambda r: _angka((r["selisih"] / r["jumlah_202302"] * 100) if r["jumlah_202302"] > 0 else 0),
            axis=1,
        )
        grouped = grouped.sort_values("persen", ascending=False)

        kecamatan = [
            {
                "nama_kecamatan": str(row.nama_kecamatan),
                "penduduk_202302": int(row.jumlah_202302),
                "penduduk_202401": int(row.jumlah_202401),
                "selisih": int(row.selisih),
                "perubahan_persen": float(row.persen),
            }
            for row in grouped.itertuples(index=False)
        ]

        tahun_akhir = (
            int(pd.to_numeric(df["tahun"], errors="coerce").dropna().max())
            if "tahun" in df.columns and df["tahun"].notna().any()
            else 2026
        )
        tahun_awal = tahun_akhir - 1

        return {
            "tersedia": True,
            "tahun": tahun_akhir,
            "periode_awal": str(tahun_awal),
            "periode_akhir": str(tahun_akhir),
            "total_202302": total_2023,
            "total_202401": total_2024,
            "selisih": selisih,
            "perubahan_persen": persen,
            "kecamatan": kecamatan,
        }
    except Exception:
        logger.warning("Data pertumbuhan penduduk gagal dimuat untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_tenaga_kerja():
    """Mengambil ringkasan tenaga kerja dari tabel pekerjaan_penduduk."""
    try:
        df_kerja = get_data_tenaga_kerja()
        if df_kerja is None or df_kerja.empty or "tingkat_wilayah" not in df_kerja.columns:
            return {"tersedia": False, "kecamatan": []}

        kec = df_kerja[df_kerja["tingkat_wilayah"] == "KECAMATAN"].copy()
        if kec.empty:
            return {"tersedia": False, "kecamatan": []}

        for col in ("total_penduduk_kerja", "belum_bekerja", "bekerja"):
            kec[col] = pd.to_numeric(kec[col], errors="coerce").fillna(0)

        total = int(kec["total_penduduk_kerja"].sum())
        bekerja = int(kec["bekerja"].sum())
        belum = int(kec["belum_bekerja"].sum())

        kec["persen_belum_bekerja"] = kec.apply(
            lambda r: _angka((r["belum_bekerja"] / r["total_penduduk_kerja"] * 100) if r["total_penduduk_kerja"] > 0 else 0),
            axis=1,
        )
        kec["persen_bekerja"] = kec.apply(
            lambda r: _angka((r["bekerja"] / r["total_penduduk_kerja"] * 100) if r["total_penduduk_kerja"] > 0 else 0),
            axis=1,
        )
        kec = kec.sort_values("persen_belum_bekerja", ascending=False)

        return {
            "tersedia": True,
            "total": total,
            "bekerja": bekerja,
            "belum_bekerja": belum,
            "persen_bekerja": _angka((bekerja / total * 100) if total > 0 else 0),
            "persen_belum_bekerja": _angka((belum / total * 100) if total > 0 else 0),
            "kecamatan": [
                {
                    "nama_kecamatan": str(row.nama_wilayah),
                    "total": int(row.total_penduduk_kerja),
                    "bekerja": int(row.bekerja),
                    "belum_bekerja": int(row.belum_bekerja),
                    "persen_bekerja": float(row.persen_bekerja),
                    "persen_belum_bekerja": float(row.persen_belum_bekerja),
                }
                for row in kec.itertuples(index=False)
            ],
        }
    except Exception:
        logger.warning("Data tenaga kerja gagal dimuat untuk insight.", exc_info=True)
        return {"tersedia": False, "kecamatan": []}


def _ambil_ringkasan_rekomendasi():
    """Mengambil ringkasan status rekomendasi yang tersimpan di database."""
    try:
        agg = Recommendation.objects.aggregate(
            total=Count("id"),
            baru=Count("id", filter=Q(status="baru")),
            tersimpan=Count("id", filter=Q(status="tersimpan")),
            diterapkan=Count("id", filter=Q(status="diterapkan")),
            diabaikan=Count("id", filter=Q(status="diabaikan")),
        )
        return {k: int(v or 0) for k, v in agg.items()}
    except Exception:
        logger.warning("Ringkasan tabel rekomendasi gagal diambil.", exc_info=True)
        return {"total": 0, "baru": 0, "tersimpan": 0, "diterapkan": 0, "diabaikan": 0}


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_insights(request):
    """
    Menyediakan insight multisektor yang terhubung ke SituahEngine v1.1.0
    dan ringkasan sektoral PostgreSQL.
    """
    try:
        kategori_filter = (request.query_params.get("kategori") or "").strip()
        raw_tahun = request.query_params.get("tahun")
        tahun = int(raw_tahun) if raw_tahun not in (None, "") else None
        skenario_bobot = (request.query_params.get("skenario_bobot") or "BOBOT_SETARA").strip()
        force_refresh = (
            request.query_params.get("refresh") in ("1", "true")
            or request.query_params.get("force") in ("1", "true")
        )
        cache_key = f"{INSIGHT_CACHE_KEY}:{tahun or 'latest'}:{skenario_bobot}"

        payload = None if force_refresh else cache.get(cache_key)

        if payload is None:
            df_ind = fetch_situah_indikator(tahun=tahun)
            readiness = get_data_kesiapan_situah(df=df_ind, tahun=tahun)
            if not readiness.get("siap"):
                return Response({
                    "success": False,
                    "message": readiness.get("pesan") or "Data indikator SITUAH belum tersedia.",
                    "data": readiness,
                }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

            situah_engine = get_situah_engine()
            if skenario_bobot not in situah_engine.topsis["bobot_skenario"]:
                return Response({
                    "success": False,
                    "message": f"Skenario bobot tidak tersedia: {skenario_bobot}",
                }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

            pendidikan_sd = _ambil_ringkasan_pendidikan_sd()
            kesehatan = _ambil_ringkasan_kesehatan()
            kependudukan = _ambil_ringkasan_kependudukan()
            tenaga_kerja = _ambil_ringkasan_tenaga_kerja()
            rekomendasi_db = _ambil_ringkasan_rekomendasi()
            regional = get_regional_data(tahun=tahun) or []
            payload = build_situah_insights_payload(
                tahun=tahun,
                skenario_bobot=skenario_bobot,
                df_ind=df_ind,
                pendidikan_sd=pendidikan_sd,
                kesehatan=kesehatan,
                kependudukan=kependudukan,
                tenaga_kerja=tenaga_kerja,
                rekomendasi_db=rekomendasi_db,
                regional=regional,
            )
            cache.set(cache_key, payload, INSIGHT_CACHE_TTL)

        if kategori_filter and kategori_filter.lower() != "semua kategori":
            filtered_findings = [
                item for item in payload.get("temuanSektor", [])
                if kategori_filter.lower() in item.get("kategori", "").lower()
                or kategori_filter.lower() in item.get("sektorLabel", "").lower()
            ]
            response_payload = {
                **payload,
                "temuanSektor": filtered_findings,
            }
        else:
            response_payload = payload

        return Response(response_payload)

    except (ValueError, TypeError, KeyError) as exc:
        return Response({
            "success": False,
            "message": str(exc),
        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    except Exception:
        logger.exception("Gagal menghasilkan insight SITUAH.")
        return Response({
            "success": False,
            "message": "Terjadi kesalahan saat menghasilkan insight.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
