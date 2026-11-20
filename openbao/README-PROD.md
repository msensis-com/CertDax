# Production checklist (docker-compose deployment)

This is a single-VM deployment shape. For multi-node HA, use the Helm
chart in `helm/certdax/` instead.

## What `docker compose up -d` gives you out of the box

| Concern | Posture |
| --- | --- |
| OpenBao master key | File-storage backend; survives container recreates, image upgrades, reboots. |
| Unseal | 3-of-5 Shamir; `openbao-init` auto-unseals from `init.json` on every restart. |
| Audit log | Enabled automatically at `/openbao/audit/audit.log` inside the audit volume. |
| Capability surface | `cap_drop: ALL` + `no-new-privileges` on every openbao container; `IPC_LOCK` only where required. |
| Memory limit | 512 MiB on the openbao process. |
| Log retention | 5×10 MiB rotated json log on openbao; 3×10 MiB elsewhere. |
| Volume isolation | Unseal material lives in its own volume that **only** `openbao-init` mounts. The backend never sees it. |

## SECURITY ACTION REQUIRED on first install

`openbao-init` writes the freshly generated unseal shares + root token
to `openbao-keys/init.json` so the host can auto-unseal across reboots.
This is the same trust model as cloud auto-unseal: anyone with `root`
on the host (or who exfiltrates the volume) can unseal.

### Step 1 — Always: export the recovery file (one command)

The first thing to do after `docker compose up -d` succeeds:

```bash
make recovery-export FILE=~/certdax-recovery.json
# or, piping straight into GPG so it's never written in plain text:
./openbao/recovery.sh export - | gpg -e -r you@example.com \
    > certdax-recovery.json.gpg
```

Move the resulting file off this host (password manager, GPG vault,
hardware token). Without it, a disk loss costs you every CA private
key CertDax has issued.

To restore on a fresh box later:

```bash
git clone <repo> /opt/certdax && cd /opt/certdax
make recovery-restore FILE=~/certdax-recovery.json
docker compose up -d
# openbao-init reads the shares from the file and unseals automatically
```

### Step 2 — Optionally: raise the bar further

The recovery file alone is enough operational safety for most
self-hosted deployments. If you also want to make sure the host can
*not* unseal on its own (so a stolen disk image is useless without
your manual input), do **one** of the following. Both rely on having
exported the recovery file in step 1.

### Option A — Manual share for the last unseal step (recommended)

1. `docker compose exec openbao-init cat /openbao/keys/init.json` → copy
   the JSON to your password manager.
2. On the host, edit the file and remove the last entry from the
   `unseal_keys_b64` array:
   ```bash
   docker run --rm -v certdax_openbao-keys:/k alpine:3.20 \
     sh -c 'jq ".unseal_keys_b64 = .unseal_keys_b64[0:2]" /k/init.json > /k/init.json.tmp && mv /k/init.json.tmp /k/init.json'
   ```
3. Now `openbao-init` can apply 2 of the 3 required shares automatically;
   the third must be entered by hand after a restart:
   ```bash
   docker compose exec openbao bao operator unseal <share-from-pwmgr>
   ```

This is a real availability/security trade-off: a reboot will leave
openbao sealed until somebody enters the share. Use Option B if 24×7
self-recovery matters more than the marginal exfiltration protection.

### Option B — Move the keys out of the named volume entirely

1. Copy `init.json` to a host path with strict perms, e.g.
   `/etc/certdax/openbao-keys/init.json`, `chmod 0400`, owned by root.
2. Edit `docker-compose.yml` and replace
   ```yaml
   - openbao-keys:/openbao/keys
   ```
   on the `openbao-init` service with
   ```yaml
   - /etc/certdax/openbao-keys:/openbao/keys:ro
   ```
3. Remove the `openbao-keys:` named volume from the `volumes:` section.

The host file is now a single point of truth that lives outside docker.
You can put it on a LUKS-encrypted partition, a tmpfs that's populated
by a startup script, etc.

## Backup

The CA private keys are useless without **both** the openbao transit
state **and** the unseal key. Capture every relevant volume in one
shot:

```bash
sudo /opt/certdax/openbao/backup.sh /var/backups/certdax
```

Suggested cron (`/etc/cron.d/certdax-backup`):

```
30 3 * * * root /opt/certdax/openbao/backup.sh /var/backups/certdax >> /var/log/certdax-backup.log 2>&1
```

The script keeps the last 14 daily tarballs. Replicate them offsite
(`rsync`, `restic`, S3) — that's not in scope of this repo.

## Restore on a fresh host

```bash
git clone <repo> /opt/certdax && cd /opt/certdax
git checkout <tag-that-matches-backup>
cp .env.snapshot .env   # then add the secrets from your password manager
docker compose up -d db openbao
docker compose stop

# Restore each volume from the latest tarball:
for vol in openbao-data openbao-keys openbao-audit vault-bootstrap db-data backend-data; do
  docker run --rm \
    -v "certdax_${vol}":/dst \
    -v /var/backups/certdax/<stamp>:/src \
    alpine:3.20 sh -c "cd /dst && tar xzf /src/${vol}.tar.gz"
done

docker compose up -d
```

## Updating

`docker compose pull && docker compose up -d` is now safe. The openbao
container restarts with the existing data volume; `openbao-init` runs
again and unseals from the same shares. No CA rotation needed.

## Audit log inspection

```bash
docker compose exec openbao tail -F /openbao/audit/audit.log | jq .
```

Each line is a structured JSON event including the request path, the
authenticated entity (AppRole / token), the source IP, and a hashed
copy of the request payload.
