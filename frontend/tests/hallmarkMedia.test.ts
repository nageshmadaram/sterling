import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {describe,it,expect} from 'vitest';
import {HALLMARK_THEMES} from '../src/appearance/catalog';

describe('sandboxed Hallmark material bridge',()=>{
  function sandbox(){
    let listener:(event:unknown)=>void=()=>{};
    const parent={},style=new Map<string,string>(),dataset:Record<string,string>={};
    runInNewContext(readFileSync('public/media/color-scheme.js','utf8'),{
      parent,addEventListener:(_:string,fn:typeof listener)=>{listener=fn;},
      document:{documentElement:{dataset,style:{setProperty:(k:string,v:string)=>style.set(k,v),removeProperty:(k:string)=>style.delete(k)},classList:{toggle:()=>{}}}},
    });
    return {parent,style,dataset,send:(data:unknown,source:unknown=parent)=>listener({source,data})};
  }
  it('applies all 50 materials and removes them when returning to classic',()=>{
    const frame=sandbox();
    for(const theme of HALLMARK_THEMES){
      frame.send({type:'sterling.media.material',preset:theme.id,tokens:{'hallmark-bg':theme.bg,'hallmark-surface':theme.surface,'hallmark-text':theme.text,'hallmark-border':theme.border,'text-muted':theme.text}});
      expect(frame.dataset.material).toBe(theme.id);
      expect(frame.style.get('--hallmark-bg')).toBe(theme.bg);
    }
    frame.send({type:'sterling.media.material',preset:'default',tokens:{}});
    expect(frame.dataset.material).toBeUndefined();expect(frame.style.size).toBe(0);
  });
  it('rejects foreign windows and arbitrary CSS values',()=>{
    const frame=sandbox();
    const data={type:'sterling.media.material',preset:'hallmark-ink',tokens:{'hallmark-bg':'url(https://invalid.example)'}};
    frame.send(data,{});frame.send(data);
    expect(frame.dataset.material).toBeUndefined();expect(frame.style.size).toBe(0);
  });
});
