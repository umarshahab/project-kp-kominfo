"""Utilitas pembatasan percobaan login (jeda progresif & pembekuan akun 24 jam)."""

import math
from datetime import timedelta

from django.utils import timezone

MAX_FAILED_LOGIN_ATTEMPTS = 5
COOLDOWN_STEP_MINUTES = 2
LOCKOUT_DURATION = timedelta(days=1)


def format_wait_duration(seconds: int) -> str:
    """Format durasi tunggu dalam bahasa Indonesia yang ringkas."""
    seconds = max(1, int(seconds))
    if seconds >= 3600:
        hours, rem = divmod(seconds, 3600)
        minutes = rem // 60
        return f"{hours} jam {minutes} menit" if minutes else f"{hours} jam"
    if seconds >= 60:
        minutes, rem = divmod(seconds, 60)
        return f"{minutes} menit {rem} detik" if rem else f"{minutes} menit"
    return f"{seconds} detik"


def reset_lockout_state(profile, save: bool = True) -> None:
    """Mengatur ulang seluruh status gagal login, jeda waktu, dan pembekuan akun."""
    profile.failed_login_attempts = 0
    profile.login_cooldown_until = None
    profile.locked_until = None
    profile.last_failed_login_at = None
    if save:
        profile.save(
            update_fields=[
                "failed_login_attempts",
                "login_cooldown_until",
                "locked_until",
                "last_failed_login_at",
                "updated_at",
            ]
        )


def clear_expired_lockout(profile, now=None) -> bool:
    """Bersihkan status pembekuan/jeda yang sudah habis masa berlakunya."""
    now = now or timezone.now()
    if profile.locked_until and profile.locked_until <= now:
        reset_lockout_state(profile, save=True)
        return True
    if profile.login_cooldown_until and profile.login_cooldown_until <= now:
        profile.login_cooldown_until = None
        profile.save(update_fields=["login_cooldown_until", "updated_at"])
    return False


def lock_status_payload(profile, now=None) -> dict:
    """Mengembalikan ringkasan status pembekuan dan jeda login untuk serializer user."""
    now = now or timezone.now()
    clear_expired_lockout(profile, now=now)

    is_locked = bool(profile.locked_until and profile.locked_until > now)
    in_cooldown = bool(
        not is_locked
        and profile.login_cooldown_until
        and profile.login_cooldown_until > now
    )

    retry_after = 0
    if is_locked:
        retry_after = max(1, int(math.ceil((profile.locked_until - now).total_seconds())))
    elif in_cooldown:
        retry_after = max(1, int(math.ceil((profile.login_cooldown_until - now).total_seconds())))

    return {
        "failed_login_attempts": profile.failed_login_attempts or 0,
        "max_login_attempts": MAX_FAILED_LOGIN_ATTEMPTS,
        "is_locked": is_locked,
        "locked_until": timezone.localtime(profile.locked_until).isoformat() if is_locked else None,
        "in_cooldown": in_cooldown,
        "cooldown_until": timezone.localtime(profile.login_cooldown_until).isoformat() if in_cooldown else None,
        "retry_after_seconds": retry_after,
    }
