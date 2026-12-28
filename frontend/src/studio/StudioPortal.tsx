import {Children,Fragment,cloneElement,isValidElement,type ReactNode} from 'react';
import {createPortal as reactPortal} from 'react-dom';
import {useStudioSurface} from './useStudioSurface';

/** Keep each native portal root and its handlers. No extra DOM or edition keys. */
function PortalSurface({children}:{children:ReactNode}){
 const surface=useStudioSurface();
 const attach=(child:ReactNode):ReactNode=>{
  if(!isValidElement<Record<string,unknown>>(child))return child;
  if(child.type===Fragment)return cloneElement(child,{},Children.map(child.props.children as ReactNode,attach));
  if(typeof child.type!=='string'||Object.hasOwn(child.props,'data-edition'))return child;
  return cloneElement(child,{...surface,'data-studio-portal':surface['data-edition']?'true':undefined});
 };
 return Children.map(children,attach);
}
/** Use only for ARC-owned portals; data, callbacks, focus and dismissal stay native. */
export function createStudioPortal(children:ReactNode,container:Element|DocumentFragment,key?:string|null){
 return reactPortal(<PortalSurface>{children}</PortalSurface>,container,key);
}
