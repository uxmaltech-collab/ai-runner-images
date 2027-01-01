"""runner-agent-base runs its harnesses on a checksum-pinned Node.js release, not on runner-base's apt nodejs."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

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


def test_the_node_extraction_keeps_every_upstream_notice(tmp_path) -> None:
    """Replays the Dockerfile's own extraction commands (uncompressed) on a small archive shaped like the release."""
    tar = shutil.which("tar")
    if not tar or "GNU tar" not in subprocess.run([tar, "--version"], capture_output=True, text=True).stdout:
        pytest.skip("GNU tar is not available")
    block = next(line for line in DOCKERFILE.replace("\\\n", " ").splitlines() if "tar -xJf /tmp/node.tar.xz" in line)
    steps = [step.strip() for step in block.split(";")
             if step.strip().startswith(("node_root=", "tar -xJf", "install -d"))]
    top = "node-v22.24.0-linux-x64"
    source = tmp_path / "source"
    for name in ("LICENSE", "README.md", "CHANGELOG.md", "bin/node", "share/doc/node/gdbinit",
                 "lib/node_modules/npm/LICENSE", "lib/node_modules/npm/node_modules/abbrev/LICENSE"):
        (source / top / name).parent.mkdir(parents=True, exist_ok=True)
        (source / top / name).write_text(name)
    archive, prefix = tmp_path / "node.tar", tmp_path / "usr-local"
    subprocess.run([tar, "-cf", str(archive), "-C", str(source), top], check=True)
    prefix.mkdir()
    script = "\n".join(steps).replace("tar -xJf /tmp/node.tar.xz", f"tar -xf {archive}").replace("/usr/local", str(prefix))
    subprocess.run(["sh", "-eu", "-c", script], check=True,
                   env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "RUNNER_AGENT_NODE_VERSION": "22.24.0",
                        "node_arch": "x64"})
    assert (prefix / "bin/node").is_file()
    assert (prefix / "share/doc/node/LICENSE").read_text() == "LICENSE"
    assert (prefix / "lib/node_modules/npm/LICENSE").is_file()
    assert (prefix / "lib/node_modules/npm/node_modules/abbrev/LICENSE").is_file()
    assert not any((prefix / name).exists() for name in ("LICENSE", "README.md", "CHANGELOG.md"))
    assert "apt-get purge -y --auto-remove nodejs npm" in DOCKERFILE
    # The purge auto-removes what nodejs and npm pulled in; jobs still link OpenSSL.
    assert 0 <= DOCKERFILE.find("apt-mark manual libssl-dev;") < DOCKERFILE.find("apt-get purge -y --auto-remove")
