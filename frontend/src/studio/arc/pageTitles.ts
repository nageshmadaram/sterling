import {useLayoutEffect,useRef} from 'react';
import {create} from 'zustand';
type Entry={owner:symbol;title:string};
/** Display metadata only. Never persisted and never used by a domain query/action. */
export const useArcPageTitles=create<{entries:Record<string,Entry>}>(()=>({entries:{}}));
export function useArcPageTitle(key:string,title:string){
 const owner=useRef(Symbol(key));
 useLayoutEffect(()=>{
  useArcPageTitles.setState(s=>({entries:{...s.entries,[key]:{owner:owner.current,title}}}));
  return()=>{useArcPageTitles.setState(s=>{if(s.entries[key]?.owner!==owner.current)return s;const entries={...s.entries};delete entries[key];return {entries};});};
 },[key,title]);
}
