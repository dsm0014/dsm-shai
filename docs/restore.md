# Restore runbook

Spec 07 part B. Restores the state that is not in git: PVC data (Hermes, OpenViking, Grafana), the LiteLLM Postgres (virtual keys, budgets, spend), the Istio CA, and the SOPS keys. Cluster desired state is in git, so a rebuild is: install k3s, restore the age key, bootstrap Flux, restore data, then verify.

**To undo a removal of spec 28** instead of recovering from a loss: revert its pull request. The volume is still in the cluster until 2027-01-31, so nothing needs to be restored. After that, use the snapshots tagged `v1.0.0`.

## What you need first (outside this machine)

1. **The age private key** (`keys.txt`). Keep an offline copy. Without it, no encrypted Secret can be decrypted.
2. **The restic repository password** (`~/.config/restic/password`). Keep it separate from the repository.
3. **The repository:** `/mnt/c/Users/danth/Backups/dsm-shai/restic` (on the Windows C: drive, outside the WSL disk). Every night it is also copied to a private DigitalOcean Spaces bucket (spec 23).

If the PC or its disk is gone, start at "The PC is gone" below. It needs only item 2 and a DigitalOcean login.

## The PC is gone: recover from the off-PC copy

You need:

- **The restic password.** Without it the copy cannot be read by anyone. It is not in DigitalOcean or in git.
- **A login to the DigitalOcean account** that owns the bucket, including its second factor.

The age key and the other keys are inside the backup, so you do not need them separately.

1. On the new PC, install WSL2 with a Linux distribution and systemd on, then clone this repository. Run `scripts/10-tools.sh` for the command line tools, and install restic 0.19.1 to `~/.local/bin/restic` from its GitHub release. Check the download against the release's `SHA256SUMS`.
2. In the DigitalOcean control panel, open Spaces Object Storage. Note the bucket name and its region. Create a new access key limited to that bucket, with read, write and delete permission. Do not reuse the old key: delete it once the new PC works, because the old PC may be in someone else's hands.
3. Write the settings. Type the values into the file with an editor, so they do not land in the shell history:

   ```sh
   mkdir -p -m 700 ~/.config/restic
   install -m 600 /dev/null ~/.config/restic/spaces.env
   install -m 600 /dev/null ~/.config/restic/password
   nano ~/.config/restic/password       # the restic password, one line
   nano ~/.config/restic/spaces.env     # the three lines below
   ```

   ```text
   AWS_ACCESS_KEY_ID=<new key id>
   AWS_SECRET_ACCESS_KEY=<new secret>
   RESTIC_OFFSITE_REPOSITORY=s3:https://<region>.digitaloceanspaces.com/<bucket>/<folder>
   ```

   `<folder>` is the folder in the bucket that holds a file named `config` and the folders `data`, `index`, `keys` and `snapshots`.
4. Check that the copy is readable. This restores every tag to a temporary folder, reads it and removes it:

   ```sh
   scripts/restore-drill.sh --offsite-only
   ```

   A wrong password or key fails here. If snapshots were deleted from the bucket, recover the older object versions first (bucket versioning is on).
5. Rebuild the local repository from the copy. From here on everything in this runbook works unchanged:

   ```sh
   export LOCAL=/mnt/c/Users/<you>/Backups/dsm-shai/restic
   set -a; . ~/.config/restic/spaces.env; set +a
   export RESTIC_FROM_REPOSITORY="$RESTIC_OFFSITE_REPOSITORY" RESTIC_FROM_PASSWORD_FILE=~/.config/restic/password
   export RESTIC_PASSWORD_FILE=~/.config/restic/password RESTIC_REPOSITORY="$LOCAL"
   mkdir -p "$LOCAL"
   restic init --copy-chunker-params
   restic copy
   ```

   If `<you>` is not `danth`, change the default paths in `scripts/backup.sh`, `scripts/offsite-lib.sh` and the units in `scripts/systemd/`.
6. Restore the age key from it:

   ```sh
   mkdir -p -m 700 ~/.config/sops/age
   (umask 077; restic dump --tag keys --path /age-keys.txt latest /age-keys.txt > ~/.config/sops/age/keys.txt)
   ```

7. Continue with step 3, "Rebuild the cluster". For `istio` and `keys`, which hold two files each, add `--path /<file>` to pick the file.
8. Afterwards: delete the old access key, and replace every credential the old PC held (GitHub, Claude, Discord and Telegram tokens), since they were readable on its disk.

## 1. Install tooling

- restic (the version used: 0.19.1; `~/.local/bin/restic`). Verify the release SHA256 before installing.
- kubectl, helm, flux, sops, age, k3s (see `scripts/10-tools.sh`, `scripts/20-k3s.sh`).

## 2. Restore the keys

```sh
mkdir -p ~/.config/sops/age ~/.config/restic
cp /path/to/offline/keys.txt ~/.config/sops/age/keys.txt && chmod 600 ~/.config/sops/age/keys.txt
cp /path/to/offline/restic-password ~/.config/restic/password && chmod 600 ~/.config/restic/password
export RESTIC_REPOSITORY=/mnt/c/Users/danth/Backups/dsm-shai/restic RESTIC_PASSWORD_FILE=$HOME/.config/restic/password
restic snapshots --compact                 # must list snapshots; a wrong password fails here
```

