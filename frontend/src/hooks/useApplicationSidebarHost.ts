import {useLayoutEffect, useState} from 'react';

export const APPLICATION_SIDEBAR_SLOT = 'sterling-kite-navigation';
export const APPLICATION_SIDEBAR_ACTION = 'sterling-sidebar-action';

/** Use the actual application sidebar; standalone terminals retain their rail. */
export function useApplicationSidebarHost(enabled: boolean) {
  const [host, setHost] = useState<HTMLElement | null>(null);
  useLayoutEffect(() => {
    setHost(enabled ? document.getElementById(APPLICATION_SIDEBAR_SLOT) : null);
  }, [enabled]);
  return enabled && host?.isConnected ? host : null;
}

/** Close the phone drawer before opening another surface and capturing focus. */
export function applicationSidebarAction(action?: () => void) {
  const host = document.getElementById(APPLICATION_SIDEBAR_SLOT);
  if (host) host.dispatchEvent(new CustomEvent(APPLICATION_SIDEBAR_ACTION, {
    bubbles: true, detail: {action},
  }));
  else action?.();
}
