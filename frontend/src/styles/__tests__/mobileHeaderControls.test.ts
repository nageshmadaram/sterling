import {expect,it} from 'vitest';
import css from '../globals.css?raw';

// The account menu dialog renders inside .sterling-mobile-controls. A
// descendant `button` selector squeezed every menu item to the 36px icon size.
it('sizes only the header icon buttons, not buttons inside the account menu',()=>{
 expect(css).not.toMatch(/\.sterling-mobile-controls\s+button/);
 expect(css).toContain('.sterling-mobile-controls > button { display:inline-flex;');
});
