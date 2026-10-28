import type {MediaKind} from './mediaBridge';
/** Call only after validating the mounted frame and opaque source origin. */
export function handleMediaActivity(kind:MediaKind,value:unknown):boolean{
 if(!value||typeof value!=='object')return false;
 const data=value as Record<string,unknown>;if(data.type!=='sterling.media.activity')return false;
 if(data.kind===kind&&typeof data.playing==='boolean'&&typeof data.blocked==='boolean'&&typeof data.interacted==='boolean')
  window.dispatchEvent(new CustomEvent('sterling-media-activity',{detail:{kind,playing:data.playing,blocked:data.blocked,interacted:data.interacted}}));
 return true;
}
