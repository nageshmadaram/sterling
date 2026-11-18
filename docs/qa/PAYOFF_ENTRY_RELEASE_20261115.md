# Manual payoff entry — 15 November 2026

Todo ID:419f106ec867. Follow-up to merged PR567/568.

The independently authored payoff workbench existed only as source and a fixture. Extended Options Intelligence now lazy-loads it through an explicit Expiry payoff entry. Existing workspace, book, verified-account and original-capability gates remain. Extended OFF does not expose the entry. No broker API, order ticket or trading authority is added.

Entered assumptions survive research-tab changes and reset with the existing account-keyed shell. The manual screen suppresses the futures-universe queries. Model provenance remains manual-unverified; this navigation change is not independent mathematical or financial certification.

Candidate validation:97 focused research/licence tests passed and the full production TypeScript/Vite build passed after correcting unsupported Testing Library role options. Regression cases cover entry/no broker reads, tab draft retention, account reset, Extended OFF and unverified broker rejection. The mounted browser fixture now opens the payoff at all five widths/light+dark and checks tab retention, no page overflow, and no extra broker reads or writes. Final exact-commit results are recorded in the PR and SHA-bound workspace evidence.

Deployment is separate from source delivery. Running source5cdf0498 must not be replaced before the standard maintenance/backup/inventory gate passes. A fresh rollback snapshot was produced using the installed CLI. Its maintenance proof initially refused because broker inventory was unknown and the frozen release manifest differed from the backup identity. The user reports reconnection; fresh diagnosis is ongoing. No false PASS, broker-free exception, or bypass is authorized by this document.

Verification:1 Log in normally, open authorized Extended Options Intelligence and choose Expiry payoff. 2 Enter an underlying, move to another research tab and return: inputs remain. 3 Change account: previous inputs clear. 4 Turn Extended OFF or lose verified broker status: the payoff entry is unavailable. 5 Confirm build identities and the normal maintenance gate before production deployment.
