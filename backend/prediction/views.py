import logging

from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from prediction.data_adapter import (
    get_available_analysis_years,
    get_data_kesiapan_situah,
)
from prediction.ml_service import (
    get_situah_cache_version,
    get_situah_engine,
    run_situah_analysis,
)
from prediction.situah_compat import (
    _kecamatan_map_by_kode,
    cluster_code_to_legacy,
    fetch_situah_indikator,
)

logger = logging.getLogger(__name__)

PREDICTION_CLUSTER_CACHE_KEY = "prediction:cluster:v3"
PREDICTION_CACHE_TTL = 60


def _parse_year(raw_val):
    if raw_val is None or str(raw_val).strip() == "":
        return None
    return int(str(raw_val).strip())


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def prediction_readiness(request):
    """Memeriksa kesiapan data 12 indikator sebelum SituahEngine dijalankan."""
    try:
        tahun = _parse_year(request.query_params.get("tahun"))
        df_ind = fetch_situah_indikator(tahun=tahun)
        result = get_data_kesiapan_situah(df=df_ind, tahun=tahun)
        return Response({
            "success": True,
            "engine": "SITUAH v1.1.0",
            "data": result,
        })
    except (ValueError, TypeError) as exc:
        return Response({
            "success": False,
            "message": str(exc),
        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except Exception:
        logger.exception("Gagal memeriksa kesiapan data prediksi.")
        return Response({
            "success": False,
            "message": "Gagal memeriksa kesiapan data prediksi.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def prediction_cluster(request):
    """Menjalankan klasterisasi dan pemeringkatan TOPSIS menggunakan SituahEngine v1.1.0."""
    try:
        tahun = _parse_year(request.query_params.get("tahun"))
        skenario_bobot = (request.query_params.get("skenario_bobot") or "BOBOT_SETARA").strip()
        force_refresh = (
            request.query_params.get("refresh") in ("1", "true")
            or request.query_params.get("force") in ("1", "true")
        )
        cache_ver = get_situah_cache_version()
        cache_key = f"{PREDICTION_CLUSTER_CACHE_KEY}:v{cache_ver}:{tahun or 'latest'}:{skenario_bobot}"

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
                "data": readiness,
            }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        situah_engine = get_situah_engine()
        if skenario_bobot not in situah_engine.topsis["bobot_skenario"]:
            return Response({
                "success": False,
                "message": f"Skenario bobot tidak tersedia: {skenario_bobot}",
            }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        result = run_situah_analysis(
            tahun=tahun,
            skenario_bobot=skenario_bobot,
            force_refresh=force_refresh,
            df_indikator=df_ind,
        )
        kec_by_kode = _kecamatan_map_by_kode()
        distribusi = {"C1": 0, "C2": 0}
        records = []
        for row in result["analisis"]:
            kode = str(row["kode_wilayah"])
            c_leg = cluster_code_to_legacy(row["kode_cluster"])
            distribusi[c_leg] = distribusi.get(c_leg, 0) + 1
            records.append({
                "kode_wilayah": kode,
                "nama_sumber": row["nama_wilayah"],
                "kecamatan_induk": kec_by_kode.get(kode, ""),
                "cluster_d_k2": c_leg,
                "kode_cluster": row["kode_cluster"],
                "cluster": row["cluster"],
                "PC1": row["PC1"],
                "PC2": row["PC2"],
                "peringkat_topsis": row["peringkat_topsis"],
                "nilai_preferensi": row["nilai_preferensi"],
                "masuk_top_10": row["masuk_top_10"],
                "sektor_dominan": row["sektor_dominan"],
                "skor_kebutuhan_multisektor": row["skor_kebutuhan_multisektor"],
                "skor_kebutuhan_pendidikan": row["skor_kebutuhan_pendidikan"],
                "skor_kebutuhan_kesehatan": row["skor_kebutuhan_kesehatan"],
                "skor_kebutuhan_ekonomi": row["skor_kebutuhan_ekonomi"],
                "skor_kebutuhan_sosial": row["skor_kebutuhan_sosial"],
                "estimasi_kemiskinan_pct": row.get("estimasi_kemiskinan_pct"),
                "jumlah_rekomendasi": row["jumlah_rekomendasi"],
            })

        payload = {
            "success": True,
            "model": "SITUAH v1.1.0 (StandardScaler + KMeans + PCA + TOPSIS)",
            "tahun": result["metadata"]["tahun"],
            "tahun_tersedia": get_available_analysis_years(),
            "skenario_bobot": skenario_bobot,
            "skenario_tersedia": list(situah_engine.topsis["bobot_skenario"]),
            "status_model": "SIMULASI_TEKNIS",
            "status_analisis": "USULAN_BELUM_DIVALIDASI_INSTANSI",
            "jumlah_kelurahan": len(records),
            "jumlah_cluster": 2,
            "distribusi_cluster": distribusi,
            "hasil": records,
            "situah_metadata": result["metadata"],
            "catatan": (
                "Hasil cluster & peringkat TOPSIS merupakan simulasi teknis model SITUAH v1.1.0 "
                "dan bukan penetapan prioritas resmi."
            ),
        }
        cache.set(cache_key, payload, PREDICTION_CACHE_TTL)
        return Response(payload)

    except (ValueError, TypeError) as exc:
        return Response({
            "success": False,
            "message": str(exc),
        }, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    except Exception:
        logger.exception("Gagal menjalankan prediksi cluster SITUAH.")
        return Response({
            "success": False,
            "message": "Terjadi kesalahan saat menjalankan prediksi.",
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
