import type { MouseEvent } from 'react';

/**
 * A single keyboard-first bypass for Login, KITE, Administration, TV and Radio.
 * Targets are resolved at activation because routes are lazy and guarded by auth.
 * Using a real link preserves keyboard semantics and makes the control discoverable.
 */
export function SkipToContent() {
  const skip = (event: MouseEvent<HTMLAnchorElement>) => {
    const target = document.querySelector<HTMLElement>(
      'main:not([hidden]), [role="main"]:not([hidden]), .term-root, .workspace-shell, .sterling-signin',
    );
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
  return <a className="sterling-skip-link" href="#root" onClick={skip}>Skip to main content</a>;
}
