# syntax=docker/dockerfile:1.7
ARG AI_REPO_RESOURCES_RUNNER_AGENT_BASE_IMAGE
FROM ${AI_REPO_RESOURCES_RUNNER_AGENT_BASE_IMAGE}

ARG AI_REPO_RESOURCES_PLAYWRIGHT_VERSION=1.61.1
ARG AI_REPO_RESOURCES_PLAYWRIGHT_MCP_VERSION=0.0.76
ARG AI_REPO_RESOURCES_COREPACK_VERSION=0.35.0
ARG AI_REPO_RESOURCES_PNPM_VERSION=11.17.0
# The one Node.js pin of this stack: the newest 22.x LTS release, from the official
# https://nodejs.org/dist/v22.24.0/SHASUMS256.txt (linux-x64 and linux-arm64 tar.xz).
# The archive is verified against its digest and a mismatch stops the build.
ARG AI_REPO_RESOURCES_NODE_VERSION=22.24.0
ARG AI_REPO_RESOURCES_NODE_SHA256_AMD64=d97f6cf3dcda8aac8401ffc168b0e6b6debb387a10816752e40e4bc88de33fa2
ARG AI_REPO_RESOURCES_NODE_SHA256_ARM64=2c80687029b236cb3db838be270e061391b6cee0bf32ac9aa303a3f15c405152
ARG TARGETARCH
LABEL org.opencontainers.image.title="runner-resolver-nuxt-pnpm" \
      collab.runner.profile="resolver-nuxt-pnpm" \
      collab.runner.stack="nuxt-pnpm"

# Stack runtime for a web application repository: pnpm through
# Corepack, so the checkout's `packageManager` pin is honored. The toolchain is baked here; the
# checkout's own pnpm-lock.yaml is installed at job time by
# runner-web-stack-install (corepack enable, corepack prepare --activate,
# pnpm install --frozen-lockfile) - never `npm ci`, never package-lock.json. No
# stack image is built from the target repository and nothing is read from the
# predecessor pack. COREPACK_HOME is shared and world-writable so the
# unprivileged runner can activate the pinned package manager offline.
# Keep the stack's Playwright pin separate from the agent base's shared
# @playwright/test runtime and binary. Both package trees remain available.
ENV AI_REPO_RESOURCES_WEB_TOOLS_PREFIX=/opt/runner-web-tools \
    PATH=/opt/runner-web-tools/bin:${PATH} \
    PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright \
    COREPACK_HOME=/opt/corepack \
    COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    COREPACK_ENABLE_AUTO_PIN=0 \
    RUNNER_WEB_STACK_PROBE=/opt/runner-web-stack-probe

USER root
# Node.js comes from the pin above, never from apt. runner-agent-base already installs its own
# pinned release in /usr/local and purges the apt nodejs and npm of runner-base; this layer puts
# the stack's pinned release in /usr/local (the release's LICENSE in share/doc/node), whose bin
# directory precedes /usr/bin on PATH, so every later step and every job runs the pinned
# node, npm, npx and the Corepack it bundles. The version is written where
# runner-web-stack-install reads it for its engines floor check.
RUN set -eux; \
    case "${TARGETARCH:-$(dpkg --print-architecture)}" in \
      amd64) node_arch=x64; node_sha="${AI_REPO_RESOURCES_NODE_SHA256_AMD64}" ;; \
      arm64) node_arch=arm64; node_sha="${AI_REPO_RESOURCES_NODE_SHA256_ARM64}" ;; \
      *) echo "unsupported Node.js architecture" >&2; exit 1 ;; \
    esac; \
    curl -fsSL \
      "https://nodejs.org/dist/v${AI_REPO_RESOURCES_NODE_VERSION}/node-v${AI_REPO_RESOURCES_NODE_VERSION}-linux-${node_arch}.tar.xz" \
      -o /tmp/node.tar.xz; \
    echo "${node_sha}  /tmp/node.tar.xz" | sha256sum -c -; \
    node_root="node-v${AI_REPO_RESOURCES_NODE_VERSION}-linux-${node_arch}"; \
    tar -xJf /tmp/node.tar.xz -C /usr/local --strip-components=1 --no-same-owner --anchored \
      --exclude="${node_root}/CHANGELOG.md" --exclude="${node_root}/README.md" --exclude="${node_root}/LICENSE"; \
    install -d -m 0755 /usr/local/share/doc/node; \
    tar -xJf /tmp/node.tar.xz -C /usr/local/share/doc/node --strip-components=1 --no-same-owner "${node_root}/LICENSE"; \
    rm -f /tmp/node.tar.xz; \
    test "$(command -v node)" = /usr/local/bin/node; \
    test "$(node --version)" = "v${AI_REPO_RESOURCES_NODE_VERSION}"; \
    test "$(command -v npm)" = /usr/local/bin/npm; \
    npm --version; \
    install -d -m 0755 /etc/runner-web-stack; \
    printf '%s\n' "${AI_REPO_RESOURCES_NODE_VERSION}" > /etc/runner-web-stack/node-version
