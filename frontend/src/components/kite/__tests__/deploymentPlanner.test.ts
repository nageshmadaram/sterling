import {describe,expect,it} from 'vitest';
import {RELEASE_DEFAULTS,canGenerateDeployment,commandTarget,releaseCommand,safeReleaseBranch} from '../deploymentPlanner';

const SHA='a'.repeat(40);
const OPEN={number:738,title:'Login presentation',draft:true,state:'open' as const,head_sha:SHA};
const MERGED={...OPEN,draft:false,state:'merged' as const};

describe('release planner source and override boundaries',()=>{
 it('defaults to an operator-only read-only plan without silently executing',()=>{
  const plan=releaseCommand(RELEASE_DEFAULTS,null);
  expect(plan.reason).toBeNull();
  expect(plan.command).toContain('sterling_release.py');
  expect(plan.command).toContain('plan --ref origin/main');
  expect(plan.command).toContain('--ci advisory --public best-effort --updates pinned --notify on');
  expect(plan.command).not.toContain('--yes');
 });
 it('permits exact reviewed compatible releases and avoids shell injection',()=>{
  expect(safeReleaseBranch('release/login-classic-compatible-backend-da354780-20261119')).toBe(true);
  for(const branch of ['feature/dev','release/../main','release//test',
   'release/x;touch /tmp/pwn','release/$HOME','release/.','release/a b']){
   expect(safeReleaseBranch(branch)).toBe(false);
  }
  const settings={...RELEASE_DEFAULTS,source:'compatible' as const,
    releaseBranch:'release/frontend-only',expectedSha:SHA,action:'deploy' as const};
  const plan=releaseCommand(settings,MERGED);
  expect(plan.reason).toBeNull();
  expect(commandTarget(settings)).toBe('refs/remotes/origin/release/frontend-only');
  expect(plan.command).toContain('deploy --ref refs/remotes/origin/release/frontend-only --sha '+SHA);
  expect(plan.command).toContain('--yes');
  expect(plan.command).not.toContain('sterling-backend.service');
 });
 it('blocks an unmerged PR from a production command without blocking read-only investigation',()=>{
  const deploy={...RELEASE_DEFAULTS,action:'deploy' as const};
  expect(canGenerateDeployment(deploy,OPEN)).toMatch(/not merged/);
  expect(releaseCommand(deploy,OPEN).command).toBe('');
  expect(canGenerateDeployment({...deploy,source:'compatible',releaseBranch:'release/approved'},OPEN)).toMatch(/not merged/);
  expect(releaseCommand({...deploy,action:'plan'},OPEN).command).toContain('plan --ref origin/main');
 });
 it('treats CI, public identity and updates as user-configurable but prevents unsafe combinations',()=>{
  const s={...RELEASE_DEFAULTS,action:'deploy' as const,
   ci:'required' as const,publicCheck:'required' as const,updates:'auto' as const,notify:'off' as const};
  const output=releaseCommand(s,MERGED);
  expect(output.reason).toBeNull();
  expect(output.command).toContain('--ci required --public required --updates auto --notify off --yes');
  expect(canGenerateDeployment({...s,source:'compatible',releaseBranch:'release/approved'},MERGED)).toMatch(/origin\/main/);
  expect(canGenerateDeployment({...s,expectedSha:'abc'},MERGED)).toMatch(/40 hexadecimal/);
 });
 it('preserves the exact target as an optional SHA pin rather than trusting a PR number',()=>{
  const p=releaseCommand({...RELEASE_DEFAULTS,expectedSha:SHA},MERGED);
  expect(p.command).toContain('--sha '+SHA);
  expect(p.command).not.toContain('--pr 738');
  expect(p.command).toMatch(/git fetch --no-tags origin/);
  expect(p.command).toContain('git show 5aa49eb639524d4c648a8a6c3bd4bb8e80491790:scripts/sterling_release.py');
  expect(p.command).not.toContain('origin/main:scripts/sterling_release.py');
 });
});
