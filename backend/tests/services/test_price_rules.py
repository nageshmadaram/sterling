from datetime import datetime, timezone
from types import SimpleNamespace
import pytest
from app.services import db, price_rules as runtime, price_rules_store as store
from app.services.execution_service import ExecutionResult
from app.services.kite_engine import order_journal, fill_ledger
from app.services.simulation.quotes import Book, InstrumentMeta
UID='price-rules-test'; SYMBOL='NIFTY99DEC25000CE'
@pytest.fixture
def env(tmp_path,monkeypatch):
 monkeypatch.setattr(db,'_DB_PATH',str(tmp_path/'strategy.db'));monkeypatch.setattr(db,'_available',True);db.init()
 # Existing lifecycle tests explicitly opt in. Missing production setting is OFF.
 store.mutate(UID,lambda doc:doc.update(enabled=True))
 account=SimpleNamespace(id='A',is_paper=False,user_id=UID)
 class Client:
  _account_id='A';_is_paper=False
  def __init__(self):self.orders={};self.gtts={};self.qty=0;self.sends=0;self.gtt_sends=0;self.quote=dict(ltp=100,ask=100,ask_qty=1000);self.watch={};self.cancels=[];self.events=[]
  async def get_margins(self, segment=None):
   equity={'available':{'live_balance':1000000}}
   return equity if segment=='equity' else {'equity':equity}
  async def get_positions_raw(self):return {'net':[dict(exchange='NFO',tradingsymbol=SYMBOL,product='NRML',quantity=self.qty,unrealised=0.0)]}
  async def get_order_history(self,oid):return [self.orders[oid]]
  async def place_gtt(self,**p):
   self.gtt_sends+=1;gid=self.gtt_sends;self.gtts[gid]=dict(id=gid,status='active',condition={'exchange':p['exchange'],'tradingsymbol':p['tradingsymbol'],'trigger_values':p['trigger_values']},orders=[dict(o,result=None) for o in p['orders']]);return {'trigger_id':gid}
  async def modify_gtt(self,gid,**p):self.gtts[gid].update(condition={'exchange':p['exchange'],'tradingsymbol':p['tradingsymbol'],'trigger_values':p['trigger_values']},orders=[dict(o,result=None) for o in p['orders']]);return {'trigger_id':gid}
  async def get_gtt(self,gid):return self.gtts[gid]
  async def delete_gtt(self,gid):self.gtts[gid]['status']='deleted';return {'trigger_id':gid}
 client=Client();monkeypatch.setattr(runtime.accounts,'get_active',lambda uid:account if uid==UID else None)
 async def acquire(a):return client
 monkeypatch.setattr(runtime.accounts,'acquire_client',acquire)
 class Source:
  def __init__(self,*a,**k):pass
  async def instrument(self,ex,s):return InstrumentMeta(ex,s,1,.05,50,'CE','NIFTY',25000,'2099-12-31')
  async def book(self,ex,s,**k):q=client.quote;return Book(ex,s,q['ltp'],99,q['ask'],1000,q['ask_qty'],0,'fixture',datetime.now(timezone.utc).timestamp())
  async def books(self,keys,**k):return {key:(Book(*key.split(':',1),client.watch[key],0,0,0,0,0,'fixture') if key in client.watch else await self.book(*key.split(':',1))) for key in keys}
 monkeypatch.setattr(runtime,'QuoteSource',Source)
 from app.services.kite_engine import market_hours
 monkeypatch.setattr(market_hours,'is_market_open',lambda **kwargs:True)
 async def submit(request,**kwargs):
  i=order_journal.reserve(uid=request.uid,account_id=request.account_id,strategy_id=request.strategy_id,generation_id=request.generation_id,signal_id=request.signal_id,exchange=request.exchange,symbol=request.symbol,side=request.side,quantity=request.quantity,payload=request.payload)
  assert order_journal.claim_submission(i.intent_key)
  client.sends+=1;oid=f'O{client.sends}';client.events.append(('submit',request.side,request.quantity));client.qty+=request.quantity if request.side=='BUY' else -request.quantity
  client.orders[oid]=dict(order_id=oid,exchange=request.exchange,tradingsymbol=request.symbol,product='NRML',transaction_type=request.side,filled_quantity=request.quantity,average_price=100 if request.side=='BUY' else 110,status='COMPLETE',exchange_timestamp=datetime.now(timezone.utc).isoformat())
  order_journal.acknowledge(i.intent_key,oid);return ExecutionResult(True,'SUBMITTED',intent_key=i.intent_key,order_id=oid)
 monkeypatch.setattr(runtime.execution_service,'submit_order',submit)
 async def cancel(uid,account_id,oid,broker_client=None,**k):
  client.cancels.append(oid);client.events.append(('cancel',oid));client.orders[oid]['status']='CANCELLED'
  return ExecutionResult(True,'ACKNOWLEDGED',order_id=oid)
 monkeypatch.setattr(runtime.execution_service,'cancel_order',cancel)
 return client
async def armed():
 r=await runtime.create(UID,dict(exchange='NFO',symbol=SYMBOL,lots=2,stop_points=20,target_points=40));return runtime.command(UID,r['id'],r['revision'],'arm')
