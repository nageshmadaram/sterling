# Snapback nonfinite capital and feasibility guard — 27 November 2026

PR #868. Source before cccbc2a213a826fb7a4704916c19f8cf5b0abbcc, after 232b083346be415f8d67cedb3d20cb540613a21d, regression tests f21d4f183c11015dd0f444d88fd3b14e37f19a68. IEEE NaN makes ordered risk comparisons false and positive infinity can imply unlimited available funds, loss budget or attainable target. Reject nonfinite values before cost estimation and return a finite rejected plan; zero or negative available capital/day loss also refuses.

Executed Python 3.13.5 isolated source-fragment test: exact build_trade_plan text matched remote length/FNV-1a (before 4222/2541befb, after 4413/e94be617). Fragment SHA256 before 418e435ce9eb938a4cf8479d4990fccc6dc8fefdd0d7dded8b3569f737fbf249, after 07efd2ee0e4c4f2065e5aa0566c5db39ea2778993a17401d018eb5628c38683f. Local probe SHA256 3e70cc03aac4dea95f5ebb70bfbc409791c84670510239e56f9592f90dbd4041; stdout SHA256 15942754a6726da0d3cc05b9538cf64e7d01764e839cdcbca273eae3fb2596a5. Actual source planning function executed with fixture model objects, fixed cost estimate (1.8 points and 40 INR fees), target formula and ceiling evaluator. No full app imports, provider calls, production or live trading.

| Test | Before | After |
|---|---|---|
| Normal valid plan | PASS | PASS |
| Cash NaN | FAIL: quantity 50 | PASS: quantity 0 |
| Cash +inf | FAIL: quantity 50 | PASS: quantity 0 |
| Cash -inf, zero, negative | 3 PASS | 3 PASS |
| Day loss NaN | FAIL: quantity 50 | PASS: quantity 0 |
| Day loss +inf | FAIL: quantity 50 | PASS: quantity 0 |
| Day loss -inf, zero, negative | 3 PASS | 3 PASS |
| Ceiling NaN | FAIL: nonfinite output | PASS: finite rejection |
| Ceiling +inf | FAIL: quantity 50 | PASS: quantity 0 |
| Ceiling -inf | FAIL: nonfinite output | PASS: finite rejection |
| Ceiling zero, insufficient capital, insufficient day risk | 3 PASS | 3 PASS |

Total 10/17 before, 17/17 after. Nine new parameterized application regression cases authored, not run. No new formal dossier closure or economic acceptance. Full integrated regression and actual market evidence remain required.
