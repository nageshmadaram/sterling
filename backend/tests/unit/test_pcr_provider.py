from types import SimpleNamespace
import pytest
from app.services.pcr_provider import Scope, select
from app.services.research_workspace import ResearchError


@pytest.mark.asyncio
async def test_bound_reader_rechecks_scope_and_reports_unknown_rights():
    scope=Scope('kite','u','a');calls=[]
    async def check(s):calls.append(s)
    async def master(venue):return [{'exchange':venue}]
    r=select('kite',scope,SimpleNamespace(get_pcr_instrument_master=master),check)
    payload=await r.master('NFO')
    assert payload.require_scope(scope)==[{'exchange':'NFO'}]
    assert calls==[scope,scope]
    assert not payload.normalized_strategy_evidence
    assert not r.capabilities.entitlement_verified and not r.capabilities.retention_verified
    with pytest.raises(ResearchError):payload.require_scope(Scope('kite','u','b'))
    with pytest.raises(ResearchError):select('dhan',scope,None,check)
    with pytest.raises(ResearchError):await r.start_passive((1,),capacity=10,duration_ms=1000)


@pytest.mark.asyncio
async def test_revocation_after_read_suppresses_payload():
    scope=Scope('kite','u','a');checks=[]
    async def check(s):
        checks.append(s)
        if len(checks)>1:raise ResearchError('revoked')
    async def master(venue):return []
    r=select('kite',scope,SimpleNamespace(get_pcr_instrument_master=master),check)
    with pytest.raises(ResearchError):await r.master('NFO')
