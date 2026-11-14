// Read-only, narrowly scoped release-identity proof. No browser authorization.
// The symmetric signing key is generated locally and never enters the build.
import fs from 'node:fs';
import path from 'node:path';
import {createHmac, randomBytes, timingSafeEqual} from 'node:crypto';
import {fileURLToPath} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const file=process.env.STERLING_RELEASE_PROBE_KEY || path.join(root,'.runtime/stack/release-probe.key');
const permitted=new Set(['/__sterling_web_health','/sterling-build.json']);

export function initializeReleaseProbeKey() {
  fs.mkdirSync(path.dirname(file),{recursive:true,mode:0o700});
  // Create a complete 0600 key before making its name visible. link() is
  // atomic and never overwrites a key created by another running gateway.
  const temp=file+'.'+process.pid+'.'+randomBytes(8).toString('hex');
  try {
    fs.writeFileSync(temp,randomBytes(32).toString('hex')+'\n',{flag:'wx',mode:0o600});
    try {fs.linkSync(temp,file);} catch(error){if(error.code!=='EEXIST')throw error;}
  } finally {try{fs.unlinkSync(temp);}catch{}}
  const stat=fs.lstatSync(file);
  if(!stat.isFile() || stat.isSymbolicLink() || (stat.mode & 0o077)!==0 || stat.uid!==process.getuid())
    throw new Error('Unsafe release probe signing-key permissions');
  const value=fs.readFileSync(file,'utf8').trim();
  if(!/^[a-f0-9]{64}$/.test(value))throw new Error('Invalid release probe signing key');
  return Buffer.from(value,'hex');
}

export function authorizedReleaseProbe(request, pathname, key) {
  if(!permitted.has(pathname))return false;
  const value=request.headers['x-sterling-release-probe'];
  if(typeof value!=='string')return false;
  const match=/^(\d{10})\.([a-f0-9]{64})$/.exec(value);
  if(!match)return false;
  const timestamp=Number(match[1]);
  if(!Number.isSafeInteger(timestamp) || Math.abs(Math.floor(Date.now()/1000)-timestamp)>30)return false;
  const expected=createHmac('sha256',key).update(`${timestamp}\nGET\n${pathname}`).digest();
  const actual=Buffer.from(match[2],'hex');
  return actual.length===expected.length && timingSafeEqual(actual,expected);
}

export function signReleaseProbe(pathname, key) {
  if (!permitted.has(pathname)) throw new Error('Unapproved release-probe route');
  const timestamp=Math.floor(Date.now()/1000);
  const signature=createHmac('sha256',key).update(`${timestamp}\nGET\n${pathname}`).digest('hex');
  return `${timestamp}.${signature}`;
}
