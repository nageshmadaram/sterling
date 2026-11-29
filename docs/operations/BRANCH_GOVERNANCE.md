# Sterling branch governance

Status: proposed policy, committed to work/platform only; not enforced server-side.
Baseline: 2026-11-28 canonical main dc6092c5ca445831244ddec4b9dad3c6cb1f44fb.
Scope: nageshmadaram/sterling only. No authorization for live trading or deployment.

## Canonical branches

| Branch | Responsibility |
| --- | --- |
| main | Reviewed canonical source; deployment requires separate release authorization |
| dev | Development and integration; synchronized with main at consolidation completion |

Exactly main and dev are permanent branches. ARC, Apex, Explain UI, Chartist, HedgeWall, OpenAlgo, multi-broker, broker workflows, navigation, media, security and platform remain functional ownership domains, not permanent refs. Temporary implementation branches and PRs may exist only while their work is in progress.

Each historical branch and PR is an implementation obligation: identify its requirements, reconcile its changes against current source, implement missing valid behavior, resolve conflicts without regressing newer safeguards, validate, integrate, and verify before closing or deleting. Exact source equivalence or confirmed ancestry permits skipping redundant reimplementation, but not skipping required retirement checks. Do not merge an older snapshot wholesale merely because its name matches a domain.

## Reference retirement gates

- Preserve main and dev permanently. Preserve open PR heads and bases, protected refs, active jobs and active worktrees until their work and dependencies are resolved.
- Record exact branch SHA, source integration evidence, local tracking dependencies, workflow dependencies and external operational dependencies before retirement.
- Exact ancestry, exact changed-path equivalence, or historical merged PR provenance are distinct evidence types. A conflicting merge is not proof of missing functionality. A no-op merge is not a regression test. Historical merge evidence is not proof that behavior persists.
- Unmerged changes must be reconciled and validated in the relevant temporary implementation branch or explicitly superseded by verified equivalent functionality. An unresolved archival disposition is not completion and does not authorize branch retirement during this consolidation. The separately suspended V2 project is an explicit exception to active integration.
- Release and recovery refs require exact SHA preservation and restoration verification; keep references used by live or rollback procedures.
- Use verified recovery bundles, exact SHA leases, atomic per-repository ref transactions and post-operation readback. Keep a separate physical-device recovery copy where feasible.
- Scan operational files and external consumers before deleting a name; never rewrite history or silently remove a local checkout.
- Do not delete or overwrite existing recovery tags. Tag and branch creation/deletion can invoke automation; inspect workflows and external consumers first.

## Dormant project boundary

The separate experimental repository is suspended. Its verified recovery manifest is retained on the archive/dormant-20261129 branch of that repository; the ten draft PRs were closed without merging. No archived functionality is admitted into active Sterling without new explicit authorization and independent validation.

## Server-side policy (pending administrator enforcement)

Preserve existing main protections and required status checks. Add non-deletion/non-force-push rules for main and dev, with appropriate documented emergency recovery procedure; protect sterling-archive/* tags from unauthorized modification/deletion. Verify plan support, effective rules and required check coverage before enabling. Do not automatically delete merged branches while stacked PRs, release pins and external consumers still depend on their names. Prefer an evidence-driven retirement workflow over unconditional deletion.

## Acceptance

Final acceptance requires exactly main and dev at the same verified SHA, zero open PRs, completed or verified-equivalent functionality, and recoverable historical tips. Report branch and tag identities, open PR inventory, actual source reconciliation, tests, effective rulesets, and recovery validation independently. No changes to running services, trading mode, live-entry permissions, broker state, kill switch or deployment authorization are implied by this document.
