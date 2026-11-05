import {describe,expect,it} from 'vitest';
import {themeFor,isStellarNativeTheme} from '../src/styles/theme';

const rgb = (hex:string) => {
  let h=hex.replace('#','');
  if(h.length===3)h=[...h].map(c=>c+c).join('');
  return [0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255).map(v=>v<=0.04045?v/12.92:((v+0.055)/1.055)**2.4);
};
const ratio = (a:string,b:string) => {
  const x=rgb(a),y=rgb(b);
  const la=x[0]*.2126+x[1]*.7152+x[2]*.0722;
  const lb=y[0]*.2126+y[1]*.7152+y[2]*.0722;
  return (Math.max(la,lb)+.05)/(Math.min(la,lb)+.05);
};

describe('native appearance palettes',()=>{
  for(const mode of ['light','dark','grey','stellar','stellar-dark'] as const){
    it(mode+' gives all text roles adequate AA contrast on canvas and cards',()=>{
      const {colors}=themeFor(mode);
      for(const text of ['textBright','textDim','textMuted'] as const){
        for(const surface of ['background','bgCard','bgHeader'] as const){
          expect(ratio(colors[text],colors[surface]),mode+'/'+text+'/'+surface).toBeGreaterThanOrEqual(4.5);
        }
      }
    });
    it(mode+' makes filled status badges legible',()=>{
      const {colors}=themeFor(mode);
      for(const bg of ['green','red','amber','blue','orange'] as const){
        expect(ratio(colors.onAccent,colors[bg]),mode+'/'+bg).toBeGreaterThanOrEqual(4.5);
      }
    });
  }
  for (const mode of ['stellar','stellar-dark'] as const) {
    it(mode+' keeps AA text contrast on canvas, cards and headers',()=>{
      const {colors}=themeFor(mode);
      for (const text of ['textBright','textDim','textMuted'] as const) {
        for (const surface of ['background','bgCard','bgHeader'] as const) {
          expect(ratio(colors[text],colors[surface]),mode+'/'+text+'/'+surface).toBeGreaterThanOrEqual(4.5);
        }
      }
    });
    it(mode+' preserves original buy/sell and status semantics',()=>{
      const color=themeFor(mode).colors;
      const stock=themeFor(mode==='stellar'?'light':'dark').colors;
      for (const semantic of ['green','red','amber','blue','orange','onAccent'] as const) {
        expect(color[semantic]).toBe(stock[semantic]);
      }
    });
  }
  it('Stellar preserves operational, financial and broker-facing colors',()=>{
    for(const [variant,base] of [['stellar','light'],['stellar-dark','dark']] as const){
      const stellar=themeFor(variant).colors,original=themeFor(base).colors;
      for(const key of ['green','red','amber','blue','orange','onAccent'] as const)
        expect(stellar[key],variant+'/'+key).toBe(original[key]);
      expect(stellar.background).not.toBe(original.background);
      expect(stellar.bgCard).not.toBe(original.bgCard);
    }
  });
  it('switching modes changes surface and text colors without affecting spacing',()=>{
    const light=themeFor('light'),dark=themeFor('dark'),grey=themeFor('grey');
    expect(light.colors.background).not.toBe(dark.colors.background);
    expect(grey.colors.background).not.toBe(dark.colors.background);
    expect(light.colors.textBright).not.toBe(dark.colors.textBright);
    expect(light.spacing).toEqual(dark.spacing);
  });
});

describe('native structural Stellar variants',()=>{
  it('enables the redesigned navigation and cards only for Stellar variants',()=>{
    expect(isStellarNativeTheme('stellar')).toBe(true);
    expect(isStellarNativeTheme('stellar-dark')).toBe(true);
    for(const classic of ['light','dark','grey'] as const)
      expect(isStellarNativeTheme(classic)).toBe(false);
  });
});
