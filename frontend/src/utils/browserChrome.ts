/**
 * Synchronise the browser's address/status bar with the currently applied
 * theme tokens, including Europe and future custom appearance presets.
 * Never infer appearance from an IP address or change trading status colours.
 */
export function syncBrowserChrome(): void {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (!meta) return;
  const root = document.documentElement;
  const surface = document.querySelector<HTMLElement>('.workspace-shell, .stellar-app, .sterling-signin');
  let color = surface && getComputedStyle(surface).backgroundColor;
  if (!color || color === 'transparent' || color === 'rgba(0, 0, 0, 0)') {
    const probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none';
    probe.style.backgroundColor = 'var(--k-bg, var(--bg))';
    root.appendChild(probe);
    color = getComputedStyle(probe).backgroundColor;
    probe.remove();
  }
  const next = color && !color.includes('var(') && color !== 'rgba(0, 0, 0, 0)' && color !== 'transparent'
    ? color : root.style.colorScheme === 'dark' ? '#131314' : '#ffffff';
  if (meta.content !== next) meta.content = next;
}
