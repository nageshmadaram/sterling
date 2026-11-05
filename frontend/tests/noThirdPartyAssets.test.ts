import {execFileSync} from 'node:child_process';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';

// Sterling ships only its own art, icons and fonts (docs/ART-AND-ASSETS.md).
// scripts/asset_check.py is the single rule set: third-party hosts, packages,
// folders and class names are forbidden; every glyph used must exist; every
// loader scene must be a finished original.
it('ships no third-party or licensed visual, icon or font assets', () => {
  let output = '';
  try {
    output = execFileSync('python3', [resolve(process.cwd(), '../scripts/asset_check.py')], {encoding: 'utf8'});
  } catch (error) {
    output = String((error as {stdout?: string}).stdout || error);
    expect.fail(output);
  }
  expect(output).not.toContain('FAIL');
}, 60_000);
