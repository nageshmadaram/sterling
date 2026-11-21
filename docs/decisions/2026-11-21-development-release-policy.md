# SterlingHQ — development-release operating decision

**Status:** User-directed policy, effective 21 November 2026 until the operator explicitly declares: **“we are going production.”**

## Development mode

- SterlingHQ is being used as a development system. The operator reports no open broker positions, open orders, available trading funds, or active end users. These are **operator-reported assumptions**, not independent broker observations.
- For **presentation-only** changes such as navigation, account bottom sheets, themes, and non-execution UI: do not block routine development publishing on independent review, broker-flatness confirmation, funding checks, go-live acceptance, or production rollout paperwork.
- Preserve existing trading and broker runtime safeguards exactly as found. Do not toggle live execution, remove safe-mode/kill switches, modify order submission, relax server-side authorization, or alter broker connectivity to enable a UI release.
- Development publication can be staged independently of real-money execution. A release must still compile, avoid regressions in authenticated routing, and have an explicit target/deploy result. Do not label it deployed merely because GitHub merged a branch.
- User authorization to omit production go-live checks does **not** mean authorization to invent successful test results, bypass code-host permissions, or present unverified external state as fact.

## Production transition

Only after the operator explicitly says “we are going production” resume the production-readiness program: deployment SHA compatibility and rollback, identity/authorization checks, broker execution protections, independent approvals where still requested, and appropriate operational verification.

**Reversal:** The operator can change this policy by an explicit subsequent instruction. This document changes release process, not code-level safety controls.
