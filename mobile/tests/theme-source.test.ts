/**
 * Source-level guard against reintroducing static dark-only colors in Expo
 * components. Palette definitions are intentionally excluded.
 */
import {describe,it,expect} from 'vitest';
import {readdirSync,readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {dirname,join} from 'node:path';

const root=join(dirname(fileURLToPath(import.meta.url)),'..');
function sources(dir:string):string[] {
  return readdirSync(dir,{withFileTypes:true}).flatMap(entry=>{
    const path=join(dir,entry.name);
    if(entry.isDirectory())return sources(path);
    return entry.isFile()&&/\.tsx$/.test(entry.name)?[path]:[];
  });
}
describe('native theme consumer integrity',()=>{
  const screens=[...sources(join(root,'app')),...sources(join(root,'src','components'))];
  it('does not import the fixed legacy palette in mounted screens',()=>{
    for(const file of screens){
      const body=readFileSync(file,'utf8');
      expect(body, file).not.toMatch(/import\s*\{\s*theme\s*\}\s*from\s*['"][^'"]*styles\/theme['"]/);
    }
  });
  it('keeps raw CSS color literals out of native screens',()=>{
    for(const file of screens){
      const body=readFileSync(file,'utf8');
      const literals=body.split(/\r?\n/).flatMap((line,i)=>
        /^\s*(?:\/\/|\*)/.test(line)?[]:
          [...line.matchAll(/#[\da-fA-F]{3,8}\b|rgba?\(\s*\d/gi)].map(m=>String(i+1)+': '+m[0]));
      expect(literals,file).toEqual([]);
    }
  });
});
