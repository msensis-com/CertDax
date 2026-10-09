"""Pins the Web Push payload encryption against the official RFC 8291
test vector (§5). Pure stdlib ``unittest`` so it runs without extra
dependencies:

    cd backend && python -m unittest tests.test_webpush_vector
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

from app.services.webpush import encrypt_payload  # noqa: E402
from app.utils.crypto import base64url_decode, base64url_encode  # noqa: E402


class RFC8291VectorTest(unittest.TestCase):
    def test_encrypt_matches_rfc8291_example(self):
        plaintext = b"When I grow up, I want to be a watermelon"
        auth_secret_b64 = "BTBZMqHH6r4Tts7J_aSIgg"
        ua_public_b64 = (
            "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcx"
            "aOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4"
        )
        as_private_b64 = "yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"
        expected_b64 = (
            "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml"
            "mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT"
            "pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
        )

        scalar = int.from_bytes(base64url_decode(as_private_b64), "big")
        as_private = ec.derive_private_key(scalar, ec.SECP256R1())
        salt = base64url_decode(expected_b64)[:16]

        body = encrypt_payload(
            plaintext,
            ua_public_b64,
            auth_secret_b64,
            salt=salt,
            server_private_key=as_private,
        )
        self.assertEqual(base64url_encode(body), expected_b64)


class VapidHeaderTest(unittest.TestCase):
    def test_vapid_jwt_verifies_and_carries_expected_claims(self):
        import json
        import time

        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric.utils import (
            encode_dss_signature,
        )

        from app.services.webpush import build_vapid_headers

        private_key = ec.generate_private_key(ec.SECP256R1())
        public_b64 = base64url_encode(
            private_key.public_key().public_bytes(
                serialization.Encoding.X962,
                serialization.PublicFormat.UncompressedPoint,
            )
        )

        headers = build_vapid_headers(
            "https://push.example.net/path/abc",
            private_key,
            public_b64,
            "mailto:ops@certdax.example",
        )
        auth = headers["Authorization"]
        self.assertTrue(auth.startswith("vapid t="))
        token = auth.split("t=", 1)[1].split(", k=", 1)[0]

        header_b64, claims_b64, sig_b64 = token.split(".")

        # Signature must verify against the advertised public key.
        signing_input = f"{header_b64}.{claims_b64}".encode()
        raw_sig = base64url_decode(sig_b64)
        r = int.from_bytes(raw_sig[:32], "big")
        s = int.from_bytes(raw_sig[32:], "big")
        der_sig = encode_dss_signature(r, s)
        private_key.public_key().verify(
            der_sig, signing_input, ec.ECDSA(hashes.SHA256())
        )

        claims = json.loads(base64url_decode(claims_b64))
        self.assertEqual(claims["aud"], "https://push.example.net")
        self.assertEqual(claims["sub"], "mailto:ops@certdax.example")
        self.assertGreater(claims["exp"], int(time.time()))


if __name__ == "__main__":
    unittest.main()
