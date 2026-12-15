from types import SimpleNamespace
from pathlib import Path
import gzip,json
import pytest
from app.services import stepup_php_capture as c
from scripts.compare_stepup_php_eod import compare

def test_compressed_frames_preserve_genuine_state_and_refuse_capacity(tmp_path,monkeypatch):
    d={'output':str(tmp_path)};row={'received_at':'2026-12-16T09:15:01+05:30','backend_sha':'pin','rows':[]}
    monkeypatch.setattr(c.shutil,'disk_usage',lambda _:SimpleNamespace(free=c.RESERVE+10*1024**2))
    c.write_frame(d,row);c.write_frame(d,row)
    with gzip.open(tmp_path/'sterling.jsonl.gz','rt') as f:assert [json.loads(x) for x in f]==[row,row]
    before=(tmp_path/'sterling.jsonl.gz').read_bytes()
    monkeypatch.setattr(c.shutil,'disk_usage',lambda _:SimpleNamespace(free=c.RESERVE))
    with pytest.raises(ValueError,match='reserve'):c.write_frame(d,row)
    assert (tmp_path/'sterling.jsonl.gz').read_bytes()==before

def test_one_day_plan_disabled_without_authorization(monkeypatch):
    monkeypatch.delenv('STERLING_PHP_CAPTURE_PLAN',raising=False)
    assert c.plan_for(None,__import__('datetime').datetime.now()) is None

def test_final_comparison_excludes_incomplete_source_and_reports_field_mismatch(tmp_path):
    day='2026-12-16';a={'symbol':'BSE','open':4090,'active':True,'direction':'BUY','entry':4090,'exit':4135,'stoploss':4080}
    x=tmp_path/'s.gz';x.write_bytes(gzip.compress((json.dumps({'session_date':day,'received_at':day+'T15:35:00+05:30','backend_sha':'pin','profile':'p','rows':[a]})+'\n').encode()))
    y=tmp_path/'r';r={'response_received':day+'T16:25:00+05:30','complete':True,'rows':{'BSE':dict(a,exit=4136)}}
    y.write_text(json.dumps(r)+'\n'+json.dumps(dict(r,complete=False))+'\n')
    result=compare(x,y,day);assert result['field_matches']['entry']==1 and result['field_matches']['exit']==0
    assert result['complete_reference_frames']==1 and result['all_fields_match']==0


def test_reference_transient_incomplete_page_is_preserved_and_retried(tmp_path,monkeypatch):
    from scripts import capture_stepup_unified_php as m
    from datetime import datetime,timedelta
    clock=[datetime.fromisoformat("2026-12-16T09:00:00+05:30")]
    class Clock(datetime):
        @classmethod
        def now(cls,tz=None):return clock[0]
    monkeypatch.setattr(m,'datetime',Clock)
    monkeypatch.setattr(m,'guard',lambda *a:None)
    monkeypatch.setattr(m.time,'sleep',lambda _:None)
    monkeypatch.setenv('STERLING_LIVE_EXECUTION','0')
    calls=[]
    def capture(_):
        clock[0]+=timedelta(seconds=15);calls.append(1)
        return {'complete':len(calls)>1,'response_received':clock[0].isoformat()}
    monkeypatch.setattr(m,'capture',capture)
    output=tmp_path/'reference'
    assert m.run(output,clock[0]+timedelta(seconds=60),m.RESERVE,8) is False
    summary=json.loads((output/'summary.json').read_text())
    assert summary['reason']=='SCHEDULED_END' and summary['snapshots']==4 and summary['complete_snapshots']==3
    assert len((output/'snapshots.jsonl').read_text().splitlines())==4

def test_reference_access_denial_stops_without_retry(tmp_path,monkeypatch):
    from scripts import capture_stepup_unified_php as m
    from datetime import datetime,timedelta
    from urllib.error import HTTPError
    monkeypatch.setenv('STERLING_LIVE_EXECUTION','0');monkeypatch.setattr(m,'guard',lambda *a:None)
    calls=[]
    def capture(_):
        calls.append(1);raise HTTPError('https://example.invalid',403,'denied',{},None)
    monkeypatch.setattr(m,'capture',capture)
    assert m.run(tmp_path/'r',datetime.now(m.IST)+timedelta(minutes=1),m.RESERVE,8) is False
    assert len(calls)==1
