import {useEffect,useRef,useState,type RefObject} from 'react';
import {modalControls} from '../../hooks/useModalLayer';
/** A responsive inspector uses the same DOM, including its live chart canvas. */
export function useInlineInspector(enabled:boolean,panel:RefObject<HTMLElement|null>,onClose:()=>void){
 const [phone,setPhone]=useState(()=>typeof window!=='undefined'&&(window.matchMedia?.('(max-width:700px)').matches??false));const close=useRef(onClose);close.current=onClose;
 useEffect(()=>{const q=window.matchMedia?.('(max-width:700px)');if(!q)return;const change=()=>setPhone(q.matches);q.addEventListener('change',change);return()=>q.removeEventListener('change',change);},[]);
 const active=enabled&&phone;
 useEffect(()=>{
  const node=panel.current;if(!active||!node)return;
  const previous=document.activeElement as HTMLElement|null;const inert:HTMLElement[]=[];
  for(let child:HTMLElement|null=node;child?.parentElement&&child.parentElement!==document.body;child=child.parentElement){
   for(const sibling of child.parentElement.children)if(sibling!==child&&sibling instanceof HTMLElement&&!sibling.matches('.su-inspector-mask')&&!sibling.hasAttribute('inert')){sibling.setAttribute('inert','');inert.push(sibling);}
  }
  const scroll=node.closest<HTMLElement>('.stellar-app')||document.body;
  const overflow=scroll.style.getPropertyValue('overflow'),priority=scroll.style.getPropertyPriority('overflow');
  // Studio's scroll owner has an important overflow rule. Lock that actual
  // owner, preserving its previous value and priority for exact restoration.
  scroll.style.setProperty('overflow','hidden','important');
  (node.querySelector<HTMLElement>('[data-inspector-close]')||node).focus({preventScroll:true});
  const key=(event:KeyboardEvent)=>{
   // A portalled child dialog owns focus and Escape while this inspector is inert.
   if(node.closest('[inert]'))return;
   if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close.current();return;}
   if(event.key!=='Tab')return;
   const items=modalControls(node),first=items[0],last=items.at(-1);
   if(!first){event.preventDefault();node.focus();return;}
   if(!node.contains(document.activeElement)||(event.shiftKey?document.activeElement===first:document.activeElement===last)){event.preventDefault();(event.shiftKey?last:first)?.focus();}
  };
  document.addEventListener('keydown',key);
  return()=>{document.removeEventListener('keydown',key);inert.forEach(el=>el.removeAttribute('inert'));scroll.style.setProperty('overflow',overflow,priority);if(previous?.isConnected)previous.focus({preventScroll:true});};
 },[active,panel]);
 return active;
}
