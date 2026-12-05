"""Pure subset selection for already validated operator-approved research plans."""

def select_plans(plans, requested=None):
    if not plans or len({(p.underlying,p.exchange,p.expiry,p.mode) for p in plans})!=len(plans):
        raise ValueError("Empty or duplicate approved plans")
    if requested is None:
        return list(plans)
    selected=set(requested)
    if not selected or len(selected)!=len(requested) or not selected.issubset({p.mode for p in plans}):
        raise ValueError("Requested modes must be a distinct subset of approved plans")
    return [p for p in plans if p.mode in selected]
