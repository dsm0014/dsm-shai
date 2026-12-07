#!/usr/bin/env python3
# Every Python module in the hermes-swarm ConfigMap (deploy/hermes/kustomization.yaml) must be listed in the explicit key lists that mount it
# in the Hermes Deployment and in the repo-maintainer CronJob, because the maintainer imports repo_work and the engine modules it imports.
# A module missing from a mount list is an ImportError at runtime (found when skills.py was added). Prints `path: message` per problem and
# `OK swarm-mounts`, exit 0, when clean. Run from the repository root; no network.
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KUSTOMIZATION = "deploy/hermes/kustomization.yaml"
MOUNTS = ("deploy/hermes/hermes.yaml", "deploy/hermes/maintainer-cronjob.yaml")


def read(path):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError) as e:
        print("%s: unreadable: %s" % (path, e))
        sys.exit(1)


def main():
    text = read(KUSTOMIZATION)
    m = re.search(r"- name: hermes-swarm\n\s+files:\n((?:\s+- [^\n]+\n)+)", text)
    if not m:
        print("%s: no hermes-swarm configMapGenerator with a files list" % KUSTOMIZATION)
        return 1
    modules = [k for k in re.findall(r"- ([A-Za-z0-9_]+\.py)=", m.group(1))]
    if not modules:
        print("%s: hermes-swarm lists no .py files" % KUSTOMIZATION)
        return 1
    problems = []
    for path in MOUNTS:
        keys = set(re.findall(r"\{key: ([A-Za-z0-9_.-]+), path: ([A-Za-z0-9_./-]+)\}", read(path)))
        mounted = {k for k, p in keys if k == p}
        for mod in modules:
            if mod not in mounted:
                problems.append("%s: hermes-swarm module %s is not mounted (add {key: %s, path: %s})" % (path, mod, mod, mod))
    if problems:
        print("\n".join(problems))
        return 1
    print("OK swarm-mounts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
