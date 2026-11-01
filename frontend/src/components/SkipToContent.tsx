import type { MouseEvent } from 'react';

/**
 * A single keyboard-first bypass for Login, KITE, Administration, TV and Radio.
 * Targets are resolved at activation because routes are lazy and guarded by auth.
 * Using a real link preserves keyboard semantics and makes the control discoverable.
 */
export function SkipToContent() {
  const skip = (event: MouseEvent<HTMLAnchorElement>) => {
    // A selector list is returned in document order, not preference order. Never
    // focus the shell/header or a retained, inactive media player's main.
    const target = [...document.querySelectorAll<HTMLElement>('main, [role="main"]')]
      .find(element => !element.closest('[hidden], [inert], [aria-hidden="true"]')
        && getComputedStyle(element).display !== 'none');
    if (!target) return;
    event.preventDefault();
    const needsTabIndex = !target.hasAttribute('tabindex');
    if (needsTabIndex) target.setAttribute('tabindex', '-1');
    target.focus({ preventScroll: true });
    target.scrollIntoView?.({ block: 'start' });
    if (needsTabIndex) {
      target.addEventListener('blur', () => target.removeAttribute('tabindex'), { once: true });
    }
  };
  return <a className="sterling-skip-link" href="#sterling-main" onClick={skip}>Skip to main content</a>;
}
