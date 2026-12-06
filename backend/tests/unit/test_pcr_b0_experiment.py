from copy import deepcopy
import pytest
from app.engines.pcr import b0_experiment as b
from app.engines.pcr.sampled_replay import ReplayError
from tests.unit.test_pcr_receipt_ablation import sample, PLAN


def policy():
    groups={g:[{"field":sorted(fields)[0],"op":"gte","value":-1e9}] for g,fields in b.FIELDS.items()}
    # Do not require absent IV in the synthetic fixture.
    groups["pcr_iv_dynamics"]=[{"field":"pcr_velocity_per_minute","op":"gte","value":-1e9}]
    return {"version":b.VERSION,"missing_policy":"reject_shared_window","call":groups,"put":deepcopy(groups)}


def run(data=None, p=None):
    return b.evaluate(sample() if data is None else data,{**PLAN,"b0_policy":policy() if p is None else p},lambda *a:True)


def test_six_principles_and_fourteen_matched_arms_share_causal_outcome():
    r=run()
    assert len(r["arms"])==14
    assert all(r["windows"][0]["arms"].values())
    assert set(r["windows"][0]["features"])==set(b.FIELDS)
    for cost in r["costs"]:
        assert all(x["completed"]==1 for x in r["summary"][cost].values())
        assert all(x["candidate_retention"]==1 for x in r["matched_retention"][cost].values())
    assert r["actual_net_pnl"] is None and not r["performance_verified"]


def test_missing_iv_rejects_shared_window_without_imputation():
    p=policy();p["call"]["pcr_iv_dynamics"]=[{"field":"reported_atm_skew_pp","op":"gte","value":0}]
    r=run(p=p)
    assert r["windows"][0]["status"]=="rejected"
    assert all(x["candidates"]==0 and x["observed_net_pnl"] is None for x in r["summary"]["base"].values())
    assert all(x["candidate_retention"] is None for x in r["matched_retention"]["base"].values())


def test_omission_changes_eligibility_not_payoff_and_future_cannot_change_features():
    p=policy();p["call"]["fresh_positioning"][0]["value"]=1e9
    a=run(p=p);w=a["windows"][0]
    assert not w["arms"]["b0"] and w["arms"]["without_fresh_positioning"]
    assert a["matched_retention"]["base"]["fresh_positioning"]["additional_completed"]==1
    d=sample();d[-1][1]["spot"]=9999
    z=run(d,p)
    assert z["windows"][0]["features"]==w["features"]
    assert z["windows"][0]["strike"]==w["strike"]


def test_policy_requires_all_principles_and_both_directions():
    for mutate in (lambda p:p.pop("put"),lambda p:p["call"].pop("price_oi"),
                   lambda p:p.update(missing_policy="zero"),lambda p:p["call"]["price_oi"][0].update(value=float('nan'))):
        p=policy();mutate(p)
        with pytest.raises(ReplayError):run(p=p)


def test_ex_ante_strike_and_trailing_compare_identical_windows_with_later_exits():
    data=sample()
    for i in (6,7):
        identity,frame,receipt=deepcopy(data[0])
        delta=i*2000
        frame['asof_ms']+=delta;frame['spot_asof_ms']+=delta
        for side in ('call','put'):frame['expiries'][0]['rows'][0][side+'_asof_ms']+=delta
        for k in ('requested_ms','payload_available_ms','ready_ms','persisted_ms'):receipt[k]+=delta
        data.append((format(i,'064x'),frame,receipt))
    for _,frame,_ in data:
        row=deepcopy(frame['expiries'][0]['rows'][0]);row['strike']=90
        for side in ('call','put'):
            row[side+'_token']+=10;row[side+'_symbol']='ALT'+row[side+'_symbol']
        frame['expiries'][0]['rows'].append(row)
    plan={**PLAN,'window_size':8,'b0_policy':policy(),
          'b0_comparisons':{'alternative_strike':'one_step_itm','activation_rupees':50,'giveback_rupees':20}}
    r=b.evaluate(data,plan,lambda *a:True)
    comparison=r['windows'][0]['comparison']
    assert comparison['atm_strike']==100 and comparison['alternative_strike']==90
    fixed=comparison['outcomes']['base']['atm_fixed']
    trail=comparison['outcomes']['base']['atm_trailing']
    assert fixed['trigger']=='target' and trail['trigger']=='trail'
    assert fixed['entry_ms']==trail['entry_ms'] and fixed['exit_ms']<trail['exit_ms']
    assert all(x['completed']==1 for x in r['selection_exit_summary']['base'].values())
    assert not r['performance_verified']
