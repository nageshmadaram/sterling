/**
 * Synchronise the browser's address/status bar with the currently applied
 * theme tokens, including Europe and future custom appearance presets.
 * Never infer appearance from an IP address or change trading status colours.
 */
export function syncBrowserChrome(): void {
  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]');
  if (!meta) return;
  const root = document.documentElement;
  const styles = getComputedStyle(root);
  const raw = (styles.getPropertyValue('--k-bg') || styles.getPropertyValue('--bg')).trim();
  // Theme tokens are authored as CSS colors; never write unresolved var() into meta.
  const valid = /^(#[0-9a-f]{3,8}|rgba?\([\d\s.,%]+\))$/i.test(raw);
  meta.content = valid ? raw : root.style.colorScheme === 'dark' ? '#131314' : '#ffffff';
}
