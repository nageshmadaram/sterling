# Targeted application safety regression runner

The standalone witness receipt covers 53 module tests, not the application integration.
The next acceptance stage retains the actual repository conftest and application modules,
and executes the seven named safety test files in verify_application_safety.sh.

At bad5e9d1de0785d5046ddb0dfc27f80fa61aed44, the backend plus required CLI script contains 1,948 regular Git blobs
and 24,174,190 bytes of source/fixtures. The runner extracts only these paths,
verifies the full archive inventory and each Git blob, refuses unexpected dotenv
files, and uses the existing Python environment with no dependency installation.
It requires at least 512 MiB free as a minimum preflight, not a guarantee of
sufficient space for every test output.

Requires Linux bubblewrap and permitted user/network namespaces. The host filesystem
is mounted read-only and the temporary QA directory is writable; inherited environment
is cleared, networking is isolated, and repository test fixtures provide synthetic
credentials and isolated databases. It is intended for trusted reviewed repository
code, not adversarial code: host files remain readable. If sandbox startup, source
inventory or dependencies fail, stop rather than bypass the guard. There is no
unsandboxed fallback. Test fixtures may require assets outside the selected archive;
such failures are evidence of a runner limitation, not proof of a production defect.

Usage: bash docs/qa/2026-11-27/verify_application_safety.sh REPO_ROOT FULL_COMMIT_SHA ABSOLUTE_PYTHON

**Execution status:** exact runner Bash syntax checked; local Git blob matched
`1f3657b996f44930ac881ce3491a6d627f9e8653`. Four isolated archive-helper
checks passed against a synthetic Git fixture: intact archive, modified blob
refusal, unexpected file refusal, and dotenv refusal. These checks did not
execute application tests or bubblewrap. Bubblewrap is unavailable in the local
verification container. Actual application test execution is blocked
in the current cloud environment by exhausted machine credits. No test-pass claim
is made for this runner or the seven application test files. Run on a supported
operator QA host, preserve the generated logs and checksums, and review any failures.
No production restart, deployment, trade, or live permission change is authorized
by this procedure. Whole-database rollback detection and production acceptance
remain open.
