import json
import logging
import re

import pandas as pd

from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .audit import record_activity
from .models import Recommendation
from .serializers import RecommendationSerializer

from prediction.data_adapter import (
    get_available_analysis_years,
    get_data_kesiapan_situah,
    get_data_pendidikan_sd,
    get_latest_analysis_year,
)
from prediction.situah_compat import (
    fetch_situah_indikator,
    generate_situah_recommendation_records,
)


logger = logging.getLogger(__name__)
REC_CACHE_KEY = "recommendations:list_base"


def _nilai_angka(value):
    if pd.isna(value):
        raise ValueError("Terdapat nilai numerik kosong.")
    angka = float(value)
    if not angka >= 0 or angka in (float("inf"), float("-inf")) or not angka.is_integer():
        raise ValueError("Nilai jumlah harus berupa bilangan bulat non-negatif.")
    return int(angka)


def _invalidate_recommendation_cache():
    cache.delete(REC_CACHE_KEY)
    cache.delete("dashboard:recommendations_top3")


def _extract_source_year(source_key):
    if not source_key:
        return None
    sk = str(source_key).strip()
    if sk.startswith("SITUAH:"):
        head = sk[len("SITUAH:"):].split("-", 1)[0].strip()
        if head.isdigit() and len(head) == 4:
            return int(head)
    m = re.search(r"\b(20\d{2})\b", sk)
    return int(m.group(1)) if m else None


def _stored_recommendation_years():
    keys = (
        Recommendation.objects.filter(source_key__startswith="SITUAH:")
        .values_list("source_key", flat=True)
    )
    return sorted({
        yr for k in keys
        if (yr := _extract_source_year(k)) is not None
    })


def _prune_unready_recommendation_years():
    """Hapus rekomendasi per tahun apabila dataset tahun tersebut tidak lagi siap dianalisis."""
    stored_years = _stored_recommendation_years()
    if not stored_years:
        return 0
    ready_years = set(get_available_analysis_years() or [])
    deleted_total = 0
    for yr in stored_years:
        if yr not in ready_years:
            deleted_count, _ = Recommendation.objects.filter(
                source_key__startswith=f"SITUAH:{yr}-"
            ).delete()
            deleted_total += int(deleted_count or 0)
    return deleted_total


