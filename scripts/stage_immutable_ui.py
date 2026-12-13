#!/usr/bin/env python3
"""Stage exactly one immutable frontend release without controlling the web or broker.

Intended for systems with an older pinned presentation manager. The existing
manager may keep rejecting the release or may not have staged it at all; this
prepares immutable assets in its separate workspace, never replacing its
published symlink or its shared npm build directory. The one-shot publisher
must independently verify the release before making it live.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.runtime' / 'stack'
RELEASES = STATE / 'releases'
SHA_RE = re.compile(r'^[a-f0-9]{40}$')
MIN_FREE = 2 * 1024**3


def fail(reason: str) -> None:
    raise SystemExit(f'BLOCKED: isolated frontend staging: {reason}')


def require_space() -> None:
    if shutil.disk_usage(STATE).free < MIN_FREE:
        fail('less than 2 GiB free; existing UI and backend unchanged')


def build_valid(path: Path, sha: str) -> bool:
    if path.is_symlink() or not path.is_dir() or (path / 'index.html').is_symlink() or not (path / 'index.html').is_file():
        return False
    for name, field in [('sterling-build.json', 'sha'), ('sterling-changelog.json', 'buildSha')]:
        file = path / name
        if file.is_symlink() or not file.is_file():
            return False
        try:
            content = json.loads(file.read_text(encoding='utf8'))
        except (OSError, ValueError, TypeError):
            return False
        if not isinstance(content, dict) or content.get(field) != sha:
            return False
    return True


def archive_checkout(sha: str, stage: Path) -> None:
    process = subprocess.Popen(['git', '-C', str(ROOT), 'archive', '--format=tar', sha, 'frontend'],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        assert process.stdout is not None
        with tarfile.open(fileobj=process.stdout, mode='r|') as archive:
            for member in archive:
                path = Path(member.name)
                if (path.is_absolute() or '..' in path.parts or not path.parts
                        or path.parts[0] != 'frontend'
                        or not (member.isfile() or member.isdir())):
                    fail('untrusted path/type in committed frontend archive')
                dest = (stage / path).resolve()
                if not dest.is_relative_to(stage.resolve()):
                    fail('frontend archive path escapes isolated staging')
                archive.extract(member, path=stage, filter='data')
    except BaseException:
        process.kill()
        process.wait()
        raise
    if process.wait(timeout=45) != 0 or not (stage / 'frontend/package-lock.json').is_file():
        fail('could not extract committed frontend package lock')


def run_build(frontend: Path, sha: str) -> None:
    # Do not propagate broker tokens, DB keys, or secrets to npm lifecycle scripts.
    env = {key: value for key, value in os.environ.items() if key in {
        'HOME', 'PATH', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'TERM', 'TMPDIR',
        'XDG_CACHE_HOME', 'npm_config_cache', 'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY'
    }}
    env.update(STERLING_BUILD_SHA=sha, VITE_API_BASE_URL='')
    log = STATE / 'isolated-stage-build.log'
    fd = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as out:
        out.write(f'\n=== Isolated build {sha} ===\n')
        out.flush()
        for command, timeout in ((['npm', 'ci', '--no-audit', '--no-fund'], 600),
                                 (['npm', 'run', 'build'], 360)):
            require_space()
            print('Isolated frontend stage:', ' '.join(command), flush=True)
            try:
                result = subprocess.run(command, cwd=frontend, env=env, stdout=out,
                                        stderr=subprocess.STDOUT, timeout=timeout, check=False)
            except (OSError, subprocess.TimeoutExpired) as error:
                fail(f'{command[1]} did not complete ({type(error).__name__}); see {log}')
            if result.returncode != 0:
                fail(f'{command[1]} exited {result.returncode}; see {log}')
        require_space()


def stage(sha: str, refname: str = 'origin/main') -> None:
    if not SHA_RE.fullmatch(sha):
        fail('invalid commit SHA')
    # A verified remote release ref may pin an older, backend-compatible
    # presentation without deploying newer backend Python code from main.
    if refname != 'origin/main':
        prefix='refs/remotes/origin/release/'
        if not refname.startswith(prefix) or not all(
                part and part not in {'.', '..'} for part in refname.split('/')):
            fail('unsupported immutable presentation release ref')
    try:
        ref = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--verify', f'{refname}^{{commit}}'],
                             check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        fail('could not resolve the approved presentation ref')
    if sha != ref:
        fail('approved presentation ref moved or mismatched requested SHA')
    import importlib.util
    spec=importlib.util.spec_from_file_location('_sterling_card_build_env', ROOT/'scripts/sterling_card_build_env.py')
    if spec is None or spec.loader is None:
        fail('card environment helper unavailable')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.configure(ROOT)
    if STATE.is_symlink() or RELEASES.is_symlink():
        fail('runtime staging directories may not be symlinks')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    RELEASES.mkdir(parents=True, exist_ok=True, mode=0o700)
    existing = RELEASES / sha
    if existing.exists() or existing.is_symlink():
        if build_valid(existing, sha):
            print(f'Immutable UI already staged: {sha}', flush=True)
            return
        fail('an incomplete or untrusted release directory already exists; not overwriting')
    require_space()
    umask = os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix=f'.isolated-build-{sha[:12]}-', dir=STATE) as scratch:
            temp = Path(scratch)
            print(f'Extracting committed frontend: {sha}', flush=True)
            archive_checkout(sha, temp)
            run_build(temp / 'frontend', sha)
            build = temp / 'frontend/dist'
            if not build_valid(build, sha):
                fail('output identity is incomplete or differs from requested SHA')
            destination = temp / 'verified-release'
            shutil.copytree(build, destination, symlinks=False)
            if not build_valid(destination, sha):
                fail('copied release identity verification failed')
            # Retain old hashed assets needed by browser tabs that were already open.
            pointer = STATE / 'published'
            if pointer.is_symlink():
                prior = pointer.resolve()
                if prior.parent == RELEASES.resolve() and prior.is_dir():
                    original = prior / 'assets'
                    fresh = destination / 'assets'
                    if original.is_dir() and not original.is_symlink():
                        fresh.mkdir(exist_ok=True)
                        for file in original.iterdir():
                            if file.is_file() and not file.is_symlink() and not (fresh / file.name).exists():
                                try:
                                    os.link(file, fresh / file.name)
                                except OSError:
                                    shutil.copy2(file, fresh / file.name)
            require_space()
            if existing.exists() or existing.is_symlink():
                if build_valid(existing, sha):
                    print('Release was staged concurrently by existing supervisor.', flush=True)
                    return
                fail('target release changed during staging; refusing replacement')
            destination.rename(existing)
            print(f'STAGED: {sha}; no service or published pointer changed', flush=True)
    finally:
        os.umask(umask)


if __name__ == '__main__':
    if len(sys.argv) not in {2,3}:
        fail('usage: scripts/stage_immutable_ui.py <40-character-SHA> [verified-release-ref]')
    stage(sys.argv[1], sys.argv[2] if len(sys.argv)==3 else 'origin/main')
