"""Regression tests for the install one-liner URL.

The bootstrap URL must never be the mTLS-only agent port: a new host has
no client certificate yet, so the strict listener rejects its handshake.

Pure stdlib ``unittest``:

    cd backend && python -m unittest tests.test_install_bootstrap_url
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.api import agents  # noqa: E402
from app.config import settings  # noqa: E402


class _FakeDB:
    def __init__(self, api_base_url=None):
        self._row = SimpleNamespace(api_base_url=api_base_url) if api_base_url is not None else None

    def query(self, _model):
        return self

    def first(self):
        return self._row


def _request(host="certdax.sqdr.home", proto="https"):
    return SimpleNamespace(
        headers={"host": host, "x-forwarded-proto": proto},
        base_url=f"{proto}://{host}/",
    )


AGENT_URL = "https://agents.certdax.sqdr.home:10443"


class InstallBootstrapUrlTests(unittest.TestCase):
    def _call(self, db=None, request=None, **env):
        values = {"INSTALL_BOOTSTRAP_URL": "", "API_BASE_URL": "", "AGENT_BACKEND_URL": ""}
        values.update(env)
        with mock.patch.multiple(settings, **values):
            return agents.install_bootstrap_url(request or _request(), db or _FakeDB())

    def test_agent_url_alone_does_not_become_bootstrap(self):
        r = self._call(AGENT_BACKEND_URL=AGENT_URL)
        self.assertEqual(r["bootstrap_url"], "https://certdax.sqdr.home")
        self.assertEqual(r["canonical_url"], AGENT_URL)

    def test_explicit_bootstrap_wins(self):
        r = self._call(INSTALL_BOOTSTRAP_URL="http://boot:8080/", AGENT_BACKEND_URL=AGENT_URL)
        self.assertEqual(r["bootstrap_url"], "http://boot:8080")

    def test_api_base_url_before_setup_wizard_url(self):
        r = self._call(db=_FakeDB("https://wizard.example"), API_BASE_URL="https://api.example")
        self.assertEqual(r["bootstrap_url"], "https://api.example")

    def test_setup_wizard_url_before_request_origin(self):
        r = self._call(db=_FakeDB("https://wizard.example/"))
        self.assertEqual(r["bootstrap_url"], "https://wizard.example")

    def test_no_settings_uses_request_origin_for_both(self):
        r = self._call()
        self.assertEqual(r["bootstrap_url"], "https://certdax.sqdr.home")
        self.assertEqual(r["canonical_url"], "https://certdax.sqdr.home")


if __name__ == "__main__":
    unittest.main()
