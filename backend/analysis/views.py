import logging

from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from dashboard.views import get_regional_data
from prediction.data_adapter import (
    get_available_analysis_years,
    get_available_data_years,
    get_data_imunisasi,
    get_data_kesiapan_imunisasi,
    get_data_kesiapan_situah,
)
from prediction.ml_service import get_situah_cache_version, get_situah_engine
from prediction.situah_compat import (
    build_situah_analysis_overview_payload,
    fetch_situah_indikator,
)


logger = logging.getLogger(__name__)

ANALYSIS_OVERVIEW_CACHE_KEY = "analysis:overview:v6"
ANALYSIS_CACHE_TTL = 60


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def analysis_overview(request):
    """
    Ringkasan analisis multisektor kelurahan Kota Dumai menggunakan SituahEngine v1.1.0.
    """
    try:
        raw_tahun = request.query_params.get("tahun")
        tahun = int(raw_tahun) if raw_tahun not in (None, "") else None
        skenario_bobot = (request.query_params.get("skenario_bobot") or "BOBOT_SETARA").strip()
        force_refresh = (
            request.query_params.get("refresh") in ("1", "true")
            or request.query_params.get("force") in ("1", "true")
        )
        cache_ver = get_situah_cache_version()
        cache_key = f"{ANALYSIS_OVERVIEW_CACHE_KEY}:v{cache_ver}:{tahun or 'latest'}:{skenario_bobot}"

        if not force_refresh:
            cached_payload = cache.get(cache_key)
            if cached_payload is not None:
                return Response(cached_payload)

        df_ind = fetch_situah_indikator(tahun=tahun)
        readiness = get_data_kesiapan_situah(df=df_ind, tahun=tahun)
        if not readiness.get("feature_ready", readiness.get("siap")):
            return Response({
                "success": False,
                "message": readiness["pesan"],
                "kesiapan_data": readiness,
            }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        situah_engine = get_situah_engine()
        if skenario_bobot not in situah_engine.topsis["bobot_skenario"]:
            return Response({
                "success": False,
                "message": f"Skenario bobot tidak tersedia: {skenario_bobot}",
            }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        df_imu = get_data_imunisasi(tahun=tahun)
        regional = get_regional_data(tahun=tahun) or []
        payload = build_situah_analysis_overview_payload(
            tahun=tahun,
            skenario_bobot=skenario_bobot,
            df_ind=df_ind,
            df_imunisasi=df_imu,
            regional=regional,
        )
        cache.set(cache_key, payload, ANALYSIS_CACHE_TTL)
        return Response(payload)

    except (ValueError, TypeError, KeyError) as exc:
        logger.exception("Validasi atau pemrosesan analisis SITUAH gagal.")
        return Response({
            "success": False,
            "message": str(exc),
        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    except Exception:
        logger.exception("Gagal menjalankan analisis SITUAH.")
        return Response({
            "success": False,
            "message": "Terjadi kesalahan saat menjalankan analisis.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def analysis_readiness(request):
    """Memeriksa kesiapan seluruh sumber data analisis SITUAH v1.1.0."""
    try:
        raw_tahun = request.query_params.get("tahun")
        tahun = int(raw_tahun) if raw_tahun not in (None, "") else None
        df_ind = fetch_situah_indikator(tahun=tahun)
        readiness = get_data_kesiapan_situah(df=df_ind, tahun=tahun)
        readiness_imunisasi = get_data_kesiapan_imunisasi()

        analysis_years = get_available_analysis_years()
        data_years = get_available_data_years()
        return Response({
            "success": True,
            "engine": "SITUAH v1.1.0",
            "data": {
                "kelurahan": readiness,
                "imunisasi": readiness_imunisasi,
                "tahun_data_tersedia": data_years,
                "tahun_siap_analisis": analysis_years,
            },
            "fitur_analisis": {
                "cluster_kelurahan": readiness["siap"],
                "profiling_multisektor": readiness["siap"],
                "ranking_topsis": readiness["siap"],
                "rule_based_rekomendasi": readiness["siap"],
                "statistik_deskriptif": readiness["siap"],
                "deteksi_outlier": readiness["siap"],
                "data_imunisasi_kecamatan": readiness_imunisasi["siap"],
                "gap_pendidikan": True,
                "gap_kesehatan_idl": True,
            },
            "keterangan": [
                "SituahEngine v1.1.0 aktif (5 model PKL, 12 indikator lintas sektor, 36 kelurahan).",
                "Data multi-tahun 2023–2026 siap dianalisis langsung dari database.",
            ],
        })

    except Exception:
        logger.exception("Gagal memeriksa kesiapan analisis.")
        return Response({
            "success": False,
            "message": "Gagal memeriksa kesiapan analisis.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
