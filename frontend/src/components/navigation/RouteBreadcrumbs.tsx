import type {ReactNode} from 'react';
import {Glyph} from '../../art/glyphs/Glyph';

/** Clickable ancestors with an inert current-page label; arbitrary depth. */
export type RouteCrumb={label:string;onSelect?:()=>void};
export function RouteBreadcrumbs({items,className=''}:{items:readonly RouteCrumb[];className?:string}):ReactNode {
  if(!items.length)return null;
  return <nav className={`sx-route-breadcrumb ${className}`.trim()} aria-label="Breadcrumb">
    {items.map((item,index)=>{
      const isHome=index===0&&item.label==='Home';
      const content=isHome
        ? <><Glyph name="home" size={15}/><span className="sx-route-breadcrumb__home-label">Home</span></>
        : item.label;
      return <span key={index} className="sx-route-breadcrumb__item">
        {index>0&&<span className="sx-route-breadcrumb__separator" aria-hidden="true"><Glyph name="chevron-right" size={13}/></span>}
        {index===items.length-1
          ? <span className="sx-route-breadcrumb__current" aria-current="page">{content}</span>
          : item.onSelect
            ? <button className="sx-route-breadcrumb__link" type="button"
                aria-label={isHome?'Home':undefined} onClick={item.onSelect}>{content}</button>
            : <span className="sx-route-breadcrumb__current">{content}</span>}
      </span>;
    })}
  </nav>;
}