def get_recommendation_summary(queryset):
    return queryset.aggregate(
        total=Count("id"),
        tinggi=Count("id", filter=Q(prioritas="Tinggi")),
        sedang=Count("id", filter=Q(prioritas="Sedang")),
        rendah=Count("id", filter=Q(prioritas="Rendah")),
        diterapkan=Count("id", filter=Q(status="diterapkan")),
        tersimpan=Count("id", filter=Q(status="tersimpan")),
        diabaikan=Count("id", filter=Q(status="diabaikan")),
        baru=Count("id", filter=Q(status="baru")),
    )


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def recommendation_list_create(request):
    if request.method == "GET":
        base = cache.get(REC_CACHE_KEY)
        if base is None:
            items = sorted(
                Recommendation.objects.all(),
                key=lambda obj: (
                    -(_extract_source_year(obj.source_key) or 0),
                    -(int(obj.created_at.timestamp()) if obj.created_at else 0),
                    -(obj.id or 0),
                ),
            )
            base = RecommendationSerializer(items, many=True).data
            cache.set(REC_CACHE_KEY, base, timeout=120)

        search = (request.query_params.get("q") or "").strip().lower()
        prioritas = (request.query_params.get("prioritas") or "").strip().lower()
        kategori = (request.query_params.get("kategori") or "").strip().lower()
        status_filter = (request.query_params.get("status") or "").strip().lower()
        tahun_raw = (request.query_params.get("tahun") or "").strip()
        tahun_filter = None
        if tahun_raw and tahun_raw.lower() not in ("semua", "semua tahun"):
            try:
                tahun_filter = int(tahun_raw)
            except (TypeError, ValueError):
                tahun_filter = None

        year_counts = {}
        for item in base:
            yr = item.get("tahun")
            if yr is not None:
                yr_key = str(yr)
                year_counts[yr_key] = year_counts.get(yr_key, 0) + 1

        available_years = sorted(
            [int(yr_key) for yr_key in year_counts.keys()],
            reverse=True,
        )

        filtered = [
            item
            for item in base
            if (
                not search
                or search in (item.get("judul") or "").lower()
                or search in (item.get("deskripsi") or "").lower()
                or search in (item.get("lokasi") or "").lower()
                or search in (item.get("sektor") or "").lower()
            )
            and (not prioritas or (item.get("prioritas") or "").lower() == prioritas)
            and (not kategori or (item.get("kategori") or "").lower() == kategori)
            and (not status_filter or (item.get("status") or "").lower() == status_filter)
            and (tahun_filter is None or item.get("tahun") == tahun_filter)
        ]

        summary = {
            "total": len(filtered),
            "tinggi": sum(1 for i in filtered if i.get("prioritas") == "Tinggi"),
            "sedang": sum(1 for i in filtered if i.get("prioritas") == "Sedang"),
            "rendah": sum(1 for i in filtered if i.get("prioritas") == "Rendah"),
            "diterapkan": sum(1 for i in filtered if i.get("status") == "diterapkan"),
            "tersimpan": sum(1 for i in filtered if i.get("status") == "tersimpan"),
            "diabaikan": sum(1 for i in filtered if i.get("status") == "diabaikan"),
            "baru": sum(1 for i in filtered if i.get("status") == "baru"),
        }

        return Response({
            "results": filtered,
            "summary": summary,
            "available_years": available_years,
            "year_counts": year_counts,
            "total_all": len(base),
        })

    serializer = RecommendationSerializer(data=request.data)
    if serializer.is_valid():
        recommendation = serializer.save()
        _invalidate_recommendation_cache()
        return Response(
            RecommendationSerializer(recommendation).data,
            status=status.HTTP_201_CREATED,
        )

    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


def _normalize_detail_sekolah(daftar_sekolah):
    """Normalisasi rincian sekolah SD-SMP yang memiliki ruang kelas rusak."""
    if isinstance(daftar_sekolah, str):
        daftar_sekolah = json.loads(daftar_sekolah)
    if not isinstance(daftar_sekolah, list):
        return []

    detail_sekolah = []
    for sekolah in daftar_sekolah:
        if not isinstance(sekolah, dict):
            continue
        baik = _nilai_angka(sekolah.get("ruang_kelas_baik", 0))
        ringan = _nilai_angka(sekolah.get("rusak_ringan", 0))
        sedang = _nilai_angka(sekolah.get("rusak_sedang", 0))
        berat = _nilai_angka(sekolah.get("rusak_berat", 0))
        total_rusak = _nilai_angka(
            sekolah.get("total_ruang_rusak", ringan + sedang + berat)
        )
        if total_rusak <= 0:
            continue
        total_kelas = _nilai_angka(
            sekolah.get("total_ruang_kelas", baik + total_rusak)
        )
        persen_rusak = (
            round(float(sekolah["persen_rusak"]), 2)
            if sekolah.get("persen_rusak") is not None
            else (round(100.0 * total_rusak / total_kelas, 2) if total_kelas > 0 else 0.0)
        )
        detail_sekolah.append({
            "npsn": str(sekolah.get("npsn", "-") or "-"),
            "nama_sekolah": str(
                sekolah.get("nama_sekolah", "Nama tidak tersedia")
                or "Nama tidak tersedia"
            ),
            "jenjang": str(sekolah.get("jenjang", "-") or "-"),
            "ruang_kelas_baik": baik,
            "rusak_ringan": ringan,
            "rusak_sedang": sedang,
            "rusak_berat": berat,
            "total_ruang_rusak": total_rusak,
            "total_ruang_kelas": total_kelas,
            "persen_rusak": persen_rusak,
        })

    detail_sekolah.sort(
        key=lambda item: (
            -float(item["persen_rusak"]),
            -int(item["total_ruang_rusak"]),
            item["nama_sekolah"],
        )
    )
    return detail_sekolah


