import type { ReactNode } from 'react';
import {StartupPending} from '../StartupCurtain';
export function SessionRestoreCard({message,children}:{stage:'session'|'settings';message:string;children?:ReactNode}) {
 if(!children)return <StartupPending/>;
 return <main className="workspace-state"><p role="alert">{message}</p>{children}</main>;
}
