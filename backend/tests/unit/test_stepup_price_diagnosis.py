from copy import deepcopy
from scripts.diagnose_stepup_php_prices import diagnose
from app.engines.stepup.php_directional import create_php_engine, DEFAULT_PROFILE
from app.api.v1.endpoints.stepup import get_stepup_contract
from fastapi import Response
import pytest

DAY='2026-12-16'


def remote(price, stamp):
    return {'response_received':DAY+'T'+stamp+'+05:30','complete':False,'layout_readable':True,'rows':{
        'ABB':{'direction':'BUY','entry':7434.,'exit':price,'stoploss':7417.,'signal_time':stamp,
            'raw_cells':['ABB','7435','BUY','7434 (Open)',str(price)+' (high1)','7417','O:7434 H:7530 L:7400','Buy/target :7434']}}}


def local(stamp, target=7516):
    return {'session_date':DAY,'received_at':DAY+'T'+stamp+'+05:30','rows':[{'symbol':'ABB','open':7434,'active':True,
        'direction':'BUY','entry':7434,'exit':target,'stoploss':7417,'entry_level':'open','signal_time':'09:15:01'}]}


def test_same_rung_changes_and_geometry_are_conditional_not_causal():
    a=[local('10:00:00'),local('10:00:15')];b=[remote(7499,'10:00:01'),remote(7504,'10:00:16')]
    original=deepcopy((a,b));r=diagnose(a,b,DAY)
    assert (a,b)==original
    assert r['counts']['same_direction_and_entry_rung']==2
    assert r['counts']['same_state_entry_matches']==2 and r['counts'].get('same_state_exit_matches',0)==0
    changed=r['same_rung_changing_values'][0]
    assert changed['rung']==1 and set(changed['observed_values'])=={'7499','7504'}
    assert not r['first_observed_state_mismatches']


def test_future_local_and_stale_local_are_not_used_and_missing_rows_not_filled():
    r=diagnose([local('10:00:10')],[remote(7504,'10:00:01')],DAY)
    assert r['windows']['reference_frames_without_fresh_local']==1
    assert r['counts'].get('paired_changed_reference_rows',0)==0
    r=diagnose([local('09:59:00')],[remote(7504,'10:00:01')],DAY)
    assert r['counts']['unpaired_changed_reference_rows']==1


@pytest.mark.asyncio
async def test_contract_reports_actual_php_profile_and_not_legacy_geometry():
    r=await get_stepup_contract(Response(),None)
    assert r['profile']==DEFAULT_PROFILE and not r['publisher_parity_verified']
    assert r['factors']['stock']['1']=='0.011'
    assert create_php_engine()._level_factors['stock'][1].is_finite()
    assert r['hybrid_exit']['entry_policy']=='unchanged_php'
