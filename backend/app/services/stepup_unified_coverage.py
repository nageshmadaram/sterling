"""Shared completeness labels for real-data research; no invented observations."""
from math import isfinite


def issues_for_coverage(report):
    coverage=report["coverage"]
    issues=[]
    def ratio(n,d):
        return n/d if d else None
    candidate=ratio(coverage["fresh_candidate_observations"],coverage["candidate_observations"])
    paired=ratio(coverage["paired_candidate_observations"],coverage["fresh_candidate_observations"])
    reference=ratio(coverage["ready_reference_observations"],coverage["reference_observations"])
    if candidate is None or candidate<.80:
        issues.append("FRESH_CANDIDATE_COVERAGE_LOW")
    if paired is None or paired<.80:
        issues.append("PAIRED_OPTION_CONTRACT_COVERAGE_LOW")
    if reference is None or reference<.80:
        issues.append("MARKET_REFERENCE_COVERAGE_LOW")
    sector=coverage["sector_mapping_coverage"]
    if sector is None or sector<.80:
        issues.append("SECTOR_MAPPING_COVERAGE_LOW")
    if coverage["identity_quarantined"]:
        issues.append("UNRESOLVED_ECONOMIC_IDENTITIES")
    if coverage["invalid_option_depth"]:
        issues.append("INVALID_OR_STALE_OPTION_DEPTH")
    for side,row in coverage["option_sides"].items():
        requested=row["requested"]
        if not requested:
            issues.append(side+"_OPTION_COVERAGE_ABSENT")
            continue
        valid=requested-row["missing"]-row["invalid_depth"]
        if valid<=0:
            issues.append(side+"_OPTION_VALID_DEPTH_ABSENT")
        elif valid/requested<.80:
            issues.append(side+"_OPTION_VALID_DEPTH_COVERAGE_LOW")
    if report.get("signal_source")=="original":
        supported=report.get("ticker_supported",0)
        seeded=report.get("ticker_seeded",0)
        if not supported or seeded/supported<.80:
            issues.append("ORIGINAL_TICKER_OPENING_COVERAGE_LOW")
        if "ticker_invalid_seeded" in report:
            if not supported or (seeded-report["ticker_invalid_seeded"])/supported<.80:
                issues.append("ORIGINAL_TICKER_VALID_PATH_COVERAGE_LOW")
        if report.get("ticker_invalid_paths"):
            issues.append("ORIGINAL_TICKER_PATH_INVALIDATED")
        if report.get("ticker_blocked_frames",0):
            issues.append("ORIGINAL_TICKER_FEED_GAPS")
        if report.get("ticker_rejected",0):
            issues.append("INVALID_ORIGINAL_TICKER_OBSERVATIONS")
        if report.get("ticker_unsupported"):
            issues.append("ORIGINAL_LADDER_POLICY_UNSUPPORTED")
        if not report.get("ticker_observations"):
            issues.append("ORIGINAL_TICKER_EVIDENCE_ABSENT")
    return issues


def validate_coverage(coverage,frames,requested,missing):
    """Validate counts and denominators before displaying a summary."""
    if not isinstance(coverage,dict):
        raise ValueError("missing capture coverage")
    keys=("candidate_observations","fresh_candidate_observations",
          "paired_candidate_observations","reference_observations",
          "ready_reference_observations","reference_coverage_low_frames",
          "invalid_option_depth","identity_quarantined")
    if any(type(coverage.get(k)) is not int or coverage[k]<0 for k in keys):
        raise ValueError("invalid capture count")
    if not (coverage["paired_candidate_observations"]<=coverage["fresh_candidate_observations"]<=coverage["candidate_observations"]
            and coverage["ready_reference_observations"]<=coverage["reference_observations"]
            and coverage["reference_coverage_low_frames"]<=frames):
        raise ValueError("inconsistent capture denominators")
    sector=coverage["sector_mapping_coverage"]
    if sector is not None and (type(sector) not in (int,float) or not isfinite(sector) or not 0<=sector<=1):
        raise ValueError("invalid sector coverage")
    sides=coverage["option_sides"]
    if set(sides)!={"CE","PE"}:
        raise ValueError("invalid option side coverage")
    for row in sides.values():
        if any(type(row.get(k)) is not int or row[k]<0 for k in ("requested","missing","invalid_depth")):
            raise ValueError("invalid quote count")
        if row["missing"]+row["invalid_depth"]>row["requested"]:
            raise ValueError("inconsistent quote coverage")
    if (sum(r["requested"] for r in sides.values())!=requested
            or sum(r["missing"] for r in sides.values())!=missing
            or sum(r["invalid_depth"] for r in sides.values())!=coverage["invalid_option_depth"]):
        raise ValueError("quote counts do not reconcile")
    return coverage
