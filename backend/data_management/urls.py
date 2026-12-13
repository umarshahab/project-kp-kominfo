from django.urls import path

from .views import (
    WilayahListAPIView,
    ImportWilayahCSVAPIView,
    CategoryListCreateAPIView,
    CategoryDetailAPIView,
)

from .data_table_views import (
    DataTableDatasetAPIView,
    DataTableAPIView,
    DataTableExportAPIView,
    DataTableDeleteAPIView,
)
from .dataset_views import (
    DatasetCompletenessAPIView,
    DatasetDeleteAPIView,
    DatasetListAPIView,
    DatasetManualInputAPIView,
    DatasetMatchReportAPIView,
    DatasetPreviewAPIView,
    DatasetProcessAPIView,
    DatasetRunAnalysisAPIView,
    DatasetSchemaAPIView,
    DatasetSyncSidatinAPIView,
    DatasetUploadAPIView,
)

urlpatterns = [
    path(
        "wilayah/",
        WilayahListAPIView.as_view(),
        name="wilayah-list",
    ),
    path(
        "import/wilayah/",
        ImportWilayahCSVAPIView.as_view(),
        name="import-wilayah-csv",
    ),

    # Pengolahan Dataset
    path(
        "datasets/",
        DatasetListAPIView.as_view(),
        name="dataset-list",
    ),
    path(
        "datasets/schema/",
        DatasetSchemaAPIView.as_view(),
        name="dataset-schema",
    ),
    path(
        "datasets/manual/",
        DatasetManualInputAPIView.as_view(),
        name="dataset-manual-input",
    ),
    path(
        "datasets/upload",
        DatasetUploadAPIView.as_view(),
        name="dataset-upload",
    ),
    path(
        "datasets/sync-sidatin",
        DatasetSyncSidatinAPIView.as_view(),
        name="dataset-sync-sidatin",
    ),
    path(
        "datasets/completeness",
        DatasetCompletenessAPIView.as_view(),
        name="dataset-completeness",
    ),
    path(
        "datasets/run-analysis",
        DatasetRunAnalysisAPIView.as_view(),
        name="dataset-run-analysis",
    ),
    path(
        "datasets/<int:pk>/preview",
        DatasetPreviewAPIView.as_view(),
        name="dataset-preview",
    ),
    path(
        "datasets/<int:pk>/match-report",
        DatasetMatchReportAPIView.as_view(),
        name="dataset-match-report",
    ),
    path(
        "datasets/<int:pk>/process",
        DatasetProcessAPIView.as_view(),
        name="dataset-process",
    ),
    path(
        "datasets/<int:pk>",
        DatasetDeleteAPIView.as_view(),
        name="dataset-delete",
    ),

    # Kategori Data
    path(
        "categories/",
        CategoryListCreateAPIView.as_view(),
        name="category-list-create",
    ),
    path(
        "categories/<int:pk>/",
        CategoryDetailAPIView.as_view(),
        name="category-detail",
    ),
        # Data Table
    path(
        "data/datasets/",
        DataTableDatasetAPIView.as_view(),
        name="data-datasets",
    ),
    path(
        "data/table/",
        DataTableAPIView.as_view(),
        name="data-table",
    ),
    path(
        "data/export/",
        DataTableExportAPIView.as_view(),
        name="data-export",
    ),
    path(
        "data/delete/",
        DataTableDeleteAPIView.as_view(),
        name="data-delete",
    ),
]