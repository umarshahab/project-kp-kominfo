import json
import logging
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd
from django.core.cache import cache

logger = logging.getLogger(__name__)


BASE_DIR = Path(__file__).resolve().parent.parent

DEPLOYMENT_DIR = BASE_DIR / "ml_models" / "deployment"
PIPELINE_DIR = DEPLOYMENT_DIR / "PIPELINE"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from situah_engine import SituahEngine  # noqa: E402

SITUAH_CACHE_PREFIX = "situah:analysis:v2"
SITUAH_CACHE_VERSION_KEY = "situah:dataset_version"
SITUAH_CACHE_TTL = 60


def get_situah_cache_version():
    """Mengambil versi cache dataset SITUAH saat ini untuk menghindari pembacaan hasil usang."""
    ver = cache.get(SITUAH_CACHE_VERSION_KEY)
    if ver is None:
        ver = 1
        cache.set(SITUAH_CACHE_VERSION_KEY, ver, timeout=None)
    return int(ver)


def invalidate_situah_cache(tahun=None):
    """Menginvalidasi seluruh cache hasil analisis SITUAH setelah perubahan/upload/hapus dataset."""
    try:
        new_ver = get_situah_cache_version() + 1
        cache.clear()
        cache.set(SITUAH_CACHE_VERSION_KEY, new_ver, timeout=None)
        logger.info("Cache SITUAH diinvalidasi (tahun=%s, version=%s).", tahun, new_ver)
        return new_ver
    except Exception:
        logger.warning("Gagal menginvalidasi cache SITUAH.", exc_info=True)
        return None


@lru_cache(maxsize=1)
def get_situah_engine():
    """Memuat dan memvalidasi SituahEngine resmi dari DATA_DEPLOYMENT (checksum SHA-256)."""
    return SituahEngine(DEPLOYMENT_DIR)


def serialize_situah_result(hasil):
    """Mengonversi seluruh DataFrame output SituahEngine menjadi list dict JSON-safe (NaN -> None)."""
    serialized = {}
    for key, value in hasil.items():
        if isinstance(value, pd.DataFrame):
            serialized[key] = json.loads(
                value.to_json(
                    orient="records",
                    force_ascii=False,
                    double_precision=15,
                )
            )
        else:
            serialized[key] = value
    return serialized


def run_situah_analysis(
    tahun=None,
    skenario_bobot="BOBOT_SETARA",
    *,
    force_refresh=False,
    df_indikator=None,
):
    """
    Menjalankan pipeline penuh SituahEngine (5 PKL: clustering, profiling,
    recommendation, TOPSIS 5 skenario, estimasi kemiskinan) setelah memvalidasi 12 fitur & 36 kelurahan.
    """
    from prediction.data_adapter import (
        get_data_indikator_kelurahan,
        get_latest_analysis_year,
        validate_indicator_dataset,
    )

    engine = get_situah_engine()
    if skenario_bobot not in engine.topsis["bobot_skenario"]:
        raise ValueError(f"Skenario bobot tidak tersedia: {skenario_bobot}")

    resolved_year = tahun
    if resolved_year is None:
        if df_indikator is not None and not df_indikator.empty and "tahun" in df_indikator.columns:
            yrs = pd.to_numeric(df_indikator["tahun"], errors="coerce").dropna().astype(int).unique().tolist()
            resolved_year = int(yrs[0]) if len(yrs) == 1 else None
        else:
            resolved_year = get_latest_analysis_year()

    if resolved_year is None and df_indikator is None:
        raise ValueError("Belum ada tahun dataset yang memenuhi seluruh persyaratan analisis SITUAH.")

    use_cache = df_indikator is None and not force_refresh
    cache_ver = get_situah_cache_version()
    cache_year = int(resolved_year) if resolved_year is not None else "custom"
    cache_key = f"{SITUAH_CACHE_PREFIX}:v{cache_ver}:{cache_year}:{skenario_bobot}"

    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    df = get_data_indikator_kelurahan(tahun=resolved_year) if df_indikator is None else df_indikator.copy()
    readiness = validate_indicator_dataset(df, tahun=resolved_year)
    if not readiness["feature_ready"]:
        logger.warning(
            "Inference SituahEngine dihentikan untuk tahun=%s status=%s alasan=%s",
            resolved_year,
            readiness.get("status"),
            readiness.get("validation_errors"),
        )
        raise ValueError(readiness["pesan"])

    raw_output = engine.run_analysis(
        df,
        skenario_bobot=skenario_bobot,
        input_tervalidasi=True,
    )
    payload = serialize_situah_result(raw_output)
    if isinstance(payload.get("metadata"), dict):
        payload["metadata"]["status_validasi"] = readiness["status"]
        payload["metadata"]["target_ready"] = readiness["target_ready"]
        payload["metadata"]["target_ditahan"] = readiness["target_ditahan"]

    if use_cache:
        cache.set(cache_key, payload, SITUAH_CACHE_TTL)

    return payload