def generate_rekomendasi_p6_engine(tahun=None, skenario_bobot="BOBOT_SETARA"):
    """
    Menjalankan Rule-Based Recommendation Engine resmi dari SituahEngine (recommendation.pkl + TOPSIS).
    """
    df_ind = fetch_situah_indikator(tahun=tahun)
    readiness = get_data_kesiapan_situah(df=df_ind, tahun=tahun)
    if not readiness.get("siap"):
        raise ValueError(readiness.get("pesan") or "Data indikator SITUAH belum siap.")

    sekolah_by_kec = {}
    try:
        df_pend = get_data_pendidikan_sd()
        if df_pend is not None and not df_pend.empty:
            for _, p_row in df_pend.iterrows():
                kec_nama = str(p_row.get("nama_kecamatan", "")).upper().strip()
                sekolah_by_kec[kec_nama] = _normalize_detail_sekolah(
                    p_row.get("daftar_sekolah", [])
                )
    except Exception:
        pass

    return generate_situah_recommendation_records(
        tahun=tahun,
        skenario_bobot=skenario_bobot,
        df_ind=df_ind,
        sekolah_by_kec=sekolah_by_kec,
    )


def simpan_rekomendasi(daftar, *, prune_stale=False, tahun=None):
    """
    Menyimpan atau memperbarui rekomendasi secara massal (bulk) per tahun.
    source_key mencegah duplikasi sekaligus memisahkan hasil tiap tahun, sementara
    status, catatan_aksi, dan tanggal_diterapkan yang diubah pengguna tetap dipertahankan.
    """
    if not daftar:
        return {
            "dibuat": 0,
            "diperbarui": 0,
        }

    deduped = {}
    for item in daftar:
        data = item.copy()
        source_key = data.pop("source_key")
        deduped[source_key] = data

    active_keys = list(deduped.keys())
    existing_by_key = {
        obj.source_key: obj
        for obj in Recommendation.objects.filter(source_key__in=active_keys)
    }

    now = timezone.now()
    to_create = []
    to_update = []
    update_fields = set()

    for source_key, data in deduped.items():
        existing = existing_by_key.get(source_key)
        if existing is None:
            to_create.append(Recommendation(source_key=source_key, **data))
        else:
            for field, val in data.items():
                setattr(existing, field, val)
                update_fields.add(field)
            existing.updated_at = now
            to_update.append(existing)

    if to_create:
        Recommendation.objects.bulk_create(to_create, batch_size=200)
    if to_update:
        Recommendation.objects.bulk_update(
            to_update,
            fields=[*sorted(update_fields), "updated_at"],
            batch_size=200,
        )

    if prune_stale and active_keys:
        target_prune_year = None
        if tahun is not None:
            target_prune_year = int(tahun)
        else:
            inferred_years = sorted({
                yr for key in active_keys
                if (yr := _extract_source_year(key)) is not None
            })
            if len(inferred_years) == 1:
                target_prune_year = inferred_years[0]

        stale_qs = Recommendation.objects.filter(source_key__isnull=False)
        if target_prune_year is not None:
            stale_qs = stale_qs.filter(source_key__startswith=f"SITUAH:{target_prune_year}-")
        else:
            stale_qs = stale_qs.filter(source_key__startswith="SITUAH:")
        stale_qs.exclude(source_key__in=active_keys).delete()

    return {
        "dibuat": len(to_create),
        "diperbarui": len(to_update),
    }


