import json
import sys
from functools import lru_cache
from pathlib import Path

import pandas as pd
from django.core.cache import cache


BASE_DIR = Path(__file__).resolve().parent.parent

DEPLOYMENT_DIR = BASE_DIR / "ml_models" / "deployment"
PIPELINE_DIR = DEPLOYMENT_DIR / "PIPELINE"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from situah_engine import SituahEngine  # noqa: E402

SITUAH_CACHE_PREFIX = "situah:analysis:v1"
SITUAH_CACHE_TTL = 60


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
    recommendation, TOPSIS 5 skenario, estimasi kemiskinan) dari data PostgreSQL.
    """
    from prediction.data_adapter import get_data_indikator_kelurahan, get_data_kesiapan_situah

    engine = get_situah_engine()
    if skenario_bobot not in engine.topsis["bobot_skenario"]:
        raise ValueError(f"Skenario bobot tidak tersedia: {skenario_bobot}")

    use_cache = df_indikator is None and not force_refresh
    cache_year = int(tahun) if tahun is not None else "latest"
    cache_key = f"{SITUAH_CACHE_PREFIX}:{cache_year}:{skenario_bobot}"

    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            return cached

    df = get_data_indikator_kelurahan(tahun=tahun) if df_indikator is None else df_indikator.copy()
    readiness = get_data_kesiapan_situah(df=df, tahun=tahun)
    if not readiness["siap"]:
        raise ValueError(readiness["pesan"])

    raw_output = engine.run_analysis(
        df,
        skenario_bobot=skenario_bobot,
        input_tervalidasi=True,
    )
    payload = serialize_situah_result(raw_output)

    if use_cache:
        cache.set(cache_key, payload, SITUAH_CACHE_TTL)

    return payload
