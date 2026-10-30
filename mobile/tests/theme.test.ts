import {describe,expect,it} from 'vitest';
import {themeFor} from '../src/styles/theme';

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
  for(const mode of ['light','dark','grey'] as const){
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
  it('switching modes changes surface and text colors without affecting spacing',()=>{
    const light=themeFor('light'),dark=themeFor('dark'),grey=themeFor('grey');
    expect(light.colors.background).not.toBe(dark.colors.background);
    expect(grey.colors.background).not.toBe(dark.colors.background);
    expect(light.colors.textBright).not.toBe(dark.colors.textBright);
    expect(light.spacing).toEqual(dark.spacing);
  });
});
