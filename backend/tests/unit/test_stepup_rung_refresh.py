from dataclasses import replace
from decimal import Decimal as D
from pathlib import Path
from copy import deepcopy
import json
import pytest
from app.engines.stepup.hybrid_exit import EXIT_GEOMETRY, LEGACY_EXIT_GEOMETRY, EXIT_GEOMETRIES, exit_plan, HybridExitBook
from app.engines.stepup.php_directional import create_php_engine
from app.engines.stepup.engine import V4_FACTORS
from scripts.audit_stepup_rung_refresh import audit

DAY='2026-12-16'


def s(symbol, opening, direction, rung):
    e=create_php_engine()
    e.seed_from_open_bar(symbol=symbol,session_date=DAY,session_open=opening,bar0_close=opening,ts='09:15:01')
    return e._build_state(symbol,e.get_state(symbol).instrument_type,DAY,D(str(opening)),direction,rung,'13:00:00',None,'13:00:00',None,None)


@pytest.mark.parametrize('symbol,opening,direction,rung,expected',[
    ('LT',4265.9,'BUY',1,4346), ('ADANIENT',2444,'SELL',-1,2399),
    ('BANKNIFTY',63753,'SELL',-3,62991), ('SENSEX',84124.57,'SELL',-3,83119),
    ('HDFCBANK',869.3,'BUY',1,886), ('JSWSTEEL',1299,'BUY',1,1323)])
def test_observed_grid_prices_without_changing_php_entries(symbol,opening,direction,rung,expected):
    state=s(symbol,opening,direction,rung);before=deepcopy(state);frozen=deepcopy(V4_FACTORS)
    assert exit_plan(state)['target']==expected
    assert state==before and V4_FACTORS==frozen
    assert state.entry_price==create_php_engine()._level(D(str(opening)),rung,state.instrument_type)


def test_target_latches_until_next_php_signal_and_old_geometry_is_replayable(monkeypatch):
    state=s('LT',4265.9,'BUY',1);book=HybridExitBook(DAY)
    book.observe(state,[],float(state.entry_price)+1,'13:00:00',seed=True)
    target=book.current['LT'].target
    monkeypatch.setitem(EXIT_GEOMETRIES[EXIT_GEOMETRY]['stock'],2,D('.02'))
    book.observe(state,[],float(state.entry_price)+2,'13:00:01')
    assert book.current['LT'].target==target==4346
    assert exit_plan(state,LEGACY_EXIT_GEOMETRY)['target']==4345
    with pytest.raises(ValueError):exit_plan(state,'unknown')


def row(sym,stamp,entry,target,status):
    return {'symbol':sym,'direction':'BUY','entry':entry,'exit':target,'stoploss':entry-10,'signal_time':stamp,'ltp':entry+1,
        'raw_cells':[sym,str(entry+1),'BUY',str(entry)+' (Open)',str(target)+' (high1)',str(entry-10),'O:1000 H:1030 L:990',status]}


def test_audit_separates_refresh_from_quotes_and_does_not_bridge_absent_rows(tmp_path):
    frames=[{'response_received':DAY+'T12:00:00+05:30','complete':True,'rows':{x:row(x,'09:15:23',1000,1009,'bought at:1000 09:15:23') for x in ('LT','ABB')}},
        {'response_received':DAY+'T12:00:15+05:30','complete':True,'rows':{x:row(x,'12:00:10',1000,1011,'bought at:1000 12:00:10') for x in ('LT','ABB')}}]
    f=tmp_path/'snapshots.jsonl';f.write_text(''.join(json.dumps(x)+'\n' for x in frames))
    result=audit([f],DAY)
    assert result['post_refresh_anchor']=='12:00:10'
    assert result['synchronized_refreshes'][0]['count']==2
    assert result['counts'].get('price_changes_without_signal_clock_change',0)==0
    assert result['counts']['numeric_entry_or_exit_changes']==2
    assert result['initial_snapshot_rounding_constraints'][0]['nonempty']
    assert result['initial_snapshot_rounding_constraints'][0]['lower_inclusive'] != result['rounding_constraints'][0]['lower_inclusive']
    # A missing intervening frame prevents an observed transition assertion.
    frames.insert(1,{'response_received':DAY+'T12:00:05+05:30','layout_readable':True,'rows':{'LT':frames[0]['rows']['LT']}})
    frames[-1]['rows']['ABB'].update(direction='SELL')
    frames[-1]['rows']['ABB']['raw_cells'][7]='buy/stoploss at990'
    f.write_text(''.join(json.dumps(x)+'\n' for x in frames))
    assert audit([f],DAY)['counts'].get('reversal_changes',0)==0
