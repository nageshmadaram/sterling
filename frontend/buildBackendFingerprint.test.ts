import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import path from 'node:path';
import {afterEach,expect,it} from 'vitest';
import {committedBackendSourceFingerprint} from './buildBackendFingerprint';

const dirs:string[]=[];
afterEach(()=>{for(const dir of dirs.splice(0))rmSync(dir,{recursive:true,force:true});});

it('fingerprints committed backend Python code, never modified worktree files',()=>{
 const root=mkdtempSync(path.join(tmpdir(),'sterling-backend-fingerprint-'));
 dirs.push(root);
 const git=(...args:string[])=>execFileSync('git',args,{cwd:root,encoding:'utf8'}).trim();
 git('init','-q');
 mkdirSync(path.join(root,'backend','app'),{recursive:true});
 writeFileSync(path.join(root,'backend','main.py'),'print("start")\n');
 writeFileSync(path.join(root,'backend','app','routing.py'),'def route(): return 3\n');
 writeFileSync(path.join(root,'backend','app','ignore.txt'),'unrelated\n');
 git('add','.');
 git('-c','user.email=ci@example.test','-c','user.name=CI','commit','-qm','fixture');
 const sha=git('rev-parse','HEAD');
 const expected=createHash('sha256')
  .update('app/routing.py').update('def route(): return 3\n')
  .update('main.py').update('print("start")\n').digest('hex');
 expect(committedBackendSourceFingerprint(sha,root)).toBe(expected);
 writeFileSync(path.join(root,'backend','app','routing.py'),'def route(): return 9\n');
 expect(committedBackendSourceFingerprint(sha,root)).toBe(expected);
 expect(committedBackendSourceFingerprint('INVALID',root)).toBe('');
 git('add','.');
 git('-c','user.email=ci@example.test','-c','user.name=CI','commit','-qm','changed');
 expect(committedBackendSourceFingerprint(git('rev-parse','HEAD'),root)).not.toBe(expected);
});
