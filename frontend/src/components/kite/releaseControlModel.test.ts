import {describe,expect,it} from 'vitest';
import {releaseEvidenceValid,releaseGates,nextSafeActions,releaseSnapshotStale,type ReleaseEvidence} from './releaseControlModel';
import type {DeliverySnapshot} from './DeliveryFlowView';
const HEAD='a'.repeat(40), OTHER='b'.repeat(40), NOW='2026-11-07T12:00:00.000Z';
const fixture=():ReleaseEvidence=>({
 repository:'nageshmadaram/sterling',fetched_at:NOW,stale:false,
 target:'main',main_sha:HEAD,head_sha:HEAD,complete:true,pr:null,
 required_checks:['unit-tests'],workflows:[{id:123,name:'test',status:'completed',conclusion:'success',
  created_at:NOW,updated_at:NOW,url:null,jobs_complete:true,classification:'unclassified',
  jobs:[{name:'unit-tests',status:'completed',conclusion:'success',runner_name:'runner',url:null,
   started_at:NOW,completed_at:NOW,classification:'unclassified',
   steps:[{name:'Run tests',status:'completed',conclusion:'success'}]}]}],
 check_runs:[{name:'unit-tests',status:'completed',conclusion:'success',url:null,title:'',summary:'',annotations:[],classification:'unclassified'}],
 commit_statuses:[],
});
const runtime=():DeliverySnapshot=>({
 repository:'nageshmadaram/sterling',
 connection:{connected:true,configured:true,needs_reconnect:false,error:null},
 github:null,github_error:null,
 runtime:{observed_at:NOW,supervisor_fresh:true,target_sha:HEAD,build_ready:true,update_pending:false,blocker:null,
  backend_sha:OTHER,compatibility_proof:{status:'verified',method:'immutable_source',frontend_sha:HEAD,backend_sha:OTHER,verified_at_ms:Date.parse(NOW)},
  dev_mode:'published_alias',sites:(['local','dev','cloudflare'] as const).map(id=>({id,url:null,sha:HEAD,verified:true}))},
});
describe('release-control fail-closed gates',()=>{
 it('validates identity and rejects incomplete evidence shapes',()=>{
  expect(releaseEvidenceValid(fixture())).toBe(true);
  expect(releaseEvidenceValid({...fixture(),head_sha:'fake'})).toBe(false);
  expect(releaseEvidenceValid({...fixture(),workflows:null})).toBe(false);
 });
 it('never treats green source/CI/sites as independent approval or broker authorization',()=>{
  const gates=releaseGates(fixture(),runtime(),HEAD,false,Date.parse(NOW));
  for(const key of ['head','ci','required','compat','sites'])expect(gates.find(g=>g.id===key)?.state).toBe('verified');
  for(const key of ['deploy','mobile','media','backup','review'])expect(gates.find(g=>g.id===key)?.state).toBe('unverified');
  expect(gates.find(g=>g.id==='broker')?.state).toBe('blocked');
 });
 it('detects exact-head changes and stale observations',()=>{
  const evidence=fixture(),now=Date.parse(NOW);
  expect(releaseSnapshotStale(evidence,now,OTHER,false)).toBe(true);
  expect(releaseSnapshotStale(evidence,now+121000,HEAD,false)).toBe(true);
  expect(releaseGates(evidence,runtime(),OTHER,false,now).find(g=>g.id==='head')?.state).toBe('stale');
 });
 it('does not count a workflow conclusion as executed job evidence',()=>{
  const value=fixture();value.workflows[0].jobs[0].steps=[];
  expect(releaseGates(value,runtime(),HEAD,false,Date.parse(NOW)).find(g=>g.id==='ci')?.state).toBe('unverified');
 });
 it('holds draft PRs and never treats PR head as published main',()=>{
  const value=fixture();
  value.target='pr:555';value.pr={number:555,draft:true,state:'open',merged:false,mergeable:true,mergeable_state:'clean',updated_at:NOW,merged_at:null,merge_sha:null};
  const gates=releaseGates(value,runtime(),HEAD,false,Date.parse(NOW));
  expect(gates.find(g=>g.id==='sites')?.state).toBe('unverified');
  expect(gates.find(g=>g.id==='merge')?.state).toBe('blocked');
  expect(nextSafeActions(gates,value).join(' ')).toMatch(/Keep this draft PR unmerged/);
 });
 it('keeps failed tests distinct from successful check statuses',()=>{
  const value=fixture();value.workflows[0].conclusion='failure';
  value.workflows[0].jobs[0].conclusion='failure';
  value.workflows[0].jobs[0].classification='application-test';
  value.workflows[0].jobs[0].steps[0].conclusion='failure';
  const gates=releaseGates(value,runtime(),HEAD,false,Date.parse(NOW));
  expect(gates.find(g=>g.id==='ci')?.state).toBe('blocked');
  expect(nextSafeActions(gates,value).join(' ')).toMatch(/Reproduce the named failing test step/);
 });
 it('never allows an old matching success to mask another failed required run',()=>{
  const value=fixture();
  value.check_runs.push({...value.check_runs[0],conclusion:'failure'});
  expect(releaseGates(value,runtime(),HEAD,false,Date.parse(NOW)).find(g=>g.id==='required')?.state).toBe('blocked');
 });

});
