// Counts raw design literals in app code (tests, the SDL source and the art palettes excluded).
import {readdirSync,readFileSync,statSync} from 'node:fs';
import path from 'node:path';
export const RULES={
  hexColour:/#[0-9a-fA-F]{3,8}\b(?![-\w])/g,
  rgbHslColour:/\b(?:rgba?|hsla?)\(/g,
  numericFontSize:/fontSize:\s*['"]?[\d.]+(?:px)?['"]?|font-size:\s*[\d.]+px/g,
  numericZIndex:/zIndex:\s*-?\d|z-index:\s*-?\d/g,
  numericRadius:/borderRadius:\s*['"]?\d|border-radius:\s*\d/g,
};
export function countLiterals(srcDir){
  const totals=Object.fromEntries(Object.keys(RULES).map(k=>[k,0]));
  const walk=dir=>{for(const name of readdirSync(dir)){const file=path.join(dir,name);
    if(statSync(file).isDirectory()){if(!['__tests__','test','sdl','art'].includes(name))walk(file);continue;}
    if(!/\.(tsx?|css)$/.test(name)||/\.test\./.test(name))continue;
    const text=readFileSync(file,'utf8');for(const [k,re] of Object.entries(RULES))totals[k]+=(text.match(re)||[]).length;}};
  walk(srcDir);return totals;
}
