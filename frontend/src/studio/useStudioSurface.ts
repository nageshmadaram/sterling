import {useEditionStore} from './editionStore';
import {useStudioTone} from './StudioBoundary';
import {useAppearance} from '../appearance/store';
import './overlays.css';
import './arc/surfaces.css';
/** Apply only to an owned surface, including roots rendered through existing portals. */
export function useStudioSurface(){
 const studio=useEditionStore(s=>s.pref.edition==='studio');
 const tone=useStudioTone();
 const font=useAppearance(s=>s.settings.font);
 const motion=useAppearance(s=>s.settings.motion);
 return {'data-edition':studio?'studio' as const:undefined,'data-tone':studio?tone:undefined,'data-motion':studio?motion:undefined,'data-studio-font':studio&&font!=='preset'?'custom':undefined};
}
