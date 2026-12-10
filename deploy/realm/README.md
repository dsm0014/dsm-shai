# deploy/realm

The realm (spec 17) is the read-mostly view of the swarm and its command server, in namespace `hermes`. The app lives in `dsm0014/dsm-realm`. This directory deploys it. Its executor runs in the Hermes pod as the `realm-exec` container (see `deploy/hermes/realm-exec.patch.md`). Status: **planned**; the Flux stage (`clusters/dsm-shai/realm.yaml`) is not yet listed in `clusters/dsm-shai/kustomization.yaml`.

## What is deployed

- Deployment `realm`, Service `realm` (port 8080), ServiceAccount `realm` (no RBAC, no token automount).
- The Hermes data PVC `hermes-home`: read-only at `/opt/data`, and writable only at `/opt/realm-spool` (`subPath: realm`).
- Ingress: Gateway `realm` for `realm.localhost`, with an AuthorizationPolicy that admits only the Istio ingress gateway.
- ServiceMonitor `realm` (`/api/metrics`, 30 s) with AuthorizationPolicy `realm-metrics-from-prometheus` (Prometheus principal, port 8080).
- NetworkPolicy `realm-egress`: DNS, Prometheus on 9090 and the HBONE tunnel. Nothing else.

The realm server executes nothing. It writes command files to the spool and returns 202. The executor reads them, applies the allowlists and the fail-closed rules, and runs the same scripts as `make swarm-*`.

## Kill switch

Flux restores the replica count at its next reconcile (every 10 minutes), so suspend the stage first:

```sh
flux suspend kustomization realm
kubectl -n hermes scale deploy/realm --replicas=0
```

Undo with `kubectl -n hermes scale deploy/realm --replicas=1` and `flux resume kustomization realm`. To stop a swarm that is running, use `make swarm-stop`. To block new swarm starts, use `make hermes-pause`.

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

The image is built from `dsm-realm` and pinned by digest. It has no registry, so it is loaded into k3s, the same way as the Hermes image in `scripts/build-hermes-image.sh`. The tag and digest must match `deploy/realm/realm.yaml`.

```sh
# from a checkout of dsm0014/dsm-realm, with its Dockerfile
docker build -t dsm-shai/realm:0.1.0 .
docker save dsm-shai/realm:0.1.0 | sudo k3s ctr images import -
sudo k3s ctr images ls | grep dsm-shai/realm     # copy the sha256 digest from the DIGEST column
```

Put the 64-hex-digit digest in `deploy/realm/realm.yaml` in place of `REPLACE_WITH_BUILT_DIGEST`, and only then add the stage to `clusters/dsm-shai/kustomization.yaml`. The placeholder is deliberately not a valid digest, so the pod fails to start rather than running an unpinned image.

## Checks

- `make realm-status`: deployment, pods, executor heartbeat and the latest results.
- `make realm-logs`: the last lines from the realm server and the executor.
- `make realm-restart`: restart the realm server. The executor restarts with the Hermes pod.
- `make realm-test`: live smoke test. `GET /api/health` must answer 200, and a command without the token must answer 403.
