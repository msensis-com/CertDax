"""DNS provider record handling against mocked provider APIs, plus the
ACME cleanup path. Uses ``httpx.MockTransport``, so no network access:

    cd backend && python -m unittest tests.test_dns_providers
"""

import asyncio
import json
import os
import sys
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import dns_providers  # noqa: E402
from app.services.acme_service import AcmeClient, AcmeError  # noqa: E402
from app.services.dns_providers import (  # noqa: E402
    DigitalOceanDnsProvider,
    GoogleCloudDnsProvider,
    HetznerDnsProvider,
    IonosDnsProvider,
    Route53DnsProvider,
    TransIPDnsProvider,
)


def run(coro):
    return asyncio.run(coro)


def mock_client(handler, headers=None) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), headers=headers)


def body(req: httpx.Request):
    return json.loads(req.content) if req.content else None


class HetznerCloudApiTest(unittest.TestCase):
    ZONES = "/v1/zones"
    RRSET = "/v1/zones/example.com/rrsets/_acme-challenge.sub/TXT"

    def setUp(self):
        self.calls = []
        self.rrset = None  # current TXT RRSet on the fake server
        self.provider = HetznerDnsProvider("token")
        self.provider.client = mock_client(self.handler, self.provider.client.headers)

    def handler(self, req: httpx.Request) -> httpx.Response:
        self.calls.append((req.method, req.url.path, body(req)))
        assert req.headers["Authorization"] == "Bearer token"
        path = req.url.path
        if path == self.ZONES:
            name = req.url.params["name"]
            zones = [{"id": 1, "name": name}] if name == "example.com" else []
            return httpx.Response(200, json={"zones": zones})
        if path == self.RRSET and req.method == "GET":
            if self.rrset is None:
                return httpx.Response(404, json={"error": {"code": "not_found"}})
            return httpx.Response(200, json={"rrset": self.rrset})
        if path.endswith("/actions/add_records") or path.endswith("/actions/remove_records"):
            return httpx.Response(201, json={"action": {"id": 7, "status": "running"}})
        if path == "/v1/zones/actions/7":
            return httpx.Response(200, json={"action": {"id": 7, "status": "success"}})
        return httpx.Response(500)

    def test_create_adds_quoted_value_and_waits_for_action(self):
        with mock.patch.object(dns_providers.asyncio, "sleep", mock.AsyncMock()):
            run(self.provider.create_txt_record(
                "sub.example.com", "_acme-challenge.sub.example.com", "tok"))
        add = [c for c in self.calls if c[1].endswith("/add_records")]
        self.assertEqual(add, [(
            "POST", self.RRSET + "/actions/add_records",
            {"records": [{"value": '"tok"'}], "ttl": 60},
        )])
        self.assertIn(("GET", "/v1/zones/actions/7", None), self.calls)

    def test_create_reuses_ttl_of_existing_rrset(self):
        self.rrset = {"ttl": 300, "records": [{"value": '"old"'}]}
        with mock.patch.object(dns_providers.asyncio, "sleep", mock.AsyncMock()):
            run(self.provider.create_txt_record(
                "sub.example.com", "_acme-challenge.sub.example.com", "tok"))
        add = [c for c in self.calls if c[1].endswith("/add_records")]
        self.assertEqual(add[0][2]["ttl"], 300)

    def test_delete_removes_only_own_value(self):
        self.rrset = {"ttl": 60, "records": [{"value": '"tok"'}, {"value": '"other"'}]}
        with mock.patch.object(dns_providers.asyncio, "sleep", mock.AsyncMock()):
            run(self.provider.delete_txt_record(
                "sub.example.com", "_acme-challenge.sub.example.com", "tok"))
        remove = [c for c in self.calls if c[1].endswith("/remove_records")]
        self.assertEqual(remove, [(
            "POST", self.RRSET + "/actions/remove_records",
            {"records": [{"value": '"tok"'}]},
        )])

    def test_delete_is_noop_when_record_is_gone(self):
        run(self.provider.delete_txt_record(
            "sub.example.com", "_acme-challenge.sub.example.com", "tok"))
        self.assertFalse([c for c in self.calls if "/actions/" in c[1]])

    def test_failed_action_raises(self):
        def handler(req):
            if req.url.path.endswith("/add_records"):
                return httpx.Response(201, json={"action": {
                    "id": 8, "status": "error", "error": {"code": "invalid_input"}}})
            return self.handler(req)

        self.provider.client = mock_client(handler, self.provider.client.headers)
        with self.assertRaises(RuntimeError):
            run(self.provider.create_txt_record(
                "sub.example.com", "_acme-challenge.sub.example.com", "tok"))


