
import json
import math

from django.conf import settings
from django.core.cache import cache
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
)
from django.contrib.auth.forms import PasswordResetForm
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import (
    csrf_protect,
    ensure_csrf_cookie,
)
from django.views.decorators.http import require_GET, require_POST
from dashboard.audit import record_activity
from .lockout import (
    COOLDOWN_STEP_MINUTES,
    LOCKOUT_DURATION,
    MAX_FAILED_LOGIN_ATTEMPTS,
    clear_expired_lockout,
    format_wait_duration,
    reset_lockout_state,
)
from .models import UserProfile

User = get_user_model()


def get_json_body(request):
    try:
        return json.loads(request.body or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


def user_payload(user):
    name = user.first_name.strip() or user.username

    user_groups = list(user.groups.values_list("name", flat=True))

    role_mapping = {
        "Admin": "admin",
        "Operator": "operator",
        "Viewer": "viewer",
    }

    role = next(
        (
            role_mapping[group]
            for group in user_groups
            if group in role_mapping
        ),
        None,
    )

    profile = getattr(user, "profile", None)

    if profile:
        instansi = profile.instansi
        jabatan = profile.jabatan
    else:
        _, separator, legacy_instansi = user.last_name.partition("|")
        instansi = (
            legacy_instansi.strip()
            if separator
            else "Diskominfo Kota Dumai"
        )
        jabatan = ""

    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "name": name,
        "role": role,
        "instansi": instansi,
        "jabatan": jabatan,
        "is_active": user.is_active,
        "avatar": (
            "https://api.dicebear.com/7.x/avataaars/svg"
            f"?seed={user.username}"
        ),
    }


@ensure_csrf_cookie
@require_GET
def csrf_token(request):
    return JsonResponse({
        "detail": "CSRF cookie berhasil disiapkan."
    })


def _client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _rate_limit_key(prefix: str, request, identity: str = "") -> str:
    return f"ratelimit:{prefix}:{_client_ip(request)}:{identity.lower()}"


