#!/bin/sh
# CertDax Agent — unattended/Ansible bootstrap installer (Linux)
#
# Creates a fresh CertDax agent, downloads the per-agent install script
# and runs it. Agent name and hostname are auto-detected; the API key
# does the authentication.
#
# Required environment variables (or use the matching CLI flags below):
#
#   CERTDAX_URL       Base URL of the CertDax backend, e.g.
#                     https://certdax.example.com
#   CERTDAX_API_KEY   API key with permission to create agents
#                     (CertDax → API Keys, scope: agents)
#
# Optional:
#
#   CERTDAX_NAME       Override auto-detected agent name
#   CERTDAX_HOSTNAME   Override auto-detected hostname
#   CERTDAX_DEPLOY_PATH  Override deploy path (default: /etc/ssl/certs)
#   CERTDAX_GROUPS     Comma-separated list of agent-group names to add
#                      this agent to. Groups are created if they don't
#                      exist. Example: CERTDAX_GROUPS="webservers,prod"
#   CERTDAX_GROUP_ID   Optional group_id to attach the agent to
#                      (defaults to the API key owner's group)
#   CERTDAX_CA_BUNDLE  Path to a CA bundle used for the bootstrap
#                      (defaults to system trust)
#
# Example (Ansible):
#   - hosts: linux_servers
#     tasks:
#       - name: Install CertDax agent
#         ansible.builtin.shell: |
#           curl -fsSL https://certdax.example.com/install/agent.sh \
#             | env CERTDAX_URL=https://certdax.example.com \
#                   CERTDAX_API_KEY={{ certdax_api_key }} sh
#         args:
#           creates: /usr/local/bin/certdax-agent

set -e

# ---- Args / env -----------------------------------------------------------

while [ "$#" -gt 0 ]; do
  case "$1" in
    --url)         CERTDAX_URL="$2"; shift 2 ;;
    --api-key)     CERTDAX_API_KEY="$2"; shift 2 ;;
    --name)        CERTDAX_NAME="$2"; shift 2 ;;
    --hostname)    CERTDAX_HOSTNAME="$2"; shift 2 ;;
    --deploy-path) CERTDAX_DEPLOY_PATH="$2"; shift 2 ;;
    --group-id)    CERTDAX_GROUP_ID="$2"; shift 2 ;;
    --groups)      CERTDAX_GROUPS="$2"; shift 2 ;;
    --ca-bundle)   CERTDAX_CA_BUNDLE="$2"; shift 2 ;;
    -h|--help)
      sed -n '2,30p' "$0"
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

if [ -z "${CERTDAX_URL:-}" ] || [ -z "${CERTDAX_API_KEY:-}" ]; then
  echo "Error: CERTDAX_URL and CERTDAX_API_KEY must be set." >&2
  echo "       Run with --help for details." >&2
  exit 2
fi

if [ "$(id -u)" != "0" ]; then
  echo "Error: this installer must be run as root (it installs a systemd service)." >&2
  exit 3
fi

# Strip trailing slash from URL
CERTDAX_URL="${CERTDAX_URL%/}"

# Pick a JSON parser (jq preferred, python3 fallback)
JSON_GET() {
  # $1 = JSON string, $2 = dotted key path (e.g. enrolment.role_id)
  if command -v jq >/dev/null 2>&1; then
    printf '%s' "$1" | jq -r ".$2 // empty"
  elif command -v python3 >/dev/null 2>&1; then
    printf '%s' "$1" | python3 -c "import json,sys
data=json.load(sys.stdin)
for p in '$2'.split('.'):
    if data is None: break
    data=data.get(p) if isinstance(data, dict) else None
print('' if data is None else data)"
  else
    echo "Error: neither jq nor python3 is available; cannot parse JSON." >&2
    exit 4
  fi
}

# ---- Detect identity ------------------------------------------------------

if [ -z "${CERTDAX_HOSTNAME:-}" ]; then
  if command -v hostname >/dev/null 2>&1; then
    CERTDAX_HOSTNAME="$(hostname -f 2>/dev/null || hostname)"
  else
    CERTDAX_HOSTNAME="$(cat /proc/sys/kernel/hostname 2>/dev/null || echo localhost)"
  fi
fi

if [ -z "${CERTDAX_NAME:-}" ]; then
  # Strip common local suffixes and take the first label
  CERTDAX_NAME="${CERTDAX_HOSTNAME%.local}"
  CERTDAX_NAME="${CERTDAX_NAME%.localdomain}"
  CERTDAX_NAME="${CERTDAX_NAME%%.*}"
fi

DEPLOY_PATH="${CERTDAX_DEPLOY_PATH:-/etc/ssl/certs}"

CURL_OPTS="--fail-with-body -sS"
if [ -n "${CERTDAX_CA_BUNDLE:-}" ]; then
  CURL_OPTS="$CURL_OPTS --cacert ${CERTDAX_CA_BUNDLE}"
fi

echo "CertDax Agent bootstrap"
echo "==========================="
echo "Backend URL:  ${CERTDAX_URL}"
echo "Agent name:   ${CERTDAX_NAME}"
echo "Hostname:     ${CERTDAX_HOSTNAME}"
echo "Deploy path:  ${DEPLOY_PATH}"
if [ -n "${CERTDAX_GROUPS:-}" ]; then
  echo "Groups:       ${CERTDAX_GROUPS}"
