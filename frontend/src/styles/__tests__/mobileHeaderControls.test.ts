import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';

// The account menu dialog renders inside .sterling-mobile-controls. A
// descendant `button` selector squeezed every menu item to the 36px icon size.
it('sizes only the header icon buttons, not buttons inside the account menu',()=>{
 const css=readFileSync(resolve(process.cwd(),'src/styles/globals.css'),'utf8');
 expect(css).not.toMatch(/\.sterling-mobile-controls\s+button/);
 expect(css).toContain('.sterling-mobile-controls > button { display:inline-flex;');
});
