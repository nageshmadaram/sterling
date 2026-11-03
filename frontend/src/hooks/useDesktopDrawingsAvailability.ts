import {useEffect,useState} from 'react';

/**
 * Dimensional drawings are an inspection/authoring tool, not a mobile feature.
 * Require a desktop-sized viewport and a fine, hover-capable pointing device.
 * The same gate applies to both account-menu and profile-security launchers.
 */
export const DESKTOP_DRAWINGS_QUERY='(min-width: 1024px) and (hover: hover) and (pointer: fine)';

const desktopAvailable=()=>typeof window!=='undefined'
  && window.matchMedia?.(DESKTOP_DRAWINGS_QUERY).matches===true;

export function useDesktopDrawingsAvailability(){
  const [available,setAvailable]=useState(desktopAvailable);
  useEffect(()=>{
    const media=window.matchMedia?.(DESKTOP_DRAWINGS_QUERY);
    if(!media)return;
    const update=()=>setAvailable(media.matches);
    update();
    media.addEventListener?.('change',update);
    return()=>media.removeEventListener?.('change',update);
  },[]);
  return available;
}
