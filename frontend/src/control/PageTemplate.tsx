import {useId,type ReactNode} from 'react';
export type PageKind = 'overview'|'resources'|'detail'|'analysis'|'trading'|'settings'|'setup'|'directory'|'media'|'activity'|'recovery';
export function PageHeader({title,description,context,actions}:{title:string;description:string;context?:ReactNode;actions?:ReactNode}) {
  return <header className="control-page-header"><div>{context&&<div className="control-page-context">{context}</div>}<h1>{title}</h1><p>{description}</p></div>{actions&&<div className="control-page-actions">{actions}</div>}</header>;
}
/** Composition only: domain components retain their subscriptions, drafts and action handlers. */
export function PageTemplate({kind,title,description,context,actions,children,aside}:{kind:PageKind;title:string;description:string;context?:ReactNode;actions?:ReactNode;children:ReactNode;aside?:ReactNode}) {
  const id=useId();
  return <main id="sterling-main" className="control-page" data-page-kind={kind} tabIndex={-1} aria-label={title}>
    <PageHeader title={title} description={description} context={context} actions={actions}/>
    <div className="control-page-layout"><div className="control-page-content">{children}</div>{aside&&<aside aria-labelledby={id}><h2 id={id}>Context</h2>{aside}</aside>}</div>
  </main>;
}
