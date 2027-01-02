# Realm executor in the Hermes pod (spec 17)

The executor (`/opt/jobs/realm/executor.py`) is the only component that acts on the commands of the realm. The swarm was removed (spec 28 step 2): the catalog holds no task, `plan` and `run` are refused, and a maintainer pass can still be started. It runs as a fourth container, `realm-exec`, in the Hermes pod. This patch is the only change to the Hermes pod. The realm server and its policies are in `deploy/realm/`.

## What changes

| Where | Change |
|---|---|
| `deploy/hermes/realm-exec-patch.yaml` (new) | Pod `shareProcessNamespace: true`; container `realm-exec` (same image as `hermes`, `python3 -I /opt/jobs/realm/executor.py`, read-only root filesystem, all capabilities dropped); volume `realm-exec-job` from the ConfigMap `hermes-realm-exec`. |
| `deploy/hermes/jobs/realm/executor.py` (new) | Copy of `realm/executor.py` from `dsm0014/dsm-realm`, at the reviewed commit named in the PR. |
| `deploy/hermes/kustomization.yaml` (edited) | One `configMapGenerator` entry and one top-level `patches:` entry. |

Nothing else changes. No new Secret is referenced: `realm-exec` reads the same four optional secret keys as the `hermes` container and never reads `realm-token`.

## Steps

1. Copy the executor into the repository. Use the same content as the reviewed `dsm-realm` commit and name that commit in the PR body:

   ```sh
   mkdir -p deploy/hermes/jobs/realm
   cp <checkout-of-dsm-realm>/realm/executor.py deploy/hermes/jobs/realm/executor.py
   ```

2. Add this entry to `configMapGenerator` in `deploy/hermes/kustomization.yaml`, next to the other generated ConfigMaps:

   ```yaml
     # Spec 17 realm executor: /opt/jobs/realm/executor.py, read-only. Tests stay out.
     - name: hermes-realm-exec
       files:
         - executor.py=jobs/realm/executor.py
   ```

3. Add a top-level `patches:` key to the same kustomization (there is none today):

   ```yaml
   patches:
     - path: realm-exec-patch.yaml
   ```

4. Render the result outside the repository and check it:

   ```sh
   kubectl kustomize deploy/hermes > /tmp/hermes-rendered.yaml
   grep -n 'name: realm-exec' /tmp/hermes-rendered.yaml
   ```

   The Deployment should list the containers `hermes`, `metrics` and `realm-exec`, and a volume `realm-exec-job` should point at the generated `hermes-realm-exec` ConfigMap (with its hash suffix).

5. Run `make check`. The generator line in step 2 names a file that must exist, so step 1 comes first.

## Rollout

- Flux applies the change. The Hermes Deployment uses the `Recreate` strategy, so Hermes stops for about a minute while the new pod starts. Discord and chat are down for that minute.
- Roll out when no maintainer pass is running: `make maint-status` should show `no manual pass running`.
- Verify:

  ```sh
  kubectl -n hermes get pod -l app.kubernetes.io/name=hermes -o jsonpath='{.items[0].spec.containers[*].name}'; echo
  kubectl -n hermes logs deploy/hermes -c realm-exec --tail=20
  kubectl -n hermes exec deploy/hermes -c realm-exec -- ls /opt/data/realm
  make maint-preflight
  ```

  The container list should read `hermes metrics realm-exec`. The `catalog.json` and `heartbeat.json` files should appear in `/opt/data/realm` within a few seconds.

## Rollback

Remove the `patches:` entry and the `configMapGenerator` entry, then let Flux apply the change. The spool under `/opt/data/realm` is kept. The realm server keeps answering, but its commands are no longer executed until the container returns.

## Risks and deliberate choices

- **Resource limits.** The requests are small (50m and 64Mi), as asked. The limits are not the tiny values suggested (200m and 128Mi): the executor starts a maintainer pass and the Claude CLI as child processes in its own container, so they count against its limit. The limits here are 2 CPU and 4Gi, the same order as the `hermes` container.
- **Shared process namespace.** `shareProcessNamespace: true` is set for the whole pod. Both containers can see and signal each other's processes, and both run as UID 10000. It was needed so the executor could detect swarm runs started from the `hermes` container (the `busy` check and `stop`), and is kept so that the pod does not change more than it must. Verify that `main-wrapper.sh` in the `hermes` container still handles signals and reaps children correctly, because it is no longer PID 1.
- **Environment parity by hand.** The `realm-exec` environment copies the `hermes` container's environment. When that environment changes, change this patch in the same pull request.
- **Executor must exist first.** The ConfigMap generator fails the build until `deploy/hermes/jobs/realm/executor.py` is in the repository.
