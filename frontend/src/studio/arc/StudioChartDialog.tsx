import {useRef,type ReactNode,type CSSProperties} from 'react';
import {createPortal} from 'react-dom';
import {useStudioSurface} from '../useStudioSurface';
import {useModalLayer} from '../../hooks/useModalLayer';
import {useMobileBackLayer} from '../../hooks/useMobileBackLayer';
/** The chart's existing fields and callbacks remain in their source component. */
export function StudioChartDialog({title,onClose,style,backdropStyle,className,backdropClass,inlineInCurrent=false,children}:{title:string;onClose:()=>void;style:CSSProperties;backdropStyle:CSSProperties;className?:string;backdropClass?:string;inlineInCurrent?:boolean;children:ReactNode}){
 const surface=useStudioSurface(),studio=!!surface['data-edition'];const panel=useRef<HTMLDivElement>(null);
 useModalLayer(studio,panel,onClose);useMobileBackLayer(studio,onClose,'chart-dialog');
 const node=<div {...surface} data-studio-portal={studio?'native-dialog':undefined} className={`${backdropClass||''} su-chart-backdrop`} style={backdropStyle} onClick={onClose}>
  <div ref={panel} role={studio?'dialog':undefined} aria-modal={studio?true:undefined} aria-label={studio?title:undefined} tabIndex={studio?-1:undefined} className={`${className||''} su-chart-dialog`} style={style} onClick={event=>event.stopPropagation()}>{children}</div>
 </div>;
 return studio?createPortal(node,document.body):inlineInCurrent?<>{children}</>:node;
}
