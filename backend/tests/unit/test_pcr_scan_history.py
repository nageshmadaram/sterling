from app.services.pcr_scan_history import valid_policy,build_payload
import pytest

T=1796531234567
SCOPE=dict(underlying="NIFTY",exchange="NFO",expiry="2026-12-29",mode="continuation")
CARD={**SCOPE,"side":"call","strike":100,"symbol":"FIXTURECE","spot":101,"ltp":8,
      "max_entry":9,"entry_reference":8.2,"quantity":50,"quote_ms":T-500,"signal_ms":T-100,
      "full_loss_reference":410,"unapproved_extra":"omit"}
RESULT={**SCOPE,"account_id":"a","observations":3,"qualified":False,"live_entry_authorized":False,
        "retention":"transient_memory_only","evaluated_ms":T,"result":{"status":"candidate","reason":None,"card":CARD}}

def make(result=RESULT):
    return build_payload("a",job_id="a"*32,ordinal=1,plan_hash="b"*64,scope=SCOPE,result=result)

def test_exact_compact_candidate_not_raw_provider_payload():
    p=make()
    assert p["strategy"]=="Intraday" and p["subtype"]=="automatic_observation"
    assert p["reply"]["result"]["card"]=={k:v for k,v in CARD.items() if k!="unapproved_extra"}
    assert p["reply"]["result"]["actual_net_pnl"] is None and not p["live"]

def test_wait_has_evaluation_timestamp_without_invented_card():
    p=make({**RESULT,"result":{"status":"wait","reason":"gate failed","card":None}})
    assert p["status"]=="wait" and p["reply"]["result"]["card"] is None
    assert p["reply"]["result"]["evaluated_ms"]==T

def test_invalid_scope_chronology_and_qualification_rejected():
    for change in ({"account_id":"b"},{"observations":2},{"live_entry_authorized":True},{"qualified":True}):
        with pytest.raises(ValueError):make({**RESULT,**change})
    with pytest.raises(ValueError):make({**RESULT,"result":{**RESULT["result"],"card":{**CARD,"quote_ms":T+1}}})

def test_explicit_storage_permission_required():
    policy=dict(retention_allowed=True,publish_allowed=True,storage_root="/archive",min_free_bytes=1024**3,max_db_bytes=2*1024**3)
    assert valid_policy(policy)
    for change in ({"retention_allowed":False},{"publish_allowed":False},{"storage_root":"relative"},{"min_free_bytes":1}):
        assert not valid_policy({**policy,**change})
