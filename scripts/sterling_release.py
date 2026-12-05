#!/usr/bin/env python3
"""Sterling release v2: one operator action; immutable frontend; fail-closed backend.

Commands:
  plan    Fetch Git ref and compare source/runtime; no service or publication changes.
  deploy  Stage if necessary, select a publisher ref and verify local + public identity.
  status  Show observed state; no publication side effects.
  verify  Recheck an already published exact SHA; no restart or rebuild.

This runs on the self-hosted Ubuntu operator computer, never inside an API
request, browser, GitHub CI runner or the broker execution engine.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.release_checkpoint import record, web_release_lock
from scripts.operator_progress import OperationProgress
STATE = ROOT / ".runtime/stack"
ENV = ROOT / "backend/.env"
EXPECTED_HOST = "https://www.sterlinghq.me"
SHA = re.compile(r"^[a-f0-9]{40}$")
RELEASE_REF = re.compile(r"^refs/remotes/origin/release/[A-Za-z0-9][A-Za-z0-9._/-]{0,150}$")
CONTRACTS = (
    "scripts/serve_frontend.mjs",
    "frontend/vite.config.ts",
    "frontend/buildBackendFingerprint.ts",
    "frontend/src/utils/api.ts",
    "frontend/src/appearance/preferences.ts",
)
# Mirror only the exact known nonruntime-test exemptions in the pinned web
# supervisor. Arbitrary backend/tests files are NOT automatically exempt.
NONRUNTIME_TESTS = frozenset({
    "backend/tests/e2e_live/machine.py",
    "backend/tests/test_backend_ui_skew.py",
    "backend/tests/test_pull_request_report.py",
    "backend/tests/unit/simulation/test_tenancy_api.py",
    "backend/tests/unit/test_route_auth_coverage.py",
    "backend/tests/unit/test_snapback_ops_scheduler.py",
    "backend/tests/test_telegram_login_upgrade.py",
})


class Blocked(RuntimeError):
    pass


class PublicOriginPending(Blocked):
    """A known tunnel mode has not yet reported an origin; not a trust failure."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise Blocked(reason)


def shell(*argv: str, timeout: int = 20, check: bool = True) -> str:
    name = Path(argv[0]).name
    try:
        p = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                                "GIT_OPTIONAL_LOCKS": "0"},
                           timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise Blocked(f"{name}: deadline exceeded ({timeout}s); inspect active process before retrying") from None
    if check and p.returncode:
        raise Blocked(f"{name}: command failed (exit {p.returncode})")
    return p.stdout.strip()


def git(*args: str, check: bool = True) -> str:
    return shell("git", *args, check=check)


def ref_allowed(ref: str) -> bool:
    if ref == "origin/main":
        return True
    return bool(RELEASE_REF.fullmatch(ref) and all(
        x not in ("", ".", "..") for x in ref.split("/")))


def approved_origin(state: dict) -> str:
    """Use only the supervisor-observed Cloudflare origin; no arbitrary URLs."""
    raw = state.get("cloudflare_url")
    if raw in (None, "") and state.get("mode") in ("named", "quick"):
        raise PublicOriginPending("PUBLIC_ORIGIN_PENDING: tunnel has not reported its origin")
    if not isinstance(raw, str):
        raise Blocked("Public origin missing from running supervisor")
    try:
        url = urlsplit(raw)
        hostname = (url.hostname or "").lower()
        named = hostname == "www.sterlinghq.me" and state.get("mode") == "named"
        quick = bool(re.fullmatch(r"[a-z0-9-]+\.trycloudflare\.com", hostname)) and state.get("mode") == "quick"
        require(url.scheme == "https" and (named or quick) and
                url.path in ("", "/") and not url.query and not url.fragment
                and not url.username and not url.password and url.port is None,
                "Untrusted Cloudflare origin or tunnel mode")
        return "https://" + hostname
    except ValueError:
        raise Blocked("Invalid Cloudflare origin") from None


def status() -> dict:
    value = json.loads(shell("./sterling.sh", "status", timeout=12))
    require(isinstance(value, dict), "Runtime status invalid")
    return value


