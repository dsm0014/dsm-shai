# Hermes 1.1.3 for the hermes-next deployment (spec 26): the pinned upstream image plus two small local patches. No Claude Code CLI here:
# hermes-next has no Anthropic token and no route to Anthropic. Build and load with scripts/build-hermes-next-image.sh.
# The digest is the multi-arch index published for the tag v1.1.3. Bump it together with the tag in hermes-next.yaml.
ARG HERMES_BASE=docker.io/nousresearch/hermes-agent:v1.1.3@sha256:321d1f195d57d4662b7a3677216017ee38ca0fd461e5a01ac2ccb5cac0545527
FROM ${HERMES_BASE}
# The build fails if upstream no longer matches, or if a case that the patches fix is broken.
COPY patch_hermes.py check_patch.py /tmp/patch/
RUN cd /opt/hermes && .venv/bin/python /tmp/patch/patch_hermes.py \
 && HERMES_HOME=/tmp/patch/home PYTHONPATH=/opt/hermes PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /tmp/patch/check_patch.py \
 && rm -rf /tmp/patch
