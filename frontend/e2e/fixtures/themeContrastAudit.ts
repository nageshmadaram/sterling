/**
 * Computes actual foreground/background contrast for currently rendered DOM
 * text. This is a visible-state audit, not proof of every dynamic state.
 * Paints behind images/gradients and canvas-rendered text are UNKNOWN.
 */
export type ThemeContrastFinding = {
  selector: string;
  text: string;
  ratio: number;
  foreground: string;
  background: string;
  kind: 'text' | 'placeholder';
};
export type ThemeContrastReport = {
  checked: number;
  unknown: number;
  exempt: number;
  violations: ThemeContrastFinding[];
};

export function auditVisibleThemeContrast(scope?: unknown): ThemeContrastReport {
  type RGB = { r: number; g: number; b: number; a: number };
  const parse = (value: string): RGB | null => {
    const match = value.match(/^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+))?\s*\)$/);
    if (!match) return null;
    return {r: Number(match[1]), g: Number(match[2]), b: Number(match[3]), a: match[4] === undefined ? 1 : Number(match[4])};
  };
  const mix = (top: RGB, lower: RGB): RGB => ({
    r: top.r * top.a + lower.r * (1 - top.a),
    g: top.g * top.a + lower.g * (1 - top.a),
    b: top.b * top.a + lower.b * (1 - top.a),
    a: 1
  });
  const channel = (v: number) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const lum = (c: RGB) => channel(c.r) * .2126 + channel(c.g) * .7152 + channel(c.b) * .0722;
  const contrast = (a: RGB, b: RGB) => {
    const high = Math.max(lum(a), lum(b));
    const low = Math.min(lum(a), lum(b));
    return (high + .05) / (low + .05);
  };
  const styleCache = new WeakMap<Element, CSSStyleDeclaration>();
  const styleOf = (el: Element) => {
    let value = styleCache.get(el);
    if (!value) {value = getComputedStyle(el); styleCache.set(el,value);}
    return value;
  };
  const looksVisible = (el: Element) => {
    if (!el.getClientRects().length || el.closest('[aria-hidden="true"],[inert]')) return false;
    let current: Element | null = el;
    while (current) {
      const style = styleOf(current);
      if (style.display === 'none' || style.visibility !== 'visible' || Number(style.opacity) === 0) return false;
      current = current.parentElement;
    }
    return true;
  };
  const surface = (el: Element): RGB | null => {
    const chain: Element[] = [];
    for (let current: Element | null = el; current; current = current.parentElement) chain.push(current);
    chain.reverse();
    const scheme = styleOf(document.documentElement).colorScheme;
    const darkCanvas = scheme.split(/\s+/)[0] === 'dark';
    let base: RGB = darkCanvas ? {r:0,g:0,b:0,a:1} : {r:255,g:255,b:255,a:1};
    let uncertain = false;
    for (const layer of chain) {
      const computed = styleOf(layer);
      // A later fully opaque solid surface can cover a gradient below it.
      const bg = parse(computed.backgroundColor);
      if (bg && bg.a >= 1) uncertain = false;
      if (computed.backgroundImage !== 'none') uncertain = true;
      if (bg) base = mix(bg, base);
    }
    return uncertain ? null : base;
  };
  const selectorOf = (el: Element): string => {
    const parts: string[] = [];
    for (let current: Element | null = el; current && parts.length < 4; current = current.parentElement) {
      const element = current as HTMLElement;
      const id = element.id ? '#' + element.id.replace(/[^a-zA-Z0-9_-]/g, '') : '';
      const cls = (typeof element.className === 'string' ? element.className : '').split(/\s+/).filter(Boolean).slice(0,2).join('.');
      parts.unshift(element.tagName.toLowerCase() + id + (cls ? '.' + cls : ''));
      if (id) break;
    }
    return parts.join(' > ');
  };
  let checked = 0, unknown = 0, exempt = 0;
  const violations: ThemeContrastFinding[] = [];
  // Locator.evaluate supplies the element as its first argument. Existing
  // locator calls still audit the document; page calls may supply a selector.
  const selector = typeof scope === 'string' ? scope : undefined;
  const root = selector ? document.querySelector(selector) : document.body;
  if (!root) throw new Error('Contrast audit scope is missing: ' + selector);
  const elements = [root, ...Array.from(root.querySelectorAll('*'))];
  for (const el of elements) {
    if (el.matches('script,style,noscript,svg,canvas,img,video') || el.closest('svg,canvas')) continue;
    if (!looksVisible(el)) continue;
    // WCAG 1.4.3 explicitly exempts inactive user-interface components.
    if (el.matches(':disabled,[aria-disabled="true"]') || el.closest('[disabled],[aria-disabled="true"]')) {
      exempt++;
      continue;
    }
    const direct = [...el.childNodes].filter(n => n.nodeType === Node.TEXT_NODE)
      .map(n => n.textContent?.trim() ?? '').filter(Boolean).join(' ').trim();
    const input = el.matches('input,textarea') ? el as HTMLInputElement : null;
    const entries: Array<{text:string;kind:'text'|'placeholder';color:string}> = [];
    if (direct) entries.push({text:direct,kind:'text',color:styleOf(el).color});
    if (input && input.placeholder && !input.value) {
      entries.push({text:input.placeholder,kind:'placeholder',color:getComputedStyle(el,'::placeholder').color});
    }
    if (!entries.length) continue;
    // Fractional opacity on any ancestor blends the entire subtree into
    // backdrop pixels. Without compositing that scene, its contrast is unknown.
    let fractionalOpacity = false;
    for (let parent: Element | null = el; parent; parent = parent.parentElement) {
      const opacity = Number(styleOf(parent).opacity);
      if (opacity > 0 && opacity < 1) { fractionalOpacity = true; break; }
    }
    if (fractionalOpacity) { unknown += entries.length; continue; }
    const bg = surface(el);
    if (!bg) {unknown += entries.length;continue;}
    for (const entry of entries) {
      const color = parse(entry.color);
      if (!color) {unknown++;continue;}
      const foreground = mix(color,bg);
      const computed = styleOf(el);
      // WCAG AA allows 3:1 for bold text >= 14pt (18.67px), or normal >= 18pt (24px).
      const px = parseFloat(computed.fontSize) || 16;
      const weight = Number(computed.fontWeight) || (computed.fontWeight === 'bold' ? 700 : 400);
      const minimum = entry.kind === 'text' && (px >= 24 || (px >= 18.67 && weight >= 700)) ? 3 : 4.5;
      const ratio = contrast(foreground,bg);
      checked++;
      if (ratio < minimum) violations.push({
        selector:selectorOf(el), text:entry.text.slice(0,90),
        ratio:Number(ratio.toFixed(2)), foreground:entry.color,
        background:'rgb('+[bg.r,bg.g,bg.b].map(n=>Math.round(n)).join(', ')+')',
        kind:entry.kind
      });
    }
  }
  return {checked,unknown,exempt,violations};
}
