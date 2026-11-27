# Arc consolidated remediation batch — 27 November 2026

Candidate prior to batch: 85c15cd34993ddee35fe4a8cc52c30c117b21759. Integration PR #873. Source PR heads retained. Two production-source files and their regression modules changed directly in integration. Original source SHA and integrated override SHA are preserved separately in the integration manifest.

## Actual isolated Python verification

Drawdown persistence: actual extracted CAS, persistence and reset functions from prior integration. Prior length/FNV-1a: CAS 675/c488f41d, persist 935/94e91351, reset 1053/d9e15214. Prospective patch length/FNV-1a: CAS 862/e41b9c42, persist 957/d4504d80, reset 1159/c2e9f5ea. Remote source identity matched before publication. Test ran with temporary actual SQLite database, a fixture DB adapter starting at synchronous=NORMAL, fixture breaker/config objects and halt spy. Before 3/6; after 6/6. Before: competing HALT with identical peak accepted; corrupt same-peak record accepted; CAS used sync mode 1. After: both replacements refused and sync mode 2. Normal reset and missing/unreadable read-back cases pass both versions. No actual halt file, app DB adapter or live endpoint exercised.

Attribution: actual extracted old money helper 177/f244f35f and prospective new money/amount helper 1008/30d6fc62; remote fragment identity checked. Old report arithmetic reproduced from source with fixture fill dictionaries. Before 4/14, after 14/14. Old arithmetic accepted zero/fractional/boolean quantity, contradictory or unknown side, zero/negative price, negative fees; malformed price/absent fees raised untyped Decimal errors. New helper refuses those values and preserves valid signed fills and numeric strings. This is not a full SQL report test or economic acceptance.

Total isolated checks: 7/20 before, 20/20 after. Three reset regression parameters and 12 attribution regression instances authored, not executed. No integrated test or production acceptance claimed.

## Independent regression entry point

verify_arc_offline.sh: bash syntax checked locally (exit 0; length/FNV-1a 3541/f163a9bd). Full runner NOT executed. It requires an already provisioned, disposable QA checkout, locked CPython 3.12 venv, Node 22, npm lock dependencies and functioning unprivileged network namespaces. Do not execute from production checkout, mount live data, copy credentials or set real broker environment. Requires exact candidate SHA, clean Git status and no specified runtime dotenv. Network-isolated execution, separate scratch HOME/TMPDIR, and logs/results outside checkout. The runner covers compilation, full backend, data lake, release compatibility, frontend tests and build. It does not execute physical Safari, Docker smoke, actual host/broker verification, or all CI/security gates. Logs are evidence for review, not permission to deploy. If the isolation preflight fails, stop rather than weakening it.

GitHub Actions previously failed before any reported job steps; dedicated execution machine rejected startup due to empty wallet. Live KITE To-do unavailable; durable tracking fallback retained. No source PR closed, main merged, production deployed, trading authority changed, formal criterion closed or economic lane accepted.
