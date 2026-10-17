"""Smoke test for the source-built signing tools (makensis, osslsigncode).

Runs INSIDE the built backend image (mounted and executed by
update-signing-tools.sh) and uses the application's own helpers
(_generate_codesign_cert, _osslsign, _NSIS_TEMPLATE) so it exercises the same
code path as the agent download endpoints:

  - makensis / osslsigncode report the expected versions
  - the real Windows agent binary can be signed and verified against the CA
  - an installer built from the app's NSIS template is a valid PE, signs and
    verifies, and a tampered copy is rejected

Expected versions come from EXPECT_NSIS / EXPECT_OSSLSIGNCODE (optional).
"""
import datetime
import os
import subprocess
import sys
import tempfile

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

failed = False


def check(name, cond, extra=""):
    global failed
    failed |= not cond
    print(f"[{'PASS' if cond else 'FAIL'}] {name} {extra}".rstrip())


def run(*args, **kw):
    return subprocess.run(args, capture_output=True, text=True, **kw)


nsis_ver = run("makensis", "-VERSION").stdout.strip()
ossl_ver = run("osslsigncode", "--version").stdout.splitlines()[0]
print(f"makensis {nsis_ver} | {ossl_ver}")
if os.environ.get("EXPECT_NSIS"):
    check("makensis version", nsis_ver == "v" + os.environ["EXPECT_NSIS"], f"({nsis_ver})")
if os.environ.get("EXPECT_OSSLSIGNCODE"):
    check("osslsigncode version", os.environ["EXPECT_OSSLSIGNCODE"] in ossl_ver, f"({ossl_ver})")

sys.path.insert(0, "/app")
os.environ.setdefault("DATABASE_URL", "sqlite://")
from app.api import agents as A  # noqa: E402

ca_key = rsa.generate_private_key(65537, 2048)
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Smoke Test CA")])
now = datetime.datetime.now(datetime.timezone.utc)
ca_cert = (
    x509.CertificateBuilder().subject_name(name).issuer_name(name)
    .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
    .not_valid_before(now - datetime.timedelta(days=1))
    .not_valid_after(now + datetime.timedelta(days=1))
    .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
    .sign(ca_key, hashes.SHA256())
)
ca_pem = ca_cert.public_bytes(serialization.Encoding.PEM).decode()
ca_key_pem = ca_key.private_bytes(
    serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
).decode()
cs_cert_pem, cs_key_pem = A._generate_codesign_cert(ca_pem, ca_key_pem, "smoke-agent")


def verifies(path, ca_file):
    return "Signature verification: ok" in run("osslsigncode", "verify", "-CAfile", ca_file, "-in", path).stdout


with tempfile.TemporaryDirectory() as tmp:
    ca_file = os.path.join(tmp, "ca.crt")
    open(ca_file, "w").write(ca_pem)

    src = "/app/agent-dist/certdax-agent-windows-amd64.exe"
    agent_exe = os.path.join(tmp, "certdax-agent.exe")
    A._osslsign(cs_cert_pem, ca_pem, cs_key_pem, src, agent_exe, tmp, "CertDax Agent - smoke")
    check("agent exe signed and verifies against CA", verifies(agent_exe, ca_file))

    for fn, content in (("ca.crt", ca_pem), ("config.yaml", "x: 1\n"), ("install-service.ps1", "# smoke\n")):
        open(os.path.join(tmp, fn), "w").write(content)
    installer = os.path.join(tmp, "certdax-agent-installer.exe")
    nsi = os.path.join(tmp, "installer.nsi")
    open(nsi, "w").write(A._NSIS_TEMPLATE.format(out_file=installer, agent_name_display="Smoke Agent"))
    r = run("makensis", nsi, cwd=tmp, timeout=180)
    built = r.returncode == 0 and os.path.exists(installer)
    check("makensis builds installer from app template", built, "" if built else (r.stdout + r.stderr)[-500:])
    if built:
        check("installer is a PE (MZ) file", open(installer, "rb").read(2) == b"MZ")
        signed = os.path.join(tmp, "installer-signed.exe")
        A._osslsign(cs_cert_pem, ca_pem, cs_key_pem, installer, signed, tmp, "CertDax Agent - smoke Setup")
        check("installer signed and verifies against CA", verifies(signed, ca_file))
        data = bytearray(open(signed, "rb").read())
        data[1000] ^= 0xFF
        bad = os.path.join(tmp, "bad.exe")
        open(bad, "wb").write(data)
        check("tampered installer is rejected", not verifies(bad, ca_file))

print("RESULT:", "FAILURES" if failed else "ALL PASS")
sys.exit(1 if failed else 0)
