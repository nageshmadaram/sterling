import { describe, expect, it } from 'vitest';
import { NAV_OPTIONS } from '../../../store/useExperienceOptions';
import kiteTab from '../KiteTab.tsx?raw';
import kiteLayout from '../KiteLayout.tsx?raw';

describe('retired Trade Journal navigation', () => {
  it('does not offer Journal in the application navigation or mount its page', () => {
    expect(NAV_OPTIONS.map(([id]) => id)).not.toContain('journal');
    expect(kiteLayout).not.toMatch(/\| 'journal'/);
    expect(kiteTab).not.toMatch(/JournalTab|nav === 'journal'/);
  });
});
