# deploy/realm

The realm (spec 17) is the read-mostly view of the automated work and its command server, in namespace `hermes`. The app lives in `dsm0014/dsm-realm`. This directory deploys it. Its executor runs in the Hermes pod as the `realm-exec` container (see `deploy/hermes/realm-exec.patch.md`). Status: **deployed** by Flux (stage `clusters/dsm-shai/realm.yaml`), image `dsm-shai/realm:0.2.2` pinned by digest.

## What is deployed

- Deployment `realm`, Service `realm` (port 8080), ServiceAccount `realm` (no RBAC, no token automount).
- The Hermes data PVC `hermes-home`: read-only at `/opt/data`, and writable only at `/opt/realm-spool` (`subPath: realm`).
- Ingress: Gateway `realm` for `realm.localhost` and the tailnet name (`*.ts.net`, through `tailscale serve`), with an AuthorizationPolicy that admits only the Istio ingress gateway. The NetworkPolicy `realm-callers` in `deploy/network` says the same.
- ServiceMonitor `realm` (`/api/metrics`, 30 s) with AuthorizationPolicy `realm-metrics-from-prometheus` (Prometheus principal, port 8080).
- NetworkPolicy `realm-egress`: DNS, Prometheus on 9090 and the HBONE tunnel. Nothing else.

The realm server executes nothing. It writes command files to the spool and returns 202. The executor reads them, applies the allowlists and the fail-closed rules, and runs the same script as `make maint-run`. Since the swarm was removed (spec 28 step 2) its catalog holds no task, so the page has nothing to plan or run.

## Kill switch

Flux restores the replica count at its next reconcile (every 10 minutes), so suspend the stage first:

```sh
flux suspend kustomization realm
kubectl -n hermes scale deploy/realm --replicas=0
```

Undo with `kubectl -n hermes scale deploy/realm --replicas=1` and `flux resume kustomization realm`. To stop a maintainer pass that is running, use `make maint-stop`. To block new ones, use `make hermes-pause`.

## The token

The realm UI asks for a token once and keeps it in memory. The server reads it from `REALM_TOKEN`, which comes from the Secret `realm-token` (key `token`). The Secret is committed only as SOPS ciphertext, as described in `docs/secrets.md`:

```sh
VALUE="$(openssl rand -hex 32)"        # generated in the shell; never echoed or written to a file in the repo
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: realm-token\n  namespace: hermes\ntype: Opaque\nstringData:\n  token: %s\n' "$VALUE" \
  | sops --encrypt --filename-override deploy/secrets/realm-token.sops.yaml /dev/stdin \
  > deploy/secrets/realm-token.sops.yaml
unset VALUE
```

Then add `realm-token.sops.yaml` to `deploy/secrets/kustomization.yaml`, and copy the value into your password manager. Check that the committed file contains no plaintext: `make check`. Until the Secret exists, the realm starts and refuses every command with 403.

## The image

The image is built from `dsm-realm` and pinned by digest in `deploy/realm/realm.yaml` (`dsm-shai/realm:TAG@sha256:...`). It has no registry, so it is loaded into k3s. Use the script, not a plain `docker save | ctr images import`:

```sh
# from a checkout of dsm0014/dsm-realm, with its Dockerfile
docker build -t dsm-shai/realm:0.2.0 .
# then, from this repo
scripts/load-realm-image.sh 0.2.0
```

Why a script: a plain import registers only `docker.io/dsm-shai/realm:0.2.0`. The kubelet resolves the pinned reference `docker.io/dsm-shai/realm@sha256:...`, which containerd does not know, so the pod sits in ImagePullBackOff. The script saves the image, adds a second entry to the tar's `index.json` for the same manifest named `docker.io/dsm-shai/realm@<digest>` (`scripts/realm_image_tar.py`, tested in `deploy/realm/tests`), and imports it with `sudo /usr/local/bin/k3s ctr images import -`, the only import command the sudo rule allows. It then checks with `sudo /usr/local/bin/k3s ctr images ls` that both names exist, and prints the `image:` line to paste into `realm.yaml`. The digest is the manifest digest from `index.json`, the one containerd reports.

To roll out a new build, put the printed digest and tag in `deploy/realm/realm.yaml` and let Flux apply it. Keep the pin in the `TAG@sha256:...` form; an unpinned tag is not acceptable.

## Checks

- `make realm-status`: deployment, pods, executor heartbeat and the latest results.
- `make realm-logs`: the last lines from the realm server and the executor.
- `make realm-restart`: restart the realm server. The executor restarts with the Hermes pod.
- `make realm-test`: live smoke test. `GET /api/health` must answer 200, and a command without the token must answer 403.
