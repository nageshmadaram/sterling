import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {describe,expect,it} from 'vitest';
import {sdlCss,SDL_TYPE,SDL_RADIUS,SDL_LAYER} from '../src/sdl/tokens';
// @ts-expect-error plain ESM helper shared with the budget script
import {countLiterals} from './sdlLiterals.mjs';

const root=process.cwd();
describe('Sterling Design Language foundations',()=>{
  it('tokens.css is generated from tokens.ts (run `npm run sdl:tokens`)',()=>{
    expect(readFileSync(resolve(root,'src/sdl/tokens.css'),'utf8')).toBe(sdlCss());
  });
  it('keeps the scales the spec allows',()=>{
    const weights=new Set(Object.values(SDL_TYPE).map(([, , w])=>w));
    expect([...weights].every(w=>[400,500,600,700].includes(w))).toBe(true);
    expect(Math.min(...Object.values(SDL_TYPE).map(([s])=>s))).toBeGreaterThanOrEqual(11);
    expect(Object.keys(SDL_RADIUS)).toEqual(['sm','md','lg','full']);
    expect(Object.keys(SDL_LAYER)).toHaveLength(7);
  });
  it('raw design literals in app code only go down (ratchet)',()=>{
    const budget=JSON.parse(readFileSync(resolve(root,'src/sdl/literal-budget.json'),'utf8'));
    const now=countLiterals(resolve(root,'src'));
    for(const [rule,limit] of Object.entries(budget as Record<string,number>)){
      expect(now[rule],`${rule}: ${now[rule]} > budget ${limit}. Use --sdl-* tokens instead of raw values.`).toBeLessThanOrEqual(limit);
    }
  });
});
