import json,gzip
from datetime import datetime,timedelta
from scripts.capture_stepup_reference import parse
from scripts.compare_stepup_php_eod import compare

def page():
    header='<tr>'+''.join('<th>'+s+'</th>' for s in ['Indices','Ltp','signal','Entry','Exit','stoploss','OHL','Last signal'])+'</tr>'
    cells=['1.BSE','100','BUY 10:00:00','100 (Open)','110 (high1)','95','O:100 H:105 L:99','Buy/target :100']
    return 'Updated Time:10:00:00<table>'+header+'<tr>'+''.join('<td>'+s+'</td>' for s in cells)+'</tr></table><table>'+header+'</table>'

def test_dynamic_absence_is_readable_but_never_complete():
    r=parse(page());assert r['layout_readable'] and not r['complete']
    assert r['count']==1 and 'DLF' in r['missing'] and r['rows']['BSE']['entry']==100

def test_broken_layout_and_duplicate_rows_are_not_readable():
    assert not parse(page().replace('stoploss','unknown'))['layout_readable']
    assert not parse(page()+page())['layout_readable']
    assert not parse('<html>Login required</html>')['layout_readable']

def test_partial_comparison_is_explicit_and_does_not_fill_missing(tmp_path):
    day='2026-12-16';r=parse(page());r['response_received']=day+'T16:25:00+05:30'
    x=tmp_path/'s.gz';y=tmp_path/'r'
    x.write_bytes(gzip.compress((json.dumps({'session_date':day,'received_at':day+'T15:35:00+05:30','backend_sha':None,'profile':'p','rows':[dict(r['rows']['BSE'],open=100,active=True),{'symbol':'DLF','active':True}]})+'\n').encode()));y.write_text(json.dumps(r)+'\n')
    import pytest
    with pytest.raises(ValueError):compare(x,y,day)
    result=compare(x,y,day,True)
    assert result['complete_reference_frames']==0 and result['accepted_reference_frames']==1
    assert 'DLF' in result['reference_missing'] and result['reference_complete'] is False
    assert next(r for r in result['rows'] if r['symbol']=='DLF')['reference'] is None

def test_readable_partial_does_not_exhaust_layout_retry(tmp_path,monkeypatch):
    from scripts import capture_stepup_unified_php as m
    now=[datetime.fromisoformat('2026-12-16T10:00:00+05:30')]
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return now[0]
    monkeypatch.setattr(m,'datetime',Clock);monkeypatch.setattr(m,'guard',lambda *a:None)
    monkeypatch.setenv('STERLING_LIVE_EXECUTION','0');monkeypatch.setattr(m.time,'sleep',lambda _:None)
    def capture(_):
        now[0]+=timedelta(seconds=15);return {'complete':False,'layout_readable':True,'missing':['DLF']}
    monkeypatch.setattr(m,'capture',capture)
    out=tmp_path/'out';m.run(out,now[0]+timedelta(minutes=1),m.RESERVE,1,True)
    summary=json.loads((out/'summary.json').read_text());assert summary['reason']=='SCHEDULED_END' and summary['snapshots']==4 and summary['complete_snapshots']==0
