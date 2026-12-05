"""Offline regressions for frontend-only release orchestration.

No live services, broker calls, GitHub requests or external processes.
"""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest import mock

SRC = Path(__file__).resolve().parents[1] / "sterling_release.py"
SPEC = importlib.util.spec_from_file_location("sterling_release_v2", SRC)
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)

BACKEND = "a" * 40
TARGET = "b" * 40


class ReleaseWorkflowTests(unittest.TestCase):
    def test_allowed_release_ref_does_not_accept_user_controlled_url_or_shell(self):
        for value in ("origin/main", "refs/remotes/origin/release/login-20261119"):
            self.assertTrue(M.ref_allowed(value))
        for value in ("origin/dev", "refs/remotes/origin/feature/dev",
                      "refs/remotes/origin/release/../main",
                      "refs/remotes/origin/release//main",
                      "refs/remotes/origin/release/$(touch /tmp/unsafe)"):
            self.assertFalse(M.ref_allowed(value))


    def test_only_verified_named_or_quick_cloudflare_origin_is_allowed(self):
        self.assertEqual(M.approved_origin({
            "mode":"named","cloudflare_url":M.EXPECTED_HOST
        }),M.EXPECTED_HOST)
        self.assertEqual(M.approved_origin({
            "mode":"quick","cloudflare_url":"https://safe-123.trycloudflare.com"
        }),"https://safe-123.trycloudflare.com")
        for mode,origin in [
            ("named","https://evil.example"),
            ("quick","https://www.sterlinghq.me"),
            ("named","https://www.sterlinghq.me.evil.invalid"),
            ("named","https://www.sterlinghq.me/path"),
            ("named","https://www.sterlinghq.me?secret=1"),
        ]:
            with self.assertRaises(M.Blocked):
                M.approved_origin({"mode":mode,"cloudflare_url":origin})

    def test_pending_cloudflare_origin_retries_observation_only(self):
        pending = {"mode": "named", "cloudflare_url": ""}
        ready = {"mode": "named", "cloudflare_url": M.EXPECTED_HOST}
        with mock.patch.object(M, "status", side_effect=[pending, ready]) as status, \
             mock.patch.object(M.time, "sleep") as sleep:
            self.assertEqual(M.status_with_origin(), (ready, M.EXPECTED_HOST))
            self.assertEqual(status.call_count, 2)
            sleep.assert_called_once_with(3)

    def test_pending_origin_stays_blocked_after_bounded_attempts(self):
        pending = {"mode": "quick", "cloudflare_url": ""}
        with mock.patch.object(M, "status", return_value=pending) as status, \
             mock.patch.object(M.time, "sleep") as sleep:
            with self.assertRaises(M.PublicOriginPending):
                M.status_with_origin()
            self.assertEqual(status.call_count, 3)
            self.assertEqual(sleep.call_count, 2)

    def test_untrusted_origin_never_retried_or_normalized(self):
        untrusted = {"mode": "named", "cloudflare_url": "https://evil.example"}
        with mock.patch.object(M, "status", return_value=untrusted) as status, \
             mock.patch.object(M.time, "sleep") as sleep:
            with self.assertRaisesRegex(M.Blocked, "Untrusted Cloudflare"):
                M.status_with_origin()
            status.assert_called_once()
            sleep.assert_not_called()

    def test_notification_and_tracking_are_atomic_explicit_overrides(self):
        with tempfile.TemporaryDirectory() as dirname:
            old = Path(dirname)/"backend.env"
            old.write_text("SECRET=unmodified\nSTERLING_PUBLISH_REF=origin/main\n"
                           "STERLING_PUBLISH_REF=origin/main\nSTERLING_DEPLOY_NOTIFY=1\n")
            dest = Path(dirname)/"updated"
            with mock.patch.object(M, "ENV", old):
                M.save_env("refs/remotes/origin/release/approved", False, False, dest)
            value = dest.read_text()
            self.assertEqual(value.count("STERLING_PUBLISH_REF="), 1)
            self.assertIn("STERLING_PUBLISH_FETCH=0", value)
            self.assertIn("STERLING_DEPLOY_NOTIFY=0", value)
            self.assertIn("SECRET=unmodified", value)
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)

    def test_staged_identity_rejects_symlink_and_wrong_sha(self):
        with tempfile.TemporaryDirectory() as dirname:
            state = Path(dirname)
            build = state/"releases"/TARGET
            build.mkdir(parents=True)
            (build/"index.html").write_text("app")
            (build/"sterling-build.json").write_text(json.dumps({"sha":TARGET}))
            (build/"sterling-changelog.json").write_text(json.dumps({"buildSha":TARGET}))
            with mock.patch.object(M, "STATE", state):
                self.assertTrue(M.staged_valid(TARGET))
                (build/"sterling-build.json").write_text('{"sha":"wrong"}')
                self.assertFalse(M.staged_valid(TARGET))
                (build/"sterling-build.json").unlink()
                (build/"sterling-build.json").symlink_to("sterling-changelog.json")
                self.assertFalse(M.staged_valid(TARGET))

    def test_advisory_ci_never_claims_test_success(self):
        self.assertIn("no test pass", M.optional_ci(TARGET, "advisory"))
        with mock.patch.object(M.shutil, "which", return_value=None):
            with self.assertRaisesRegex(M.Blocked, "CI_REQUIRED"):
                M.optional_ci(TARGET, "required")

    def test_compatible_release_rejects_runtime_backend_but_accepts_nonruntime_tests(self):
        with tempfile.TemporaryDirectory() as dirname:
            root = Path(dirname)
            (root/"backend.env").write_text("PUBLISH_REF=origin/main\n")
            (root/"releases"/BACKEND).mkdir(parents=True)
            (root/"releases"/BACKEND/"index.html").write_text("current")
            (root/"published").symlink_to(root/"releases"/BACKEND)
            status = {"manager_running":True,"gateway_running":True,
                      "backend_ready":True,"backend_process_verified":True,
                      "mode":"named","cloudflare_url":M.EXPECTED_HOST,
                      "backend_runtime_sha":BACKEND,"release_commit":BACKEND,
                      "backend_listener_pids":[456],
                      "manager_script_kind":"pinned","release_ref":"origin/main"}

            def fake_git(*args,**kwargs):
                if args[0]=="diff":
                    return "backend/tests/test_pull_request_report.py"
                return "c"*40

            with mock.patch.object(M, "ENV", root/"backend.env"), \
                 mock.patch.object(M, "STATE", root), \
                 mock.patch.object(M, "service_pid", return_value=123), \
                 mock.patch.object(M, "status", return_value=status), \
                 mock.patch.object(M, "backend_identity", return_value=BACKEND), \
                 mock.patch.object(M, "target_commit", return_value=TARGET), \
                 mock.patch.object(M, "git", side_effect=fake_git), \
                 mock.patch.object(M.subprocess, "run", return_value=SimpleNamespace(returncode=0)):
                info=M.preflight("origin/main", TARGET, False)
                self.assertEqual(info["target"], TARGET)
                def unsafe_git(*args,**kwargs):
                    if args[0]=="diff":
                        return "backend/app/services/brokers/providers.py"
                    return "c"*40
                with mock.patch.object(M, "git", side_effect=unsafe_git):
                    with self.assertRaisesRegex(M.Blocked, "BACKEND_CHANGE"):
                        M.preflight("origin/main", TARGET, False)

    def test_public_probe_unavailable_keeps_successfully_published_local_release(self):
        with tempfile.TemporaryDirectory() as dirname:
            state=Path(dirname)
            env=state/"backend.env"
            env.write_text("TOKEN=secret\nSTERLING_PUBLISH_REF=origin/main\n")
            report={"release_ref":"refs/remotes/origin/release/approved",
                    "release_commit":TARGET, "backend_runtime_sha":BACKEND,
                    "gateway_running":True,"backend_ready":True,
                    "backend_listener_pids":[456],"backend_process_verified":True}
            info={"target":TARGET,"ref":"refs/remotes/origin/release/approved",
                  "backend":BACKEND,"backend_pid":123,"backend_listener_pids":[456],
                  "previous":BACKEND,"origin":M.EXPECTED_HOST}
            with mock.patch.object(M,"STATE",state),mock.patch.object(M,"ENV",env), \
                 mock.patch.object(M,"shell",return_value=""), \
                 mock.patch.object(M,"status",return_value=report), \
                 mock.patch.object(M,"service_pid",return_value=123), \
                 mock.patch.object(M,"verified_local",return_value=True), \
                 mock.patch.object(M,"checked_public",return_value=False):
                result=M.deploy(info,"best-effort",False,False)
            self.assertEqual(result,0)
            self.assertIn("STERLING_PUBLISH_FETCH=0",env.read_text())
            self.assertIn("STERLING_DEPLOY_NOTIFY=0",env.read_text())


    def test_resume_verification_never_restarts_or_rebuilds(self):
        info = {"target":TARGET,"previous":TARGET,"backend":BACKEND,
                "backend_pid":123,"origin":M.EXPECTED_HOST}
        with tempfile.TemporaryDirectory() as dirname:
            state=Path(dirname)
            with mock.patch.object(M,"STATE",state), \
                 mock.patch.object(M,"staged_valid",return_value=True), \
                 mock.patch.object(M,"service_pid",return_value=123), \
                 mock.patch.object(M,"backend_identity",return_value=BACKEND), \
                 mock.patch.object(M,"verified_local",return_value=True), \
                 mock.patch.object(M,"checked_public",side_effect=[False,True]), \
                 mock.patch.object(M,"shell") as shell:
                self.assertEqual(M.verify_current(info),3)
                receipt=state/"release-checkpoints"/(TARGET+".json")
                self.assertEqual(json.loads(receipt.read_text())["phase"],"public_unverified")
                self.assertEqual(M.verify_current(info),0)
                self.assertEqual(json.loads(receipt.read_text())["phase"],"verified")
                shell.assert_not_called()

    def test_resume_refuses_uninstalled_target_even_if_previous_receipt_passed(self):
        info={"target":TARGET,"previous":BACKEND,"backend":BACKEND}
        with mock.patch.object(M,"checked_public") as public:
            with self.assertRaisesRegex(M.Blocked,"TARGET_NOT_INSTALLED"):
                M.verify_current(info)
            public.assert_not_called()


    def test_public_identity_contradiction_cannot_fall_back_to_previous_evidence(self):
        with mock.patch.object(M,"release_json",return_value={
                "service":"sterling-web","ready":True,"release_commit":BACKEND}), \
             mock.patch.object(M,"status") as status:
            self.assertFalse(M.checked_public(TARGET,M.EXPECTED_HOST))
            status.assert_not_called()

    def test_public_http_failure_reports_status_and_needs_fresh_exact_evidence(self):
        error=M.urllib.error.HTTPError(M.EXPECTED_HOST,403,"Forbidden",{},None)
        fresh={"release_identity_checked_at_ms":int(M.time.time()*1000),
               "manager_running":True,"gateway_running":True,"backend_ready":True,
               "public_ready":{"cloudflare":True},"cloudflare_url":M.EXPECTED_HOST,
               "cloudflare_release_commit":TARGET,"url_consistency":"consistent"}
        with mock.patch.object(M,"release_json",side_effect=error), \
             mock.patch.object(M,"status",return_value=fresh):
            self.assertTrue(M.checked_public(TARGET,M.EXPECTED_HOST))
            fresh["release_identity_checked_at_ms"]-=60_000
            self.assertFalse(M.checked_public(TARGET,M.EXPECTED_HOST))

    def test_redirected_signed_probe_is_refused(self):
        self.assertIsNone(M.NoProbeRedirect().redirect_request(
            None,None,302,"Found",{},"https://untrusted.invalid"))

    def test_atomic_environment_writer_does_not_follow_destination_symlink(self):
        with tempfile.TemporaryDirectory() as dirname:
            root=Path(dirname)
            original=root/"operator-owned"
            original.write_bytes(b"preserve")
            link=root/"env"
            link.symlink_to(original)
            M.write_private(link,b"replacement")
            self.assertFalse(link.is_symlink())
            self.assertEqual(original.read_bytes(),b"preserve")
            self.assertEqual(link.read_bytes(),b"replacement")
            self.assertEqual(link.stat().st_mode & 0o777,0o600)


if __name__ == "__main__":
    unittest.main()
