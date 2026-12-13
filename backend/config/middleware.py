import time

from django.db import close_old_connections, connection

from dashboard.audit import record_system_log


def _resolve_source(path: str) -> str:
    if path.startswith("/api/auth/") or path.startswith("/api/users/"):
        return "Auth-Service"
    if path.startswith("/api/datasets/") or path.startswith("/api/data/") or path.startswith("/api/categories/"):
        return "Data-Pipeline"
    if path.startswith("/api/analysis/") or path.startswith("/api/prediction/"):
        return "Analysis-Worker"
    if path.startswith("/api/insights/") or path.startswith("/api/recommendations/"):
        return "Policy-Engine"
    if path.startswith("/api/reports/"):
        return "Report-Engine"
    if path.startswith("/api/activity-logs/"):
        return "Audit-Service"
    return "Django-Core"


class DatabaseConnectionMiddleware:
    """Membersihkan koneksi database basi sebelum SessionMiddleware membaca PostgreSQL."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        close_old_connections()
        if connection.connection is not None and not connection.is_usable():
            connection.close()
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Menambahkan security response headers standar OWASP pada seluruh response API."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")

        path = request.path or ""
        if path.startswith("/api/auth/") or path.startswith("/api/users/"):
            response.setdefault("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            response.setdefault("Pragma", "no-cache")

        return response


class SystemLogMiddleware:
    """Merekam request API dan waktu respons secara asinkron untuk Log Sistem."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path or ""
        method = request.method or ""

        should_log = (
            path.startswith("/api/")
            and method != "OPTIONS"
            and not (path.startswith("/api/system-logs/") and method == "GET")
        )

        start = time.perf_counter()
        response = self.get_response(request)

        if should_log:
            elapsed_ms = int(round((time.perf_counter() - start) * 1000))
            status_code = getattr(response, "status_code", 200)
            if status_code >= 500:
                level = "ERROR"
            elif status_code >= 400:
                level = "WARN"
            elif method in {"POST", "PATCH", "PUT", "DELETE"}:
                level = "SUCCESS"
            else:
                level = "INFO"

            query_string = request.META.get("QUERY_STRING", "")
            full_path = f"{path}?{query_string}" if query_string else path
            reason = getattr(response, "reason_phrase", "") or ""
            source = _resolve_source(path)
            msg = f"HTTP {method} {full_path} {status_code} {reason} ({elapsed_ms}ms)".strip()

            record_system_log(
                level=level,
                source=source,
                message=msg,
                method=method,
                path=full_path[:255],
                status_code=status_code,
                duration_ms=elapsed_ms,
            )

        return response
