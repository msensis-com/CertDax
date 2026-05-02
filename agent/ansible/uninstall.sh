#!/bin/sh
# CertDax Agent — unattended/Ansible uninstaller (Linux)
#
# Stops + disables the systemd service, removes the binary, config and
# state directories, and (optionally) deletes the matching agent record
# from the CertDax dashboard via API.
#
# Required environment variables / flags: none for a pure local cleanup.
#
# Optional (only needed to also remove the agent from CertDax):
#   CERTDAX_URL       Base URL of the CertDax backend
#   CERTDAX_API_KEY   API key with permission to delete agents
#   CERTDAX_NAME      Agent name as registered (defaults to first
#                     hostname label, e.g. dietpi.local -> dietpi)
#   CERTDAX_HOSTNAME  Match agents by this hostname instead of name
#                     (use this if you used --hostname during install)
#   CERTDAX_CA_BUNDLE Custom CA bundle for the API call
#
# Example (Ansible):
#   - hosts: linux_servers
#     become: true
#     tasks:
#       - name: Uninstall CertDax agent
#         ansible.builtin.shell: |
#           curl -fsSL "{{ certdax_url }}/api/agents/install/ansible-uninstall.sh" \
#             | env CERTDAX_URL="{{ certdax_url }}" \
#                   CERTDAX_API_KEY="{{ certdax_api_key }}" sh

set -e

# ---- Args / env -----------------------------------------------------------

while [ "$#" -gt 0 ]; do
  case "$1" in
    --url)        CERTDAX_URL="$2"; shift 2 ;;
    --api-key)    CERTDAX_API_KEY="$2"; shift 2 ;;
    --name)       CERTDAX_NAME="$2"; shift 2 ;;
    --hostname)   CERTDAX_HOSTNAME="$2"; shift 2 ;;
    --ca-bundle)  CERTDAX_CA_BUNDLE="$2"; shift 2 ;;
    --keep-remote) KEEP_REMOTE=1; shift ;;
    --keep-local)  KEEP_LOCAL=1; shift ;;
    -h|--help)
      sed -n '2,30p' "$0"
      exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: must be run as root (use sudo)." >&2
  exit 1
fi

# ---- Resolve hostname / name (for the optional API call) -----------------

if [ -z "$CERTDAX_HOSTNAME" ]; then
  CERTDAX_HOSTNAME="$(hostname -f 2>/dev/null || hostname)"
fi
if [ -z "$CERTDAX_NAME" ]; then
  base="$CERTDAX_HOSTNAME"
  case "$base" in
    *.local|*.localdomain) base="${base%.*}" ;;
  esac
  CERTDAX_NAME="${base%%.*}"
fi

# ---- Step 1: remove agent from CertDax (optional) ------------------------

if [ -z "$KEEP_REMOTE" ] && [ -n "$CERTDAX_URL" ] && [ -n "$CERTDAX_API_KEY" ]; then
  echo "==> Looking up agent in CertDax..."
  CURL_CA=""
  [ -n "$CERTDAX_CA_BUNDLE" ] && CURL_CA="--cacert $CERTDAX_CA_BUNDLE"

  AGENTS_JSON="$(curl -fsS $CURL_CA \
    -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
    "${CERTDAX_URL%/}/api/agents" || true)"

  if [ -n "$AGENTS_JSON" ]; then
    if command -v jq >/dev/null 2>&1; then
      AGENT_ID="$(echo "$AGENTS_JSON" | jq -r --arg n "$CERTDAX_NAME" --arg h "$CERTDAX_HOSTNAME" \
        '[.[] | select(.name == $n or .hostname == $h)] | first | .id // empty')"
    else
      AGENT_ID="$(echo "$AGENTS_JSON" | python3 -c '
import json, os, sys
name = os.environ.get("CERTDAX_NAME", "")
host = os.environ.get("CERTDAX_HOSTNAME", "")
data = json.load(sys.stdin)
for a in data:
    if a.get("name") == name or a.get("hostname") == host:
        print(a["id"]); break
' 2>/dev/null || true)"
    fi

    if [ -n "$AGENT_ID" ]; then
      echo "==> Deleting agent #${AGENT_ID} (${CERTDAX_NAME}) from CertDax..."
      curl -fsS $CURL_CA -X DELETE \
        -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
        "${CERTDAX_URL%/}/api/agents/${AGENT_ID}" >/dev/null \
        && echo "    -> removed" \
        || echo "    -> WARN: API delete failed; continuing with local cleanup"
    else
      echo "    -> no matching agent record found (name=${CERTDAX_NAME}, hostname=${CERTDAX_HOSTNAME})"
    fi
  else
    echo "    -> WARN: could not fetch agent list; skipping remote cleanup"
  fi
fi

# ---- Step 2: local cleanup -----------------------------------------------

if [ -n "$KEEP_LOCAL" ]; then
  echo "==> --keep-local set, skipping local removal"
  exit 0
fi

echo "==> Stopping certdax-agent service..."
if command -v systemctl >/dev/null 2>&1; then
  systemctl disable --now certdax-agent 2>/dev/null || true
  systemctl reset-failed certdax-agent 2>/dev/null || true
fi

echo "==> Removing files..."
rm -f /etc/systemd/system/certdax-agent.service
rm -f /etc/systemd/system/multi-user.target.wants/certdax-agent.service
rm -f /usr/local/bin/certdax-agent
rm -rf /etc/certdax
rm -rf /var/lib/certdax

if command -v systemctl >/dev/null 2>&1; then
  systemctl daemon-reload 2>/dev/null || true
fi

echo "==> Done."
