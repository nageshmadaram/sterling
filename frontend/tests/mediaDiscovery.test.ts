import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {Script,createContext} from 'node:vm';
import {describe,expect,it} from 'vitest';

type Station={id:string;title:string;country:string;languages:string[];tags:string[];pop:number};
function load(){
  const window:Record<string,unknown>={};
  const context=createContext({window,setTimeout,requestAnimationFrame:(cb:()=>void)=>setTimeout(cb,0)});
  for(const file of ['discovery-data.js','discovery.js'])new Script(readFileSync(resolve(process.cwd(),'media',file),'utf8')).runInContext(context);
  return window as {SterlingDiscoveryData:any;SterlingDiscovery:any};
}
const station=(id:string,title:string,country:string,languages:string[],tags:string[],pop=10):Station=>({id,title,country,languages,tags,pop});
function engine(items:Station[],current?:Station){
  const {SterlingDiscovery}=load();
  return SterlingDiscovery.create({kind:'radio',items:()=>items,key:(s:Station)=>s.id,title:(s:Station)=>s.title,art:()=>'',
    country:(s:Station)=>s.country,languages:(s:Station)=>s.languages,tags:(s:Station)=>s.tags,pop:(s:Station)=>s.pop,
    current:()=>current,recent:()=>[],liked:()=>[],play:()=>{}});
}

describe('discovery reference data',()=>{
  it('maps catalogue country names and codes to one country',()=>{
    const D=load().SterlingDiscoveryData;
    expect(D.country('The United States Of America')?.iso).toBe('us');
    expect(D.country('The United Kingdom Of Great Britain And Northern Ireland')?.iso).toBe('gb');
    expect(D.country('Taiwan, Republic Of China')?.iso).toBe('tw');
    expect(D.country('IN')?.name).toBe('India');
    expect(D.country('XX')).toBeNull();
  });
  it('collapses regional spellings and treats language tags as languages',()=>{
    const D=load().SterlingDiscoveryData;
    expect(D.language('american english')).toBe('english');
    expect(D.language('español mexico')).toBe('spanish');
    expect(D.language('Indian')).toBe('');
    expect(D.isLanguage('telugu')).toBe(true);
    expect(D.tag('fm')).toBe('');
    expect(D.nativeName('telugu')).toBe('తెలుగు');
  });
});

describe('discovery engine',()=>{
  const anchor=station('a','AIR Hyderabad','India',[],['telugu','classical']);
  const air=Array.from({length:8},(_,i)=>station('air'+i,'AIR Station '+i,'India',['telugu'],['classical'],50));
  const others=[station('tori','TORi Live','India',['telugu'],['film'],20),station('melody','Melody Telugu','India',['telugu'],['melody'],15),
    station('jazz','Paris Classical','France',['french'],['classical'],30),station('vienna','Wien Klassik','Austria',['german'],['classical'],25)];
  const items=[anchor,...air,...others];
  it('diversifies related picks instead of returning one network',()=>{
    const picks=engine(items,anchor).related(anchor,{limit:6});
    const airCount=picks.filter((r:{key:string})=>r.key.startsWith('air')).length;
    expect(picks).toHaveLength(6);
    expect(airCount).toBeLessThan(6);
    expect(picks.every((r:{reason:string})=>r.reason.length>0)).toBe(true);
  });
  it('infers the language from a language tag and explains picks with it',()=>{
    const picks=engine(items,anchor).related(anchor,{limit:3});
    expect(picks[0].reason).toMatch(/తెలుగు/);
  });
  it('builds distinct queue sections without repeating a station',()=>{
    const sections=engine(items,anchor).queue(anchor);
    expect(sections[0].id).toBe('like');
    expect(sections.map((s:{id:string})=>s.id)).toContain('world');
    const keys=sections.flatMap((s:{items:{key:string}[]})=>s.items.map(r=>r.key));
    expect(new Set(keys).size).toBe(keys.length);
    expect(keys).not.toContain('a');
    const world=sections.find((s:{id:string})=>s.id==='world');
    expect(world.items.every((r:{key:string})=>['jazz','vienna'].includes(r.key))).toBe(true);
  });
});
