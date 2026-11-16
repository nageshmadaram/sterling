// @vitest-environment node
import {expect,it} from 'vitest';
import {THEME_PRESETS} from './src/appearance/catalog';
import {publicLoginAppearance} from './loginAppearancePlugin';
it('emits public login presentation from every current appearance preset',()=>{
 let html='';
 const plugin=publicLoginAppearance();
 (plugin.generateBundle as Function).call({emitFile:(artifact:{source:string})=>{html=artifact.source;}});
 const match=html.match(/\/\* LOGIN_PALETTES_START \*\/([\s\S]*?)\/\* LOGIN_PALETTES_END \*\//);
 const palettes=JSON.parse(match![1]);
 for(const preset of THEME_PRESETS)expect(palettes[preset.id]).toEqual([preset.bg,preset.surface,preset.text,preset.accent,preset.dark]);
 expect(html).not.toMatch(/\/assets\/|\/src\/main/);
});
