import logging
import math

import pandas as pd
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from prediction.data_adapter import (
    get_available_analysis_years,
    get_available_data_years,
    get_latest_analysis_year,
)
from prediction.ml_service import (
    get_situah_engine,
    run_situah_analysis,
    serialize_situah_result,
)

logger = logging.getLogger(__name__)

SKENARIO_DEFAULT = "BOBOT_SETARA"
LAG_COLUMN = "rasio_kemiskinan_tahun_sebelumnya_pct"


@api_view(["GET"])
@permission_classes([AllowAny])
def v1_health(request):
    engine = get_situah_engine()
    return Response({
        "status": "ready",
        "nama_sistem": "SITUAH",
        "model_utama": 5,
        "jumlah_fitur": len(engine.fitur),
        "jumlah_kelurahan": len(engine.master),
        "status_data": "SIMULASI_TEKNIS",
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def v1_metadata(request):
    engine = get_situah_engine()
    analysis_years = get_available_analysis_years()
    data_years = get_available_data_years()
    latest_year = max(analysis_years) if analysis_years else get_latest_analysis_year()
    return Response({
        "nama_sistem": "SITUAH",
        "versi_deployment": "1.1.0",
        "tahun_tersedia": analysis_years,
        "tahun_data_tersedia": data_years,
        "tahun_terbaru_siap": latest_year,
        "tingkat_wilayah": "KELURAHAN",
        "jumlah_kelurahan": len(engine.master),
        "fitur_input": engine.fitur,
        "kriteria_topsis": engine.kriteria,
        "skenario_bobot": list(engine.topsis["bobot_skenario"]),
        "skenario_default": SKENARIO_DEFAULT,
        "model": [
            "StandardScaler",
            "KMeans",
            "Mean Change Baseline",
            "Cluster Profiling",
            "Rule-Based Recommendation",
            "TOPSIS",
        ],
        "input_data_mentah_didukung": False,
        "diagnostik_profil_lengkap": False,
        "estimasi_tersedia_tahun": [2025],
        "status_data": "SIMULASI_TEKNIS",
        "layak_kebijakan_resmi": False,
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def v1_wilayah(request):
    engine = get_situah_engine()
    return Response({
        "jumlah_wilayah": len(engine.master),
        "data": [
            {
                "kode_wilayah": kode,
                "nama_wilayah": nama,
                "kode_kecamatan": kode[:6],
                "kode_kota": kode[:4],
            }
            for kode, nama in sorted(engine.master.items())
        ],
    })


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def v1_analysis_tahunan(request, tahun):
    engine = get_situah_engine()
    skenario = (request.query_params.get("skenario_bobot") or SKENARIO_DEFAULT).strip()

    if tahun not in get_available_analysis_years():
        return Response(
            {"detail": "Dataset tahun tersebut belum tersedia."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if skenario not in engine.topsis["bobot_skenario"]:
        return Response(
            {"detail": "Skenario bobot tidak tersedia."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    force_refresh = request.query_params.get("refresh") in ("1", "true")
    try:
        payload = run_situah_analysis(
            tahun=tahun,
            skenario_bobot=skenario,
            force_refresh=force_refresh,
        )
        return Response(payload)
    except (ValueError, TypeError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except Exception:
        logger.exception("Gagal menjalankan analisis SITUAH v1.")
        return Response(
            {"detail": "Terjadi kesalahan saat menjalankan analisis tahunan."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def v1_analysis_wilayah(request, tahun, kode):
    engine = get_situah_engine()
    skenario = (request.query_params.get("skenario_bobot") or SKENARIO_DEFAULT).strip()

    if kode not in engine.master:
        return Response(
            {"detail": "Kode kelurahan tidak ditemukan."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if tahun not in get_available_analysis_years():
        return Response(
            {"detail": "Dataset tahun tersebut belum tersedia."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if skenario not in engine.topsis["bobot_skenario"]:
        return Response(
            {"detail": "Skenario bobot tidak tersedia."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    try:
        hasil = run_situah_analysis(tahun=tahun, skenario_bobot=skenario)
        detail = {
            "metadata": hasil["metadata"],
            "kode_wilayah": kode,
            "nama_wilayah": engine.master[kode],
        }
        for key in ("analisis", "indikator", "sektor", "rekomendasi", "ranking_skenario"):
            records = hasil.get(key, [])
            detail[key] = [r for r in records if str(r.get("kode_wilayah")) == kode]
        return Response(detail)
    except (ValueError, TypeError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except Exception:
        logger.exception("Gagal mengambil detail wilayah SITUAH v1.")
        return Response(
            {"detail": "Terjadi kesalahan saat mengambil detail wilayah."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def v1_predict(request):
    engine = get_situah_engine()
    body = request.data if isinstance(request.data, dict) else {}

    if body.get("input_tervalidasi") is not True:
        return Response(
            {
                "detail": (
                    "Input harus melalui validasi preprocessing "
                    "dan feature engineering terlebih dahulu."
                )
            },
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    skenario = (body.get("skenario_bobot") or SKENARIO_DEFAULT).strip()
    if skenario not in engine.topsis["bobot_skenario"]:
        return Response(
            {"detail": "Skenario bobot tidak tersedia."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    rows = body.get("data")
    if not isinstance(rows, list) or len(rows) != 36:
        return Response(
            {"detail": "Field data harus berisi tepat 36 baris kelurahan."},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    kolom_wajib = {"tahun", "kode_wilayah", *engine.fitur}
    kolom_diizinkan = kolom_wajib | {LAG_COLUMN, "riwayat_valid", "nama_wilayah"}

    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            return Response(
                {"detail": f"Format baris {i + 1} tidak valid."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if not kolom_wajib.issubset(row):
            return Response(
                {"detail": f"Kolom wajib kurang pada baris {i + 1}."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if set(row) - kolom_diizinkan:
            return Response(
                {"detail": f"Kolom tidak dikenal pada baris {i + 1}."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if type(row["tahun"]) is not int:
            return Response(
                {"detail": "Tahun wajib berupa integer."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if not 1900 <= row["tahun"] <= 2100:
            return Response(
                {"detail": "Tahun di luar rentang input."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if not isinstance(row["kode_wilayah"], str):
            return Response(
                {"detail": "Kode wilayah wajib berupa string."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        for fitur in engine.fitur:
            nilai = row[fitur]
            if type(nilai) not in (int, float) or not math.isfinite(nilai):
                return Response(
                    {"detail": f"Nilai fitur tidak valid: {fitur}"},
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        if "riwayat_valid" in row and type(row["riwayat_valid"]) is not bool:
            return Response(
                {"detail": "riwayat_valid wajib boolean."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if row.get(LAG_COLUMN) is not None:
            nilai = row[LAG_COLUMN]
            if type(nilai) not in (int, float) or not math.isfinite(nilai) or not 0 <= nilai <= 100:
                return Response(
                    {"detail": "Riwayat kemiskinan tidak valid."},
                    status=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

    try:
        raw_out = engine.run_analysis(
            pd.DataFrame(rows),
            skenario_bobot=skenario,
            input_tervalidasi=True,
        )
        return Response(serialize_situah_result(raw_out))
    except (ValueError, TypeError) as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
