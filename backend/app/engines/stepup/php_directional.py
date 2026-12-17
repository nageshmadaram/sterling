"""PHP-only ladder candidates. No publisher signals or per-symbol overrides.
Candidate geometry derives from the December 14 displayed rung observations.
Outer rungs are extrapolated hypotheses; no profitability or universal formula claim.
"""
from decimal import Decimal as D
from copy import deepcopy
from .engine import StepUpLadderEngine, V4_FACTORS

DEFAULT_PROFILE = "dec14_refine_central_s0_t1_o0"

def extend(rungs, limit=8):
    r = dict(rungs)
    while min(r) > -limit:
        k = min(r)
        r[k-1] = r[k] + (r[k] - r[k+1])
    while max(r) < limit:
        k = max(r)
        r[k+1] = r[k] + (r[k] - r[k-1])
    return r

GEOMETRY = {
    "stock": extend({-3:D("-.0283"),-2:D("-.01855"),-1:D("-.010995"),
                     1:D(".011"),2:D(".019")}),
    "index": extend({-4:D("-.009366"),-3:D("-.006985"),-2:D("-.004595"),
                     -1:D("-.0023"),1:D(".0023"),2:D(".0046"),3:D(".006985"),4:D(".009366")}),
}

def compound(base):
    return {k: (1+base if k>0 else 1-base)**abs(k)-1 for k in range(-8,9) if k}

PROFILES = {
    "frozen": deepcopy(V4_FACTORS),
    "extended_v4": {kind:extend(r) for kind,r in V4_FACTORS.items()},
    "geometry_dec14": GEOMETRY,
    "compound_110_023": {"stock":compound(D(".011")),"index":compound(D(".0023"))},
}

# Narrow, globally shared geometry sensitivity; not a proven proprietary formula.
from itertools import product as _product
from copy import deepcopy as _copy_profile
_REFINED_STOCK = {
    "central": {},
    "lower": {-1:D("-.011"),-2:D("-.018618"),-3:D("-.028357"),1:D(".010981"),2:D(".018728")},
    "upper": {-1:D("-.0109904"),-2:D("-.018500"),-3:D("-.028252"),1:D(".011006"),2:D(".019240")},
}
REFINEMENT_POLICIES = {}
for _variant,_inclusive,_target_inclusive,_tie_sell in _product(_REFINED_STOCK,(True,False),(True,False),(False,True)):
    if _variant=="central" and _inclusive and _target_inclusive and not _tie_sell:
        continue
    _name=f"dec14_refine_{_variant}_s{int(_inclusive)}_t{int(_target_inclusive)}_o{int(_tie_sell)}"
    _factors=_copy_profile(GEOMETRY)
    _factors["stock"].update(_REFINED_STOCK[_variant])
    PROFILES[_name]=_factors
    REFINEMENT_POLICIES[_name]=(_inclusive,_target_inclusive,_tie_sell)

# Experimental Dec17 geometry; no publisher input or date/clock switches.
# Outer rungs are extrapolations, not validated publisher levels.
PROFILES["compound_088_022_research"] = {
    "stock": compound(D(".0088")), "index": compound(D(".0022")),
}
REFINEMENT_POLICIES["compound_088_022_research"] = REFINEMENT_POLICIES[DEFAULT_PROFILE]

# Prior Dec16 descriptive stock third-rung map; experimental, not proven universal.
PROFILES["compound_088_022_stock_third_0935_research"] = deepcopy(PROFILES["compound_088_022_research"])
for _third_rung in (-3, 3):
    PROFILES["compound_088_022_stock_third_0935_research"]["stock"][_third_rung] = compound(D(".00935"))[_third_rung]
REFINEMENT_POLICIES["compound_088_022_stock_third_0935_research"] = REFINEMENT_POLICIES[DEFAULT_PROFILE]

# Use the same factory for live state and historical reconstruction.
def create_php_engine(profile=None):
    name=DEFAULT_PROFILE if profile is None else profile
    inclusive,target_inclusive,tie_sell=REFINEMENT_POLICIES.get(name,(True,True,False))
    return StepUpLadderEngine(inclusive_stop=inclusive,php_quirks=True,
                              level_factors=PROFILES[name],regular_session_only=True,
                              inclusive_target=target_inclusive,opening_tie_sell=tie_sell,
                              stop_band_from_trigger=True)
