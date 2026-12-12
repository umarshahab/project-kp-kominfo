from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

from dashboard.audit_views import activity_log_list, system_logs_view
from dashboard.insight_views import get_insights
from dashboard.views import geo_kecamatan
from prediction.v1_views import v1_health


def home(request):
    return JsonResponse({
        "success": True,
        "message": "Backend SITUAH API berjalan",
    })


urlpatterns = [
    path("", home, name="home"),
    path("health", v1_health, name="health"),
    path("admin/", admin.site.urls),

    path("api/v1/", include("prediction.v1_urls")),
    path("api/auth/", include("authentication.urls")),
    path("api/users/", include("authentication.user_urls")),

    path("api/insights/", get_insights, name="get-insights"),
    path("api/prediction/", include("prediction.urls")),
    path("api/analysis/", include("analysis.urls")),

    path("api/dashboard/", include("dashboard.urls")),
    path("api/geo/kecamatan", geo_kecamatan, name="geo-kecamatan"),
    path("api/reports/", include("dashboard.report_urls")),
    path("api/recommendations/", include("dashboard.recommendation_urls")),
    path("api/activity-logs/", activity_log_list, name="activity-log-list"),
    path("api/system-logs/", system_logs_view, name="system-logs"),

    path("api/", include("data_management.urls")),
]
