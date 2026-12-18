# syntax=docker/dockerfile:1.7
ARG AI_REPO_RESOURCES_RUNNER_AGENT_BASE_IMAGE
FROM ${AI_REPO_RESOURCES_RUNNER_AGENT_BASE_IMAGE}

# Thin leaf for skill-validation jobs: the agent base already carries the three harnesses
# (Claude Code, Codex CLI, Grok CLI), so this layer installs no tool. It only probes them and
# declares the profile.
LABEL org.opencontainers.image.title="runner-resolver-skill-validation" \
      collab.runner.profile="resolver-skill-validation"

USER root
RUN claude --version \
    && codex --version \
    && grok --version
USER runner

# The image carries no Collab runtime. At job start the control plane mounts the host's verified
# runtime read-only, exports COLLAB_RUNTIME=<path>@sha256:<digest> and puts its bin first on PATH, so a
# Collab release rebuilds no image. The pack revision changes with every publication, so it is declared
# last, and the parent digest is never redeclared inside a stage: a pack change rebuilds nothing.
ENV ARCHIFY_UPDATE_CHECK_DISABLED=1
ARG AI_REPO_RESOURCES_BUNDLE_COMMIT
LABEL org.opencontainers.image.revision="${AI_REPO_RESOURCES_BUNDLE_COMMIT}"
USER runner
