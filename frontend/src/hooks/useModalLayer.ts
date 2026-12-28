import {SDL_LAYER} from '../sdl/tokens';
import {useLayoutEffect,useRef,type RefObject} from 'react';
const layers:Array<{id:symbol;previous:HTMLElement|null;panel:HTMLElement|null;inert:boolean;root:HTMLElement|null;priorZ:string;priorPriority:string;z:number}>=[];
let restoreRoots:Array<HTMLElement>=[];
let overflow='';
function visible(element:HTMLElement){
  for(let node:HTMLElement|null=element;node;node=node.parentElement){const style=getComputedStyle(node);if(style.display==='none'||style.visibility==='hidden')return false;}
  return true;
}
// Roving-tabindex controls (such as Profile tabs) must not enter the modal's
// first/last focus-trap boundary while tabindex=-1.
const focusable = 'button,a[href],input:not([type=hidden]),select,textarea,summary,[tabindex]';

export function modalControls(panel: HTMLElement | null) {
  if (!panel) return [];
  const candidates = panel.querySelectorAll<HTMLElement>(focusable);
  // Many controls share ancestors. Read each ancestor's display once per
  // keyboard event, then discard the cache so dynamic forms stay current.
  const displayed = new Map<HTMLElement, boolean>();
  function isDisplayed(element: HTMLElement): boolean {
    const cached = displayed.get(element);
    if (cached !== undefined) return cached;
    const result = getComputedStyle(element).display !== 'none' &&
      (!element.parentElement || isDisplayed(element.parentElement));
    displayed.set(element, result);
    return result;
  }
  const controls = [...candidates].filter(el => {
    if (el.matches(':disabled') || el.closest('[inert],[hidden]')) return false;
    const summary = el.tagName === 'SUMMARY' &&
      el.parentElement?.tagName === 'DETAILS' && el.parentElement.querySelector(':scope > summary') === el;
    if (el.tabIndex < 0 && !(summary && !el.hasAttribute('tabindex'))) return false;
    for (let ancestor = el.parentElement; ancestor; ancestor = ancestor.parentElement) {
      if (ancestor.matches('details:not([open])') &&
          !ancestor.querySelector(':scope > summary')?.contains(el)) return false;
    }
    return isDisplayed(el) && getComputedStyle(el).visibility === 'visible';
  });
  const selectedRadios = controls.filter((el): el is HTMLInputElement =>
    el instanceof HTMLInputElement && el.type === 'radio' && el.checked && !!el.name);
  return controls.filter(el => {
    if (!(el instanceof HTMLInputElement) || el.type !== 'radio' || el.checked || !el.name) return true;
    return !selectedRadios.some(selected => selected.name === el.name && selected.form === el.form);
  }).sort((a,b) => (a.tabIndex > 0 ? a.tabIndex : Infinity) - (b.tabIndex > 0 ? b.tabIndex : Infinity));
}
/** Shared focus, scroll and background behavior for portalled application dialogs. */
export function useModalLayer(open:boolean,panel:RefObject<HTMLElement|null>,onClose:()=>void){
  const close=useRef(onClose);close.current=onClose;
  useLayoutEffect(()=>{
    if(!open)return;
    const id=Symbol('modal'),previous=document.activeElement as HTMLElement|null;
    if(!layers.length){
      overflow=document.body.style.overflow;document.body.style.overflow='hidden';
      restoreRoots=[...document.querySelectorAll<HTMLElement>('.workspace-shell,.stellar-app,.sterling-signin,.term-root')].filter(root=>!root.hasAttribute('inert')&&!root.parentElement?.closest('.workspace-shell,.stellar-app,.sterling-signin'));
      restoreRoots.forEach(root=>root.setAttribute('inert',''));
    }
    layers.forEach(layer=>layer.panel?.setAttribute('inert',''));
    // Portalled panels share one stacking authority even when a legacy owner
    // still supplies a high inline z-index. Restore its original style on exit.
    const root=panel.current?.parentElement===document.body?panel.current:panel.current?.parentElement||null;
    const priorZ=root?.style.zIndex||'';
    const priorPriority=root?.style.getPropertyPriority('z-index')||'';
    const base=parseInt(getComputedStyle(document.documentElement).getPropertyValue('--sdl-layer-overlay'))||SDL_LAYER.overlay;
    const z=layers.length?Math.max(base,...layers.map(layer=>layer.z))+1:base;
    if(root)root.style.setProperty('z-index',String(z),'important');
    layers.push({id,previous,panel:panel.current,inert:panel.current?.hasAttribute('inert')||false,root,priorZ,priorPriority,z});
    const controls = () => modalControls(panel.current);
    (controls()[0]||panel.current)?.focus();
    const key=(event:KeyboardEvent)=>{
      if (layers.at(-1)?.id !== id || event.isComposing || event.keyCode === 229) return;
      if(event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();close.current();}
      if(event.key==='Tab'){
        const items=controls(),first=items[0],last=items.at(-1);
        if(!first){event.preventDefault();panel.current?.focus();return;}
        if(!items.includes(document.activeElement as HTMLElement)||(event.shiftKey?document.activeElement===first:document.activeElement===last)){
          event.preventDefault();(event.shiftKey?last:first)?.focus();
        }
      }
    };
    document.addEventListener('keydown',key,true);
    return()=>{
      document.removeEventListener('keydown',key,true);const index=layers.findIndex(layer=>layer.id===id);
      if (index < 0) return;
      const [removed] = layers.splice(index, 1);
      if (!removed.inert) removed.panel?.removeAttribute('inert');
      const nextOnRoot = layers.slice(index).find(layer => layer.root === removed.root);
      if (nextOnRoot) {
        nextOnRoot.priorZ = removed.priorZ;
        nextOnRoot.priorPriority = removed.priorPriority;
      } else {
        removed.root?.style.setProperty('z-index', removed.priorZ, removed.priorPriority);
      }
      const successor = layers[index];
      if (successor) {
        if (!successor.previous?.isConnected || removed.panel?.contains(successor.previous)) {
          successor.previous = removed.previous;
        }
        return;
      }
      const top = layers.at(-1);
      if (top && !top.inert) top.panel?.removeAttribute('inert');
      if (!top) {
        restoreRoots.forEach(root => root.removeAttribute('inert'));
        restoreRoots = [];
        document.body.style.overflow = overflow;
      }
      let target = removed.previous;
      // An action menu may fold while its dialog is open. Return to its visible summary.
      let folded=target?.closest<HTMLDetailsElement>('details:not([open])');
      while(folded){
        target=folded.querySelector<HTMLElement>(':scope > summary')||target;
        folded=folded.parentElement?.closest<HTMLDetailsElement>('details:not([open])');
      }
      if (target?.isConnected && target !== document.body && !target.closest('[inert],[hidden]') &&
          !target.matches(':disabled') && visible(target) && (!top || top.panel?.contains(target))) {
        target.focus();
      } else if (top) {
        (modalControls(top.panel)[0] || top.panel)?.focus();
      } else {
        document.querySelector<HTMLElement>('.account-menu-trigger')?.focus();
      }
    };
  },[open,panel]);
}
