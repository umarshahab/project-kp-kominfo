from django.urls import path

from prediction import v1_views

urlpatterns = [
    path("health", v1_views.v1_health, name="v1-health"),
    path("metadata", v1_views.v1_metadata, name="v1-metadata"),
    path("wilayah", v1_views.v1_wilayah, name="v1-wilayah"),
    path("analysis/<int:tahun>", v1_views.v1_analysis_tahunan, name="v1-analysis-tahunan"),
    path(
        "analysis/<int:tahun>/wilayah/<str:kode>",
        v1_views.v1_analysis_wilayah,
        name="v1-analysis-wilayah",
    ),
    path("predict", v1_views.v1_predict, name="v1-predict"),
]
