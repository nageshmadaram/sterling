"""Causal, signal-only ORT management observations.

Noa #9815: after a range completes, wait for reverse Model #1 or ride.
#11037/#7566: book profits/partials at range completion.
#5388/#5450/#5454/#8921: another pair's completion can create renewed SMT.
Keep these alternatives distinct. Reverse geometry is a research mapping.
No orders, fills, P&L, position sizing or assumed intrabar ordering.
"""


def management(parent, primary, opposite, index, cutoff, first_model_close):
    start=parent["confirmation_minute"]+5
    stop,target=parent["stop"],parent["target"]
    direction=1 if parent["side"]=="CE" else -1
    other_target=parent.get("opposite_range_low")
    index_target=parent.get("index_range_high" if direction==1 else "index_range_low")
    completed={}
    events=[]
    fixed="OPEN_OR_UNOBSERVED"
    ride="WATCHING"
    purges=[]
    for m in range(start,cutoff,5):
        b=primary.get(m)
        if b is None:
            if fixed=="OPEN_OR_UNOBSERVED":
                fixed="COVERAGE_GAP"
            ride="COVERAGE_GAP"
            break
        hit_stop=b.low<=stop
        hit_target=b.high>=target
        # A stop and first own-target touch on the same candle are unordered.
        if hit_stop:
            if fixed=="OPEN_OR_UNOBSERVED":
                fixed="AMBIGUOUS_SAME_BAR" if hit_target else "STOP_TOUCHED"
            observed_stop="AMBIGUOUS_SAME_BAR" if hit_target and "primary" not in completed else "STOP_TOUCHED"
            if ride!="COVERAGE_GAP":
                ride=observed_stop
            events.append({"kind":observed_stop,"minute":m})
            break
        if hit_target and "primary" not in completed:
            completed["primary"]=m
            fixed="TARGET_TOUCHED"
            events.append({"kind":"OWN_RANGE_COMPLETED","minute":m,"level":target})
        other=opposite.get(m)
        idx=index.get(m)
        if other is None or idx is None:
            # The fixed-target observation remains valid, but correlated
            # management cannot bridge missing five-minute bars.
            if ride!="COVERAGE_GAP":
                events.append({"kind":"CORRELATED_COVERAGE_GAP","minute":m})
            ride="COVERAGE_GAP"
            continue
        if ride=="COVERAGE_GAP":
            continue
        if other_target is not None and other.low<=other_target and "opposite" not in completed:
            completed["opposite"]=m
            events.append({"kind":"OPPOSITE_RANGE_COMPLETED","minute":m,"level":other_target})
        if index_target is not None and (idx.high>=index_target if direction==1 else idx.low<=index_target) and "index" not in completed:
            completed["index"]=m
            events.append({"kind":"INDEX_RANGE_COMPLETED","minute":m,"level":index_target})
        # Only consider a reverse purge after completion is observable.
        # A completed candle's high may establish a candidate pivot;
        # the original Model #1 body-close algorithm is mirrored.
        if completed and m>=min(completed.values()):
            prev=primary.get(m-5)
            if prev is not None and b.high>=prev.high:
                purges.append(m)
            purges=[p for p in purges if m-p<=20]
            for p in purges:
                if p>=m:
                    continue
                if first_model_close(primary,p,m,-1)!=m:
                    continue
                # Opposite premium and index must confirm the reverse
                # direction on the same or earlier closed candle.
                a=first_model_close(opposite,p,m,1)
                i=first_model_close(index,p,m,-direction)
                if a is None or i is None or max(a,i,m)!=m:
                    continue
                events.append({"kind":"REVERSE_MODEL_ONE_RESEARCH","minute":m,
                               "purge_minute":p,"close_reference":b.close,
                               "confirmation_minutes":{"primary":m,"opposite":a,"index":i}})
                ride="REVERSE_MODEL_ONE_RESEARCH"
                break
            if ride=="REVERSE_MODEL_ONE_RESEARCH":
                break
            ride="RANGE_COMPLETE_WATCH_REVERSE"
    # The reverse alternative may finish before the primary target.
    # Independently finish the fixed-target observation to avoid conflation.
    if fixed=="OPEN_OR_UNOBSERVED":
        for m in range(start,cutoff,5):
            b=primary.get(m)
            if b is None:
                fixed="COVERAGE_GAP"
                break
            s,t=b.low<=stop,b.high>=target
            if s or t:
                fixed="AMBIGUOUS_SAME_BAR" if s and t else "STOP_TOUCHED" if s else "TARGET_TOUCHED"
                break
    return {"fixed_range_outcome":fixed,"reverse_watch":ride,
            "range_completion_minutes":completed,"events":events,
            "profile":"NOA_RANGE_MANAGEMENT_RECONSTRUCTION",
            "author_verified":False,"live_execution":False}
