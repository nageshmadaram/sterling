# Apex frozen QA handoff

This helper is on an operations-only branch. The strategy candidate stays at 62b40e9f7ce46ea283f46eb6de981a9782e168d9, PR #875.

Save the exact helper from its pinned operations commit to a temporary file, verify its Git blob hash, check bash syntax, then run it with all, backend or frontend. The default is all: both independent stages run even if one fails. If the frontend is blocked by storage or dependency manifests, the backend evidence is still available. The helper requires existing installed dependencies; it does not install or change them. Matching manifests are not proof of exact installed dependency integrity.

Each stage checks the frozen remote ref, creates a separate private QA directory next to the checkout, archives pinned source, uses a fresh HOME/TMPDIR and a network namespace, and retains result.log, summary.txt and evidence.sha256 if execution reaches completion. It performs no deployment, service restart, live order call or cleanup of existing files. Network isolation is not filesystem isolation; use only trusted repository tests and the existing trusted environment.

Expected backend regression: 225 tests (four added lifecycle/database regressions; exact integrated count pending). Both stages must exit zero for the integrated gate. Missing logs, incomplete execution, storage failure or a changed candidate are blockers, not passes.

The operator may run through a persistent SSH session (tmux if already installed) and return the two stage summaries. Full application regression and independent review are not claimed. Paper-only deployment remains a separate step.

## Low-space SSH revision

The operator's first attempt found 858238976 bytes free and both original fixed preflights blocked before execution. The helper now measures the exact tar stream, adds 32 MiB filesystem allowance, uses the larger of apparent and allocated dependency size, budgets 64 MiB backend or 192 MiB frontend scratch, and reserves 256 MiB on a non-system volume or 1 GiB on the system volume. These are conservative engineering estimates, not quotas or guaranteed upper bounds. It selects the SD parent first, then the existing home directory; set APEX_QA_PARENT to an existing writable alternative to override selection. The private work subtree created during each stage is removed on exit, retaining result.log, summary.txt and checksums. A hard kill may leave scratch behind; existing directories are never automatically removed. Do not delete unrelated QA or production data to satisfy the gate. No change to the frozen Apex candidate.

The frozen candidate advanced solely for the concrete lifecycle and SQLite error-handling fixes. The low-space helper is otherwise unchanged. Prior tests at the older pin do not verify the new candidate.

## Operator QA result and frontend dependency repair

At candidate 62b40e9f7ce46ea283f46eb6de981a9782e168d9, operator reported 225 backend tests passed, one Starlette deprecation warning, exit 0, 107.50 seconds. Evidence directory /run/media/nageshmadaram/STERLING-CARD/apex-backend-qa.CW0NwQ. Frontend evidence apex-frontend-qa.pAoQ1M exited 1 before TypeScript: missing @tailwindcss/cli/dist/index.mjs in copied dependencies. The candidate manifest and lock both include the CLI at 4.3.5. No source change is required for this observed failure.

The frontend stage now installs a fresh lockfile dependency tree including dev dependencies, with lifecycle scripts disabled, private HOME/cache and scrubbed environment, allowing network only for npm registry acquisition before running the build in a network namespace. Existing production node_modules are never used or modified. The frontend storage estimate is 768 MiB dependency/cache plus 256 MiB scratch plus source and volume reserve. This supersedes earlier copied-dependency instructions. Install output remains in install.log. The build receives the frozen build SHA but Git-less archive metadata is not production artifact attestation. Retry frontend only; the backend evidence remains valid at this unchanged pin. Registry access, exact package availability, native build tooling and actual disk usage remain execution-time checks.

## npm configuration collision repair

The operator's isolated install at apex-frontend-qa.8nXi1u failed before dependency resolution: npm refused to load /dev/null as both user and global config. Use distinct private empty files and the same scrubbed npm environment for the version/registry preflight, locked installation and network-isolated build. The strategy pin and prior 225-test backend acceptance are unchanged. The actual npm installation and build remain unverified.
