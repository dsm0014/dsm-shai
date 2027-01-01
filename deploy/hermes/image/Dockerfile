# Custom Hermes image (spec 12). Base is the pinned upstream Hermes image; add anything the pod needs here so nothing is
# downloaded at runtime. Build and load into k3s with scripts/build-hermes-image.sh. Bump HERMES_BASE and CLAUDE_CODE_VERSION together with hermes.yaml.
ARG HERMES_BASE=docker.io/nousresearch/hermes-agent:v0.23.1@sha256:276d44685c65c0cb2a25f190b63c65c8906f9dc76486fb1c05ae71b5826bda08

# Stage 1: fetch the Claude Code CLI with a full Node toolchain (build time only; the pod has no registry access).
FROM docker.io/library/node:22-bookworm-slim AS claude-cli
ARG CLAUDE_CODE_VERSION=latest
RUN npm install -g --prefix /opt/claude "@anthropic-ai/claude-code@${CLAUDE_CODE_VERSION}" \
 && /opt/claude/bin/claude --version

# Stage 2: the OpenViking memory plugin (spec 24), at the commit the Hermes marketplace pins for 3.0.2. Its Node bridge comes from
# npm at the exact version, checked against the integrity hash in openviking-bridge/package-lock.json; no install scripts run.
FROM docker.io/library/node:22-bookworm-slim AS openviking-plugin
ADD https://github.com/volcengine/OpenViking.git#69cfdc1d3f2d37791df9051e500a64a8beae72ee:examples/hermes-plugin /openviking
COPY openviking-bridge/package-lock.json /openviking/package-lock.json
WORKDIR /openviking
RUN grep -qx 'version: 3.0.2' plugin.yaml && npm ci --ignore-scripts --no-audit --no-fund && rm -rf tests node \
 && node --check node_modules/@openviking/hermes-plugin/run.mjs

# Stage 3: upstream Hermes plus the CLI. Runs as the same user (10000) as upstream.
FROM ${HERMES_BASE}
COPY --from=claude-cli /opt/claude /opt/claude
# seed-config copies this into HERMES_HOME/plugins on every start, so the image decides the version, not the volume.
COPY --from=openviking-plugin /openviking /opt/openviking-plugin
# Local fix (see patch_hermes.py); the build fails if upstream no longer matches or the repro case fails.
COPY patch_hermes.py check_patch.py /tmp/patch/
RUN cd /opt/hermes && .venv/bin/python /tmp/patch/patch_hermes.py \
 && HERMES_HOME=/tmp/patch/home PYTHONPATH=/opt/hermes PYTHONDONTWRITEBYTECODE=1 .venv/bin/python /tmp/patch/check_patch.py \
 && rm -rf /tmp/patch
ENV CLAUDE_BIN=/opt/claude/bin/claude \
    DISABLE_AUTOUPDATER=1
# Fail the build if the CLI cannot start with the base image's own runtime.
RUN /opt/claude/bin/claude --version
