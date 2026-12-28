"""Exercise the runner release planner with real Git reads from a local repository."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


PLAN = Path(__file__).resolve().parents[1] / 'recipes/collab-runners/runner-base/plan-runner-release.py'
UPSTREAM = 'https://github.com/actions/runner.git'


@pytest.fixture
def upstream(tmp_path):
    repository = tmp_path / 'runner'
    subprocess.run(['git', 'init', '-q', str(repository)], check=True)
    subprocess.run(
        ['git', '-C', str(repository), '-c', 'user.name=Release Fixture',
         '-c', 'user.email=fixture@example.test', 'commit', '-q', '--allow-empty', '-m', 'release'],
        check=True,
    )
    for tag in ('v2.337.99', 'v2.338.2', 'v2.338.10', 'v3.1.0-preview', 'vbroken'):
        subprocess.run(['git', '-C', str(repository), 'tag', tag], check=True)
    return repository


def plan(repository, pin=None, *options):
    environment = {
        **os.environ,
        'GIT_CONFIG_GLOBAL': os.devnull,
        'GIT_CONFIG_NOSYSTEM': '1',
        'GIT_CONFIG_COUNT': '1',
        'GIT_CONFIG_KEY_0': f'url.{repository.as_uri()}.insteadOf',
        'GIT_CONFIG_VALUE_0': UPSTREAM,
    }
    if pin is None:
        environment.pop('ACTIONS_RUNNER_VERSION', None)
    else:
        environment['ACTIONS_RUNNER_VERSION'] = pin
    return subprocess.run(
        [sys.executable, str(PLAN), *options], env=environment, capture_output=True, text=True, timeout=15,
    )


def test_old_pin_warns_and_keeps_the_selected_version(upstream):
    result = plan(upstream, '2.338.2')
    assert result.returncode == 0, result.stderr
    assert result.stdout == '2.338.2\n'
    assert result.stderr == 'WARNING: Actions runner pin 2.338.2 is older than upstream 2.338.10\n'


def test_current_pin_is_silent_and_takes_precedence_over_the_environment(upstream):
    result = plan(upstream, '2.337.99', '--version', '2.338.10')
    assert result.returncode == 0, result.stderr
    assert result.stdout == '2.338.10\n'
    assert result.stderr == ''


def test_missing_pin_warns_and_uses_the_default(upstream):
    result = plan(upstream)
    assert result.returncode == 0, result.stderr
    assert result.stdout == '2.338.2\n'
    assert 'no Actions runner version declared; using 2.338.2' in result.stderr


def test_unreadable_upstream_warns_and_keeps_the_selected_version(tmp_path):
    result = plan(tmp_path / 'missing-repository', '2.338.2')
    assert result.returncode == 0, result.stderr
    assert result.stdout == '2.338.2\n'
    assert result.stderr == 'WARNING: could not read a stable Actions runner release from upstream tags\n'
