# Explicit percentage stress research

Todo ID: 419f106ec867

This original Phase 2 feature extends the manual expiry scenario matrix. It is
prepared on `feat/research-stress-grid-20261116` from main
`021e462b7f9bcdf8b1dbfa8b7c340b0d23b07715`. This document records implementation
and acceptance requirements; it does not claim merge, deployment, independent
financial/security approval, or authenticated broker acceptance.

## Manual input contract

- Reference price is explicitly entered, positive, at most INR100,000,000 and
  exactly representable by the existing eight-decimal model. No market value is
  supplied or fetched.
- Enter 1–24 distinct percentage changes between -100% and +1000%, with up to
  four decimal places. Neither zero change nor any suggested shock is inserted.
- Each generated expiry price is `reference * (1 + change / 100)`. Calculation
  uses scaled integers. Nonintegral eight-decimal results, values above the
  price limit, and values that cannot round-trip through the existing numeric
  model are rejected. No tick size, distribution or rounding is assumed.
- Input order is retained. There is no partial grid after an invalid input.
- Preview changes no scenarios. Use is explicit; existing scenario text requires
  replacement confirmation, including when that text is currently invalid.
  Cancellation preserves it. Editing either assumption or the scenario field
  invalidates pending confirmation.
- Importing a configuration or replacing leg templates clears stress drafts.
  The existing account-keyed parent clears all workbench state on account change;
  research-tab switches retain it. No storage or network access is added.

## Precision and compatibility repairs

Manual monetary text is checked before accepting its numeric representation.
For example, `100.000000000000001` must not silently become100. Valid trailing
zeros and exact scientific notation remain accepted by monetary fields.
The comma-separated scenario field retains its existing plain-decimal syntax.

Configuration import checks number spellings in the original valid JSON before
accepting rounded `JSON.parse` numbers. Whole quoted strings, including escaped
characters, are skipped. The schema's numeric fields are integers or amounts
with up to eight decimal places. Duplicate scenario prices are rejected to match
the evaluator. Existing version1 fields and `manual-unverified` provenance remain
unchanged; exports save resulting expiry prices, not hidden helper state.

Tiny imported prices are rendered as plain decimals, so `1e-8` becomes
`0.00000001` in the scenario field and remains editable/exportable. The expiry
payoff formula, analytical unbounded tails, fees, Classic frontend, research
backend endpoints, credentials, execution and trading controls are unchanged.

## Verification

1. In a build containing this branch, use normal login and an authorized broker
   account, enable Extended and open Options Intelligence > Expiry payoff.
2. Complete valid manual legs. Open the stress builder, enter reference100 and
   changes `-10,0,+10`. Preview must be90,100,110; existing scenarios stay intact
   until Use and confirmation. Cancellation must retain the original text.
3. Inspect per-leg/portfolio results; export and restore JSON. Provenance remains
   manual-unverified. Import a price of0.00000001; it must remain editable and
   re-exportable. Excess precision must be refused, without a rounded result.
4. Switch research tabs, then accounts: drafts persist across tabs and clear on
   account change. Extended OFF and disconnected account gates remain in force.
5. Check320/375/768/960/1440 widths, light/dark, keyboard confirmation,
   horizontal containment, accessibility and absence of broker requests.

## Validation and promotion

At document preparation, all93 targeted tests passed across seven files covering
payoff mathematics, percentage shocks, scenario/configuration admission, mounted
workbench and account isolation. An initial runner setup failed after an older
temporary dependency directory disappeared; a fresh `npm ci` from the unchanged
lockfile restored Vitest5.0.3, and the complete targeted run passed. Initial
failure evidence is retained; it is not counted as a passing run.

Run production build, the full frontend regression and integrated research
browser suite on the final commit. Save SHA-bound logs and browser artifacts and
report actual results in the PR and live To-do. Keep the PR draft pending
independent numerical/security review and release acceptance. No hosted CI,
production click-through, live data verification or deployment is implied.