def jalankan_generator_rekomendasi(tahun=None, skenario_bobot="BOBOT_SETARA"):
    """
    Menjalankan Rule-Based Recommendation Engine SITUAH dan menyimpannya ke dashboard_recommendation.
    Rekomendasi per tahun disimpan terpisah agar tahun baru (misal 2027) menambah total tanpa menimpa 2026,
    serta tahun yang datanya dihapus otomatis dibersihkan.
    """
    daftar_rekomendasi = []
    jumlah_kelurahan_terdampak = 0
    kesalahan = []

    try:
        daftar_rekomendasi, jumlah_kelurahan_terdampak = generate_rekomendasi_p6_engine(
            tahun=tahun,
            skenario_bobot=skenario_bobot,
        )
    except Exception as exc:
        logger.warning("Generator rekomendasi SITUAH gagal (tahun=%s): %s", tahun, exc, exc_info=True)
        kesalahan.append({
            "sektor": "SITUAH Rule Engine",
            "detail": str(exc),
        })

    if daftar_rekomendasi:
        with transaction.atomic():
            hasil_simpan = simpan_rekomendasi(
                daftar_rekomendasi,
                prune_stale=True,
                tahun=tahun,
            )
            _prune_unready_recommendation_years()
    else:
        hasil_simpan = {"dibuat": 0, "diperbarui": 0}
        if not kesalahan:
            _prune_unready_recommendation_years()

    _invalidate_recommendation_cache()
    berhasil = len(kesalahan) == 0

    return {
        "success": berhasil,
        "message": (
            "Seluruh rekomendasi SITUAH berhasil disinkronkan."
            if berhasil
            else "Generator selesai dengan kendala."
        ),
        "detail": kesalahan[0]["detail"] if kesalahan else None,
        "jumlah_temuan_outlier": jumlah_kelurahan_terdampak,
        "jumlah_rekomendasi": len(daftar_rekomendasi),
        "jumlah_rekomendasi_pendidikan": sum(1 for r in daftar_rekomendasi if r.get("kategori") == "Pendidikan"),
        "jumlah_rekomendasi_kesehatan": sum(1 for r in daftar_rekomendasi if r.get("kategori") == "Kesehatan"),
        "jumlah_rekomendasi_kemiskinan": sum(1 for r in daftar_rekomendasi if r.get("kategori") == "Kemiskinan"),
        "jumlah_rekomendasi_sosial": sum(1 for r in daftar_rekomendasi if r.get("kategori") == "Sosial"),
        "dibuat": hasil_simpan["dibuat"],
        "diperbarui": hasil_simpan["diperbarui"],
        "kesalahan": kesalahan,
    }