fi
echo ""

# ---- Build agent payload --------------------------------------------------

PAYLOAD_FILE="$(mktemp)"
trap 'rm -f "$PAYLOAD_FILE"' EXIT

# Build JSON without depending on jq
cat >"$PAYLOAD_FILE" <<JSON
{
  "name": "${CERTDAX_NAME}",
  "hostname": "${CERTDAX_HOSTNAME}",
  "os_type": "linux",
  "deploy_path": "${DEPLOY_PATH}"
}
JSON

# ---- Create the agent -----------------------------------------------------

echo "→ Creating agent via ${CERTDAX_URL}/api/agents ..."
# shellcheck disable=SC2086
RESPONSE="$(curl $CURL_OPTS \
  -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
  -H "Content-Type: application/json" \
  -X POST \
  --data-binary "@${PAYLOAD_FILE}" \
  "${CERTDAX_URL}/api/agents")"

AGENT_ID="$(JSON_GET "$RESPONSE" id)"
INSTALL_TOKEN="$(JSON_GET "$RESPONSE" install_token)"

if [ -z "$AGENT_ID" ] || [ -z "$INSTALL_TOKEN" ]; then
  echo "Error: agent creation did not return an id / install_token." >&2
  echo "Server response:" >&2
  echo "$RESPONSE" >&2
  exit 5
fi

echo "  Agent created: id=${AGENT_ID}"

# ---- Optional: attach to agent groups -------------------------------------

if [ -n "${CERTDAX_GROUPS:-}" ]; then
  echo "→ Resolving agent groups ..."
  # shellcheck disable=SC2086
  GROUPS_JSON="$(curl $CURL_OPTS \
    -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
    "${CERTDAX_URL}/api/agent-groups")"

  # Helper: find group id by name (returns "" if not found).
  GROUP_FIND_ID() {
    _name="$1"
    if command -v jq >/dev/null 2>&1; then
      printf '%s' "$GROUPS_JSON" | jq -r --arg n "$_name" \
        '.[] | select(.name == $n) | .id' | head -n1
    else
      printf '%s' "$GROUPS_JSON" | python3 -c "import json,sys,os
data=json.load(sys.stdin)
name=os.environ['G']
for g in data:
    if g.get('name')==name:
        print(g.get('id')); break
" G="$_name"
    fi
  }

  # Split CERTDAX_GROUPS on comma, trim whitespace, process each.
  OLD_IFS="$IFS"
  IFS=','
  for raw_name in $CERTDAX_GROUPS; do
    IFS="$OLD_IFS"
    # Trim leading/trailing whitespace
    name="$(printf '%s' "$raw_name" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
    [ -z "$name" ] && continue

    gid="$(GROUP_FIND_ID "$name")"
    if [ -z "$gid" ]; then
      echo "  • creating group '${name}'"
      # JSON-escape the name (basic: backslash + double-quote)
      esc="$(printf '%s' "$name" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g')"
      # shellcheck disable=SC2086
      CREATE_RESP="$(curl $CURL_OPTS \
        -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
        -H "Content-Type: application/json" \
        -X POST \
        --data-binary "{\"name\":\"${esc}\"}" \
        "${CERTDAX_URL}/api/agent-groups")"
      gid="$(JSON_GET "$CREATE_RESP" id)"
      if [ -z "$gid" ]; then
        echo "  ! failed to create group '${name}'; skipping. Response: $CREATE_RESP" >&2
        IFS=','
        continue
      fi
      # refresh the cached list so subsequent iterations see this one
      GROUPS_JSON="$(curl $CURL_OPTS \
        -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
        "${CERTDAX_URL}/api/agent-groups")"
    fi

    echo "  • adding agent to group '${name}' (id=${gid})"
    # shellcheck disable=SC2086
    if ! curl $CURL_OPTS -o /dev/null \
        -H "Authorization: Bearer ${CERTDAX_API_KEY}" \
        -X POST \
        "${CERTDAX_URL}/api/agent-groups/${gid}/members?target_id=${AGENT_ID}"; then
      echo "  ! failed to add agent to group '${name}'; continuing." >&2
    fi
    IFS=','
  done
  IFS="$OLD_IFS"
fi

# ---- Fetch + run the per-agent install script -----------------------------

echo "→ Fetching install script ..."
# shellcheck disable=SC2086
SCRIPT="$(curl $CURL_OPTS \
  -H "Authorization: Bearer ${INSTALL_TOKEN}" \
  "${CERTDAX_URL}/api/agents/${AGENT_ID}/install-script")"

if [ -z "$SCRIPT" ]; then
  echo "Error: empty install script from server." >&2
  exit 6
fi

TMP_SCRIPT="$(mktemp /tmp/certdax-install.XXXXXX.sh)"
printf '%s\n' "$SCRIPT" >"$TMP_SCRIPT"
chmod 700 "$TMP_SCRIPT"

echo "→ Running install script ..."
sh "$TMP_SCRIPT"
rm -f "$TMP_SCRIPT"

echo ""
echo "✓ CertDax agent installed and registered (id=${AGENT_ID})."
