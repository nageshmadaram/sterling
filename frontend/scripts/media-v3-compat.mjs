// Tailwind v3-compatible `space-*` and `divide-*` rules for the media players.
//
// Tailwind v4 rewrote these utilities as `:where(.space-y-2 > :not(:last-child))`
// with zero specificity, putting the gap on the opposite side of each child.
// The TV and Radio templates reset margins and borders in their own <style>
// blocks, so under v4 those resets silently win and lists collapse (measured:
// TV drawer items shifted up to 16px). v3 used
// `.space-y-2 > :not([hidden]) ~ :not([hidden])` (specificity 0,3,0).
//
// build-media-styles.mjs calls this with the template class manifest, writes
// the result next to media/utilities.css and imports it there. The
// `@source not inline(...)` line stops v4 generating its own version of the
// same classes, so each class is emitted exactly once with v3 semantics.

const BREAKPOINTS = {sm: '640px', md: '768px', lg: '1024px', xl: '1280px', '2xl': '1536px'};

const esc = (s) => s.replace(/[^a-zA-Z0-9_-]/g, (c) => `\\${c}`);
const sib = ' > :not([hidden]) ~ :not([hidden])';

// v3 spacing scale: numeric keys are multiples of 0.25rem, plus `px`.
function spacing(key) {
  if (key === 'px') return '1px';
  if (key === '0') return '0px';
  if (/^\d+(\.5)?$/.test(key)) return `${Number(key) * 0.25}rem`;
  return null;
}

function alpha(mod) {
  if (mod === undefined) return null;
  const arb = /^\[(\d*\.?\d+)\]$/.exec(mod);
  if (arb) return Number(arb[1]);
  if (/^\d+$/.test(mod)) return Number(mod) / 100;
  return null;
}

function colour(name, colours) {
  const arb = /^\[(#[0-9a-fA-F]{3,8}|rgba?\([^\]]*\))\]$/.exec(name);
  if (arb) return arb[1];
  if (name === 'transparent') return 'transparent';
  if (name === 'current') return 'currentColor';
  if (name === 'inherit') return 'inherit';
  return colours[name] ?? null;
}

// Names Tailwind would treat as a colour; anything else (`divide-by` in a
// script, say) is plain text in the manifest and is ignored.
const PALETTE = /^(?:\[.*\]|black|white|transparent|current|inherit|(?:slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose|mauve|olive|mist|taupe)-\d+)$/;

/**
 * @param {string[]} tokens class-manifest tokens
 * @param {Record<string,string>} colours v3 colour values by name (e.g. white → #fff)
 * @returns {{css: string, classes: string[]}}
 */
export function v3SpacingCompat(tokens, colours) {
  const rules = [];
  const classes = [];
  const unsupported = [];
  for (const token of [...new Set(tokens)].sort()) {
    const m = /^(?:(sm|md|lg|xl|2xl):)?(-?)(space-[xy]|divide)(?:-(.+))?$/.exec(token);
    if (!m) continue;
    const [, bp, neg, kind, rest] = m;
    // Any other variant prefix (hover:, group-hover:, ...) is not reproduced.
    let body = null;
    if (kind === 'space-x' || kind === 'space-y') {
      const axis = kind.at(-1);
      const r = `var(--tw-space-${axis}-reverse)`;
      if (rest === 'reverse' && !neg) {
        body = `--tw-space-${axis}-reverse: 1;`;
      } else {
        const v = rest === undefined ? null : spacing(rest);
        if (v) {
          const size = neg ? `-${v}` : v;
          body = axis === 'x'
            ? `--tw-space-x-reverse: 0; margin-right: calc(${size} * ${r}); margin-left: calc(${size} * calc(1 - ${r}));`
            : `--tw-space-y-reverse: 0; margin-top: calc(${size} * calc(1 - ${r})); margin-bottom: calc(${size} * ${r});`;
        }
      }
    } else if (!neg) {
      const width = /^([xy])(?:-(0|2|4|8))?$/.exec(rest ?? '');
      const reverse = /^([xy])-reverse$/.exec(rest ?? '');
      const style = /^(solid|dashed|dotted|double|none)$/.exec(rest ?? '');
      if (width) {
        const [, axis, px = '1'] = width;
        const w = `${px}px`;
        const r = `var(--tw-divide-${axis}-reverse)`;
        body = axis === 'x'
          ? `--tw-divide-x-reverse: 0; border-right-width: calc(${w} * ${r}); border-left-width: calc(${w} * calc(1 - ${r}));`
          : `--tw-divide-y-reverse: 0; border-top-width: calc(${w} * calc(1 - ${r})); border-bottom-width: calc(${w} * ${r});`;
      } else if (reverse) {
        body = `--tw-divide-${reverse[1]}-reverse: 1;`;
      } else if (style) {
        body = `border-style: ${style[1]};`;
      } else if (rest) {
        const slash = rest.lastIndexOf('/');
        const name = slash === -1 ? rest : rest.slice(0, slash);
        const mod = slash === -1 ? undefined : rest.slice(slash + 1);
        const c = colour(name, colours);
        const a = alpha(mod);
        if (c && (mod === undefined || a !== null)) {
          body = mod === undefined
            ? `border-color: ${c};`
            : `border-color: color-mix(in srgb, ${c} ${+(a * 100).toFixed(4)}%, transparent);`;
        }
      }
    }
    if (!body) {
      // Plain words (`divide`, `divide-by`, `space-x`) are not utilities.
      const colourLike = kind === 'divide' && rest && PALETTE.test(rest.split('/')[0]);
      const sizeLike = kind !== 'divide' && rest !== undefined && /^(?:\d|px|\[)/.test(rest);
      const widthLike = kind === 'divide' && /^[xy]-/.test(rest ?? '');
      if (colourLike || sizeLike || widthLike) unsupported.push(token);
      continue;
    }
    classes.push(token);
    const rule = `.${esc(token)}${sib} { ${body} }`;
    rules.push(bp ? `@media (min-width: ${BREAKPOINTS[bp]}) { ${rule} }` : rule);
  }
  // Variant-prefixed forms such as hover:space-x-2 never reach the regex above;
  // flag them so a template change cannot silently pick up v4 semantics.
  for (const token of tokens) {
    if (/^(?!(?:sm|md|lg|xl|2xl):)[^:\s]+:-?(?:space-[xy]-|divide-[xy]\b|divide-(?:white|black|\[))/.test(token)) unsupported.push(token);
  }
  if (unsupported.length) {
    throw new Error(
      `media styles: no Tailwind v3-compatible rule for ${[...new Set(unsupported)].join(', ')}. ` +
        'Extend scripts/media-v3-compat.mjs, or use gap-*/border utilities in the template.',
    );
  }
  const header =
    '/* Generated by scripts/build-media-styles.mjs from media/player-template-classes.txt.\n' +
    '   Do not edit: see scripts/media-v3-compat.mjs. */\n';
  const css =
    header +
    (classes.length ? `@source not inline(${JSON.stringify(classes.join(' '))});\n` : '') +
    rules.join('\n') +
    '\n';
  return {css, classes};
}