def sync_all_ready_recommendations(skenario_bobot="BOBOT_SETARA"):
    """
    Menjalankan dan menyinkronkan rekomendasi untuk seluruh tahun yang datanya
    sudah siap dianalisis di database sekaligus memangkas tahun yang tidak siap.
    """
    target_years = sorted(set(get_available_analysis_years() or []))
    if not target_years:
        _prune_unready_recommendation_years()
        _invalidate_recommendation_cache()
        return {
            "success": True,
            "message": "Belum ada tahun dataset yang siap untuk membentuk rekomendasi.",
            "detail": None,
            "tahun_diproses": [],
            "jumlah_temuan_outlier": 0,
            "jumlah_rekomendasi": 0,
            "jumlah_rekomendasi_pendidikan": 0,
            "jumlah_rekomendasi_kesehatan": 0,
            "jumlah_rekomendasi_kemiskinan": 0,
            "jumlah_rekomendasi_sosial": 0,
            "dibuat": 0,
            "diperbarui": 0,
            "kesalahan": [],
        }

    if len(target_years) == 1:
        res = jalankan_generator_rekomendasi(
            tahun=target_years[0],
            skenario_bobot=skenario_bobot,
        )
        res["tahun_diproses"] = target_years
        return res

    agg = {
        "success": True,
        "message": "Seluruh rekomendasi multi-tahun SITUAH berhasil disinkronkan.",
        "detail": None,
        "tahun_diproses": target_years,
        "jumlah_temuan_outlier": 0,
        "jumlah_rekomendasi": 0,
        "jumlah_rekomendasi_pendidikan": 0,
        "jumlah_rekomendasi_kesehatan": 0,
        "jumlah_rekomendasi_kemiskinan": 0,
        "jumlah_rekomendasi_sosial": 0,
        "dibuat": 0,
        "diperbarui": 0,
        "kesalahan": [],
    }
    for yr in target_years:
        sub = jalankan_generator_rekomendasi(
            tahun=yr,
            skenario_bobot=skenario_bobot,
        )
        agg["success"] = agg["success"] and bool(sub.get("success", True))
        agg["jumlah_temuan_outlier"] = max(
            agg["jumlah_temuan_outlier"],
            sub.get("jumlah_temuan_outlier", 0),
        )
        agg["jumlah_rekomendasi"] += sub.get("jumlah_rekomendasi", 0)
        agg["jumlah_rekomendasi_pendidikan"] += sub.get("jumlah_rekomendasi_pendidikan", 0)
        agg["jumlah_rekomendasi_kesehatan"] += sub.get("jumlah_rekomendasi_kesehatan", 0)
        agg["jumlah_rekomendasi_kemiskinan"] += sub.get("jumlah_rekomendasi_kemiskinan", 0)
        agg["jumlah_rekomendasi_sosial"] += sub.get("jumlah_rekomendasi_sosial", 0)
        agg["dibuat"] += sub.get("dibuat", 0)
        agg["diperbarui"] += sub.get("diperbarui", 0)
        if sub.get("kesalahan"):
            agg["kesalahan"].extend(sub["kesalahan"])

    if not agg["success"]:
        agg["message"] = "Generator selesai dengan kendala."
        agg["detail"] = agg["kesalahan"][0]["detail"] if agg["kesalahan"] else None
    return agg


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def recommendation_generate(request):
    """Generator rekomendasi multi-sektor SITUAH."""
    raw_tahun = (
        request.data.get("tahun")
        if isinstance(request.data, dict)
        else None
    )
    try:
        if raw_tahun not in (None, "", "Semua", "Semua Tahun"):
            hasil = jalankan_generator_rekomendasi(tahun=int(raw_tahun))
        else:
            hasil = sync_all_ready_recommendations()
    except Exception:
        logger.exception("Gagal menjalankan generator rekomendasi.")
        return Response(
            {
                "success": False,
                "detail": "Gagal menyimpan rekomendasi ke database.",
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    record_activity(
        request,
        "menjalankan generator rekomendasi kebijakan",
        f"{hasil.get('jumlah_rekomendasi', 0)} rekomendasi sektoral",
        "Rekomendasi",
    )

    return Response(
        hasil,
        status=(
            status.HTTP_200_OK
            if hasil["success"]
            else status.HTTP_207_MULTI_STATUS
        ),
    )


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def recommendation_detail(request, pk):
    try:
        recommendation = Recommendation.objects.get(pk=pk)
    except Recommendation.DoesNotExist:
        return Response(
            {"detail": "Rekomendasi tidak ditemukan."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        return Response(RecommendationSerializer(recommendation).data)

    if request.method == "PATCH":
        serializer = RecommendationSerializer(
            recommendation,
            data=request.data,
            partial=True,
        )
        if serializer.is_valid():
            updated = serializer.save()
            if updated.status == "diterapkan":
                if not updated.tanggal_diterapkan:
                    updated.tanggal_diterapkan = timezone.localdate()
                    updated.save(update_fields=["tanggal_diterapkan"])
            elif updated.tanggal_diterapkan:
                updated.tanggal_diterapkan = None
                updated.save(update_fields=["tanggal_diterapkan"])

            record_activity(
                request,
                f"mengubah status rekomendasi menjadi '{updated.status}'",
                updated.judul,
                "Rekomendasi",
            )
            _invalidate_recommendation_cache()
            return Response(RecommendationSerializer(updated).data)

        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    deleted_title = recommendation.judul
    recommendation.delete()
    _invalidate_recommendation_cache()

    record_activity(
        request,
        "menghapus rekomendasi kebijakan",
        deleted_title,
        "Rekomendasi",
    )

    return Response(
        {"detail": "Rekomendasi berhasil dihapus."},
        status=status.HTTP_200_OK,
    )