class TransIPTest(unittest.TestCase):
    def test_create_posts_single_entry_and_never_replaces_zone(self):
        calls = []

        def handler(req):
            calls.append((req.method, req.url.path, body(req)))
            return httpx.Response(201)

        provider = TransIPDnsProvider("login", "unused-key")
        provider._token = "t"
        provider.client = mock_client(handler)
        run(provider.create_txt_record(
            "example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(calls, [(
            "POST", "/v6/domains/example.com/dns",
            {"dnsEntry": {"name": "_acme-challenge", "expire": 60,
                          "type": "TXT", "content": "tok"}},
        )])

    def test_delete_sends_entry_in_body(self):
        calls = []

        def handler(req):
            calls.append((req.method, req.url.path, body(req)))
            return httpx.Response(204)

        provider = TransIPDnsProvider("login", "unused-key")
        provider._token = "t"
        provider.client = mock_client(handler)
        run(provider.delete_txt_record(
            "example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(calls, [(
            "DELETE", "/v6/domains/example.com/dns",
            {"dnsEntry": {"name": "_acme-challenge", "expire": 60,
                          "type": "TXT", "content": "tok"}},
        )])

    def test_failed_delete_raises(self):
        provider = TransIPDnsProvider("login", "unused-key")
        provider._token = "t"
        provider.client = mock_client(lambda req: httpx.Response(403, text="denied"))
        with self.assertRaises(RuntimeError):
            run(provider.delete_txt_record(
                "example.com", "_acme-challenge.example.com", "tok"))


