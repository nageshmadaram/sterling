import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
// @ts-expect-error -- plain ESM build helper without type declarations
import { v3SpacingCompat } from '../scripts/media-v3-compat.mjs';

// The media players were designed against Tailwind v3. These checks pin the
// compatibility choices made when the build moved to Tailwind v4.
describe('media Tailwind v4 build keeps v3 behaviour', () => {
  const css = () => readFileSync(resolve(process.cwd(), 'public/media/interface.css'), 'utf8');

  it('emits space/divide utilities with v3 sibling selectors, not zero-specificity :where()', () => {
    const out = css();
    expect(out).toContain('.space-y-1>:not([hidden])~:not([hidden]){');
    expect(out).toContain('.divide-y>:not([hidden])~:not([hidden]){');
    expect(out).not.toMatch(/:where\(\.(space-[xy]|divide)-/);
  });

  it('keeps preflight and utilities out of cascade layers so template CSS competes as before', () => {
    const out = css();
    expect(out).not.toMatch(/@layer (theme|base|components|utilities)\b/);
    // v3 preflight, not v4: gray-200 default borders and no !important on [hidden].
    expect(out).toMatch(/\*,:before,:after\{box-sizing:border-box;border:0 solid #e5e7eb/);
    expect(out).not.toMatch(/\[hidden\][^{]*\{display:none!important/);
  });

  it('pins v3 type, shadow and outline values', () => {
    const out = css();
    expect(out).toMatch(/--text-xs--line-height:1rem/);
    expect(out).toContain(".shadow-sm{--tw-shadow:0 1px 2px 0 var(--tw-shadow-color,#0000000d)");
    expect(out).toMatch(/\.outline-none\{outline-offset:2px;outline:2px solid #0000\}/);
  });

  it('generates v3 rules and fails loudly for forms it cannot reproduce', () => {
    const { css: out, classes } = v3SpacingCompat(
      ['space-x-2', 'sm:space-y-1.5', 'divide-y', 'divide-white/[0.05]', 'divide', 'divide-by', 'space-x'],
      { white: '#fff' },
    );
    expect(classes).toEqual(['divide-white/[0.05]', 'divide-y', 'sm:space-y-1.5', 'space-x-2']);
    expect(out).toContain('@source not inline("divide-white/[0.05] divide-y sm:space-y-1.5 space-x-2");');
    expect(out).toContain('@media (min-width: 640px) { .sm\\:space-y-1\\.5 > :not([hidden]) ~ :not([hidden]) {');
    expect(out).toContain('border-color: color-mix(in srgb, #fff 5%, transparent);');
    expect(() => v3SpacingCompat(['hover:space-x-2'], {})).toThrow(/hover:space-x-2/);
    expect(() => v3SpacingCompat(['divide-zinc-800'], {})).toThrow(/divide-zinc-800/);
  });
});
