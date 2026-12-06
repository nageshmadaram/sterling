"""Matched eligibility accounting for a fixed comparator and fixed sample.

No selection, fills, optimization, or imputation is performed here.
"""
from math import isfinite

FEATURES = ("net_additions", "net_reductions", "pcr_change", "premium_confirmation")


def comparisons(windows, cost):
    result={}
    admitted=[w for w in windows if w["status"]=="eligible"]
    for feature in FEATURES:
        arm="without_"+feature
        full=[w for w in admitted if w["arms"]["combined_continuation"]]
        reduced=[w for w in admitted if w["arms"][arm]]
        if any(not w["arms"][arm] for w in full):
            raise ValueError("Combined admission is not a subset of omitted-feature admission")
        added=[w for w in reduced if not w["arms"]["combined_continuation"]]
        complete=[w["outcomes"][cost]["net_pnl"] for w in added
                  if w["outcomes"][cost]["status"]=="completed"]
        if not all(type(x) in (int,float) and isfinite(x) for x in complete):
            raise ValueError("Completed sampled outcome is not finite")
        result[feature]={"full_candidates":len(full),"omitted_candidates":len(reduced),
                         "additional_candidates":len(added),
                         "candidate_retention":len(full)/len(reduced) if reduced else None,
                         "additional_completed":len(complete),
                         "additional_missed":sum(w["outcomes"][cost]["status"]=="missed" for w in added),
                         "additional_censored":sum(w["outcomes"][cost]["status"]=="censored" for w in added),
                         "additional_completed_net":sum(complete) if complete else None}
    return result
