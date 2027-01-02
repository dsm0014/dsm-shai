# deploy/secrets

Every Secret of the cluster, encrypted with SOPS and age. Flux decrypts them in the cluster. This repository is public: **only files named `*.sops.yaml` with encrypted values belong here.**

What each file holds, and how to add, edit or rotate one: [`docs/secrets.md`](../../docs/secrets.md).