COPY recipes/collab-runners/runner-resolver-nuxt-pnpm/scripts/runner-web-stack-install.sh /usr/local/bin/runner-web-stack-install
COPY recipes/collab-runners/runner-resolver-nuxt-pnpm/scripts/runner-web-stack-probe.sh /usr/local/bin/runner-web-stack-probe
COPY recipes/collab-runners/runner-resolver-nuxt-pnpm/scripts/runner-web-playwright-mcp.sh /usr/local/bin/runner-web-playwright-mcp
COPY recipes/collab-runners/runner-resolver-nuxt-pnpm/scripts/runner-web-screenshot.sh /usr/local/bin/runner-web-screenshot
COPY --chown=runner:runner recipes/collab-runners/runner-resolver-nuxt-pnpm/stack-probe /opt/runner-web-stack-probe
RUN chmod 0755 \
      /usr/local/bin/runner-web-stack-install \
      /usr/local/bin/runner-web-stack-probe \
      /usr/local/bin/runner-web-playwright-mcp \
      /usr/local/bin/runner-web-screenshot \
    && apt-get update \
    && apt-get install -y --no-install-recommends redis-server redis-tools rsync zip \
    && rm -rf /var/lib/apt/lists/* \
    && npm install --global \
      "corepack@${AI_REPO_RESOURCES_COREPACK_VERSION}" \
      "@playwright/mcp@${AI_REPO_RESOURCES_PLAYWRIGHT_MCP_VERSION}" \
    && npm install --global --prefix "${AI_REPO_RESOURCES_WEB_TOOLS_PREFIX}" \
      "playwright@${AI_REPO_RESOURCES_PLAYWRIGHT_VERSION}" \
    && corepack enable --install-directory /usr/local/bin \
    && corepack prepare "pnpm@${AI_REPO_RESOURCES_PNPM_VERSION}" --activate \
    && playwright install --with-deps chromium firefox webkit \
    && mcp_playwright="$(node -p "require('node:path').dirname(require.resolve('playwright/package.json', { paths: ['$(npm root -g)/@playwright/mcp'] }))")" \
    && node "${mcp_playwright}/cli.js" install chromium \
    && chmod -R a+rwX "${PLAYWRIGHT_BROWSERS_PATH}" "${COREPACK_HOME}" \
    && npm cache clean --force \
    && codex --version \
    && test "$(node --version)" = "v${AI_REPO_RESOURCES_NODE_VERSION}" \
    && corepack --version | grep -Fx "${AI_REPO_RESOURCES_COREPACK_VERSION}" \
    && pnpm --version | grep -Fx "${AI_REPO_RESOURCES_PNPM_VERSION}" \
    && playwright --version | grep -Fx "Version ${AI_REPO_RESOURCES_PLAYWRIGHT_VERSION}" \
    && playwright-mcp --version \
    && redis-server --version

# Plan-time inputs, read by the planner from the organization canon (see
# common/plan-inputs.py): the former helper paths a consumer still declares, as ALIAS=TARGET
# pairs, and the package registries the install needs, as SCOPE=HOST[=CREDENTIAL_VARIABLE_NAME]
# entries (the variable's name, never a value). Without them only the neutral helper names
# are installed and the install uses the job's own npm configuration, with a warning. They
# are declared after the toolchain layer so that a change of the canon rebuilds only the
# layers below it.
ARG RUNNER_HELPER_ALIASES=
ARG RUNNER_WEB_REGISTRIES=
COPY recipes/collab-runners/common/plan-inputs.py /opt/runner-plan-inputs/plan-inputs.py
RUN python3 /opt/runner-plan-inputs/plan-inputs.py aliases \
    && python3 /opt/runner-plan-inputs/plan-inputs.py registries \
    && chmod -R a+rX /opt/runner-plan-inputs
USER runner
# Prove the job-time install contract as the unprivileged runner: the bundled
# probe project installs from its pnpm-lock.yaml with --frozen-lockfile and
# exposes project Playwright plus the MCP; the same proof is then repeated
# offline, which is what the publisher's in-image probe re-runs.
RUN HOME=/home/runner runner-web-stack-install --project "${RUNNER_WEB_STACK_PROBE}" \
    && HOME=/home/runner runner-web-stack-probe

# The image carries no Collab runtime. At job start the control plane mounts the host's verified
# runtime read-only, exports COLLAB_RUNTIME=<path>@sha256:<digest> and puts its bin first on PATH, so a
# Collab release rebuilds no image. The pack revision changes with every publication, so it is declared
# last, and the parent digest is never redeclared inside a stage: a pack change rebuilds nothing.
ENV ARCHIFY_UPDATE_CHECK_DISABLED=1
ARG AI_REPO_RESOURCES_BUNDLE_COMMIT
LABEL org.opencontainers.image.revision="${AI_REPO_RESOURCES_BUNDLE_COMMIT}"
USER runner
