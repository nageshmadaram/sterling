# Apex causal recent-opportunity ranking

Optional server setting `settings.ranking_window_ms` enables a recent
eligible-candidate ranking gate. It must be positive, no greater than
max_age_ms, and at most 5,000 ms. Omit it to preserve the original runtime.
Score = observed premium velocity / executable round-trip book friction;
ties use directional underlying return, friction, capital and token.
This score has units of inverse seconds, not probability or net expectancy.

The current eligible observation may enter only if ranked first. No waiting,
future observations or stale peer orders are used. Peers are removed when
their contract becomes ineligible, their underlying updates, their freshness
window expires, or capture continuity fails. Static eligibility is separate
from portfolio capacity; a held or unaffordable-after-reservations peer can
veto another entry. This is a conservative heuristic, not globally optimal
allocation. The first observed eligible candidate can still enter immediately.

Independent episode reconstruction retains lower-ranked opportunities and
their rank metadata. Scenario.require_top_rank can compare the fixed cohort
with and without the rank veto. Unknown rank evidence rejects gated
comparisons. Per-signal summaries report ABSTAIN separately from execution NO_FILL;
portfolio ledgers distinguish RANK_REJECTED. Recorded signal ranks are
exposed only after causal reconstruction reproduces the features and rank. This is not full counterfactual discovery
or a validated predictive model. No live trading authority.
