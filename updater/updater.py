#!/usr/bin/env python3
"""CertDax self-update helper.

A deliberately tiny, dependency-free (stdlib-only) HTTP service that performs
exactly one privileged operation: verify + pull + recreate the CertDax
application containers of the *already running* docker compose project.

Security model
--------------
* It exposes a single fixed operation. There is no command/parameter
  passthrough, so a caller cannot turn this into an arbitrary-command RCE.
* It is reachable only on the internal compose network (no published port) and
  additionally requires a shared bearer token (``UPDATER_TOKEN``).
* cosign signature verification runs as a hard gate *before* any recreate.
* It never touches stateful infrastructure (db / openbao) or itself; only the
  services listed in ``UPDATER_SERVICES`` are pulled and recreated.

The caller is the CertDax backend, which only forwards an authenticated,
audited, admin-only request to here.
"""
from __future__ import annotations

import hmac
import json
import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _log(msg: str) -> None:
    """Structured line to stdout so `docker logs certdax-updater` is useful."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{ts} [updater] {msg}", flush=True)

TOKEN = os.environ.get("UPDATER_TOKEN", "")
SERVICES = (os.environ.get("UPDATER_SERVICES") or "backend frontend certdax-acme-server").split()
# Full image repositories (without tag) whose cosign signature must verify
# before a recreate. Defaults to the CertDax application images present in the
# compose stack.
VERIFY_IMAGES = (
    os.environ.get("UPDATER_VERIFY_IMAGES")
    or "ghcr.certdax.com/certdax/certdax/backend"
    " ghcr.certdax.com/certdax/certdax/frontend"
    " ghcr.certdax.com/certdax/certdax/acme-server"
).split()
TAG = os.environ.get("UPDATER_TAG", "latest")
PROJECT_DIR = os.environ.get("UPDATER_PROJECT_DIR", "/project")
COMPOSE_FILE = os.environ.get("UPDATER_COMPOSE_FILE", os.path.join(PROJECT_DIR, "docker-compose.yml"))
VERIFY_SCRIPT = os.environ.get("UPDATER_VERIFY_SCRIPT", os.path.join(PROJECT_DIR, "verify-images.sh"))
# Pre-upgrade snapshot: take a full backup before touching anything so a
# failed update can be rolled back with `make restore`. Enabled by default;
# set UPDATER_SNAPSHOT=false to skip (e.g. when the host handles backups out
# of band). SNAPSHOT_DIR must be a writable, host-persisted path.
SNAPSHOT = (os.environ.get("UPDATER_SNAPSHOT", "true").lower() not in ("false", "0", "no"))
SNAPSHOT_SCRIPT = os.environ.get("UPDATER_SNAPSHOT_SCRIPT", os.path.join(PROJECT_DIR, "openbao", "backup.sh"))
SNAPSHOT_DIR = os.environ.get("UPDATER_SNAPSHOT_DIR", "/backups")
LISTEN_PORT = int(os.environ.get("UPDATER_PORT", "9000"))
LOG_CAP = 2000  # max log lines retained per job

def _parse_env_file(path: str) -> dict:
    """Minimal, stdlib-only ``.env`` parser.

    Its values are injected into the compose *subprocess environment* rather
    than passed via ``--env-file``. The helper mounts the compose project
    read-only at ``PROJECT_DIR`` (``/project``) but must hand compose the
    *host* project path as ``--project-directory`` (e.g. ``/opt/certdax``) so
    the Docker daemon receives real host bind sources. Some Docker Compose
    versions resolve an explicit ``--env-file`` relative to
    ``--project-directory``, turning ``/project/.env`` into
    ``/opt/certdax/.env`` — a path that does not exist inside this container —
    and hard-fail with ``env file ... not found``. Compose still interpolates
    ``${VAR}`` from the process environment, and a missing *default* project
    ``.env`` is ignored silently, so injecting the values here is both robust
    across compose versions and dependency-free.
    """
    values: dict = {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.readlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        key, sep, val = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if not key:
            continue
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            quote = val[0]
            val = val[1:-1]
            if quote == '"':
                val = (val.replace("\\n", "\n").replace("\\r", "\r")
                          .replace("\\t", "\t").replace('\\"', '"')
                          .replace("\\\\", "\\"))
        values[key] = val
    return values


_lock = threading.Lock()
_job = {
    "state": "idle",      # idle | running | success | failed
    "kind": "",           # update | snapshot
    "step": "",           # snapshot | verify | pull | recreate | done
    "started_at": None,
    "finished_at": None,
    "returncode": None,
    "target_tag": TAG,
    "services": SERVICES,
    "keep": None,         # retention: keep N newest snapshots (None=default)
    "log": [],
}


def _discover_project() -> str:
    """Resolve the compose project name of the running stack.

    The updater runs as part of the same compose project, so its own container
    carries the ``com.docker.compose.project`` label. Reading it avoids any
    reliance on the working directory name (which also scopes named volumes),
    so we never accidentally act on — or create — a different project.
    """
    override = os.environ.get("COMPOSE_PROJECT_NAME")
    if override:
        return override
    try:
        cid = os.environ.get("HOSTNAME") or subprocess.check_output(["hostname"], text=True).strip()
        out = subprocess.check_output(
            ["docker", "inspect", cid, "--format", '{{index .Config.Labels "com.docker.compose.project"}}'],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return out
    except Exception:
        pass
    return "certdax"


def _discover_project_dir() -> str:
    """Resolve the *host* working directory of the compose project.

    Relative bind mounts in the stack (e.g. ``./openbao/server.hcl``) must be
    resolved against the real host path, not the helper's own filesystem. When
    the helper runs ``docker compose`` it therefore has to pass the host
    project directory as ``--project-directory``; otherwise the Docker daemon
    receives bind sources under the helper's mount point (``/project/...``),
    which do not exist on the host — Docker then creates empty dirs and
    services like OpenBao start without their config ("a storage backend must
    be specified").

    Compose records the host path on every container as the
    ``com.docker.compose.project.working_dir`` label, so we read our own.
    """
    override = os.environ.get("UPDATER_HOST_PROJECT_DIR")
    if override:
        return override
    try:
        cid = os.environ.get("HOSTNAME") or subprocess.check_output(["hostname"], text=True).strip()
        out = subprocess.check_output(
            ["docker", "inspect", cid, "--format",
             '{{index .Config.Labels "com.docker.compose.project.working_dir"}}'],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return out
    except Exception:
        pass
    return ""


def _append(line: str) -> None:
    line = line.rstrip("\n")
    log = _job["log"]
    log.append(line)
    if len(log) > LOG_CAP:
        del log[: len(log) - LOG_CAP]
    # Mirror job output to stdout so it is captured by `docker logs` too,
    # not just the in-UI log buffer.
    _log(line)


def _run(cmd: list[str], env: dict | None = None) -> int:
    """Run a command, streaming combined output into the job log + stdout."""
    _append(f"$ {' '.join(cmd)}")
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=PROJECT_DIR,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except FileNotFoundError as exc:
        _append(f"error: {exc}")
        return 127
    assert proc.stdout is not None
    for line in proc.stdout:
        _append(line)
    proc.wait()
    _append(f"[exit {proc.returncode}]")
    return proc.returncode


def _snapshot_env(base_env: dict) -> dict:
    """Environment for a backup.sh run, applying the retention keep count."""
    env = dict(base_env)
    keep = _job.get("keep")
    if keep is not None:
        env["BACKUP_RETENTION_KEEP"] = str(keep)
    return env


def _run_job() -> None:
    project = _discover_project()
    base_env = dict(os.environ)
    # Load the deployment .env into the compose subprocess environment for
    # ${VAR} interpolation. We deliberately do NOT pass --env-file: some
    # compose versions resolve it relative to --project-directory (the host
    # path), which does not exist inside this container. See _parse_env_file.
    # The real environment keeps precedence over .env (compose semantics).
    env_file = os.path.join(PROJECT_DIR, ".env")
    env_values = _parse_env_file(env_file)
    for k, v in env_values.items():
        base_env.setdefault(k, v)
    base_env["COMPOSE_PROJECT_NAME"] = project

    # Resolve the real host project directory so relative bind mounts in the
    # stack resolve correctly when the helper drives compose. Read the compose
    # file from the mounted copy (PROJECT_DIR), but point --project-directory
    # at the host path so the daemon gets real host bind sources.
    host_dir = _discover_project_dir()
    compose = ["docker", "compose", "-f", COMPOSE_FILE]
    if host_dir:
        compose += ["--project-directory", host_dir]
    else:
        compose += ["--project-directory", PROJECT_DIR]
    kind = _job.get("kind", "update")

    _log(f"job start: kind={kind} project={project} host_dir={host_dir or '(unresolved)'} "
         f"env_vars={len(env_values)} services={','.join(SERVICES)} keep={_job.get('keep')}")
    _log(f"compose base: {' '.join(compose)}")

    try:
        # Snapshot-only job: take a full backup and stop.
        if kind == "snapshot":
            _job["step"] = "snapshot"
            if _run(["sh", SNAPSHOT_SCRIPT, SNAPSHOT_DIR], env=_snapshot_env(base_env)) != 0:
                _finish(False, 1, "snapshot failed")
                return
            _finish(True, 0, f"snapshot stored under {SNAPSHOT_DIR}")
            return

        # 0. Pre-upgrade snapshot — a full backup so a failed update can be
        # rolled back with `make restore`. Mandatory by default: if the
        # snapshot fails we abort before changing anything.
        if SNAPSHOT:
            _job["step"] = "snapshot"
            if _run(["sh", SNAPSHOT_SCRIPT, SNAPSHOT_DIR], env=_snapshot_env(base_env)) != 0:
                _finish(False, 1, "pre-upgrade snapshot failed; aborting before any change")
                return
            _append(f"snapshot stored under {SNAPSHOT_DIR} — roll back with: make restore FILE=<tarball> FORCE=1")

        # 1. cosign signature gate — refuse to proceed on an unsigned/forged image.
        _job["step"] = "verify"
        if not host_dir:
            _append("WARNING: could not determine the host project directory "
                    "(com.docker.compose.project.working_dir label missing). "
                    "Set UPDATER_HOST_PROJECT_DIR to the host path to proceed safely.")
            _finish(False, 1, "cannot resolve host project directory; aborting before recreate")
            return
        verify_env = dict(base_env)
        verify_env["CERTDAX_IMAGES"] = " ".join(VERIFY_IMAGES)
        if _run(["bash", VERIFY_SCRIPT, TAG], env=verify_env) != 0:
            _finish(False, 1, "signature verification failed")
            return

        # 2. Pull the freshly signed images.
        _job["step"] = "pull"
        rc = _run(compose + ["pull", *SERVICES], env=base_env)
        if rc != 0:
            _finish(False, rc, "pull failed")
            return

        # 3. Recreate ONLY the application services; --no-deps leaves the
        # stateful infra (db / openbao) untouched so a routine app update never
        # recreates or disturbs them.
        _job["step"] = "recreate"
        rc = _run(compose + ["up", "-d", "--no-deps", *SERVICES], env=base_env)
        if rc != 0:
            _finish(False, rc, "recreate failed")
            return

        _finish(True, 0, "update applied")
    except Exception as exc:  # pragma: no cover - defensive
        _append(f"unexpected error: {exc}")
        _finish(False, 1, "unexpected error")


def _finish(ok: bool, rc: int, msg: str) -> None:
    _append(msg)
    _job["state"] = "success" if ok else "failed"
    _job["step"] = "done"
    _job["returncode"] = rc
    _job["finished_at"] = time.time()
    dur = ""
    if _job.get("started_at"):
        dur = f" in {_job['finished_at'] - _job['started_at']:.1f}s"
    _log(f"job {_job['state']}: kind={_job.get('kind')} rc={rc}{dur} — {msg}")


def _start_job(kind: str = "update", keep=None) -> bool:
    with _lock:
        if _job["state"] == "running":
            _log(f"job rejected: {kind} requested while a {_job.get('kind')} job is running")
            return False
        _job.update(
            state="running",
            kind=kind,
            step="snapshot" if (kind == "snapshot" or SNAPSHOT) else "verify",
            started_at=time.time(),
            finished_at=None,
            returncode=None,
            target_tag=TAG,
            services=SERVICES,
            keep=keep,
            log=[],
        )
    threading.Thread(target=_run_job, daemon=True).start()
    return True


def _job_snapshot() -> dict:
    return {k: v for k, v in _job.items()}


def _list_snapshots() -> list:
    """List snapshot tarballs in SNAPSHOT_DIR, newest first."""
    out = []
    try:
        for name in os.listdir(SNAPSHOT_DIR):
            if not name.endswith(".tar"):
                continue
            path = os.path.join(SNAPSHOT_DIR, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            out.append({"name": name, "size": st.st_size, "mtime": int(st.st_mtime)})
    except FileNotFoundError:
        return []
    out.sort(key=lambda e: e["mtime"], reverse=True)
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "certdax-updater"

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        # Log every request/response (except health probes) to stdout so
        # `docker logs` shows who called what and the outcome.
        if self.path != "/healthz":
            _log(f"{self.command} {self.path} -> {code} (from {self.client_address[0]})")

    def _authed(self) -> bool:
        if not TOKEN:
            return False
        header = self.headers.get("Authorization", "")
        prefix = "Bearer "
        if not header.startswith(prefix):
            return False
        return hmac.compare_digest(header[len(prefix):], TOKEN)

    def log_message(self, *args) -> None:  # default stderr logging handled in _send
        return

    def _read_json_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            length = 0
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode() or "{}")
        except (ValueError, UnicodeDecodeError):
            return {}

    def do_GET(self) -> None:
        if self.path == "/healthz":
            self._send(200, {"status": "ok"})
            return
        if not self._authed():
            self._send(401, {"detail": "unauthorized"})
            return
        if self.path == "/status":
            self._send(200, _job_snapshot())
            return
        if self.path == "/snapshots":
            self._send(200, {"snapshots": _list_snapshots(), "dir": SNAPSHOT_DIR})
            return
        self._send(404, {"detail": "not found"})

    def do_POST(self) -> None:
        if not self._authed():
            self._send(401, {"detail": "unauthorized"})
            return
        if self.path == "/update":
            body = self._read_json_body()
            if _start_job("update", keep=body.get("keep")):
                self._send(202, _job_snapshot())
            else:
                self._send(409, {"detail": "a job is already in progress"})
            return
        if self.path == "/snapshot":
            body = self._read_json_body()
            if _start_job("snapshot", keep=body.get("keep")):
                self._send(202, _job_snapshot())
            else:
                self._send(409, {"detail": "a job is already in progress"})
            return
        self._send(404, {"detail": "not found"})


def main() -> None:
    if not TOKEN:
        raise SystemExit("UPDATER_TOKEN must be set; refusing to start without authentication.")
    # Startup banner with the effective configuration — handy for debugging
    # from `docker logs` without exec'ing into the container.
    _log(f"certdax-updater starting on :{LISTEN_PORT}")
    _log(f"  services         = {', '.join(SERVICES)}")
    _log(f"  tag              = {TAG}")
    _log(f"  project_dir      = {PROJECT_DIR}")
    _log(f"  compose_file     = {COMPOSE_FILE}")
    _log(f"  verify_script    = {VERIFY_SCRIPT}")
    _log(f"  snapshot         = {SNAPSHOT} (dir={SNAPSHOT_DIR}, script={SNAPSHOT_SCRIPT})")
    _log(f"  discovered proj  = {_discover_project()}")
    _log(f"  discovered host  = {_discover_project_dir() or '(unresolved — set UPDATER_HOST_PROJECT_DIR)'}")
    server = ThreadingHTTPServer(("0.0.0.0", LISTEN_PORT), Handler)
    _log("ready; waiting for requests")
    server.serve_forever()


if __name__ == "__main__":
    main()
