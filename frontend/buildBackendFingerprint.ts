/** Build-time fingerprint of the exact committed Python runtime source.
 * This mirrors backend/app/core/runtime_identity.py source_fingerprint().
 * We intentionally do not use the mutable backend working tree: a published
 * UI may be built from origin/main while the service still runs an older SHA.
 */
import {execFileSync,spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';

export function committedBackendSourceFingerprint(commit:string,root:string):string {
 if(!/^[a-f0-9]{40}$/.test(commit))return '';
 try{
  const listing=execFileSync('git',['ls-tree','-r','-z','--name-only',commit,'--','backend/main.py','backend/app'],{
   cwd:root,timeout:15000,maxBuffer:4*1024*1024,
  });
  const paths=listing.toString('utf8').split('\0')
   .filter(p=>p==='backend/main.py'||(p.startsWith('backend/app/')&&p.endsWith('.py')))
   .sort();
  if(!paths.includes('backend/main.py')||!paths.some(p=>p.startsWith('backend/app/')))return '';
  const result=spawnSync('git',['cat-file','--batch'],{
   cwd:root,timeout:30000,maxBuffer:64*1024*1024,
   input:Buffer.from(paths.map(p=>commit+':'+p+'\n').join('')),
  });
  if(result.error||result.status!==0||!Buffer.isBuffer(result.stdout))return '';
  const raw=result.stdout;
  const digest=createHash('sha256');
  let offset=0;
  for(const file of paths){
   const lineEnd=raw.indexOf(10,offset);
   if(lineEnd<0)return '';
   const header=raw.subarray(offset,lineEnd).toString('ascii');
   const match=/^[a-f0-9]{40,64} blob ([0-9]+)$/.exec(header);
   if(!match)return '';
   const size=Number(match[1]);
   if(!Number.isSafeInteger(size)||size<0||size>64*1024*1024)return '';
   const begin=lineEnd+1,end=begin+size;
   if(end>=raw.length||raw[end]!==10)return '';
   digest.update(file.slice('backend/'.length),'utf8');
   digest.update(raw.subarray(begin,end));
   offset=end+1;
  }
  return offset===raw.length?digest.digest('hex'):'';
 }catch{return '';} // No trustworthy source identity: fail closed.
}
