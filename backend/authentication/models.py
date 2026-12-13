from django.db import models
from django.contrib.auth.models import User


class UserProfile(models.Model):
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile"
    )

    instansi = models.CharField(
        max_length=150,
        default="Diskominfo Kota Dumai"
    )

    jabatan = models.CharField(
        max_length=150,
        blank=True,
        default=""
    )

    failed_login_attempts = models.PositiveSmallIntegerField(default=0)
    login_cooldown_until = models.DateTimeField(null=True, blank=True)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_failed_login_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.instansi}"

    class Meta:
        db_table = "authentication_userprofile"
        verbose_name = "Profil Pengguna"
        verbose_name_plural = "Profil Pengguna"
