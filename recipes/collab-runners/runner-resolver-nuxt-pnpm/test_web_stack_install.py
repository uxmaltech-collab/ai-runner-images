"""runner-web-stack-install takes its registry bindings from declarations, keeps the user's npm settings, never stops on them."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent / 'scripts' / 'runner-web-stack-install.sh'
TOKEN = 'example-token-value-0123456789'

STUB = """#!/bin/sh
# Stand-in for corepack, pnpm, node and the Playwright commands: they only record what the helper hands pnpm.
case "$1" in --version) echo 1.0.0; exit 0;; esac
if [ "$(basename "$0")" = pnpm ] && [ "$1" = install ]; then
  printf '%s\n' "$@" > "$CAPTURE.args"
  if [ -n "${NPM_CONFIG_USERCONFIG:-}" ]; then cp "$NPM_CONFIG_USERCONFIG" "$CAPTURE"; else echo UNSET > "$CAPTURE"; fi
fi
exit 0
"""


@pytest.fixture
def job(tmp_path):
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    for name in ('corepack', 'pnpm', 'node', 'playwright-mcp', 'runner-web-playwright-mcp', 'runner-web-screenshot'):
        (bin_dir / name).write_text(STUB)
        (bin_dir / name).chmod(0o755)
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'package.json').write_text('{}')
    (project / 'pnpm-lock.yaml').write_text('lockfileVersion: 9\n')
    home = tmp_path / 'home'
    home.mkdir()
    (home / '.npmrc').write_text('unrelated-setting=kept\n')
    scratch = tmp_path / 'scratch'
    scratch.mkdir()

    def run(extra=None, *, registries_file=None, home_npmrc=True, package=None, node_version='22.24.0'):
        if package is not None:
            (project / 'package.json').write_text(package)
        version_file = tmp_path / 'node-version'
        if node_version is not None:
            version_file.write_text(node_version + '\n')
        if not home_npmrc:
            (home / '.npmrc').unlink()
        environment = {'PATH': f'{bin_dir}{os.pathsep}/usr/bin:/bin', 'HOME': str(home), 'TMPDIR': str(scratch),
                       'CAPTURE': str(tmp_path / 'captured'),
                       'RUNNER_WEB_STACK_REGISTRIES_FILE': str(registries_file or tmp_path / 'absent'),
                       'RUNNER_WEB_NODE_VERSION_FILE': str(version_file), **(extra or {})}
        result = subprocess.run(['bash', str(SCRIPT), '--project', str(project)], env=environment,
                                capture_output=True, text=True, cwd=tmp_path)
        captured = tmp_path / 'captured'
        return result, captured.read_text() if captured.exists() else None, scratch
    return run


def test_a_declared_binding_is_written_with_its_credential_and_the_user_settings_are_kept(job):
    result, config, scratch = job({'RUNNER_WEB_REGISTRIES': '@example-scope=packages.example.test=EXAMPLE_REGISTRY_TOKEN',
                                   'EXAMPLE_REGISTRY_TOKEN': TOKEN})
    assert result.returncode == 0, result.stderr
    assert 'unrelated-setting=kept' in config
    assert '@example-scope:registry=https://packages.example.test/' in config
    assert f'//packages.example.test/:_authToken={TOKEN}' in config
    assert TOKEN not in result.stdout + result.stderr
    assert 'WARNING' not in result.stderr
    assert list(scratch.iterdir()) == []  # the temporary config is gone


def test_an_empty_credential_variable_warns_by_name_and_the_install_goes_on(job):
    """A second organization's scope with its own variable: nothing of another organization's variable is needed."""
    result, config, _ = job({'RUNNER_WEB_REGISTRIES': '@second-scope=registry.second.example.test=SECOND_REGISTRY_TOKEN'})
    assert result.returncode == 0
    assert 'the credential variable SECOND_REGISTRY_TOKEN for @second-scope is empty' in result.stderr
    assert '@second-scope:registry=https://registry.second.example.test/' in config
    assert '_authToken' not in config and 'unrelated-setting=kept' in config


def test_two_bindings_each_use_their_own_variable(job):
    result, config, _ = job({'RUNNER_WEB_REGISTRIES': '@one=one.example.test=ONE_TOKEN @two=two.example.test:8443/npm=TWO_TOKEN @three=three.example.test',
                             'ONE_TOKEN': 'one-value', 'TWO_TOKEN': 'two-value'})
    assert result.returncode == 0 and result.stderr == ''
    assert '//one.example.test/:_authToken=one-value' in config
    assert '//two.example.test:8443/npm/:_authToken=two-value' in config
    assert '@three:registry=https://three.example.test/' in config and 'three.example.test/:_authToken' not in config
    assert 'one-value' not in result.stdout + result.stderr and 'two-value' not in result.stdout + result.stderr


def test_the_bindings_can_come_from_the_image_owned_file(job, tmp_path):
    listing = tmp_path / 'registries'
    listing.write_text('@example-scope=packages.example.test=EXAMPLE_REGISTRY_TOKEN\n')
    result, config, _ = job({'EXAMPLE_REGISTRY_TOKEN': TOKEN}, registries_file=listing)
    assert result.returncode == 0 and result.stderr == ''
    assert f'//packages.example.test/:_authToken={TOKEN}' in config


def test_with_no_declaration_the_jobs_own_npm_configuration_is_used_and_the_install_warns(job):
    result, config, scratch = job()
    assert result.returncode == 0
    assert config == 'UNSET\n'  # the helper replaced nothing
    assert 'no registry binding is declared' in result.stderr
    assert list(scratch.iterdir()) == []


def test_the_jobs_own_user_config_variable_is_kept_when_nothing_is_declared(job, tmp_path):
    own = tmp_path / 'own-npmrc'
    own.write_text('from-the-job=1\n')
    result, config, _ = job({'NPM_CONFIG_USERCONFIG': str(own)})
    assert result.returncode == 0 and config == 'from-the-job=1\n'


def test_a_malformed_entry_warns_and_its_siblings_are_used(job, tmp_path):
    (tmp_path / 'matched').write_text('')
    result, config, _ = job({'RUNNER_WEB_REGISTRIES': 'not-an-entry @Bad=host.example.test @ok=ok.example.test=OK_TOKEN @x=h.example.test=1BAD * @y=h.test=A=B',
                             'OK_TOKEN': 'ok-value'}, home_npmrc=False)
    assert result.returncode == 0
    assert result.stderr.count('ignored a registry entry') == 5
    assert '@ok:registry=https://ok.example.test/' in config and '_authToken=ok-value' in config
    assert 'unrelated' not in config


def test_the_file_the_planner_tool_writes_is_the_file_the_helper_reads(job, tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location('plan_inputs', Path(__file__).resolve().parents[1] / 'common' / 'plan-inputs.py')
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    listing = tmp_path / 'etc' / 'registries'
    written = tool.write_registries('@example-scope=packages.example.test=EXAMPLE_REGISTRY_TOKEN bad', listing)
    assert written['status'] == 'ok' and len(written['warnings']) == 1
    result, config, _ = job({'EXAMPLE_REGISTRY_TOKEN': TOKEN}, registries_file=listing)
    assert result.returncode == 0 and result.stderr == ''
    assert f'//packages.example.test/:_authToken={TOKEN}' in config and 'unrelated-setting=kept' in config


def test_the_script_carries_no_organization_scope_host_or_credential_variable():
    text = SCRIPT.read_text()
    for word in ('@uxmaltech', 'npm.pkg.github.com', 'STOREFRONT', 'enviaflores'):
        assert word not in text


def test_an_engines_floor_above_the_pinned_node_warns_once_names_the_repository_and_the_install_goes_on(job):
    result, config, _ = job({'RUNNER_WEB_REGISTRIES': '@example-scope=packages.example.test', 'GITHUB_REPOSITORY': 'example-owner/example-app'},
                            package='{"name": "example-app", "engines": {"node": ">=22.25.0"}}')
    assert result.returncode == 0 and config is not None  # pnpm install still ran
    warnings = [line for line in result.stderr.splitlines() if 'engines.node' in line]
    assert len(warnings) == 1 and 'WARNING' in warnings[0]
    assert 'example-owner/example-app' in warnings[0] and '22.25.0' in warnings[0] and '22.24.0' in warnings[0]


def test_the_floor_warning_falls_back_to_the_package_name_and_reads_caret_and_tilde_floors(job):
    for spec in ('^22.25.1', '~23.0', '23', '>=22.25 <25'):
        result, _, _ = job(package='{"name": "example-app", "engines": {"node": "%s"}}' % spec)
        assert result.returncode == 0
        assert result.stderr.count('example-app declares engines.node') == 1, (spec, result.stderr)


def test_a_floor_the_pin_meets_or_no_floor_or_an_unreadable_one_stays_silent(job):
    for package in ('{}', '{"engines": {"node": ">=22.22.3"}}', '{"engines": {"node": "22.24.0"}}',
                    '{"engines": {"node": ">=20"}}', '{"engines": {"node": "latest"}}', '{"engines": {"node": 22}}',
                    '{"engines": "x"}', '[1]', 'not json'):
        result, _, _ = job({'RUNNER_WEB_REGISTRIES': '@example-scope=packages.example.test'}, package=package)
        assert result.returncode == 0 and result.stderr == '', (package, result.stderr)


def test_an_engine_strict_checkout_whose_range_excludes_the_pin_still_installs(job, tmp_path):
    # engines.node '~22.22.0' accepted the old apt Node 22.22.1 but excludes the pinned 22.24.0; with engine-strict
    # set by the checkout, pnpm would refuse. The command line turns engine-strict off, so it only warns.
    project = tmp_path / 'project'
    (project / '.npmrc').write_text('engine-strict=true\n')
    (project / 'pnpm-workspace.yaml').write_text('engineStrict: true\n')
    result, config, _ = job(package='{"name": "example-app", "engineStrict": true, "engines": {"node": "~22.22.0"}}')
    assert result.returncode == 0 and config is not None
    arguments = (tmp_path / 'captured.args').read_text().splitlines()
    assert arguments[:2] == ['install', '--frozen-lockfile'] and '--config.engine-strict=false' in arguments


def test_without_the_version_file_the_floor_check_uses_the_node_on_path(job):
    result, _, _ = job(package='{"engines": {"node": ">=99.0.0"}}', node_version=None)
    assert result.returncode == 0 and result.stderr.count('engines.node') == 1
    assert 'pins Node.js 1.0.0' in result.stderr  # the stub on PATH answered 1.0.0


def test_the_node_pin_is_declared_once_with_both_digests_and_nothing_installs_node_from_apt_in_the_leaf():
    text = (Path(__file__).resolve().parent / 'Dockerfile').read_text()
    assert text.count('ARG AI_REPO_RESOURCES_NODE_VERSION=') == 1
    for arch in ('AMD64', 'ARM64'):
        assert f'ARG AI_REPO_RESOURCES_NODE_SHA256_{arch}=' in text
    assert 'sha256sum -c' in text and 'nodejs.org/dist/v${AI_REPO_RESOURCES_NODE_VERSION}/' in text
    code = [line for line in text.splitlines() if not line.lstrip().startswith('#')]
    assert not [line for line in code if 'nodejs' in line.replace('nodejs.org', '') or 'apt-get install' in line and 'node' in line]
