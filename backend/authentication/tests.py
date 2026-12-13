import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import RequestFactory, TestCase
from django.utils import timezone

from authentication.lockout import MAX_FAILED_LOGIN_ATTEMPTS
from authentication.models import UserProfile
from authentication.user_views import unlock_user_account
from authentication.views import login_view
from dashboard.models import ActivityLog

User = get_user_model()


class LoginLockoutAndRecoveryTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        admin_group, _ = Group.objects.get_or_create(name="Admin")
        operator_group, _ = Group.objects.get_or_create(name="Operator")
        viewer_group, _ = Group.objects.get_or_create(name="Viewer")

        self.admin = User.objects.create_user(
            username="admin_lock_test",
            email="admin.lock@dumai.go.id",
            password="CorrectPassword1!",
            first_name="Admin Test",
        )
        self.admin.groups.add(admin_group)

        self.operator = User.objects.create_user(
            username="op_lock_test",
            email="operator.lock@dumai.go.id",
            password="CorrectPassword1!",
            first_name="Operator Test",
        )
        self.operator.groups.add(operator_group)

        self.viewer = User.objects.create_user(
            username="viewer_lock_test",
            email="viewer.lock@dumai.go.id",
            password="CorrectPassword1!",
            first_name="Viewer Test",
        )
        self.viewer.groups.add(viewer_group)

    def _post_login(self, email, password):
        req = self.factory.post(
            "/api/auth/login/",
            data=json.dumps({"email": email, "password": password}),
            content_type="application/json",
        )
        req._dont_enforce_csrf_checks = True
        req.session = self.client.session
        return login_view(req)

    def _post_unlock(self, actor, target_user_id):
        req = self.factory.post(
            f"/api/users/{target_user_id}/unlock/",
            data=json.dumps({}),
            content_type="application/json",
        )
        req._dont_enforce_csrf_checks = True
        req.user = actor
        return unlock_user_account(req, target_user_id)

    def test_progressive_cooldown_and_24h_lockout(self):
        expected_minutes = [2, 4, 6, 8]
        profile, _ = UserProfile.objects.get_or_create(user=self.operator)

        for idx, wait_mins in enumerate(expected_minutes, start=1):
            resp = self._post_login(self.operator.email, "WrongPass!")
            payload = json.loads(resp.content)
            self.assertEqual(resp.status_code, 401)
            self.assertEqual(payload["failed_attempts"], idx)
            self.assertEqual(payload["cooldown_minutes"], wait_mins)
            self.assertEqual(payload["retry_after_seconds"], wait_mins * 60)

            # Mencoba login kembali saat masih dalam masa jeda harus ditolak 429 tanpa menambah hitungan gagal.
            cooldown_resp = self._post_login(self.operator.email, "WrongPass!")
            cooldown_payload = json.loads(cooldown_resp.content)
            self.assertEqual(cooldown_resp.status_code, 429)
            self.assertEqual(cooldown_payload["code"], "login_cooldown")
            self.assertEqual(cooldown_payload["failed_attempts"], idx)

            profile.refresh_from_db()
            self.assertEqual(profile.failed_login_attempts, idx)
            # Simulasikan masa jeda telah berlalu agar dapat menguji percobaan berikutnya.
            profile.login_cooldown_until = timezone.now() - timedelta(seconds=1)
            profile.save(update_fields=["login_cooldown_until"])

        # Percobaan gagal ke-5 membekukan akun selama 1 hari (24 jam).
        lock_resp = self._post_login(self.operator.email, "WrongPass!")
        lock_payload = json.loads(lock_resp.content)
        self.assertEqual(lock_resp.status_code, 423)
        self.assertTrue(lock_payload["locked"])
        self.assertEqual(lock_payload["code"], "account_locked")
        self.assertEqual(lock_payload["failed_attempts"], MAX_FAILED_LOGIN_ATTEMPTS)
        self.assertEqual(lock_payload["retry_after_seconds"], 86400)

        profile.refresh_from_db()
        self.assertIsNotNone(profile.locked_until)
        self.assertTrue(
            ActivityLog.objects.filter(
                target=self.operator.email,
                module="Keamanan",
            ).exists()
        )

        # Password yang benar pun tetap ditolak selama akun masih dibekukan.
        blocked_valid_resp = self._post_login(self.operator.email, "CorrectPassword1!")
        self.assertEqual(blocked_valid_resp.status_code, 423)

    def test_successful_login_resets_failed_attempts(self):
        self._post_login(self.operator.email, "WrongPass!")
        profile = UserProfile.objects.get(user=self.operator)
        profile.login_cooldown_until = timezone.now() - timedelta(seconds=1)
        profile.save(update_fields=["login_cooldown_until"])

        ok_resp = self._post_login(self.operator.email, "CorrectPassword1!")
        self.assertEqual(ok_resp.status_code, 200)

        profile.refresh_from_db()
        self.assertEqual(profile.failed_login_attempts, 0)
        self.assertIsNone(profile.login_cooldown_until)
        self.assertIsNone(profile.locked_until)

    def test_admin_unlock_recovers_locked_account_and_rejects_non_admin(self):
        profile, _ = UserProfile.objects.get_or_create(user=self.operator)
        profile.failed_login_attempts = MAX_FAILED_LOGIN_ATTEMPTS
        profile.locked_until = timezone.now() + timedelta(days=1)
        profile.save()

        # Role non-admin tidak boleh memulihkan akun.
        forbidden = self._post_unlock(self.viewer, self.operator.id)
        self.assertEqual(forbidden.status_code, 403)

        # Admin memulihkan akun yang dibekukan.
        recovered = self._post_unlock(self.admin, self.operator.id)
        recovered_payload = json.loads(recovered.content)
        self.assertEqual(recovered.status_code, 200)
        self.assertFalse(recovered_payload["is_locked"])
        self.assertEqual(recovered_payload["failed_login_attempts"], 0)

        # Operator langsung dapat login kembali dengan password benar.
        login_ok = self._post_login(self.operator.email, "CorrectPassword1!")
        self.assertEqual(login_ok.status_code, 200)

    def test_expired_24h_lock_resets_automatically(self):
        profile, _ = UserProfile.objects.get_or_create(user=self.operator)
        profile.failed_login_attempts = MAX_FAILED_LOGIN_ATTEMPTS
        profile.locked_until = timezone.now() - timedelta(minutes=1)
        profile.save()

        ok_resp = self._post_login(self.operator.email, "CorrectPassword1!")
        self.assertEqual(ok_resp.status_code, 200)

        profile.refresh_from_db()
        self.assertEqual(profile.failed_login_attempts, 0)
        self.assertIsNone(profile.locked_until)
