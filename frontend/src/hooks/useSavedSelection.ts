import { useState, useCallback, type Dispatch, type SetStateAction } from 'react';

/**
 * Page navigation remains session-scoped. Other selections stay ephemeral
 * unless explicitly opted in; only signal-board *view* preferences use local
 * storage (and the authenticated preference-sync allowlist). This avoids
 * persisting transient order state, panes, simulations or search cursors.
 */
export function useSavedSelection<T extends string | boolean>(
 key: string | undefined,
 fallback: T,
 initialSelection?: T | null,
 persist?: 'local',
): [T, Dispatch<SetStateAction<T>>] {
 const navigation=Boolean(key?.startsWith('workspace.'));
 const local=Boolean(key && persist==='local' && !navigation);
 const storageKey=local ? `sterling.board.filters.v1.${key}` : navigation ? `sterling.page.${key}` : '';
 const [value,setValue]=useState<T>(()=>{
  if(initialSelection!=null)return initialSelection;
  if(!storageKey)return fallback;
  try{
   const storage=local ? localStorage : sessionStorage;
   const parsed=JSON.parse(storage.getItem(storageKey)??'null');
   return typeof parsed===typeof fallback?parsed:fallback;
  }catch{return fallback;}
 });
 const update=useCallback<Dispatch<SetStateAction<T>>>(next=>setValue(previous=>{
  const resolved=typeof next==='function'?next(previous):next;
  if(storageKey)try{
   const storage=local ? localStorage : sessionStorage;
   storage.setItem(storageKey,JSON.stringify(resolved));
  }catch{/* Blocked storage must never break the signal table. */}
  return resolved;
 }),[storageKey,local]);
 return [value,update];
}
