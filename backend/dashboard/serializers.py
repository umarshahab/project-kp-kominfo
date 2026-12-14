
import re

from rest_framework import serializers

from .models import Recommendation


class RecommendationSerializer(serializers.ModelSerializer):
    tahun = serializers.SerializerMethodField()

    def get_tahun(self, obj):
        sk = getattr(obj, "source_key", None) or ""
        if str(sk).startswith("SITUAH:"):
            head = str(sk)[len("SITUAH:"):].split("-", 1)[0].strip()
            if head.isdigit() and len(head) == 4:
                return int(head)
        tw = getattr(obj, "target_waktu", None) or ""
        m = re.search(r"\b(20\d{2})\b", str(tw))
        return int(m.group(1)) if m else None
    targetWaktu = serializers.CharField(
        source="target_waktu",
        required=False,
        allow_blank=True,
    )

    catatanAksi = serializers.CharField(
        source="catatan_aksi",
        required=False,
        allow_blank=True,
    )

    sumberAnalisis = serializers.CharField(
        source="sumber_analisis",
        required=False,
        allow_blank=True,
    )

    detailSekolah = serializers.JSONField(
        source="detail_sekolah",
        required=False,
    )

    createdAt = serializers.DateTimeField(
        source="created_at",
        read_only=True,
    )

    updatedAt = serializers.DateTimeField(
        source="updated_at",
        read_only=True,
    )

    class Meta:
        model = Recommendation
        fields = [
            "id",
            "judul",
            "deskripsi",
            "prioritas",
            "kategori",
            "sektor",
            "lokasi",
            "dampak",
            "targetWaktu",
            "opd",
            "confidence",
            "status",
            "catatanAksi",
            "sumberAnalisis",
            "detailSekolah",
            "tahun",
            "tanggal_diterapkan",
            "createdAt",
            "updatedAt",
        ]
        read_only_fields = [
            "id",
            "createdAt",
            "updatedAt",
        ]
