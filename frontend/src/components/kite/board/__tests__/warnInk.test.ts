import { describe, expect, it } from 'vitest';
import { k } from '../../../../styles/kiteUI';
import { WARN_INK, inkOf } from '../warnInk';

describe('warning ink', () => {
  it('is the theme token made for readable warning text', () => {
    expect(WARN_INK).toBe('var(--k-warn-ink)');
  });

  it('replaces only the plain amber, and returns every other tone unchanged', () => {
    expect(inkOf(k.amber)).toBe(WARN_INK);
    for (const tone of [k.green, k.red, k.blue, k.dim, k.purple, 'var(--k-brand)']) expect(inkOf(tone)).toBe(tone);
  });

  it('never returns the amber itself for the amber, so a caller cannot get it back by accident', () => {
    expect(inkOf(k.amber)).not.toBe(k.amber);
  });
});
