# Sterling branch governance

Status: proposed policy, committed to work/platform only; not enforced server-side.
Baseline: 2026-11-28 canonical main dc6092c5ca445831244ddec4b9dad3c6cb1f44fb.
Scope: nageshmadaram/sterling; separate V2 rules below. No authorization for live trading or deployment.

## Canonical branches

| Branch | Responsibility |
| --- | --- |
| main | Reviewed canonical source; deployment requires separate release authorization |
| dev | Integration, kept aligned with the reviewed source |
| work/arc | ARC strategies, Apex research, strategy replay and risk |
| work/explain-ui | Signal explanation and decision evidence |
| work/chartist | Charts and indicator presentation |
| work/hedgewall | Options intelligence, PCR and hedging |
| work/openalgo | OpenAlgo integration and research |
| work/multi-broker | Broker-neutral architecture and data contracts |
| work/broker-workflows | Authentication, account switching and execution workflows |
| work/navigation-ui-ux | App shell, navigation, themes and design system |
| work/media | Space, Echo, TV, Radio and playback |
| work/security | Authentication, authorization, tenancy and security invariants |
| work/platform | Build, CI, release, storage, recovery and governance |

All work branches were initialized from the canonical baseline. Their existence does not certify functionality or authorize release. Assign cross-domain changes an explicit owning lane and coordinate dependencies through reviewed pull requests. Do not merge an older snapshot wholesale merely because its name matches a domain.

## Reference retirement gates

- Preserve main, dev, work/*, default branch, open PR heads and bases, protected refs, active jobs and active worktrees.
- Record exact branch SHA, source integration evidence, local tracking dependencies, workflow dependencies and external operational dependencies before retirement.
- Exact ancestry, exact changed-path equivalence, or historical merged PR provenance are distinct evidence types. A conflicting merge is not proof of missing functionality. A no-op merge is not a regression test. Historical merge evidence is not proof that behavior persists.
- Unmerged changes must be reconciled and validated in the owning lane, explicitly superseded with evidence, or archived with an unresolved disposition. Do not equate archiving with implementation.
- Release and recovery refs require exact SHA preservation and restoration verification; keep references used by live or rollback procedures.
- Use verified recovery bundles, exact SHA leases, atomic per-repository ref transactions and post-operation readback. Keep a separate physical-device recovery copy where feasible.
- Scan operational files and external consumers before deleting a name; never rewrite history or silently remove a local checkout.
- Do not delete or overwrite existing recovery tags. Tag and branch creation/deletion can invoke automation; inspect workflows and external consumers first.

## V2 isolation

Keep the existing stacked draft PRs #5, #10, #13, #14, #15, #22, #31, #51, #57 and #66 and all their heads/bases. Preserve upgrade/evidence-traceability-20261029. Nine historical workflow-trigger dependencies remain; migrate trigger coverage on the appropriate stacked lanes, preserve all validation jobs and required checks, and validate before retiring names. Do not merge a draft to bypass readiness evidence.

## Server-side policy (pending administrator enforcement)

Preserve existing main protections and required status checks. Add non-deletion/non-force-push rules for main, dev and work/*, with appropriate documented emergency recovery procedure; protect sterling-archive/* tags from unauthorized modification/deletion. Verify plan support, effective rules and required check coverage before enabling. Do not automatically delete merged branches while stacked PRs, release pins and external consumers still depend on their names. Prefer an evidence-driven retirement workflow over unconditional deletion.

## Acceptance

Report branch and tag identities, open PR inventory, actual source reconciliation, tests, effective rulesets, and recovery validation independently. No changes to running services, trading mode, live-entry permissions, broker state, kill switch or deployment authorization are implied by this document.
