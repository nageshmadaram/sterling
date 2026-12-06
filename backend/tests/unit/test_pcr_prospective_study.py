"""Chronology tests use synthetic clocks and no broker or durable operator data."""
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo
import pytest
from app.engines.pcr import prospective_study as study

IST=ZoneInfo('Asia/Kolkata')
PLAN={'test_from':'2026-11-23','require_prospective_test':True}
START=int(datetime(2026,11,23,tzinfo=IST).timestamp()*1000)
REGISTERED=START-1000

def observation(source=START+1000):
    return ('a'*64,{'asof_ms':source},{'version':1,'origin':'rest_payload_available_after_reader',
        'wire_receipt_known':False,'oi_event_time_known':False,'requested_ms':source,
        'payload_available_ms':source+10,'ready_ms':source+20,'persisted_ms':source+30})

def evaluate(rows,plan=PLAN):
    return study.evidence(plan,REGISTERED,rows,now_ms=START+10000,timezone=IST)

def test_registration_uses_midnight_ist_and_is_strictly_before_start():
    assert study.test_start_ms(PLAN,IST)==int(datetime.fromisoformat('2026-11-22T18:30:00+00:00').timestamp()*1000)
    study.validate_registration(PLAN,START-1,IST)
    for created in [START,START+1]:
        with pytest.raises(ValueError,match='before its test date'):study.validate_registration(PLAN,created,IST)
    for value in [None,1,'true']:
        with pytest.raises(ValueError):study.validate_registration({**PLAN,'require_prospective_test':value},REGISTERED,IST)

def test_original_receipts_checked_without_claiming_independence_or_performance():
    result=evaluate([observation(),observation(START+2000)])
    assert result['receipt_checked_observations']==result['test_observations']==2
    assert result['status']=='registration_and_receipts_checked'
    assert result['independent_unseen_test_verified'] is result['performance_verified'] is False

def test_empty_and_legacy_results_are_explicitly_not_prospective_evidence():
    result=evaluate([])
    assert result['status']=='no_test_observations' and result['receipt_checked_observations']==0
    legacy=evaluate([('a',{},None)],{'test_from':'2026-11-23'})
    assert legacy['status']=='not_required' and legacy['required'] is False

@pytest.mark.parametrize('change',[
    {'requested_ms':REGISTERED-1},{'persisted_ms':START+10001},
    {'ready_ms':START+900},{'requested_ms':True},
    {'origin':'imported'},{'wire_receipt_known':True},
])
def test_rejects_backfill_future_regression_boolean_or_substitute_receipts(change):
    row=deepcopy(observation());row[2].update(change)
    with pytest.raises(ValueError):evaluate([row])

def test_rejects_missing_receipts_pretest_sources_and_overlapping_acquisitions():
    for rows in [[('a',{'asof_ms':START+1000},None)], [observation(START-1)],
                 [observation(START+1000),observation(START+1001)]]:
        with pytest.raises(ValueError):evaluate(rows)