class GoogleCloudDnsTest(unittest.TestCase):
    FQDN = "_acme-challenge.example.com."

    def setUp(self):
        self.calls = []
        self.rrset = None
        self.provider = GoogleCloudDnsProvider("proj", "{}")
        self.provider._token = "t"
        self.provider._token_expires = time.time() + 3600
        self.provider.client = mock_client(self.handler)

    def handler(self, req):
        self.calls.append((req.method, req.url.path, body(req)))
        if req.url.path.endswith("/managedZones"):
            return httpx.Response(200, json={"managedZones": [
                {"name": "zone1", "dnsName": "example.com."}]})
        if req.url.path.endswith("/rrsets"):
            return httpx.Response(200, json={"rrsets": [self.rrset] if self.rrset else []})
        if req.url.path.endswith("/changes"):
            return httpx.Response(200, json={"status": "pending"})
        return httpx.Response(500)

    def changes(self):
        return [c[2] for c in self.calls if c[1].endswith("/changes")]

    def test_create_merges_with_leftover_set_instead_of_409(self):
        self.rrset = {"name": self.FQDN, "type": "TXT", "ttl": 60, "rrdatas": ['"old"']}
        run(self.provider.create_txt_record(
            "example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(self.changes(), [{
            "deletions": [self.rrset],
            "additions": [{"name": self.FQDN, "type": "TXT", "ttl": 60,
                           "rrdatas": ['"old"', '"tok"']}],
        }])

    def test_delete_keeps_other_values(self):
        self.rrset = {"name": self.FQDN, "type": "TXT", "ttl": 60,
                      "rrdatas": ['"tok"', '"other"']}
        run(self.provider.delete_txt_record(
            "example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(self.changes(), [{
            "deletions": [self.rrset],
            "additions": [{"name": self.FQDN, "type": "TXT", "ttl": 60,
                           "rrdatas": ['"other"']}],
        }])

    def test_delete_is_noop_when_record_is_gone(self):
        run(self.provider.delete_txt_record(
            "example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(self.changes(), [])

    def test_rejected_change_raises(self):
        self.rrset = {"name": self.FQDN, "type": "TXT", "ttl": 60, "rrdatas": ['"tok"']}

        def handler(req):
            if req.url.path.endswith("/changes"):
                return httpx.Response(412, text="conditionNotMet")
            return self.handler(req)

        self.provider.client = mock_client(handler)
        with self.assertRaises(RuntimeError):
            run(self.provider.delete_txt_record(
                "example.com", "_acme-challenge.example.com", "tok"))


class Route53Test(unittest.TestCase):
    def test_sigv4_matches_botocore_reference(self):
        # Reference signature computed with botocore's SigV4Auth for the
        # same request, credentials and timestamp.
        provider = Route53DnsProvider(
            "AKIDEXAMPLE", "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY")
        headers = {}
        provider._sign(
            "GET", "/2013-04-01/hostedzonesbyname", "dnsname=example.com.&maxitems=1",
            b"", headers, now=datetime(2026, 10, 26, 12, 34, 56, tzinfo=timezone.utc),
        )
        self.assertEqual(
            headers["authorization"],
            "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20261026/us-east-1/route53/"
            "aws4_request, SignedHeaders=host;x-amz-date, "
            "Signature=e2743e8caf4511a5b0eac03ea1b9c72d8d22e5d709d254ddd439897bef918a18",
        )

    def test_sent_query_matches_signed_query(self):
        seen = []

        def handler(req):
            seen.append(req)
            return httpx.Response(200, text=(
                '<ListHostedZonesByNameResponse xmlns="https://route53.amazonaws.com/doc/2013-04-01/">'
                "<HostedZones><HostedZone><Id>/hostedzone/Z1</Id><Name>example.com.</Name>"
                "</HostedZone></HostedZones></ListHostedZonesByNameResponse>"))

        provider = Route53DnsProvider("AK", "SK")
        provider.client = mock_client(handler)
        self.assertEqual(run(provider._get_hosted_zone_id("example.com")), "Z1")
        req = seen[0]
        self.assertEqual(req.url.query, b"dnsname=example.com.&maxitems=1")
        self.assertEqual(req.headers["host"], "route53.amazonaws.com")
        self.assertTrue(req.headers["authorization"].startswith("AWS4-HMAC-SHA256 "))

    def test_delete_of_missing_record_is_ignored_other_errors_raise(self):
        provider = Route53DnsProvider("AK", "SK")
        provider._get_hosted_zone_id = mock.AsyncMock(return_value="Z1")
        provider.client = mock_client(lambda req: httpx.Response(400, text=(
            "Tried to delete resource record set [name='x', type='TXT'] "
            "but it was not found")))
        run(provider.delete_txt_record("example.com", "_acme-challenge.example.com", "tok"))

        provider.client = mock_client(lambda req: httpx.Response(403, text="SignatureDoesNotMatch"))
        with self.assertRaises(RuntimeError):
            run(provider.delete_txt_record("example.com", "_acme-challenge.example.com", "tok"))


class DeleteStatusTest(unittest.TestCase):
    def test_id_based_delete_raises_on_error_and_accepts_404(self):
        provider = DigitalOceanDnsProvider("token")
        provider._record_ids["_acme-challenge.example.com:tok"] = 42

        provider.client = mock_client(lambda req: httpx.Response(500, text="boom"))
        with self.assertRaises(RuntimeError):
            run(provider.delete_txt_record("example.com", "_acme-challenge.example.com", "tok"))

        provider.client = mock_client(lambda req: httpx.Response(404))
        run(provider.delete_txt_record("example.com", "_acme-challenge.example.com", "tok"))

    def test_ionos_delete_is_stateless(self):
        deleted = []

        def handler(req):
            if req.url.path == "/dns/v1/zones":
                return httpx.Response(200, json=[{"id": "z1", "name": "example.com"}])
            if req.method == "GET":
                return httpx.Response(200, json={"records": [
                    {"id": "a", "name": "_acme-challenge.example.com", "content": '"tok"'},
                    {"id": "b", "name": "_acme-challenge.example.com", "content": '"other"'},
                ]})
            deleted.append(req.url.path)
            return httpx.Response(200)

        provider = IonosDnsProvider("prefix.secret")
        provider.client = mock_client(handler)
        run(provider.delete_txt_record("example.com", "_acme-challenge.example.com", "tok"))
        self.assertEqual(deleted, ["/dns/v1/zones/z1/records/a"])


class AcmeCleanupTest(unittest.TestCase):
    def test_txt_record_is_removed_when_validation_fails(self):
        acme = AcmeClient("https://acme.invalid/directory")
        acme.directory = {"newOrder": "https://acme.invalid/new-order"}
        acme.create_order = mock.AsyncMock(return_value=("order", {"authorizations": ["authz"]}))
        acme.get_authorization = mock.AsyncMock(return_value={"identifier": {"value": "*.example.com"}})
        acme.select_challenge = mock.Mock(return_value={"token": "t", "url": "chall"})
        acme.get_key_authorization = mock.Mock(return_value="ka")
        acme.get_dns_challenge_value = mock.Mock(return_value="tok")
        acme.respond_to_challenge = mock.AsyncMock()
        acme.poll_authorization = mock.AsyncMock(side_effect=AcmeError("invalid"))
        dns = mock.Mock()
        dns.create_txt_record = mock.AsyncMock()
        dns.delete_txt_record = mock.AsyncMock()

        with mock.patch("app.services.acme_service.asyncio.sleep", mock.AsyncMock()):
            with self.assertRaises(AcmeError):
                run(acme.request_certificate(["*.example.com"], dns_provider=dns))
        dns.delete_txt_record.assert_awaited_once_with(
            "example.com", "_acme-challenge.example.com", "tok")


if __name__ == "__main__":
    unittest.main()