def status_with_origin(attempts: int = 3) -> tuple[dict, str]:
    """Bounded retry for origin discovery only; never retry an untrusted URL."""
    for attempt in range(attempts):
        state = status()
        try:
            return state, approved_origin(state)
        except PublicOriginPending:
            if attempt + 1 == attempts:
                raise
            print(f"PUBLIC_ORIGIN_PENDING: observation {attempt + 1}/{attempts}; "
                  "local release unchanged", flush=True)
            time.sleep(3)
    raise Blocked("Public origin observation unavailable")


def backend_identity() -> str:
    request = urllib.request.Request(
        "http://127.0.0.1:8000/api/v1/health/live",
        headers={"Accept": "application/json", "User-Agent": "Sterling-Release-V2/1"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=6) as response:
        raw = json.load(response)
    value = raw.get("backend_sha") if isinstance(raw, dict) else None
    require(isinstance(raw, dict) and raw.get("alive") is True
            and isinstance(value, str) and bool(SHA.fullmatch(value)),
            "Cannot verify healthy exact running backend identity")
    return value


def service_pid(name: str) -> int:
    require(shell("systemctl", "--user", "show", name,
                  "-p", "ActiveState", "--value") == "active", name + " inactive")
    value = shell("systemctl", "--user", "show", name, "-p", "MainPID", "--value")
    require(value.isdigit() and int(value) > 1, name + " PID unavailable")
    return int(value)


def target_commit(ref: str, update: bool) -> str:
    require(ref_allowed(ref), "Only origin/main or origin/release/* is allowed")
    if update:
        branch = "main" if ref == "origin/main" else ref[len("refs/remotes/origin/"):]
        shell("git", "fetch", "--no-tags", "origin",
              f"refs/heads/{branch}:refs/remotes/origin/{branch}", timeout=60)
    sha = git("rev-parse", "--verify", f"{ref}^{{commit}}")
    require(bool(SHA.fullmatch(sha)), "Target commit invalid")
    return sha


def preflight(ref: str, expected: str | None, update: bool) -> dict:
    require(ENV.is_file() and not ENV.is_symlink(),
            "Existing backend environment missing or symlinked")
    require(STATE.is_dir() and not STATE.is_symlink(),
            "Running release state unavailable")
    backend_pid = service_pid("sterling-backend.service")
    service_pid("sterling-web.service")
    s, origin = status_with_origin()
    require(s.get("manager_running") is True and
            s.get("gateway_running") is True and s.get("backend_ready") is True and
            s.get("backend_process_verified") is True,
            "Verified backend / presentation supervisor required")
    require(s.get("manager_script_kind") in ("pinned", "canonical") and
            ref_allowed(str(s.get("release_ref") or "")),
            "Unrecognized publisher process or configured release ref")
    backend = backend_identity()
    require(s.get("backend_runtime_sha") == backend,
            f"Fresh status/live backend identities disagree: status={s.get('backend_runtime_sha') or 'UNKNOWN'} live={backend}")
    listeners = s.get("backend_listener_pids")
    require(isinstance(listeners, list) and len(listeners) == 1 and
            type(listeners[0]) is int and listeners[0] > 1,
            "Active backend listener process identity unavailable")
    target = target_commit(ref, update)
    if expected:
        require(bool(SHA.fullmatch(expected)) and expected == target,
                "Selected ref moved; expected SHA mismatch")
    # The pinned publisher recognizes only these explicit test-only paths;
    # any unknown backend source, dependencies or configuration stays blocked.
    changed_backend = git("diff", "--name-only", "--no-renames", backend,
                          target, "--", "backend").splitlines()
    unsafe_backend = [path for path in changed_backend if path not in NONRUNTIME_TESTS]
    require(not unsafe_backend,
            "BACKEND_CHANGE: separate backend rollout required: " +
            ", ".join(unsafe_backend[:3]))
    for path in CONTRACTS:
        require(git("rev-parse", f"{backend}:{path}") ==
                git("rev-parse", f"{target}:{path}"),
                "GATEWAY_OR_API_CONTRACT_CHANGE: " + path)
    current = STATE / "published"
    require(current.is_symlink(), "Missing immutable published release pointer")
    resolved = current.resolve(strict=True)
    require(resolved.parent == (STATE / "releases").resolve() and
            bool(SHA.fullmatch(resolved.name)),
            "Current release symlink outside immutable release directory")
    previous = resolved.name
    # A compatible release branch may diverge from origin/main, but an actual
    # downgrade relative to the currently serving frontend is never automatic.
    ancestor = subprocess.run(
        ["git", "merge-base", "--is-ancestor", previous, target],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=15, check=False,
    ).returncode == 0
    require(target == previous or ancestor,
            "DIVERGENT_RELEASE: select a descendant; never force-rewind")
    require(s.get("release_commit") == previous,
            "Status disagrees with current immutable published pointer")
    return {"target": target, "backend": backend, "backend_pid": backend_pid,
            "backend_listener_pids": listeners, "previous": previous,
            "ref": ref, "origin": origin, "manager_ref": s.get("release_ref")}


def staged_valid(sha: str) -> bool:
    release = STATE / "releases" / sha
    if release.is_symlink() or (release / "index.html").is_symlink() or not (release / "index.html").is_file():
        return False
    try:
        if any((release / name).is_symlink() for name in ("sterling-build.json", "sterling-changelog.json")):
            return False
        return (
            json.loads((release / "sterling-build.json").read_text()).get("sha") == sha
            and json.loads((release / "sterling-changelog.json").read_text()).get("buildSha") == sha
        )
    except (ValueError, OSError, TypeError):
        return False


def stage(sha: str, ref: str) -> None:
    if staged_valid(sha):
        print("Build: already staged and identity-verified")
        return
    require(shutil.disk_usage(STATE).free >= 2 * 1024 ** 3,
            "DISK_RESERVE: need 2 GiB free before npm build")
    # Stager reads git archive from immutable ref, creates a private temporary
    # source checkout and verifies two embedded SHA records.
    print("Staging and validating immutable frontend", sha[:12], flush=True)
    # Never execute a dirty or outdated working-tree stager. Read the
    # immutable helper blob from the already fetched main source.
    blob = git("rev-parse", "origin/main:scripts/stage_immutable_ui.py")
    require(bool(SHA.fullmatch(blob)), "Trusted staging helper missing")
    p = subprocess.run(
        ["git", "show", "origin/main:scripts/stage_immutable_ui.py"],
        cwd=ROOT, capture_output=True, timeout=20, check=False,
    )
    require(p.returncode == 0 and p.stdout, "Cannot load immutable stager")
    fd, filename = tempfile.mkstemp(prefix=".release-stage-", suffix=".py", dir=ROOT/"scripts")
    script = Path(filename)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(p.stdout)
        require(git("hash-object", str(script)) == blob,
                "Staging helper blob failed identity verification")
        # Stream the stager's own diagnostics rather than discarding stderr.
        # Archive/path/space failures can occur before the npm log even exists.
        try:
            with OperationProgress("web-stage", enabled=True).running() as progress:
                progress.phase("building immutable frontend")
                result = subprocess.run(
                    [sys.executable, str(script), sha, ref],
                    cwd=ROOT, timeout=1100, check=False,
                    env={**os.environ, "GIT_TERMINAL_PROMPT": "0",
                         "GIT_OPTIONAL_LOCKS": "0"},
                )
            if result.returncode:
                raise Blocked(
                    f"STAGE_FAILED (exit {result.returncode}): see the error above; "
                    "npm output, if started, is in .runtime/stack/isolated-stage-build.log"
                )
        except subprocess.TimeoutExpired:
            raise Blocked("STAGE_FAILED: frontend staging exceeded its deadline") from None
    finally:
        script.unlink(missing_ok=True)
    require(staged_valid(sha), "Immutable build failed validation")


def optional_ci(sha: str, policy: str) -> str:
    if policy == "advisory":
        return "CI advisory: no test pass is inferred"
    # Offline/private GitHub? Strict mode must fail instead of inventing a pass.
    require(shutil.which("gh") is not None, "CI_REQUIRED: GitHub CLI not installed")
    p = subprocess.run(
        ["gh", "api", f"repos/nageshmadaram/sterling/commits/{sha}/check-runs",
         "--jq", "[.check_runs[] | {status,conclusion}]"],
        cwd=ROOT, capture_output=True, text=True, timeout=25, check=False,
    )
    require(p.returncode == 0, "CI_REQUIRED: cannot read GitHub check runs")
    try:
        rows = json.loads(p.stdout)
    except ValueError:
        raise Blocked("CI_REQUIRED: malformed check-run evidence") from None
    require(isinstance(rows, list) and len(rows) > 0 and all(
        isinstance(row, dict) and row.get("status") == "completed" and
        row.get("conclusion") in ("success", "neutral") for row in rows
    ), "CI_REQUIRED: incomplete or failing GitHub check runs")
    return f"{len(rows)} GitHub checks completed successfully (test execution separate)"


class NoProbeRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward a signed release proof to a redirected origin."""
    def redirect_request(self, *args, **kwargs):
        return None


def release_json(url: str, timeout: int) -> dict:
    from scripts.release_probe import probe_headers
    req = urllib.request.Request(url, headers={
        "Accept": "application/json", **probe_headers(url)
    })
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoProbeRedirect()
    )
    with opener.open(req, timeout=timeout) as response:
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise ValueError("Untrusted release probe response")
        data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Release probe returned non-object JSON")
    return data


def checked_public(sha: str, origin: str) -> bool:
    # Fresh signed remote proof first. Only unavailable probes may use the
    # existing fresh supervisor evidence; a contradictory HTTP 200 must
    # never be overridden by a remembered observation.
    try:
        data = release_json(origin + "/__sterling_web_health", 8)
        matches = (data.get("service") == "sterling-web"
                   and data.get("ready") is True
                   and data.get("release_commit") == sha)
        if not matches:
            print("PUBLIC_IDENTITY_MISMATCH: signed response did not match target",
                  file=sys.stderr, flush=True)
        return matches
    except urllib.error.HTTPError as exc:
        print(f"Public release probe: HTTP {exc.code}", file=sys.stderr, flush=True)
        exc.close()
    except (OSError, ValueError, TypeError) as exc:
        print(f"Public release probe unavailable: {type(exc).__name__}",
              file=sys.stderr, flush=True)
    try:
        seen = status()
        stamp = seen.get("release_identity_checked_at_ms")
        recent = (type(stamp) is int and 0 <= int(time.time()*1000)-stamp <= 30_000)
        verified = bool(
            recent and seen.get("manager_running") is True
            and seen.get("gateway_running") is True
            and seen.get("backend_ready") is True
            and (seen.get("public_ready") or {}).get("cloudflare") is True
            and seen.get("cloudflare_url") == origin
            and seen.get("cloudflare_release_commit") == sha
            and seen.get("url_consistency") == "consistent"
        )
        if verified:
            print("Public identity verified by fresh supervisor evidence",
                  flush=True)
        return verified
    except (OSError, ValueError, TypeError, Blocked):
        return False


def verified_local(sha: str) -> bool:
    try:
        data = release_json("http://127.0.0.1:5180/__sterling_web_health", 4)
        return data.get("service") == "sterling-web" and data.get("ready") is True and data.get("release_commit") == sha
    except (OSError, ValueError, TypeError):
        return False


def save_env(ref: str, auto: bool, notify: bool, target: Path) -> None:
    lines = ENV.read_text().splitlines(keepends=True)
    overrides = {"STERLING_PUBLISH_REF": ref,
                 "STERLING_PUBLISH_FETCH": "1" if auto else "0",
                 "STERLING_DEPLOY_NOTIFY": "1" if notify else "0"}
    out: list[str] = []
    seen: set[str] = set()
    for line in lines:
        key, sep, _ = line.partition("=")
        key = key.strip()
        if sep and key in overrides:
            if key not in seen:
                out.append(f"{key}={overrides[key]}\n")
                seen.add(key)
        else:
            out.append(line)
    if out and not out[-1].endswith("\n"):
        out.append("\n")
    for key, value in overrides.items():
        if key not in seen:
            out.append(f"{key}={value}\n")
    write_private(target, "".join(out).encode())


def write_private(path: Path, payload: bytes) -> None:
    fd, name = tempfile.mkstemp(prefix=".release-config-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def checkpoint(info: dict, phase: str) -> None:
    path = record(STATE, info["target"], info["backend"], phase)
    print(f"Release phase: {phase} | evidence={path}", flush=True)


def verify_current(info: dict) -> int:
    """Resume verification without repeating any publication or service restart."""
    sha = info["target"]
    require(info["previous"] == sha and staged_valid(sha),
            "TARGET_NOT_INSTALLED: run the normal reviewed deployment")
    require(service_pid("sterling-backend.service") == info["backend_pid"],
            "Backend supervisor changed during verification")
    require(backend_identity() == info["backend"], "Backend identity changed")
    require(verified_local(sha), "Local release identity unverified")
    checkpoint(info, "local_verified")
    public_ok = checked_public(sha, info["origin"])
    require(service_pid("sterling-backend.service") == info["backend_pid"]
            and backend_identity() == info["backend"],
            "Backend identity changed during public verification")
    require(verified_local(sha), "Local identity changed during public verification")
    checkpoint(info, "verified" if public_ok else "public_unverified")
    if not public_ok:
        print("PUBLIC_VERIFICATION_REQUIRED: local release retained; rerun verify only",
              file=sys.stderr)
        return 3
    print("VERIFIED: exact local/public release; no service changes", flush=True)
    return 0


def deploy(info: dict, public: str, auto: bool, notify: bool) -> int:
    sha, ref = info["target"], info["ref"]
    before_pid = info["backend_pid"]
    backup = Path(tempfile.mkdtemp(prefix=".release-v2-", dir=STATE))
    os.chmod(backup, 0o700)
    backup_env = backup / "backend.env"
    write_private(backup_env, ENV.read_bytes())
    was_activated = False
    installed_env = None
    try:
        checkpoint(info, "activating")
        # A private atomic replacement, never a world-readable temporary
        # copy of broker credentials. Preserve concurrent operator edits.
        require(ENV.read_bytes() == backup_env.read_bytes(),
                "Environment changed before publisher activation")
        save_env(ref, auto, notify, ENV)
        installed_env = ENV.read_bytes()
        was_activated = True
        print("Restarting web supervisor only", flush=True)
        shell("systemctl", "--user", "restart", "sterling-web.service", timeout=30)
        local_ok = False
        deadline = time.monotonic() + 300
        attempt = 0
        while time.monotonic() < deadline and attempt < 35:
            attempt += 1
            print(f"Web readiness check {attempt}/35", flush=True)
            require(service_pid("sterling-backend.service") == before_pid,
                    "Backend PID changed; inspect broker recovery separately")
            latest = status()
            conditions = {
                "release_ref": latest.get("release_ref") == ref,
                "release_commit": latest.get("release_commit") == sha,
                "backend_identity": latest.get("backend_runtime_sha") == info["backend"],
                "backend_listeners": latest.get("backend_listener_pids") == info["backend_listener_pids"],
                "backend_process_verified": latest.get("backend_process_verified") is True,
                "gateway_running": latest.get("gateway_running") is True,
                "backend_ready": latest.get("backend_ready") is True,
            }
            conditions["local_signed_probe"] = all(conditions.values()) and verified_local(sha)
            local_ok = all(conditions.values())
            if local_ok:
                break
            pending = [key for key, ok in conditions.items() if not ok]
            reason = latest.get("release_failure_reason", "")
            # Only the supervisor's bounded, token-free codes may enter logs.
            if not isinstance(reason, str) or not re.fullmatch(r"[A-Z_0-9]{1,100}", reason):
                reason = "UNREPORTED"
            print("WEB_PENDING=" + ",".join(pending) +
                  " SUPERVISOR_REASON=" + reason, flush=True)
            # A reported compatibility denial for this exact target is
            # deterministic. Do not spend every readiness attempt on it.
            if (latest.get("release_target_commit") == sha
                    and reason == "BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND"):
                raise Blocked("LOCAL_PUBLICATION_INCOMPATIBLE: " + reason)
            time.sleep(2)
        require(local_ok, "LOCAL_PUBLICATION_FAILED: inspect WEB_PENDING conditions above")
        checkpoint(info, "local_verified")
        print("Checking public release identity", flush=True)
        public_ok = checked_public(sha, info["origin"])
        require(service_pid("sterling-backend.service") == before_pid,
                "Backend supervisor changed during public verification")
        require(verified_local(sha), "Local identity changed during public verification")
        checkpoint(info, "verified" if public_ok else "public_unverified")
        # After local publication is verified, a Cloudflare proxy error is a
        # distinct partial outcome, never a reason to roll back a working UI.
        # The operator can retry a read-only public check later.
        print(json.dumps({
            "result": "deployed" if public_ok else "local_deployed_public_unverified",
            "source_sha": sha, "backend_sha": info["backend"],
            "local_verified": True, "public_verified": public_ok,
            "public_origin": info["origin"], "updates": "auto" if auto else "pinned",
            "broker_backend_restarted": False, "notify_requested": notify,
        }, indent=2))
        # The reviewed supervisor owns the actual notification attempt.
        # This option only enables/disables attempts, never claims delivery.
        if notify:
            print("Notification enabled; delivery not independently verified")
        shutil.rmtree(backup)
        if not public_ok and public == "required":
            print("PUBLIC_VERIFICATION_REQUIRED: local release retained; public status unverified", file=sys.stderr)
            return 3
        return 0
    except BaseException:
        if was_activated:
            active = ""
            try:
                active = (STATE / "published").resolve(strict=True).name
            except (OSError, RuntimeError, ValueError):
                pass
            if verified_local(sha) or (active == sha and staged_valid(sha)):
                # An installed immutable UI must not be silently reverted
                # merely because the independent local HTTP probe failed.
                print("TARGET_UI_INSTALLED: retaining publisher for operator inspection", file=sys.stderr)
            else:
                print("Local publication failed: restoring prior publisher configuration", file=sys.stderr)
                if (installed_env is not None and not ENV.is_symlink()
                        and ENV.read_bytes() == installed_env):
                    write_private(ENV, backup_env.read_bytes())
                    try:
                        shell("systemctl", "--user", "restart", "sterling-web.service", timeout=30)
                    except Exception:
                        print("Web-only config recovery needs inspection", file=sys.stderr)
                else:
                    print("Environment changed; refusing automatic rollback of operator edits",
                          file=sys.stderr)
        print(f"Recovery evidence retained: {backup}", file=sys.stderr)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "plan", "deploy", "verify"))
    parser.add_argument("--ref", default="origin/main")
    parser.add_argument("--sha", help="Expected immutable target SHA; refuses moved refs")
    parser.add_argument("--ci", choices=("advisory", "required"), default="advisory")
    parser.add_argument("--public", choices=("best-effort", "required"), default="best-effort")
    parser.add_argument("--updates", choices=("pinned", "auto"), default="pinned")
    parser.add_argument("--notify", choices=("on", "off"), default="on")
    parser.add_argument("--yes", action="store_true", help="Acknowledge operator deploy intent")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.command == "status":
        s = status()
        for k in ("release_ref", "release_commit", "release_target_commit",
                  "release_stale", "release_error", "backend_runtime_sha",
                  "local_release_commit", "cloudflare_release_commit"):
            print(f"{k}: {s.get(k)}")
        return 0
    if args.command == "verify":
        require(bool(args.sha and SHA.fullmatch(args.sha)),
                "Verification requires an explicit immutable --sha")
        with web_release_lock(STATE):
            info = preflight(args.ref, args.sha, update=False)
            return verify_current(info)
    require(args.updates != "auto" or args.ref == "origin/main",
            "Auto-follow is allowed only for origin/main")
    require(args.command != "deploy" or args.yes,
            "Explicit --yes is required to activate the presentation service")
    if args.command == "plan":
        try:
            # Fetch only the requested Git ref: no frontend publication or service changes.
            info = preflight(args.ref, args.sha, update=True)
        except Blocked as error:
            print(json.dumps({
                "result": "blocked", "reason": str(error),
                "next": "Choose a compatible frontend-only release, or use the coordinated backend rollout.",
                "service_changes": False,
            }, indent=2))
            return 0  # A blocked PLAN is an observation, not an execution failure.
        print(json.dumps({**info, "ci": args.ci, "public": args.public,
            "updates": args.updates, "notify": args.notify,
            "hard_gates": ["immutable source", "unchanged broker runtime",
                           "unchanged gateway/API contracts", "no release rewind",
                           "local committed build", "backend PID preservation"],
            "next": "deploy --yes (operator action; no backend service restart)",
        }, indent=2))
        return 0
    require(STATE.is_dir(), "Host release manager is unavailable")
    with web_release_lock(STATE):
        info = preflight(args.ref, args.sha, update=True)
        print("Target:", info["target"], "Running backend:", info["backend"])
        checkpoint(info, "preflight")
        print(optional_ci(info["target"], args.ci), flush=True)
        stage(info["target"], args.ref)
        checkpoint(info, "staged")
        return deploy(info, args.public, args.updates == "auto", args.notify == "on")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (Blocked, OSError, ValueError, subprocess.TimeoutExpired) as error:
        print("BLOCKED:", str(error).split("\n")[0][:260], file=sys.stderr)
        raise SystemExit(2)
