from dataclasses import replace
from datetime import datetime,date,timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo
import pytest
from app.engines.vector.journal import Entry,Progress,Journal,scope_key
from app.engines.vector.publication import Approval,signals

T=datetime(2026,12,4,10,tzinfo=ZoneInfo('Asia/Kolkata'))
MS=int(T.timestamp()*1000)
SHA='a'*40


def entry(**kwargs):
    e=Entry('episode','FIXTURE','STOCK','MID_VCP','INTRADAY','CE',2,
        'FIXTURE-CE',100,'2026-12-31',MS,MS+5000,10.1,10,101,99,25,'scan:option',
        25,1,T.date().isoformat(),100,'source:geometry',{'facts':{'fixture':True}})
    return replace(e,**kwargs)


def approval(**kwargs):
    a=Approval(scope_key('owner','account'),SHA,'synthetic-receipt',T-timedelta(seconds=1),
               T+timedelta(hours=1),(('MID_VCP','source:geometry','scan:option'),))
    return replace(a,**kwargs)


class Feed:
    def __init__(self,**changes):
        self.underlyings={1:SimpleNamespace(symbol='FIXTURE',asset='STOCK')}
        self.spot=SimpleNamespace(price=101,exchange_at=T+timedelta(seconds=1))
        q=dict(token=2,symbol='FIXTURE-CE',side='CE',strike=100,expiry=date(2026,12,31),
            lot_size=25,bid=10,ask=10.1,bid_quantity=25,ask_quantity=25,exchange_at=T+timedelta(seconds=1))
        q.update(changes)
        self.books=(SimpleNamespace(**q),)
    def paired(self,*args,**kwargs):
        return self.spot,self.books


def run(rows,**kw):
    args=dict(approval=approval(),release=SHA,now=T+timedelta(seconds=2),feed=Feed(),
        scan_policy=SimpleNamespace(max_pair_skew_seconds=2,max_chase_pct=3),
        policies={('FIXTURE','MID_VCP'):SimpleNamespace(last_holding_date=T.date(),
             max_premium_cost=1000,max_spread_pct=5,max_strike_distance_pct=5,max_age_seconds=5)},
        entry_allowed=True,max_age_seconds=5)
    args.update(kw)
    return signals('owner','account',rows,**args)


@pytest.fixture
def ledger(tmp_path):
    j=Journal(tmp_path/'vector.sqlite3'); sid,_=j.admit('owner','account',entry())
    return j,sid


def test_valid_approved_buy(ledger):
    j,sid=ledger
    row=run(j.recent('owner','account'))[0]
    assert row['status']=='ENTRY' and row['researchOnly'] is False
    assert row['quote']['bid']==10 and row['signalId']==sid


@pytest.mark.parametrize('change',[{'ask':10.2},{'ask_quantity':24},{'symbol':'WRONG'},{'exchange_at':T-timedelta(seconds=1)}])
def test_invalid_quote_never_entry(ledger,change):
    j,_=ledger
    assert run(j.recent('owner','account'),feed=Feed(**change))[0]['status']!='ENTRY'


def test_approval_matches_scope_release_and_revision(ledger):
    j,_=ledger; rows=j.recent('owner','account')
    assert run(rows,release='b'*40)==[]
    assert run(rows,approval=approval(scope=scope_key('other','account')))==[]
    assert run(rows,approval=approval(allowed=(('MID_VCP','wrong','scan:option'),)))==[]
    assert run(rows,approval=approval(valid_from=T+timedelta(seconds=1)))==[]


def test_expired_entry_and_gate(ledger):
    j,_=ledger; rows=j.recent('owner','account')
    assert run(rows,entry_allowed=False)[0]['status']=='TRACKING'
    assert run(rows,now=T+timedelta(seconds=5))[0]['status']=='TRACKING'


def test_missing_book(ledger):
    j,_=ledger; feed=Feed();feed.books=()
    row=run(j.recent('owner','account'),feed=feed)[0]
    assert row['status']=='UNCONFIRMED' and 'quote' not in row


def test_persisted_exit_without_price(ledger):
    j,sid=ledger
    j.append('owner','account',sid,Progress(1,MS+1000,'EXIT','HOLDING_DEADLINE_MISSED'))
    row=run(j.recent('owner','account'))[0]
    assert row['status']=='EXIT' and row['exitBid'] is None
    assert not j.open_entries('owner','account')


def test_legacy_row_cannot_be_published(tmp_path):
    j=Journal(tmp_path/'legacy.sqlite3')
    j.admit('owner','account',entry(source_revision=None,source_evidence=None,trigger_level=None))
    assert run(j.recent('owner','account'))==[]


@pytest.mark.parametrize('partial,expected',[(False,'ENTRY'),(True,'TRACKING')])
def test_initial_unknown_structure_or_partial_exit(ledger,partial,expected):
    j,sid=ledger
    p=Progress(1,MS+1000,'UNCONFIRMED','STRUCTURE_UNKNOWN',None,101,
        {'state':{'partial_taken':partial,'awaiting_fresh_setup':False,
                   'option_protection_reference':None,'remaining_lots':1,'original_lots':1}})
    j.append('owner','account',sid,p)
    assert run(j.recent('owner','account'))[0]['status']==expected
