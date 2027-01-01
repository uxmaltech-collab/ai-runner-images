"""runner-agent-base runs its harnesses on a checksum-pinned Node.js release, not on runner-base's apt nodejs."""
from __future__ import annotations

import re
from pathlib import Path

DOCKERFILE = (Path(__file__).resolve().parent / "Dockerfile").read_text(encoding="utf-8")


def _arg(name: str) -> str:
    match = re.search(rf"^ARG {name}=(\S+)$", DOCKERFILE, flags=re.MULTILINE)
    assert match, name
    return match.group(1)


def test_harnesses_run_on_a_checksum_pinned_node_release() -> None:
    version = tuple(int(part) for part in _arg("RUNNER_AGENT_NODE_VERSION").split("."))
    assert version[0] == 22 and version >= (22, 23, 4)  # CVE-2026-111497 is fixed from 22.23.4 on
    for name in ("RUNNER_AGENT_NODE_SHA256_AMD64", "RUNNER_AGENT_NODE_SHA256_ARM64"):
        assert re.fullmatch(r"[0-9a-f]{64}", _arg(name)), name
    verify = DOCKERFILE.index('echo "${node_sha}  /tmp/node.tar.xz" | sha256sum -c -')
    assert verify < DOCKERFILE.index('npm install --global "@anthropic-ai/claude-code@')
    assert 'test "$(command -v node)" = /usr/local/bin/node' in DOCKERFILE
