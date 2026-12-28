#!/usr/bin/env python3
"""Print the Actions runner version to build and warn about upstream drift."""

import argparse
import os
import re
import subprocess
import sys


DEFAULT_VERSION = '2.338.2'
UPSTREAM = 'https://github.com/actions/runner.git'
VERSION = re.compile(r'([0-9]{1,9})\.([0-9]{1,9})\.([0-9]{1,9})')


def version_number(value):
    match = VERSION.fullmatch(value)
    return tuple(map(int, match.groups())) if match else None


def latest_release():
    try:
        refs = subprocess.run(
            ['git', '-c', 'credential.helper=', 'ls-remote', '--tags', '--refs', UPSTREAM, 'v*'],
            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'},
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding='ascii',
            errors='replace',
            timeout=8,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None

    prefix = 'refs/tags/v'
    versions = []
    for line in refs.splitlines():
        _, _, ref = line.partition('\t')
        if ref.startswith(prefix):
            number = version_number(ref[len(prefix):])
            if number is not None:
                versions.append(number)
    return max(versions, default=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default=os.environ.get('ACTIONS_RUNNER_VERSION', ''))
    version = parser.parse_args().version.strip()
    if not version:
        version = DEFAULT_VERSION
        print(f'WARNING: no Actions runner version declared; using {version}', file=sys.stderr)

    pinned = version_number(version)
    if pinned is None:
        print('WARNING: Actions runner pin is not a release version; skipping the staleness check', file=sys.stderr)
    else:
        latest = latest_release()
        if latest is None:
            print('WARNING: could not read a stable Actions runner release from upstream tags', file=sys.stderr)
        elif pinned < latest:
            latest_version = '.'.join(map(str, latest))
            print(f'WARNING: Actions runner pin {version} is older than upstream {latest_version}', file=sys.stderr)

    print(version)


if __name__ == '__main__':
    main()
