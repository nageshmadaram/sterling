import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {SDL_FIXED_UI_COLORS,SDL_LEGACY_CSS_COLORS,SDL_V3_CSS_COLORS} from './sterling/frontend/src/sdl/tokens.ts';
const values=Object.fromEntries([...Object.entries(SDL_FIXED_UI_COLORS).map(([k,v])=>['fixed-'+k,v]),...Object.entries(SDL_LEGACY_CSS_COLORS).map(([k,v])=>['legacy-'+k,v]),...Object.entries(SDL_V3_CSS_COLORS).map(([k,v])=>['v3-'+k,v]),...[10,16].map(n=>['fixed-font-'+n,n+'px']),...[6,7,10,12].map(n=>['fixed-radius-'+n,n+'px'])]);
const normalized=s=>s.replace(/var\(--sdl-([\w-]+)\)/g,(all,k)=>values[k]??all).replace(/#[0-9a-fA-F]{3,8}\b/g,s=>s.toLowerCase()).replace(/\s+/g,'');
const results=[];
for(const name of ['globals','sterlingExperienceV3']){
 const path='frontend/src/styles/'+name+'.css';
 const before=execFileSync('git',['show','3b7eb08e:'+path],{cwd:'./sterling',encoding:'utf8'});
 const after=fs.readFileSync('./sterling/'+path,'utf8');
 const equivalent=normalized(before)===normalized(after);results.push({path,equivalent});
 if(!equivalent)process.exitCode=1;
}
console.log(JSON.stringify({method:'Expand fixed token values on both sources and compare CSS ignoring whitespace and hex case',results},null,2));