@csrf_protect
@require_POST
def login_view(request):
    data = get_json_body(request)

    if data is None:
        return JsonResponse({
            "detail": "Format JSON tidak valid."
        }, status=400)

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return JsonResponse({
            "detail": "Email dan password wajib diisi."
        }, status=400)

    user = User.objects.filter(email__iexact=email).first()

    if user is None:
        limit_key = _rate_limit_key("login", request, email)
        attempts = cache.get(limit_key, 0)
        if attempts >= 10:
            return JsonResponse({
                "detail": "Terlalu banyak percobaan login gagal. Coba lagi dalam 5 menit."
            }, status=429)
        cache.set(limit_key, attempts + 1, timeout=300)
        return JsonResponse({
            "detail": "Email atau password salah."
        }, status=401)

    now = timezone.now()
    profile, _ = UserProfile.objects.get_or_create(user=user)
    clear_expired_lockout(profile, now=now)

    if profile.locked_until and profile.locked_until > now:
        remaining_seconds = max(1, int(math.ceil((profile.locked_until - now).total_seconds())))
        return JsonResponse({
            "detail": (
                f"Akun dibekukan selama 1 hari karena {MAX_FAILED_LOGIN_ATTEMPTS} kali salah password. "
                f"Sisa waktu: {format_wait_duration(remaining_seconds)}. Hubungi Admin untuk pemulihan."
            ),
            "code": "account_locked",
            "locked": True,
            "cooldown": False,
            "failed_attempts": profile.failed_login_attempts or MAX_FAILED_LOGIN_ATTEMPTS,
            "max_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
            "remaining_attempts": 0,
            "retry_after_seconds": remaining_seconds,
            "locked_until": timezone.localtime(profile.locked_until).isoformat(),
        }, status=423)

    if profile.login_cooldown_until and profile.login_cooldown_until > now:
        remaining_seconds = max(1, int(math.ceil((profile.login_cooldown_until - now).total_seconds())))
        return JsonResponse({
            "detail": (
                f"Mohon tunggu {format_wait_duration(remaining_seconds)} sebelum mencoba login kembali "
                f"(percobaan gagal {profile.failed_login_attempts}/{MAX_FAILED_LOGIN_ATTEMPTS})."
            ),
            "code": "login_cooldown",
            "locked": False,
            "cooldown": True,
            "failed_attempts": profile.failed_login_attempts or 0,
            "max_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
            "remaining_attempts": max(0, MAX_FAILED_LOGIN_ATTEMPTS - (profile.failed_login_attempts or 0)),
            "retry_after_seconds": remaining_seconds,
            "cooldown_until": timezone.localtime(profile.login_cooldown_until).isoformat(),
        }, status=429)

    if not user.is_active and user.check_password(password):
        return JsonResponse({
            "detail": "Akun tidak aktif. Hubungi administrator."
        }, status=403)

    authenticated_user = authenticate(
        request,
        username=user.get_username(),
        password=password,
    )

    if authenticated_user is None:
        if not user.is_active:
            return JsonResponse({
                "detail": "Akun tidak aktif. Hubungi administrator."
            }, status=403)

        attempts = min(MAX_FAILED_LOGIN_ATTEMPTS, (profile.failed_login_attempts or 0) + 1)
        profile.failed_login_attempts = attempts
        profile.last_failed_login_at = now

        if attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            locked_until = now + LOCKOUT_DURATION
            profile.locked_until = locked_until
            profile.login_cooldown_until = None
            profile.save(update_fields=[
                "failed_login_attempts",
                "login_cooldown_until",
                "locked_until",
                "last_failed_login_at",
                "updated_at",
            ])
            record_activity(
                user,
                "membekukan akun otomatis setelah 5x gagal login",
                user.email or user.username,
                "Keamanan",
            )
            return JsonResponse({
                "detail": (
                    f"Password salah ke-{MAX_FAILED_LOGIN_ATTEMPTS} kalinya. "
                    "Akun dibekukan selama 1 hari (24 jam). Hubungi Admin untuk memulihkan akun."
                ),
                "code": "account_locked",
                "locked": True,
                "cooldown": False,
                "failed_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
                "max_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
                "remaining_attempts": 0,
                "retry_after_seconds": int(LOCKOUT_DURATION.total_seconds()),
                "locked_until": timezone.localtime(locked_until).isoformat(),
            }, status=423)

        wait_minutes = attempts * COOLDOWN_STEP_MINUTES
        cooldown_until = now + timezone.timedelta(minutes=wait_minutes)
        profile.login_cooldown_until = cooldown_until
        profile.locked_until = None
        profile.save(update_fields=[
            "failed_login_attempts",
            "login_cooldown_until",
            "locked_until",
            "last_failed_login_at",
            "updated_at",
        ])
        remaining_attempts = MAX_FAILED_LOGIN_ATTEMPTS - attempts
        return JsonResponse({
            "detail": (
                f"Email atau password salah ({attempts}/{MAX_FAILED_LOGIN_ATTEMPTS}). "
                f"Tunggu {wait_minutes} menit sebelum mencoba kembali "
                f"({remaining_attempts} kesempatan tersisa sebelum dibekukan 1 hari)."
            ),
            "code": "invalid_credentials",
            "locked": False,
            "cooldown": True,
            "failed_attempts": attempts,
            "max_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
            "remaining_attempts": remaining_attempts,
            "cooldown_minutes": wait_minutes,
            "retry_after_seconds": wait_minutes * 60,
            "cooldown_until": timezone.localtime(cooldown_until).isoformat(),
        }, status=401)

    if not authenticated_user.is_active:
        return JsonResponse({
            "detail": "Akun tidak aktif. Hubungi administrator."
        }, status=403)

    reset_lockout_state(profile, save=True)
    cache.delete(_rate_limit_key("login", request, email))
    login(request, authenticated_user)

    record_activity(
        authenticated_user,
        "masuk ke sistem",
        authenticated_user.email or authenticated_user.username,
        "Autentikasi",
    )

    return JsonResponse({
        "user": user_payload(authenticated_user),
        "detail": "Login berhasil",
    })


@csrf_protect
@require_POST
def logout_view(request):
    if request.user.is_authenticated:
        record_activity(
            request.user,
            "keluar dari sesi sistem",
            request.user.email or request.user.username,
            "Autentikasi",
        )
    logout(request)

    return JsonResponse({
        "detail": "Logout berhasil"
    })


@ensure_csrf_cookie
@require_GET
def current_user(request):
    if not request.user.is_authenticated:
        return JsonResponse({
            "detail": "Anda belum login."
        }, status=401)

    return JsonResponse(user_payload(request.user))


@csrf_protect
@require_POST
def forgot_password(request):
    data = get_json_body(request)

    if data is None:
        return JsonResponse({
            "detail": "Format JSON tidak valid."
        }, status=400)

    email = data.get("email", "").strip()

    if not email:
        return JsonResponse({
            "detail": "Email wajib diisi."
        }, status=400)

    fp_key = _rate_limit_key("forgot", request, email)
    fp_attempts = cache.get(fp_key, 0)
    if fp_attempts >= 5:
        return JsonResponse({
            "detail": "Permintaan reset password melebihi batas. Coba lagi nanti."
        }, status=429)
    cache.set(fp_key, fp_attempts + 1, timeout=600)

    form = PasswordResetForm({"email": email})

    if not form.is_valid():
        return JsonResponse({
            "detail": (
                "Jika email terdaftar dan aktif, "
                "instruksi pemulihan akan dikirim."
            )
        })

    form.save(
        request=request,
        use_https=request.is_secure(),
        from_email=settings.DEFAULT_FROM_EMAIL,
    )

    return JsonResponse({
        "detail": "Tautan pemulihan kata sandi telah dikirim ke email Anda."
    })