@pytest.mark.asyncio
async def test_complete_lifecycle_partial_exit_and_replay(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='OPEN' and p['gtt_qty']==100 and p['stop']==80 and p['target']==140
 await runtime.exit_position(UID,r['id'],50);await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert runtime.remaining(p)==50 and p['gtt_qty']==50
 await runtime.exit_position(UID,r['id'],100);await runtime.cycle(UID);await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='CLOSED' and runtime.remaining(p)==0 and env.sends==3
 assert fill_ledger.inventory('A',UID,SYMBOL).net_quantity==0
 assert fill_ledger.realized_pnl(UID,account_id='A')==1000
@pytest.mark.asyncio
async def test_revision_and_pause_never_originate(env):
 r=await armed()
 with pytest.raises(ValueError,match='stale_rule'):runtime.command(UID,r['id'],1,'cancel')
 runtime.command(UID,r['id'],r['revision'],'pause');await runtime.cycle(UID);assert env.sends==0
@pytest.mark.asyncio
async def test_lost_entry_reply_never_resends(env,monkeypatch):
 r=await armed()
 async def lost(*a,**k):env.sends+=1;raise TimeoutError('reply lost')
 monkeypatch.setattr(runtime.execution_service,'submit_order',lost)
 await runtime.cycle(UID);await runtime.cycle(UID);await runtime.cycle(UID)
 assert env.sends==1 and store.load(UID)['rules'][r['id']]['state']=='UNKNOWN'
@pytest.mark.asyncio
async def test_lost_protection_reply_no_lookalike(env,monkeypatch):
 r=await armed();await runtime.cycle(UID)
 async def lost(**p):env.gtt_sends+=1;raise TimeoutError('GTT reply lost')
 monkeypatch.setattr(env,'place_gtt',lost);await runtime.cycle(UID);await runtime.cycle(UID)
 assert env.gtt_sends==1 and store.open_positions(UID)[0].protection_pending
 from app.services.protection_health import admission_blocker
 assert admission_blocker(UID,'A')[0]=='protection_integrity'
@pytest.mark.asyncio
async def test_foreign_tenant_refused(env):
 with pytest.raises(PermissionError):await runtime.client_for('other','A')
 assert store.load('other')['rules']=={}
@pytest.mark.parametrize('v',[-1,1.5,float('nan'),float('inf'),True])
def test_invalid_quantities(v):
 with pytest.raises(ValueError):runtime.units(v)
@pytest.mark.asyncio
async def test_partial_entry_protects_only_confirmed_fill(env):
 r=await armed();await runtime.cycle(UID);env.qty=50;env.orders['O1'].update(filled_quantity=50,status='OPEN');await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['filled']==p['gtt_qty']==50
 with pytest.raises(RuntimeError,match='entry_remainder'):await runtime.exit_position(UID,r['id'],100)
 env.qty=100;env.orders['O1'].update(filled_quantity=100,status='COMPLETE');await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['gtt_qty']==100 and env.gtt_sends==1
@pytest.mark.asyncio
async def test_unconfirmed_cancel_never_sells(env,monkeypatch):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 async def cancel(gid):return {'trigger_id':gid}
 monkeypatch.setattr(env,'delete_gtt',cancel)
 with pytest.raises(RuntimeError,match='stop_release'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1
@pytest.mark.asyncio
async def test_terminal_partial_stop_reprotects_residual(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']];g=env.gtts[p['gtt_id']];g['status']='triggered';g['orders'][0]['result']={'order_result':{'order_id':'STOP1'}}
 env.qty=50;env.orders['STOP1']=dict(env.orders['O1'],order_id='STOP1',transaction_type='SELL',filled_quantity=50,status='CANCELLED',average_price=80)
 await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='OPEN' and p['gtt_qty']==50 and env.gtt_sends==2
@pytest.mark.asyncio
async def test_working_stop_child_blocks_manual_exit(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']];g=env.gtts[p['gtt_id']];g['status']='triggered';g['orders'][0]['result']={'order_result':{'order_id':'STOP1'}}
 env.orders['STOP1']=dict(env.orders['O1'],order_id='STOP1',transaction_type='SELL',filled_quantity=0,status='OPEN',average_price=0)
 with pytest.raises(RuntimeError,match='exit_already_working'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1 and env.gtt_sends==1
@pytest.mark.asyncio
async def test_crashed_exit_preparation_never_auto_sells(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 runtime.update(UID,r['id'],exit_preparation='claimed-before-crash')
 await runtime.cycle(UID)
 with pytest.raises(RuntimeError,match='exit_preparation'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1 and store.open_positions(UID)[0].protection_pending
@pytest.mark.asyncio
async def test_foreign_trigger_never_modified_or_cancelled(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']];env.gtts[p['gtt_id']]['condition']['tradingsymbol']='FOREIGN'
 with pytest.raises(RuntimeError,match='trigger_contract'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1 and env.gtts[p['gtt_id']]['status']=='active'
@pytest.mark.asyncio
async def test_broker_inventory_deficit_never_sells(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);env.qty=50
 with pytest.raises(RuntimeError,match='owned_quantity'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1
@pytest.mark.asyncio
async def test_api_tenant_command_and_validation(env):
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from app.api.v1.endpoints.price_rules import router
 from app.core.auth import get_current_user
 app=FastAPI();app.include_router(router,prefix='/api/v1');owner={'uid':UID}
 app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(user_id=owner['uid'])
 with TestClient(app) as api:
  bad=api.post('/api/v1/price-rules/plans',json=dict(symbol=SYMBOL,lots=True,stop_points=20))
  assert bad.status_code==422
  good=api.post('/api/v1/price-rules/plans',json=dict(symbol=SYMBOL,lots=1,stop_points=20))
  assert good.status_code==200;rid=good.json()['id'];owner['uid']='other'
  denied=api.post(f'/api/v1/price-rules/plans/{rid}/command',json=dict(action='arm',revision=1))
  assert denied.status_code==404
  assert store.load(UID)['rules'][rid]['state']=='DRAFT' and env.sends==0
@pytest.mark.asyncio
async def test_global_flatten_disarms_and_counts_ack_as_pending(env):
 r=await armed();out=await runtime.flatten_all(UID);assert out['closed']==0 and env.sends==0
 assert store.load(UID)['rules'][r['id']]['state']=='CANCELLED'
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);out=await runtime.flatten_all(UID)
 assert out['closed']==0 and 'awaiting fill' in out['skipped'][0] and env.sends==2
 assert store.load(UID)['rules'][r['id']]['state']=='EXITING'
@pytest.mark.asyncio
async def test_structurally_corrupt_store_cannot_hide_ownership(env):
 db.set_config(store.PREFIX+UID,'{"revision":1,"rules":{"bad":{"state":"BOGUS"}}}')
 with pytest.raises(RuntimeError,match='record_unreadable'):store.open_positions(UID)
 from app.services.protection_health import admission_blocker
 assert admission_blocker(UID,'A')[0]=='protection_unreadable'
@pytest.mark.asyncio
async def test_protection_claim_prevents_duplicate_gtt(env):
 r=await armed();await runtime.cycle(UID)
 runtime.update(UID,r['id'],protection_claim='other-process')
 await runtime.cycle(UID);assert env.gtt_sends==0
 assert store.open_positions(UID)[0].protection_pending
@pytest.mark.kite_features('default', 'price-rules-test')
@pytest.mark.asyncio
async def test_real_canonical_entry_gate_preserves_fourth_strategy_scope(env):
 from app.services.execution_service import CanonicalExecutionService,ExecutionRequest
 from app.core.release_scope import may_originate
 assert may_originate('price_rules')
 req=ExecutionRequest(uid=UID,account_id='A',strategy_id='price_rules',generation_id='g',signal_id='s',exchange='NFO',symbol=SYMBOL,side='BUY',quantity=50,payload={'product':'NRML'})
 result=await CanonicalExecutionService().submit_order(req,broker_client=env)
 assert result.status=='REJECTED' and 'risk approval' in result.error.lower() and env.sends==0
@pytest.mark.asyncio
async def test_definitive_exit_refusal_restores_owned_protection(env,monkeypatch):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 async def refuse(*args,**kwargs):return ExecutionResult(False,'REJECTED',error='pre-send refusal')
 monkeypatch.setattr(runtime.execution_service,'submit_order',refuse)
 await runtime.exit_position(UID,r['id'],100);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']]
 assert p['state']=='OPEN' and p['gtt_qty']==100 and not p.get('exit_claim') and env.sends==1
@pytest.mark.asyncio
async def test_canonical_exit_uses_durable_inventory_and_live_reduction(env,monkeypatch):
 from app.services.execution_service import CanonicalExecutionService
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 async def place(**kwargs):
  assert kwargs['transaction_type']=='SELL' and kwargs['quantity']==50
  env.sends+=1;env.qty-=50;oid='CANONICAL_EXIT'
  env.orders[oid]=dict(env.orders['O1'],order_id=oid,transaction_type='SELL',filled_quantity=50,average_price=110)
  return {'order_id':oid}
 monkeypatch.setattr(env,'place_order',place,raising=False)
 monkeypatch.setattr(runtime.execution_service,'submit_order',CanonicalExecutionService().submit_order)
 result=await runtime.exit_position(UID,r['id'],50)
 assert result['order_id']=='CANONICAL_EXIT',result
 await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']]
 assert runtime.remaining(p)==50 and p['gtt_qty']==50 and fill_ledger.inventory('A',UID,SYMBOL).net_quantity==50
@pytest.mark.kite_features('default', 'price-rules-test')
@pytest.mark.asyncio
async def test_canonical_entry_with_verified_release_prerequisites(env,monkeypatch):
 monkeypatch.setenv('STERLING_LIVE_MINIMUM_MAX_LOTS','2')  # this fixture deliberately requests two 50-unit lots
 from app.services.execution_service import CanonicalExecutionService
 from app.services import continuity_doctor
 r=await armed()
 monkeypatch.setattr(continuity_doctor,'egress_status',lambda:SimpleNamespace(verified=True))
 async def binding(*args,**kwargs):return True,'fixture verified binding'
 monkeypatch.setattr(CanonicalExecutionService,'verify_production_account_binding',binding)
 monkeypatch.setattr('app.core.lane_registry.entry_transport_allowed',lambda client:True)
 async def place(**kwargs):
  assert kwargs['transaction_type']=='BUY' and kwargs['quantity']==100 and kwargs['order_type']=='LIMIT'
  env.sends+=1;env.qty=100;oid='CANONICAL_ENTRY'
  env.orders[oid]=dict(order_id=oid,exchange='NFO',tradingsymbol=SYMBOL,product='NRML',transaction_type='BUY',filled_quantity=100,average_price=100,status='COMPLETE',exchange_timestamp=datetime.now(timezone.utc).isoformat())
  return {'order_id':oid}
 monkeypatch.setattr(env,'place_order',place,raising=False)
 monkeypatch.setattr(runtime.execution_service,'submit_order',CanonicalExecutionService().submit_order)
 await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='SUBMITTED',p
 await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='OPEN' and p['gtt_qty']==100 and env.sends==1

@pytest.mark.kite_features('default', 'price-rules-test')
@pytest.mark.asyncio
@pytest.mark.parametrize('strategy_id',['price_rules','PRICE_RULES'])
async def test_global_off_during_transport_wait_prevents_a_price_rule_send(env,monkeypatch,strategy_id):
 from dataclasses import replace
 from app.services.execution_service import CanonicalExecutionService
 from app.services.snapback_family_mode import recheck_before_send_async
 monkeypatch.setenv('STERLING_LIVE_MINIMUM_MAX_LOTS','2')
 r=await armed()
 async def place(**kwargs):
  store.mutate(UID,lambda doc:doc.update(enabled=False))
  await recheck_before_send_async()
  env.sends+=1
  return {'order_id':'must-not-send'}
 monkeypatch.setattr(env,'place_order',place,raising=False)
 async def submit(request,**kwargs):
  request=replace(request,strategy_id=strategy_id)
  kwargs['risk_approval']=replace(kwargs['risk_approval'],strategy_id=strategy_id)
  return await CanonicalExecutionService().submit_order(request,**kwargs)
 monkeypatch.setattr(runtime.execution_service,'submit_order',submit)
 await runtime.cycle(UID)
 result=store.load(UID)['rules'][r['id']]
 assert result['state']=='REFUSED' and 'disabled' in result['error']
 assert env.sends==0
 assert not order_journal.get(result['intent_key']).reconciliation_required
@pytest.mark.asyncio
async def test_application_emergency_flatten_dispatches_price_rules(env,monkeypatch):
 from unittest.mock import AsyncMock
 from app.services.kite_engine import service
 from app.services import snapback_live_exits,gamma_move_runner
 monkeypatch.setattr(service.positions,'open_positions',lambda uid:[])
 monkeypatch.setattr(service.state,'log',lambda *args,**kwargs:None)
 monkeypatch.setattr(snapback_live_exits,'flatten_all',AsyncMock(return_value={'closed':0,'failed':[],'skipped':[]}))
 monkeypatch.setattr(gamma_move_runner,'flatten_all',AsyncMock(return_value={'closed':0,'failed':[],'skipped':[]}))
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 result=await service.emergency_square_off_all(env,UID)
 assert result['squared_off']==0 and result['submitted_awaiting_fill']==1 and result['failed']==0
 assert result['details'][0]['strategy']=='price_rules' and env.sends==2
@pytest.mark.asyncio
async def test_owned_exit_available_when_stop_creation_would_cross_price(env,monkeypatch):
 r=await armed();await runtime.cycle(UID)
 async def no_protection(*args,**kwargs):raise AssertionError('exit must not depend on new protection')
 monkeypatch.setattr(runtime,'protect',no_protection)
 result=await runtime.exit_position(UID,r['id'],100)
 assert result['order_id']=='O2' and env.qty==0
@pytest.mark.asyncio
async def test_unknown_stop_creation_blocks_competing_exit(env,monkeypatch):
 r=await armed();await runtime.cycle(UID)
 async def lost(**kwargs):env.gtt_sends+=1;raise TimeoutError('lost')
 monkeypatch.setattr(env,'place_gtt',lost);await runtime.cycle(UID)
 with pytest.raises(RuntimeError,match='uncertain_protection'):await runtime.exit_position(UID,r['id'],100)
 assert env.sends==1
@pytest.mark.asyncio
async def test_snapshot_does_not_offer_entry_for_paper_account(env,monkeypatch):
 from app.api.v1.endpoints.price_rules import snapshot
 from app.services.safety_supervisor import SafetySupervisor
 monkeypatch.setattr(SafetySupervisor,'authorize',lambda *args,**kwargs:SimpleNamespace(allowed=True,reason=''))
 monkeypatch.setattr(runtime.accounts,'get_active',lambda uid:SimpleNamespace(id='A',is_paper=True))
 result=await snapshot(SimpleNamespace(user_id=UID))
 assert result['entry_allowed'] is False and result['entry_blocker']=='bound_live_account_required'
@pytest.mark.asyncio
async def test_one_unreadable_tenant_does_not_stop_other_management(env,monkeypatch):
 import asyncio
 seen=[]
 monkeypatch.setattr(store,'known_uids',lambda:['bad','good'])
 async def one(uid):
  seen.append(uid)
  if uid=='bad':raise RuntimeError('unreadable tenant')
 async def end(seconds):raise asyncio.CancelledError()
 monkeypatch.setattr(runtime,'cycle',one);monkeypatch.setattr(runtime.asyncio,'sleep',end)
 with pytest.raises(asyncio.CancelledError):await runtime.run_loop()
 assert seen==['bad','good']
@pytest.mark.asyncio
async def test_new_trigger_ack_cannot_adopt_already_owned_id(env,monkeypatch):
 from app.services import external_positions
 r=await armed();await runtime.cycle(UID)
 monkeypatch.setattr(external_positions,'owned_gtt_ids',lambda account:{'1'})
 await runtime.cycle(UID);p=store.load(UID)['rules'][r['id']]
 assert p['state']=='RECOVERY_REQUIRED' and not p.get('gtt_id') and p['protection_pending']
 assert 'already_owned' in p['error'] and env.sends==1
@pytest.mark.asyncio
@pytest.mark.parametrize('blocker',['master','egress','binding'])
async def test_snapshot_reports_server_readiness_brakes(env,monkeypatch,blocker):
 from app.api.v1.endpoints.price_rules import snapshot
 from app.services.safety_supervisor import SafetySupervisor
 from app.services import continuity_doctor,account_binding_service
 from app.core import lane_registry
 monkeypatch.setattr(SafetySupervisor,'authorize',lambda *args,**kwargs:SimpleNamespace(allowed=True,reason=''))
 monkeypatch.setattr(lane_registry,'LIVE_EXECUTION_ENABLED',blocker!='master')
 monkeypatch.setattr(continuity_doctor,'egress_status',lambda:SimpleNamespace(verified=blocker!='egress'))
 monkeypatch.setattr(account_binding_service,'active_binding',lambda:None)
 result=await snapshot(SimpleNamespace(user_id=UID))
 expected={'master':'LIVE_EXECUTION_DISABLED','egress':'verified_static_egress_required','binding':'current_live_broker_binding_required'}
 assert result['entry_allowed'] is False and result['entry_blocker']==expected[blocker]


@pytest.mark.asyncio
async def test_price_rules_switch_off_blocks_new_entries_not_owned_protection(env):
 r=await armed()
 assert (await runtime.set_enabled(UID,False,True))['enabled'] is False
 await runtime.cycle(UID)
 assert env.sends==0 and store.load(UID)['rules'][r['id']]['state']=='ARMED'
 with pytest.raises(ValueError,match='switch_stale'):
  await runtime.set_enabled(UID,True,True)
 await runtime.set_enabled(UID,True,False)
 await runtime.cycle(UID)
 assert env.sends==1
 await runtime.set_enabled(UID,False,True)
 await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']]
 assert env.sends==1 and p['state']=='OPEN' and p['gtt_qty']==100

@pytest.mark.asyncio
async def test_price_rules_switch_defaults_off_and_persists_per_user(env):
 assert store.load('fresh-user')['enabled'] is False
 await runtime.set_enabled(UID,False,True)
 assert store.load(UID)['enabled'] is False and store.load('fresh-user')['enabled'] is False
 with pytest.raises(RuntimeError,match='enabled_unreadable'):
  store.mutate(UID,lambda doc:doc.update(enabled='yes'))

@pytest.mark.asyncio
async def test_price_rules_switch_http_and_tenant_isolation(env):
 from fastapi import FastAPI
 from fastapi.testclient import TestClient
 from app.api.v1.endpoints.price_rules import router
 from app.core.auth import get_current_user
 app=FastAPI();app.include_router(router,prefix='/api/v1')
 owner={'uid':UID}
 app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(user_id=owner['uid'])
 with TestClient(app) as client:
  off=client.post('/api/v1/price-rules/enabled',json={'enabled':False,'expected_enabled':True})
  assert off.status_code==200 and off.json()['enabled'] is False
  read=client.get('/api/v1/price-rules/enabled')
  assert read.status_code==200 and read.json()['enabled'] is False
  stale=client.post('/api/v1/price-rules/enabled',json={'enabled':True,'expected_enabled':True})
  assert stale.status_code==409
  invalid=client.post('/api/v1/price-rules/enabled',json={'enabled':'true','expected_enabled':False})
  assert invalid.status_code==422
  owner['uid']='another-user'
  own=client.post('/api/v1/price-rules/enabled',json={'enabled':True,'expected_enabled':False})
  assert own.status_code==200
 assert store.load(UID)['enabled'] is False and store.load('another-user')['enabled'] is True

@pytest.mark.asyncio
async def test_confirmed_price_rules_journal_replays_without_duplicate_fills(env):
 from app.services import trade_journal as journal
 r=await armed();await runtime.cycle(UID)
 assert journal.list_trades([UID],strategy='price_rules')['total']==0
 await runtime.cycle(UID)
 await runtime.exit_position(UID,r['id'],50);await runtime.cycle(UID)
 await runtime.exit_position(UID,r['id'],100);await runtime.cycle(UID);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']]
 runtime.project_journal(UID,p);runtime.project_journal(UID,p)
 result=journal.list_trades([UID],strategy='price_rules')
 assert result['total']==1
 trade=result['items'][0]
 assert trade['status']=='CLOSED' and trade['qty']==100 and trade['exit_qty']==100
 assert trade['gross_pnl']==1000

@pytest.mark.asyncio
async def test_price_rules_journal_backfill_uses_only_stored_fills(env,monkeypatch):
 from app.services import trade_journal as journal, trade_journal_backfill as backfill
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 p=store.load(UID)['rules'][r['id']]
 assert p['fill_ts_ms'] > 0
 report=backfill.backfill([UID])
 assert report['price_rules']['existing']==1
 assert journal.list_trades([UID],strategy='price_rules')['total']==1

@pytest.mark.asyncio
async def test_journal_partial_entry_is_one_cumulative_fill(env):
 from app.services import trade_journal as journal
 r=await armed();await runtime.cycle(UID)
 env.qty=50;env.orders['O1'].update(filled_quantity=50,status='OPEN');await runtime.cycle(UID)
 env.qty=100;env.orders['O1'].update(filled_quantity=100,status='COMPLETE');await runtime.cycle(UID)
 tid=journal.list_trades([UID],strategy='price_rules')['items'][0]['trade_id']
 fills=[e for e in journal.get_trade(tid,[UID])['timeline'] if e['type']==journal.FILLED]
 assert len(fills)==1 and fills[0]['qty']==100


@pytest.mark.asyncio
async def test_favorable_partial_fill_never_lowers_approved_stop(env):
    r=await armed();await runtime.cycle(UID)
    approved=store.load(UID)['rules'][r['id']]['stop']
    env.qty=50;env.orders['O1'].update(filled_quantity=50,average_price=90,status='OPEN')
    await runtime.cycle(UID)
    first=store.load(UID)['rules'][r['id']]
    assert first['stop']>=approved
    env.qty=100;env.orders['O1'].update(filled_quantity=100,average_price=95,status='COMPLETE')
    await runtime.cycle(UID)
    final=store.load(UID)['rules'][r['id']]
    assert final['entry_price']-final['stop']<=final['stop_points']


async def planned(**kw):
 body=dict(exchange='NFO',symbol=SYMBOL,lots=2,stop_points=20,target_points=40);body.update(kw)
 r=await runtime.create(UID,body);return runtime.command(UID,r['id'],r['revision'],'arm')
def rule(r):return store.load(UID)['rules'][r['id']]

@pytest.mark.asyncio
@pytest.mark.parametrize('ltp,reason',[(75,'SL_CROSSED'),(145,'TARGET_CROSSED')])
async def test_crossed_level_at_protection_exits_instead_of_looping(env,ltp,reason):
 r=await armed();await runtime.cycle(UID);env.quote['ltp']=ltp
 await runtime.cycle(UID);p=rule(r)
 assert env.gtt_sends==0 and env.sends==2 and env.qty==0 and env.events[-1]==('submit','SELL',100)
 assert [o['reason'] for o in p['exits'].values()]==[reason]
 await runtime.cycle(UID);await runtime.cycle(UID);p=rule(r)
 assert p['state']=='CLOSED' and env.sends==2

@pytest.mark.asyncio
async def test_crossed_stop_while_market_closed_waits_quietly(env,monkeypatch):
 from app.services.kite_engine import market_hours
 r=await armed();await runtime.cycle(UID);env.quote['ltp']=75
 monkeypatch.setattr(market_hours,'is_market_open',lambda **kwargs:False)
 await runtime.cycle(UID);p=rule(r)
 assert env.sends==1 and env.gtt_sends==0 and p['notice']=='sl_crossed_waiting_for_market_open'

@pytest.mark.asyncio
async def test_crossed_stop_with_working_entry_cancels_remainder_then_exits_fill(env):
 r=await armed();await runtime.cycle(UID)
 env.qty=50;env.orders['O1'].update(filled_quantity=50,status='OPEN');env.quote['ltp']=75
 await runtime.cycle(UID)
 assert env.events==[('submit','BUY',100),('cancel','O1'),('submit','SELL',50)] and env.gtt_sends==0 and env.qty==0

@pytest.mark.asyncio
async def test_partial_exit_reprotects_residual_immediately(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);old=rule(r)['gtt_id']
 await runtime.exit_position(UID,r['id'],50);p=rule(r)
 assert env.gtts[old]['status']=='deleted' and p['gtt_qty']==50 and p['gtt_id']!=old and env.gtts[p['gtt_id']]['status']=='active'

@pytest.mark.asyncio
async def test_partial_exit_exits_residual_when_stop_already_crossed(env):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);env.quote['ltp']=75
 await runtime.exit_position(UID,r['id'],50)
 assert env.events[1:]==[('submit','SELL',50),('submit','SELL',50)] and env.qty==0 and env.gtt_sends==1

@pytest.mark.asyncio
async def test_failure_after_stop_release_frees_preparation_for_reprotection(env,monkeypatch):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID)
 real=env.delete_gtt
 async def delete(gid):env.qty=50;return await real(gid)
 monkeypatch.setattr(env,'delete_gtt',delete)
 with pytest.raises(RuntimeError,match='owned_quantity'):await runtime.exit_position(UID,r['id'],50)
 p=rule(r);assert not p['exit_preparation'] and not p['gtt_id'] and env.sends==1
 env.qty=100;await runtime.cycle(UID);p=rule(r)
 assert p['state']=='OPEN' and p['gtt_qty']==100 and env.sends==1

@pytest.mark.asyncio
async def test_trigger_fires_only_on_cross_and_warns_when_already_true(env):
 env.quote.update(ltp=130,ask=101)
 r=await planned(comparison='>=',level=100)
 await runtime.cycle(UID);await runtime.cycle(UID);p=rule(r)
 assert env.sends==0 and p['state']=='ARMED' and p['last_side'] is True and 'already_true' in p['error']
 env.quote['ltp']=95;await runtime.cycle(UID);p=rule(r)
 assert env.sends==0 and p['last_side'] is False and not p['error']
 env.quote['ltp']=101;await runtime.cycle(UID)
 assert env.sends==1 and rule(r)['state']=='SUBMITTED'

@pytest.mark.asyncio
async def test_rearm_reseeds_side(env):
 env.quote['ltp']=95;r=await planned(comparison='>=',level=100);await runtime.cycle(UID)
 r=runtime.command(UID,r['id'],rule(r)['revision'],'pause');env.quote['ltp']=101
 r=runtime.command(UID,r['id'],r['revision'],'arm');await runtime.cycle(UID)
 assert env.sends==0 and rule(r)['last_side'] is True

@pytest.mark.asyncio
async def test_slippage_cap_skips_gapped_entry_and_consumes_cross(env):
 env.quote['ltp']=95;r=await planned(comparison='>=',level=100);await runtime.cycle(UID)
 env.quote.update(ltp=110,ask=110);await runtime.cycle(UID);p=rule(r)
 assert env.sends==0 and p['state']=='ARMED' and 'slippage' in p['error'] and p['last_side'] is True
 env.quote.update(ltp=101,ask=101);await runtime.cycle(UID)
 assert env.sends==0 and rule(r)['max_slippage_pct']==runtime.MAX_SLIPPAGE_PCT

@pytest.mark.asyncio
async def test_slippage_cap_is_configurable_and_guards_foreign_watch_gap(env):
 env.quote['ltp']=95;r=await planned(comparison='>=',level=100,max_slippage_pct=15);await runtime.cycle(UID)
 env.quote.update(ltp=110,ask=110);await runtime.cycle(UID);assert env.sends==1
 store.mutate(UID,lambda doc:doc['rules'].pop(r['id']));env.quote.update(ltp=100,ask=100)
 env.watch['NSE:NIFTY 50']=24900;r=await planned(watch='NSE:NIFTY 50',comparison='>=',level=25000);await runtime.cycle(UID)
 env.watch['NSE:NIFTY 50']=26000;await runtime.cycle(UID);p=rule(r)
 assert env.sends==1 and 'trigger_gap' in p['error']
 env.watch['NSE:NIFTY 50']=24900;await runtime.cycle(UID);env.watch['NSE:NIFTY 50']=25100;await runtime.cycle(UID)
 assert env.sends==2

@pytest.mark.asyncio
async def test_entry_order_sized_to_ask_depth(env):
 env.quote['ask_qty']=30;r=await armed();await runtime.cycle(UID);p=rule(r)
 assert env.sends==0 and p['state']=='ARMED' and 'insufficient_ask_depth' in p['error']
 env.quote['ask_qty']=60;await runtime.cycle(UID);p=rule(r)
 assert env.events==[('submit','BUY',50)] and p['quantity']==50 and p['requested_quantity']==100

@pytest.mark.asyncio
async def test_entry_timeout_cancels_remainder_and_protects_fill(env):
 r=await armed();await runtime.cycle(UID)
 env.qty=50;env.orders['O1'].update(filled_quantity=50,status='OPEN');await runtime.cycle(UID)
 assert env.cancels==[] and rule(r)['gtt_qty']==50
 runtime.update(UID,r['id'],submitted_ms=runtime.now_ms()-11000);await runtime.cycle(UID);p=rule(r)
 assert env.cancels==['O1'] and p['entry_status']=='CANCELLED' and p['filled']==50 and p['gtt_qty']==50
 await runtime.exit_position(UID,r['id'],100);assert env.events[-1]==('submit','SELL',50)

@pytest.mark.asyncio
async def test_entry_timeout_without_fill_closes_rule(env):
 r=await armed();await runtime.cycle(UID);env.qty=0;env.orders['O1'].update(filled_quantity=0,average_price=0,status='OPEN')
 runtime.update(UID,r['id'],entry_timeout_s=1,submitted_ms=runtime.now_ms()-2000);await runtime.cycle(UID)
 assert env.cancels==['O1'] and rule(r)['state']=='CLOSED' and env.gtt_sends==0

@pytest.mark.asyncio
async def test_flatten_cancels_working_entry_before_exiting_fill(env):
 r=await armed();await runtime.cycle(UID)
 env.qty=50;env.orders['O1'].update(filled_quantity=50,status='OPEN')
 out=await runtime.flatten_all(UID)
 assert env.events==[('submit','BUY',100),('cancel','O1'),('submit','SELL',50)] and 'awaiting fill' in out['skipped'][0]

@pytest.mark.asyncio
async def test_flatten_unfilled_working_entry_closes_without_sell(env):
 r=await armed();await runtime.cycle(UID);env.qty=0;env.orders['O1'].update(filled_quantity=0,average_price=0,status='OPEN')
 out=await runtime.flatten_all(UID)
 assert env.events==[('submit','BUY',100),('cancel','O1')] and rule(r)['state']=='CLOSED' and out['failed']==[]

@pytest.mark.asyncio
async def test_market_closed_is_quiet_wait_not_error(env,monkeypatch,caplog):
 from app.services.kite_engine import market_hours
 monkeypatch.setattr(market_hours,'is_market_open',lambda **kwargs:False)
 r=await armed();await runtime.cycle(UID);rev=rule(r)['revision']
 with caplog.at_level('WARNING'):
  await runtime.cycle(UID);await runtime.cycle(UID)
 p=rule(r)
 assert env.sends==0 and p['state']=='ARMED' and p['notice']=='waiting_for_market_open' and not p['error']
 assert p['revision']==rev and not caplog.records

@pytest.mark.asyncio
async def test_underlying_watch_caps_premium_slippage_against_pre_cross_premium(env):
 # QA 1 Nov H5: watching the underlying, a premium that jumped past the cap was bought anyway.
 env.watch['NSE:NIFTY 50']=24900;r=await planned(watch='NSE:NIFTY 50',comparison='>=',level=25000);await runtime.cycle(UID)
 assert rule(r)['last_premium']==100
 env.watch['NSE:NIFTY 50']=25010;env.quote.update(ltp=120,ask=120);await runtime.cycle(UID);p=rule(r)
 assert env.sends==0 and 'entry_slippage_exceeds_cap' in p['error'] and 'before the cross' in p['error']
 env.watch['NSE:NIFTY 50']=24900;env.quote.update(ltp=100,ask=100);await runtime.cycle(UID)
 env.watch['NSE:NIFTY 50']=25010;env.quote.update(ltp=101,ask=101);await runtime.cycle(UID)
 assert env.sends==1

@pytest.mark.asyncio
async def test_validity_window_starts_when_armed_not_created(env,monkeypatch):
 import time as _t
 r=await runtime.create(UID,dict(exchange='NFO',symbol=SYMBOL,lots=1,stop_points=20,target_points=40,valid_minutes=60))
 later=_t.time()+45*60;monkeypatch.setattr(runtime.time,'time',lambda:later)
 armed_rule=runtime.command(UID,r['id'],r['revision'],'arm')
 assert armed_rule['expires_ms']==int(later*1000)+60*60000

@pytest.mark.asyncio
async def test_exit_refused_while_market_closed_keeps_the_broker_stop(env,monkeypatch):
 r=await armed();await runtime.cycle(UID);await runtime.cycle(UID);gid=rule(r)['gtt_id']
 from app.services.kite_engine import market_hours
 monkeypatch.setattr(market_hours,'is_market_open',lambda **kwargs:False)
 with pytest.raises(ValueError,match='market_closed'):await runtime.exit_position(UID,r['id'],100)
 assert env.gtts[gid]['status']=='active' and env.sends==1


@pytest.mark.asyncio
async def test_edit_draft_revision_and_ownership(env):
    body = dict(exchange="NFO", symbol=SYMBOL, lots=2, stop_points=20, target_points=40)
    rule = await runtime.create(UID, body)
    edited = await runtime.edit(UID, rule["id"], rule["revision"],
                                dict(body, lots=3, stop_points=15))
    assert edited["id"] == rule["id"]
    assert edited["revision"] == rule["revision"] + 1
    assert edited["state"] == "DRAFT" and edited["quantity"] == 150
    assert store.load(UID)["rules"][rule["id"]]["stop_points"] == 15
    with pytest.raises(ValueError, match="stale_rule_revision"):
        await runtime.edit(UID, rule["id"], rule["revision"], body)
    with pytest.raises(KeyError):
        await runtime.edit("other", rule["id"], edited["revision"], body)
    assert env.sends == 0


@pytest.mark.asyncio
async def test_edit_armed_or_filled_rule_refused(env):
    rule = await armed()
    body = dict(exchange="NFO", symbol=SYMBOL, lots=1, stop_points=15)
    with pytest.raises(ValueError, match="rule_has_execution"):
        await runtime.edit(UID, rule["id"], rule["revision"], body)
    await runtime.cycle(UID)
    current = store.load(UID)["rules"][rule["id"]]
    with pytest.raises(ValueError, match="rule_has_execution"):
        await runtime.edit(UID, rule["id"], current["revision"], body)


@pytest.mark.asyncio
async def test_paused_edit_does_not_arm(env):
    rule = await armed()
    paused = runtime.command(UID, rule["id"], rule["revision"], "pause")
    edited = await runtime.edit(UID, paused["id"], paused["revision"],
                                dict(exchange="NFO", symbol=SYMBOL, lots=1, stop_points=10))
    assert edited["state"] == "PAUSED"
    await runtime.cycle(UID)
    assert env.sends == 0
