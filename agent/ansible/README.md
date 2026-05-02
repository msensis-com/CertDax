# CertDax Agent — Ansible / unattended installers

Two bootstrap scripts that drive a fresh agent install via API key. No
vendoring required — just `curl | sh` on Linux or `iwr | iex` on
Windows, the same way the dashboard one-liner works.

> **Authentication required.** The download endpoints below require a
> Bearer token (the same `CERTDAX_API_KEY` you'd pass to the script).
> Send it via `-H "Authorization: Bearer $CERTDAX_API_KEY"` (curl) or
> `-Headers @{ Authorization = "Bearer $env:CERTDAX_API_KEY" }`
> (Invoke-WebRequest). All examples below already do this.

| URL | OS | Service installer |
|-----|----|---------------------|
| `GET {CERTDAX_URL}/api/agents/install/ansible.sh`  | Linux   | systemd |
| `GET {CERTDAX_URL}/api/agents/install/ansible.ps1` | Windows | Windows service |
| `GET {CERTDAX_URL}/api/agents/install/ansible-uninstall.sh`  | Linux   | systemd cleanup |
| `GET {CERTDAX_URL}/api/agents/install/ansible-uninstall.ps1` | Windows | Windows service cleanup |

What they do, in order:

1. **Detect identity** — read the system hostname, derive an agent name
   (first label of the FQDN, e.g. `dietpi.local` → `dietpi`,
   `WIN-FOO.corp.local` → `WIN-FOO`). Override with `CERTDAX_NAME`
   if you need a specific value.
2. **Create the agent** via `POST /api/agents`, authenticated with an
   API key. The server allocates an agent id, mints a one-shot install
   token and a fresh Vault enrolment bundle.
3. **Download + execute** the existing per-agent install script
   (`/api/agents/{id}/install-script` for Linux,
   `/api/agents/{id}/install/windows-script` for Windows). That script
   handles binary download, CA-trust import, config write and service
   install — exactly the same flow as clicking **Install** in the
   dashboard.

The agent reports its own OS / version / IP on the first heartbeat, so
the dashboard shows e.g. `Windows 11 Pro 24H2 (Build 26100)` or
`Ubuntu 24.04.1 LTS` within ~30 seconds of the install finishing.

## API key permissions

Create the API key under **CertDax → API Keys**. The key owner's group
becomes the agent's group. The key needs read+write access to *agents*.

## Linux example

```yaml
- hosts: linux_servers
  become: true
  tasks:
    - name: Install CertDax agent
      ansible.builtin.shell: |
        curl -fsSL -H "Authorization: Bearer {{ certdax_api_key }}" \
             "{{ certdax_url }}/api/agents/install/ansible.sh" \
          | env CERTDAX_URL="{{ certdax_url }}" \
                CERTDAX_API_KEY="{{ certdax_api_key }}" sh
      args:
        creates: /usr/local/bin/certdax-agent
```

## Windows example

```yaml
- hosts: windows_servers
  tasks:
    - name: Install CertDax agent
      ansible.windows.win_powershell:
        script: |
          $env:CERTDAX_URL     = '{{ certdax_url }}'
          $env:CERTDAX_API_KEY = '{{ certdax_api_key }}'
          $env:CERTDAX_CA_ID   = '{{ certdax_code_signing_ca_id }}'
          [Net.ServicePointManager]::SecurityProtocol = `
            [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
          iwr "$env:CERTDAX_URL/api/agents/install/ansible.ps1" -UseBasicParsing `
              -Headers @{ Authorization = "Bearer $env:CERTDAX_API_KEY" } `
            | Select-Object -ExpandProperty Content | Invoke-Expression
```

`CERTDAX_CA_ID` is the ID of a CertDax-managed self-signed CA used to
**code-sign the agent .exe**. Find it in *CertDax → Self-Signed
Certificates* — only certificates marked as **CA** with code-signing
enabled show up there. Keeping it out of the script (and only in your
Ansible vault) means the script alone is useless to an attacker who
manages to snapshot it: they still don't know which CA your fleet
trusts.

## Variables

| Variable / flag | Default | Purpose |
|-----------------|---------|---------|
| `CERTDAX_URL` / `--url` | *required* | Backend base URL |
| `CERTDAX_API_KEY` / `--api-key` | *required* | API key with agent-create permission |
| `CERTDAX_CA_ID` / `-CaId` | *required (Windows only)* | Code-signing CA for the agent .exe |
| `CERTDAX_NAME` / `--name` | first label of hostname | Agent name in CertDax |
| `CERTDAX_HOSTNAME` / `--hostname` | system FQDN | Hostname stored on the agent |
| `CERTDAX_DEPLOY_PATH` / `--deploy-path` | `/etc/ssl/certs` (Linux) / `C:\ProgramData\CertDax\certs` (Windows) | Where the agent writes deployed certs |
| `CERTDAX_GROUPS` / `--groups` / `-Groups` | *unset* | Comma-separated agent-group names. Groups are created if they don't exist. Example: `webservers,prod` |
| `CERTDAX_CA_BUNDLE` / `--ca-bundle` (Linux) | system trust | Custom CA bundle for the bootstrap curl |

## Vendoring (offline / air-gapped)

If your hosts can't reach the CertDax server directly during
provisioning (or you want a frozen, audited copy), the same scripts
live in this folder ([`install.sh`](install.sh),
[`install.ps1`](install.ps1)) and can be deployed via
`ansible.builtin.script` / `ansible.windows.win_copy` instead — the
behaviour is identical.

## Re-running

If the systemd service / Windows service is already installed, the
script re-creates the CertDax-side agent record (a *new* id) and
overwrites the local config. If you want to preserve an existing
agent, re-enrol instead via `POST /api/agents/{id}/re-enroll`.

## Bundling agents into groups

Pass `CERTDAX_GROUPS` (or `--groups` / `-Groups`) as a comma-separated
list of agent-group names. Groups are matched by name; missing groups
are auto-created. This pairs neatly with Ansible inventory groups so
your inventory layout becomes the source of truth in CertDax too:

```yaml
# inventory.yml
all:
  children:
    webservers:
      hosts: { web-01: {}, web-02: {} }
    haproxy:
      hosts: { lb-01: {}, lb-02: {} }
    prod:
      children: { webservers: {}, haproxy: {} }
```

```yaml
- hosts: all
  become: true
  tasks:
    - name: Install CertDax agent
      ansible.builtin.shell: |
        curl -fsSL -H "Authorization: Bearer {{ certdax_api_key }}" \
             "{{ certdax_url }}/api/agents/install/ansible.sh" \
          | env CERTDAX_URL="{{ certdax_url }}" \
                CERTDAX_API_KEY="{{ certdax_api_key }}" \
                CERTDAX_GROUPS="{{ group_names | reject('equalto','all') | join(',') }}" sh
```

`group_names` is Ansible's built-in magic variable holding every
inventory group the current host belongs to &mdash; so `web-01`
ends up in CertDax groups `webservers` + `prod`, `lb-01` in
`haproxy` + `prod`, and so on, automatically.

## Uninstalling

The uninstaller scripts (`uninstall.sh` / `uninstall.ps1`) do the
inverse: stop and remove the service, delete the binary, config and
state directories, and &mdash; if `CERTDAX_URL` + `CERTDAX_API_KEY` are
provided &mdash; also delete the matching agent record from the
CertDax dashboard so you don't have to clean up by hand.

The agent is matched by **name** first, falling back to **hostname**;
both default to the host's auto-detected values (the same logic the
installer uses), so most uninstalls don't need any extra flags.

### Linux example

```yaml
- hosts: linux_servers
  become: true
  tasks:
    - name: Uninstall CertDax agent
      ansible.builtin.shell: |
        curl -fsSL -H "Authorization: Bearer {{ certdax_api_key }}" \
             "{{ certdax_url }}/api/agents/install/ansible-uninstall.sh" \
          | env CERTDAX_URL="{{ certdax_url }}" \
                CERTDAX_API_KEY="{{ certdax_api_key }}" sh
```

### Windows example

```yaml
- hosts: windows_servers
  tasks:
    - name: Uninstall CertDax agent
      ansible.windows.win_powershell:
        script: |
          $env:CERTDAX_URL     = '{{ certdax_url }}'
          $env:CERTDAX_API_KEY = '{{ certdax_api_key }}'
          [Net.ServicePointManager]::SecurityProtocol = `
            [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls13
          iwr "$env:CERTDAX_URL/api/agents/install/ansible-uninstall.ps1" -UseBasicParsing `
              -Headers @{ Authorization = "Bearer $env:CERTDAX_API_KEY" } `
            | Select-Object -ExpandProperty Content | Invoke-Expression
```

### Uninstaller flags

| Variable / flag | Purpose |
|-----------------|---------|
| `CERTDAX_URL` + `CERTDAX_API_KEY` | Optional. When both are set the agent record is also deleted from CertDax. Without them the script does a pure local cleanup. |
| `CERTDAX_NAME` / `--name` / `-Name` | Override the agent name used to look up the record server-side (default: first label of hostname). |
| `CERTDAX_HOSTNAME` / `--hostname` / `-Hostname` | Match agents by this hostname instead of name &mdash; useful if you customised `--hostname` during install. |
| `--keep-remote` / `-KeepRemote` | Skip the API delete; only clean up locally. |
| `--keep-local` / `-KeepLocal` | Skip local cleanup; only delete the record from CertDax. |
