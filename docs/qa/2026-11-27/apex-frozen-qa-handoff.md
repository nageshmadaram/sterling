# Apex frozen QA handoff

This helper is on an operations-only branch. The strategy candidate stays at f202f382b75a92d51c6c299abcceca5d59b03c61, PR #875.

Save the exact helper from its pinned operations commit to a temporary file, verify its Git blob hash, check bash syntax, then run it with all, backend or frontend. The default is all: both independent stages run even if one fails. If the frontend is blocked by storage or dependency manifests, the backend evidence is still available. The helper requires existing installed dependencies; it does not install or change them. Matching manifests are not proof of exact installed dependency integrity.

Each stage checks the frozen remote ref, creates a separate private QA directory next to the checkout, archives pinned source, uses a fresh HOME/TMPDIR and a network namespace, and retains result.log, summary.txt and evidence.sha256 if execution reaches completion. It performs no deployment, service restart, live order call or cleanup of existing files. Network isolation is not filesystem isolation; use only trusted repository tests and the existing trusted environment.

Expected backend regression: 221 tests. Both stages must exit zero for the integrated gate. Missing logs, incomplete execution, storage failure or a changed candidate are blockers, not passes.

The operator may run through a persistent SSH session (tmux if already installed) and return the two stage summaries. Full application regression and independent review are not claimed. Paper-only deployment remains a separate step.