## 3. Rebuild the cluster

```sh
scripts/install-all.sh                     # platform (k3s, GPU, namespaces)
scripts/bootstrap-flux.sh                  # Flux and the stage Kustomizations; the secrets stage decrypts with the age key
flux get kustomizations                    # wait for every stage to be Ready
```

If Flux cannot reach the repository or the secrets stage fails, use the break-glass path: `scripts/apply-secrets.sh`.

## 4. Restore data

Restore each snapshot to a staging folder first, then copy into the PVC of a stopped app. Use the `latest` snapshot for each tag.

| Tag | What | Target |
|---|---|---|
| `hermes` | `/opt/data` (config, sessions, skills) | `hermes` deployment, PVC `hermes-home`, mounted at `/opt/data` |
| `hermes-next` | the private chat: its sessions and settings | `hermes-next` deployment, PVC `hermes-next-home`, mounted at `/opt/data`. First snapshot: the night after 2027-01-01 |
| `hermes-tasks` | delegated tasks | `hermes-tasks` deployment, PVC `hermes-tasks-home`, mounted at `/opt/data`. First snapshot: the same night |
| `openviking` | OpenViking data | `openviking` deployment, PVC `openviking-data`, mounted at `/app/.openviking` |
| `open-webui` | `/app/backend/data` (`webui.db`, uploads) | removed in spec 28; no new snapshots. The last ones also carry the tag `v1.0.0` |
| `grafana` | `/var/lib/grafana` (Grafana DB) | `kube-prometheus-stack-grafana` in `monitoring`, PVC of the same name |
| `litellm-postgres` | `pg_dump -Fc` of database `litellm` | restore with `pg_restore` into the `litellm` Postgres |
| `istio` | `istio-ca-secret` and config maps (YAML) | `kubectl apply -f` after Istio is installed |
| `keys` | `sops-age` Secret (YAML) and the age key file | `kubectl apply` for the Secret; the file is the key you already restored in step 2 |

Example for one PVC (scale the app to 0 first, use a helper pod that mounts the PVC):

```sh
kubectl -n hermes scale deploy/hermes --replicas=0
restic dump --tag hermes latest hermes.tar | kubectl -n hermes exec -i <helper-pod> -- tar -C /opt/data -xf -
kubectl -n hermes scale deploy/hermes --replicas=1
```

Postgres:

```sh
restic dump --tag litellm-postgres latest litellm.dump > /path/to/staging/litellm.dump
kubectl -n litellm cp /path/to/staging/litellm.dump postgres-0:/tmp/litellm.dump
kubectl -n litellm exec postgres-0 -- pg_restore -U litellm -d litellm --clean --if-exists /tmp/litellm.dump
```

## 5. Verify

- Hermes: `kubectl -n hermes exec deploy/hermes -- sh -c 'hermes -z "Reply with exactly the word PONG and nothing else."'`.
- OpenViking: search for a known memory with the `hermes` tenant key.
- Models: run `scripts/fetch-models.sh` (11 GB) before the `llamacpp` stage, then `scripts/gpu.sh status`.
- LiteLLM, until it is removed: list keys with the master key.
- Grafana: `grafana.localhost` through the ingress (see `deploy/monitoring/README.md`). Dashboards come from git (ConfigMaps), not from the backup.

## Restore drill record

The drill was run on **2026-11-16** against the first backup, without touching the live PVCs:

| Check | Result |
|---|---|
| Repository needs the password | a wrong password is refused |
| Repository has no plaintext | a search for a known marker string finds nothing |
| Age key from backup matches the live key | match |
| Backed-up age key decrypts a live SOPS Secret | `hermes.sops.yaml` decrypts |
| OpenViking memory recovered | the marker is in the restored `profile.md` |
| Hermes config, sessions and skills recovered | `config.yaml` (LiteLLM URL), `sessions/`, `skills/` and `state.db` (1.2 MB) are in the restored tree |
| Open WebUI users recovered | 1 user with role `admin` |
| LiteLLM virtual keys recovered | the aliases `hermes`, `open-webui` and `openviking` are present after `pg_restore` into a scratch Postgres |
| Grafana | the `grafana` snapshot restores with `grafana.db`; dashboards come from git (ConfigMaps), so they are not part of the backup check |

**2027-01-01, from the off-PC copy** (`scripts/restore-drill.sh`, now monthly): 9 files over 7 tags restored from the bucket in 28 s. Every archive and the Postgres dump could be read, and every SHA-256 matched the local repository. The restored age key decrypted `hermes.sops.yaml` and `grafana-admin.sops.yaml`.

Not done in either drill: recovery on a second PC; a full live restore over the running PVCs (destructive); a restore into a fresh cluster (needs a second k3s install).

## `wsl --export` fallback (not yet tested)

Coarse, whole-distro fallback, run from Windows (it cannot run from inside the distro it exports):

```powershell
wsl --shutdown
wsl --export Ubuntu D:\backups\dsm-shai-$(Get-Date -Format yyyyMMdd).tar
```

The export is the whole ext4 disk, so it is large: check the size before running it, and keep the cadence to weekly or less. This procedure has not been run on this host yet.
