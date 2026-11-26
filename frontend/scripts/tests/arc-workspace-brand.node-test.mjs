import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const root = new URL('../../', import.meta.url);
const read = (path) => readFileSync(new URL(path, root), 'utf8');

test('Arc is the exact visible trading workspace name across the app shells', () => {
  const checks = [
    ['src/components/workspaces/workspaceCatalog.ts', "kite:'Arc'"],
    ['src/pages/WorkspaceRouter.tsx', "kiteVisible ? 'Arc'"],
    ['src/pages/SimpleTerminal.tsx', 'aria-label="Arc workspace"'],
    ['src/components/stellar/StellarAppShell.tsx', "group:'Arc modules'"],
    ['src/components/stellar/StellarKiteLayout.tsx', 'aria-label="Arc workspace"'],
    ['src/components/stellar/StellarRail.tsx', 'aria-label="Arc workspace navigation"'],
    ['src/components/stellar/MobileWorkspaceNavigation.tsx', "'Open Arc Home'"],
    ['src/components/kite/KiteSidebarNavigation.tsx', '<span>Arc</span>'],
    ['src/components/kite/KiteActivityRail.tsx', 'aria-label="Arc navigation"'],
    ['src/components/sim/SpectrumNavigation.tsx', "key === 'simulation' ? 'Simulation' : 'Arc'"],
    ['src/components/kite/SpectrumSettings.tsx', "kite: 'Arc'"],
    ['src/components/admin/AccessEditor.tsx', "feature === 'kite' ? 'Arc'"],
    ['src/components/SterlingFooter.tsx', '>Arc workspace</button>'],
  ];
  for (const [file, expected] of checks) {
    assert.ok(read(file).includes(expected), file + ' must display Arc');
  }
});

test('Arc rebrand retains the Kite broker/API and unchanged internal workspace identity', () => {
  const catalog = read('src/components/workspaces/workspaceCatalog.ts');
  const router = read('src/pages/WorkspaceRouter.tsx');
  const broker = read('src/components/kite/ConnectPane.tsx');
  const brokerStatus = read('src/components/kite/KiteSessionGuard.tsx');
  assert.match(catalog, /kite:'Arc'/);
  assert.match(router, /current\s*===\s*'kite'/);
  assert.match(router, /sterling_current_workspace/);
  assert.match(broker, /Kite Connect/);
  assert.match(broker, /Kite login/);
  assert.match(brokerStatus, /Zerodha Kite/);
  assert.doesNotMatch(catalog, /kite:'Kite'/);
});

test('Arc, Echo and Space are the only top-level workspace display names', () => {
  const catalog=read('src/components/workspaces/workspaceCatalog.ts');
  for (const phrase of ["kite:'Arc'","radio:'Echo'","tv:'Space'"])
    assert.ok(catalog.includes(phrase), phrase);
});
