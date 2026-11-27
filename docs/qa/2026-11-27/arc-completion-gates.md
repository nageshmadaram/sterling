# Arc consolidated completion gates — 27 November 2026

## Verified exact-source checkpoint

PR #873 at 8a07cc757f72a1a2e1b9a675af2d187e188608da, base e9267fcd3eff94bdcf296929af8acd90c6c83276. Read eight complete Git trees (base, integration, six pinned source heads) through authenticated GitHub API, all untruncated. Integration tree contains 5,740 blob/submodule paths; full base-to-head difference is 53/53 expected paths. Zero unexpected/missing paths, wrong original source blobs, integration blob mismatches or file-mode differences. This validates the previous snapshot, not subsequent runtime behavior.

The latest integration overrides four source/test blobs, as documented in the manifest. Do not overwrite them with stale feature branches. Keep original PRs open pending safe reconciliation. All 11 issues still open; source availability does not establish closure.

## Offline QA orchestration correction

The old runner depended on PATH lookup of ip inside the narrowed PATH, potentially losing /usr/sbin/ip; it also suppressed checksum failures and did not require XML receipts. Resolve executables before sanitizing PATH, reject canonical output paths inside checkout (including symlink alias), refuse dangling/known local dotenv files, require a dedicated locked Python venv, explicitly check frontend installed dependency tree and typecheck, fail on missing XML, and create and verify checksums without swallowing errors. npm dependencies must still be provisioned using the checked-in lock. Network namespace isolation is not a filesystem sandbox; only run from a disposable QA checkout with no live storage, credentials, mounted host control sockets or production resources.

Actual local Bash syntax passed; script length 4556 / FNV-1a 2d69a700 / SHA256 17e050cc9033663db868a86cae5f8248c94c58b825d6059f463dcc2667627557. Eight fixture/preflight checks passed: invalid SHA, wrong SHA, canonical symlink output refusal, dangling dotenv refusal, dirty checkout refusal, actual unshare network namespace with absolute ip under narrowed PATH, synthetic eight-command orchestration and checksum verification, missing XML refusal. Dependency and application commands in orchestration were stubs; no application test was executed. No real broker or host was contacted.

## All open issue acceptance gates

| Issue | Current disposition | Required next evidence |
|---|---|---|
| #383 | Source candidate and isolated storage/attribution tests; integrated result unknown | Locked risk persistence tests, no new entry under storage faults, actual independent safety latch and protective exit drill in disposable harness, authorized reset proof |
| #285 | Runner infrastructure blocked; historical 20 actual regressions must be retained | Obtain actual assigned runner, full exact-SHA test logs and recheck those real failures |
| #276 | Runner infrastructure blocked | Complete exact-SHA CI, release/safety and device evidence; no weakened protection |
| #277 | Source publisher available; actual current host unknown | Enrolled presentation-only supervisor, canary, public/local parity, failed-build rollback and no backend disruption |
| #294 | Device/runtime proof missing | Current mobile origin/build match, safe refresh and workspace/media behavior |
| #422 | Exact running backend/frontend compatibility and publication status unknown | Read-only sanitized host release identity, disk reserve, skew and publisher diagnostics; resolve specific actual failure |
| #411 | Actual Telegram status and phone receipt unknown | Read-only authenticated control check, single poller, menu response and authorized phone delivery receipt; no token exposure |
| #729 | Current physical/mobile and operator workflow evidence missing | Exact build mocked offline Safari/Chromium, MFA/admin/LightV2 and denied permissions, actual device and public origin verification |
| #468 | Ten-control security certification incomplete | Whole-history secret scan, resource auth/tenant proof, input/rate/error tests, dependency audits, restore, alerts and account-side spend controls; explicitly distinguish SQLite app isolation from native RLS |
| #730 | External trust and safety disposition unknown | Authorized provider account review, genuine product/branding integrity evidence, provider confirmation and unauthenticated apex/www checks without interstitial; no bypass |
| #380 | GO-LIVE HOLD | All prerequisite gates, exact runtime identity, fresh broker exposure, freeze/restore, incident drills, approved G0–G9 acceptance; leave live entries and safety controls untouched |

The six source PRs and #873 remain draft; no closure on source comparison alone. Canonical register retains 61 records, 57 engineering candidate records, seven historical local criterion receipts and zero full closures. Four economic lanes remain inconclusive: SuperTrend, Adaptive Edge, Snapback swing and EMA Trend. Authentic independent premium/quote/contract/fee evidence, 60 complete sessions, 300 authoritative completed trades, confidence/robustness, drawdown/coverage/exposure and exact configuration identity remain necessary per lane. Do not count fixture tests as economic samples.

## External constraints and execution sequence

Latest previous candidate check runs show failures/skips; current runner annotation endpoint unavailable through connector. The prior account payment/spending-limit annotation is historical, not a newly verified account state. Travis check queued at inspection, not a pass. Local isolated container has Python 3.13.5 and Node 22 but cannot resolve github.com, and has no full authenticated checkout or locked CPython 3.12. Dedicated execution machine previously refused startup due to empty credits. Actual target-host access is unavailable. No live tracker access; durable pending record used.

First obtain provisioned disposable locked checkout and run the offline suite or restore genuine runners. Fix reproduced integration failures in this one candidate, then separately execute full device/security/host and economic acceptance. Report only actual closures. No new PR, deployment, paid charges, production access, gate waiver or trading activation authorized by this checkpoint.
