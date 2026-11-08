# Sterling main-only QA agent (Simular Box)

This toolkit is self-contained under `tools/box-qa/` when reviewed in the Sterling repository, and separately available in Box at `/workspace/sterling-main-qa/`. Use the commands below from either toolkit directory.

Active target: **`nageshmadaram/sterling` only**. Focus on `main` and draft Phase 1 PR #567 / Phase 2 PR #568. Sterling V2 is deliberately excluded.

## What works now

The connected GitHub integration retrieves exact PR heads, GitHub Actions runs, jobs and executed-step metadata into `evidence/git-current.json`. This is a point-in-time snapshot, **not** a live GitHub credential in Box. It must be refreshed before decisions.

```bash
cd /workspace/sterling-main-qa
npm test
npm run collect   # requires Box GitHub CLI login; refreshes exact PR heads
npm run audit     # uses fresh read-only evidence; stale snapshots fail closed
npm run preflight # reports whether Box can access the private Sterling repo
```

`reports/main-gate.md` and `reports/main-gate.json` use independent fail-closed interpretation of each job. A GitHub Actions job with no step evidence never counts as a test pass or a proven code failure. Snapshot older than 15 minutes is stale (exit code 2). The source remains private. GitHub CLI access is verified interactively and can expire; do not copy tokens into this workspace. Use `npm run preflight` to check repository access before an explicit source clone.

Once Box has approved read-only repo access, `bash scripts/private-source-preflight.sh --clone` clones the exact main tip into `repos/sterling`; it refuses to overwrite an existing checkout. Before running source tests, review the repository safety instructions and setup isolated temporary backend data, no real broker credentials. Keep PR checkouts detached and separate. The existing anonymous browser smoke runner at `/workspace/sterling-qa/scripts/browser-smoke.mjs` can check external UI rendering; it cannot verify an authenticated feature or backend without a synthetic test server.

## Hard boundaries

- Never interpret dashboard evidence as authorization to merge or deploy; a zero-step workflow is not a passed check.
- Live routing is **NO-GO**; do not alter broker credentials, SAFE_MODE, risk gates, stop orders or API secrets.
- Synthetic test-only backend and browser state only.
- No deployment, Cloudflare rotation, restart of host backends or broker operations as part of this QA workspace.
