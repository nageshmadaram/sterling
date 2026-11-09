/**
 * Synchronise the browser's address/status bar with the currently applied
 * theme tokens, including Europe and future custom appearance presets.
 * Never infer appearance from an IP address or change trading status colours.
 */
export function syncBrowserChrome(): void {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (!meta) return;
  const root = document.documentElement;
  // Resolve aliases and modern CSS colors through a real computed property.
  const probe = document.createElement('span');
  probe.style.cssText = 'position:absolute;visibility:hidden;pointer-events:none';
  probe.style.backgroundColor = 'var(--k-bg, var(--bg))';
  root.appendChild(probe);
  const surface = document.querySelector<HTMLElement>('.workspace-shell, .stellar-app, .sterling-signin');
  const background = surface && getComputedStyle(surface).backgroundColor;
  const color = background && !['transparent', 'rgba(0, 0, 0, 0)'].includes(background)
    ? background : getComputedStyle(probe).backgroundColor;
  probe.remove();
  meta.content = color && !color.includes('var(') && color !== 'rgba(0, 0, 0, 0)' && color !== 'transparent'
    ? color : root.style.colorScheme === 'dark' ? '#131314' : '#ffffff';
}
