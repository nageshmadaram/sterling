import pytest
from app.services import pcr_scalp_history_recovery as recovery

def test_manifest_scope_and_exact_approved_contracts(monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(recovery,"Contract",lambda **kw:SimpleNamespace(**kw))
    monkeypatch.setattr(recovery,"Rules",lambda **kw:kw)
    monkeypatch.setattr(recovery,"validate_contract",lambda c:None)
    monkeypatch.setattr(recovery,"validate_rules",lambda r:None)
    c={"underlying":"AXISBANK","expiry":"2026-12-29","symbol":"AXISCE","token":123,"account":"a"}
    manifest={"owner":"u","account":"a","contracts":[c],"extended_allowed":True,"retention_allowed":True,"storage_allowed":True}
    g={"contracts":[{"underlying":"AXISBANK","expiry":"2026-12-29","symbol":"AXISCE","rules":{"lots":1}}]}
    assert recovery.approved_rules(manifest,"u","a",g)=={123:{"lots":1}}
    assert recovery.approved_rules(manifest,"other","a",g) is None
    assert recovery.approved_rules({**manifest,"contracts":[{**c,"symbol":"OTHER"}]},"u","a",g) is None
    assert recovery.approved_rules({**manifest,"contracts":[c,c]},"u","a",g) is None
    assert recovery.approved_rules({**manifest,"retention_allowed":False},"u","a",g) is None

@pytest.mark.asyncio
async def test_recovery_uses_existing_stopped_capture_only_and_reports_remaining(monkeypatch):
    import json
    cid="a"*32
    manifest={"owner":"u","account":"a"}
    rules={123:object()}
    grant={}
    calls=[]
    monkeypatch.setattr(recovery.pipeline,"permission",lambda *a:grant)
    monkeypatch.setattr(recovery,"inventory",lambda *a:([(cid,manifest,rules)],3,6,1,2))
    monkeypatch.setattr(recovery.rec,"session",lambda *a:{"state":"stopped","manifest":manifest})
    monkeypatch.setattr(recovery,"approved_rules",lambda *a:rules)
    monkeypatch.setattr(recovery.storage,"_storage",lambda *a:None)
    monkeypatch.setattr(recovery,"_published",lambda *a:set())
    async def check():pass
    class Connection:
        def execute(self,*a):
            return self
        def fetchone(self):return {"state":"stopped","manifest":json.dumps(manifest)}
    async def publish(owner,account,capture_id,**kw):
        assert (owner,account,capture_id)==("u","a",cid)
        assert await kw["authorize_read"](owner,account,cid)
        assert not await kw["authorize_read"]("other",account,cid)
        assert kw["rules_by_token"]==rules
        kw["publication_guard"](Connection())
        calls.append(capture_id)
        return {"saved":[{"status":"candidate"}]}
    monkeypatch.setattr(recovery.scan,"evaluate_and_publish",publish)
    t=1796103000000
    out=await recovery.recover("u","a",grant,start=t-1000,end=t+1000,now=t+2000,
        check=check,guard=lambda conn:None,session_allowed=lambda *a:True)
    assert calls==[cid] and out["remaining_sessions"]==2 and out["retained_decisions"]==1
    assert out["candidates"]==1 and out["wait"]==0 and not out["live_entry_authorized"]
