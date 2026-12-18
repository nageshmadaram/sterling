import {useEditionStore} from './editionStore';
import {useStudioTone} from './StudioBoundary';
import {useAppearance} from '../appearance/store';
import './overlays.css';
/** Apply only to an owned surface, including roots rendered through existing portals. */
export function useStudioSurface(){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const tone=useStudioTone();
 const motion=useAppearance(s=>s.settings.motion);
 return {'data-edition':studio?'studio' as const:undefined,'data-tone':studio?tone:undefined,'data-motion':studio?motion:undefined};
}
