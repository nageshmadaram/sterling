# Apex frozen QA handoff

This helper is on an operations-only branch. The strategy candidate stays at 62b40e9f7ce46ea283f46eb6de981a9782e168d9, PR #875.

Save the exact helper from its pinned operations commit to a temporary file, verify its Git blob hash, check bash syntax, then run it with all, backend or frontend. The default is all: both independent stages run even if one fails. If the frontend is blocked by storage or dependency manifests, the backend evidence is still available. The helper requires existing installed dependencies; it does not install or change them. Matching manifests are not proof of exact installed dependency integrity.

Each stage checks the frozen remote ref, creates a separate private QA directory next to the checkout, archives pinned source, uses a fresh HOME/TMPDIR and a network namespace, and retains result.log, summary.txt and evidence.sha256 if execution reaches completion. It performs no deployment, service restart, live order call or cleanup of existing files. Network isolation is not filesystem isolation; use only trusted repository tests and the existing trusted environment.

Expected backend regression: 225 tests (four added lifecycle/database regressions; exact integrated count pending). Both stages must exit zero for the integrated gate. Missing logs, incomplete execution, storage failure or a changed candidate are blockers, not passes.

The operator may run through a persistent SSH session (tmux if already installed) and return the two stage summaries. Full application regression and independent review are not claimed. Paper-only deployment remains a separate step.

## Low-space SSH revision

The operator's first attempt found 858238976 bytes free and both original fixed preflights blocked before execution. The helper now measures the exact tar stream, adds 32 MiB filesystem allowance, uses the larger of apparent and allocated dependency size, budgets 64 MiB backend or 192 MiB frontend scratch, and reserves 256 MiB on a non-system volume or 1 GiB on the system volume. These are conservative engineering estimates, not quotas or guaranteed upper bounds. It selects the SD parent first, then the existing home directory; set APEX_QA_PARENT to an existing writable alternative to override selection. The private work subtree created during each stage is removed on exit, retaining result.log, summary.txt and checksums. A hard kill may leave scratch behind; existing directories are never automatically removed. Do not delete unrelated QA or production data to satisfy the gate. No change to the frozen Apex candidate.

The frozen candidate advanced solely for the concrete lifecycle and SQLite error-handling fixes. The low-space helper is otherwise unchanged. Prior tests at the older pin do not verify the new candidate.
