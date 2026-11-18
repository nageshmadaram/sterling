"""Synthetic loopback-only browser backend. Never imported by production main.
Runs actual research HTTP routes and SQLite store with disposable data and no broker keys.
"""
import os
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from types import SimpleNamespace
import time

os.environ['STERLING_UNDER_TEST']='1'
os.environ['STERLING_DB_PATH']=str(Path(tempfile.mkdtemp(prefix='sterling-research-browser-'))/'research_test.db')
os.environ['ENVIRONMENT']='test'
os.environ['STERLING_SECRET_KEY']='browser-fixture-only-'+('a'*48)
os.environ['STERLING_JWT_SECRET']='browser-fixture-only-'+('b'*48)
from app.core import runtime_env
from tests.hermetic_env import isolate_dotenv
isolate_dotenv(runtime_env)
from fastapi import FastAPI, HTTPException
from app.api.v1.endpoints import kite, research_workspace as endpoint
from app.services import db, research_workspace as store
from app.services.research_participants import COLUMNS,parse_report
from app.core.auth import get_current_user

app=FastAPI()
app.include_router(endpoint.router,prefix='/api/v1/kite')
app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(user_id='fixture-owner',view='')
state={'account':'broker-a','count':0,'base':int(time.time()*1000)}
db._available=True
endpoint.accounts.get=lambda owner,account:object() if owner=='fixture-owner' and account in ('broker-a','broker-b') else None


def expiry():return (datetime.now(store.IST).date()+timedelta(days=9)).isoformat()


class Broker:
    async def get_research_contract_metadata(self,keys):
        return {key:{'expiry':expiry(),'strike':int(key.split('OPT')[1][:-2]),'lot_size':50,'instrument_token':1000+i,'instrument_type':key[-2:],'segment':key[:3]+'-OPT'} for i,key in enumerate(keys)}
    async def get_research_futures_universe(self,exchange):
        name='NIFTY' if exchange=='NFO' else 'SENSEX'
        rows=[{'name':name,'exchange':exchange,'segment':exchange+'-FUT','instrument_type':'FUT','tradingsymbol':name+suffix,'expiry':(datetime.now(store.IST).date()+timedelta(days=d)).isoformat()} for suffix,d in [('NEAR',9),('FAR',40)]]
        return {'exchange':exchange,'source':'authenticated_broker_instrument_master','listing_scope':'all_rows_in_returned_broker_master','count':2,'master_rows':2,'instruments':rows}
    async def get_quote(self,keys):
        return {key:{'last_price':100 if key.startswith(('NSE:','BSE:')) else 102 if 'NEAR' in key else 105,'oi':1000,'timestamp':datetime.now(store.IST).isoformat()} for key in keys}
    async def search_instruments(self,name,exchange,limit):
        return [r|{'instrument_token':123} for r in (await self.get_research_futures_universe(exchange))['instruments'] if r['tradingsymbol']==name]
    async def get_historical(self,token,interval,start,end,continuous=False,oi=True):
        day=start[:10]
        return {'candles':[[day+'T09:15:00+0530',100,102,99,101,500,2000],[day+'T09:30:00+0530',101,103,100,102,800,2100]]}


async def run(user,fn,*,expected_account_id=None):
    if expected_account_id!=state['account']:raise HTTPException(409,'Fixture account changed')
    return await fn(Broker())
kite._run=run


async def payload(underlying,user,*,research,account_id):
    if account_id!=state['account']:raise HTTPException(409,'Fixture account changed')
    count=min(state['count'],2);stamp=state['base']-120000+count*60000;state['count']+=1
    rows=[]
    for strike in (90,100,110):
        rows.append({'strike':strike,'call':{'oi':100+count*10,'iv':20,'ltp':5+count,'volume':[100,200,500][count],'symbol':f'OPT{strike}CE','quote_timestamp_ms':stamp},'put':{'oi':200,'iv':None,'ltp':6,'volume':[100,200,400][count],'symbol':f'OPT{strike}PE','quote_timestamp_ms':stamp}})
    return {'account_id':account_id,'research_adapter_version':1,'option_exchange':'BFO' if underlying=='SENSEX' else 'NFO','spot':100,'oldest_quote_timestamp_ms':stamp,'chain':{expiry():rows}}
kite._option_chain_payload=payload


@app.get('/api/v1/kite/status')
def status():return {'account_id':state['account'],'connected':True}


@app.get('/health')
def health():return {'fixture':True}


@app.post('/fixture/reset')
def reset():
    path=Path(db._DB_PATH)
    if not db.is_disposable_path(str(path)):raise RuntimeError('Refuse non-test DB')
    path.unlink(missing_ok=True)
    state.update(account='broker-a',count=0,base=int(time.time()*1000))
    # Use completed historical dates even when this suite runs before market open.
    today=datetime.now(store.IST).date()
    return {'fixture':True,'expiry':expiry(),'today':today.isoformat(),
            'history_day':(today-timedelta(days=1)).isoformat()}


@app.post('/fixture/account-b')
def switch():state['account']='broker-b';return {'fixture':True}


# Only the download transport is synthetic; the actual authenticated participant
# route, parser, ownership checks, persistence and GET route all execute unchanged.
import httpx
_real_async_client=httpx.AsyncClient

def _official_report(request):
    if request.url.host!='nsearchives.nseindia.com':raise RuntimeError('Unexpected fixture network destination')
    stamp=request.url.path.rsplit('_',1)[1].removesuffix('.csv')
    requested=datetime.strptime(stamp,'%d%m%Y').date()
    lines=['Participant wise Open Interest as on '+requested.strftime('%b %d,%Y'),','.join(COLUMNS)]
    for name in ('Client','DII','FII','Pro','TOTAL'):
        count=4 if name=='TOTAL' else 1
        lines.append(','.join([name]+[str(count)]*12+[str(count*6)]*2))
    return httpx.Response(200,text='\n'.join(lines),headers={'Content-Type':'text/csv'})

def _fixture_http_client(**kwargs):
    return _real_async_client(**kwargs,transport=httpx.MockTransport(_official_report))
httpx.AsyncClient=_fixture_http_client
