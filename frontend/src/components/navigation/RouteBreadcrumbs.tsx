import type {ReactNode} from 'react';

/** Clickable ancestors with an inert current-page label; arbitrary depth. */
export type RouteCrumb={label:string;onSelect?:()=>void};
export function RouteBreadcrumbs({items,className=''}:{items:readonly RouteCrumb[];className?:string}):ReactNode {
  if(!items.length)return null;
  return <nav className={`sx-route-breadcrumb ${className}`.trim()} aria-label="Breadcrumb">
    {items.map((item,index)=><span key={index} className="sx-route-breadcrumb__item">
      {index>0&&<span className="sx-route-breadcrumb__separator" aria-hidden="true"> / </span>}
      {index===items.length-1
        ? <span className="sx-route-breadcrumb__current" aria-current="page">{item.label}</span>
        : item.onSelect
          ? <button className="sx-route-breadcrumb__link" type="button" onClick={item.onSelect}>{item.label}</button>
          : <span className="sx-route-breadcrumb__current">{item.label}</span>}
    </span>)}
  </nav>;
}
