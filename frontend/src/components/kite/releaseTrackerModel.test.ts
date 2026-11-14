import {describe,it,expect} from 'vitest';
import {ciFailures,sourceStamp,stampChange,requirementState,EVIDENCE_REQUIREMENTS} from './releaseTrackerModel';
import type {ReleaseEvidence} from './releaseControlModel';

const SHA='a'.repeat(40);
const fixture=():ReleaseEvidence=>({
 repository:'nageshmadaram/sterling-v2',fetched_at:'2026-11-14T00:00:00Z',stale:false,
 target:'main',main_sha:SHA,head_sha:SHA,complete:false,pr:null,
 required_checks:null,rulesets_checked:false,ruleset_requires_review:false,merge_queue_required:false,
 workflows:[{id:12,name:'test',status:'completed',conclusion:'failure',created_at:null,updated_at:null,url:null,
 jobs_complete:true,classification:'unclassified',jobs:[{name:'unit-tests',status:'completed',
 conclusion:'failure',runner_name:'',started_at:null,completed_at:null,url:null,
 classification:'test-step-failed',steps:[{name:'Run unit tests',status:'completed',conclusion:'failure'}]}]}],
 check_runs:[],commit_statuses:[{name:'Travis CI',status:'failure',
 description:'Spending limit reached',url:null,classification:'infrastructure/spending-limit'}],
});
describe('read-only tracker classifications',()=>{
 it('separates infrastructure and test steps without claiming an application assertion',()=>{
  const rows=ciFailures(fixture());
  expect(rows).toHaveLength(2);
  expect(rows.find(r=>r.provider==='Travis / commit status')?.classification).toBe('infrastructure/spending-limit');
  expect(rows.find(r=>r.provider==='GitHub Actions')?.classification).toBe('test-step-failed');
  expect(sourceStamp(fixture()).sha).toHaveLength(40);
 });
 it('identifies HEAD transitions separately from CI transitions',()=>{
  const one=sourceStamp(fixture());
  expect(stampChange(null,one)).toBe(null);
  expect(stampChange(one,one)).toBe(null);
  const two={...one,sha:'b'.repeat(40)};
  expect(stampChange(one,two)).toContain('HEAD');
  const three={...one,ci:'other'};
  expect(stampChange(one,three)).toContain('CI status');
 });
 it('does not certify human checklist rows',()=>{
  expect(EVIDENCE_REQUIREMENTS.some(r=>r.id==='sell')).toBe(true);
  expect(requirementState('sell','verified')).toBe('unverified');
  expect(requirementState('backup','stale')).toBe('stale');
 });
 it('supports old commit statuses only as unclassified',()=>{
  const evidence=fixture();
  evidence.commit_statuses[0].classification=undefined;
  expect(ciFailures(evidence)[1].classification).toBe('unclassified');
 });
});
