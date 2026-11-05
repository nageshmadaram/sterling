import { Glyph } from '../../art/glyphs/Glyph';
import { icons8GlyphName } from '../icons8/Icons8Icon';

/** Navigation glyph for a page or command id. Always drawn: rails and menus need it to stay usable. */
export function NavigationIcon({id,size=18}:{id:string;size?:number}){
  return <Glyph name={icons8GlyphName(id)} size={size} weight={1.8} />;
}
