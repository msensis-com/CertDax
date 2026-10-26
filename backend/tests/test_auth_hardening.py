"""Regression tests for the MFA-bypass and password-reset-forgery fixes.

Pure stdlib ``unittest``:

    cd backend && python -m unittest tests.test_auth_hardening
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import HTTPException  # noqa: E402

from app.api import auth, deps  # noqa: E402
from app.config import settings  # noqa: E402


class _FakeQuery:
    def __init__(self, row):
        self._row = row

    def filter(self, *_a, **_k):
        return self

    def first(self):
        return self._row


class _FakeDB:
    """Returns the same row for every query (user, then AppSettings)."""

    def __init__(self, user, app_settings=None):
        self._user = user
        self._app_settings = app_settings
        self.committed = False

    def query(self, model):
        return _FakeQuery(self._app_settings if model is auth.AppSettings else self._user)

    def commit(self):
        self.committed = True


def _user(totp=False):
    return SimpleNamespace(
        id=1,
        email="u@example.com",
        username="u",
        display_name=None,
        totp_enabled=totp,
        totp_secret_encrypted="enc" if totp else None,
        password_reset_token=None,
    )


def _creds(token):
    return SimpleNamespace(credentials=token)


class TotpTokenPurposeTest(unittest.TestCase):
    def test_enrolled_user_gets_totp_required_token(self):
        user = _user(totp=True)
        db = _FakeDB(user)
        resp = auth._build_login_response(user, db)
        self.assertTrue(resp.totp_required)
        self.assertIs(deps.get_user_for_totp_required(_creds(resp.access_token), db), user)

    def test_totp_required_token_cannot_reach_enrolment(self):
        user = _user(totp=True)
        token = auth._create_totp_required_token(user.id)
        with self.assertRaises(HTTPException) as ctx:
            deps.get_user_for_totp_pending(_creds(token), _FakeDB(user))
        self.assertEqual(ctx.exception.status_code, 401)

    def test_pending_token_cannot_reach_verification(self):
        user = _user(totp=False)
        token = auth._create_totp_pending_token(user.id)
        with self.assertRaises(HTTPException) as ctx:
            deps.get_user_for_totp_required(_creds(token), _FakeDB(user))
        self.assertEqual(ctx.exception.status_code, 401)

    def test_pending_token_refused_once_totp_is_enabled(self):
        # A pending token issued before enrolment must not replace the secret.
        user = _user(totp=True)
        token = auth._create_totp_pending_token(user.id)
        with self.assertRaises(HTTPException) as ctx:
            deps.get_user_for_totp_pending(_creds(token), _FakeDB(user))
        self.assertEqual(ctx.exception.status_code, 401)

    def test_pending_token_still_works_for_unenrolled_user(self):
        user = _user(totp=False)
        token = auth._create_totp_pending_token(user.id)
        self.assertIs(deps.get_user_for_totp_pending(_creds(token), _FakeDB(user)), user)


class ForgotPasswordUrlTest(unittest.TestCase):
    def _reset_url(self, configured):
        sent = {}
        db = _FakeDB(_user(), SimpleNamespace(api_base_url=configured))
        with mock.patch(
            "app.services.email_service.send_password_reset_email",
            lambda **kw: sent.update(kw),
        ), mock.patch.object(settings, "FRONTEND_URL", "https://fallback.example.com"):
            auth.forgot_password(auth.ForgotPasswordRequest(email="u@example.com"), db)
        return sent["reset_url"]

    def test_uses_configured_public_url(self):
        url = self._reset_url("https://certdax.example.com/")
        self.assertTrue(url.startswith("https://certdax.example.com/reset-password?token="))

    def test_falls_back_to_frontend_url(self):
        url = self._reset_url("")
        self.assertTrue(url.startswith("https://fallback.example.com/reset-password?token="))

    def test_signature_takes_no_request_headers(self):
        # Origin/Referer must not be able to influence the link at all.
        self.assertNotIn("request", auth.forgot_password.__code__.co_varnames[:2])


if __name__ == "__main__":
    unittest.main()
