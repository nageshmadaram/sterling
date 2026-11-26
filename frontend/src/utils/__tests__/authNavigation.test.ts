import {beforeEach,expect,it} from 'vitest';
import {
  resetSignedOutBrowserRoute,
  enterFreshLoginWorkspaceChooser,
  isFreshLoginWorkspaceChooser,
  consumeFreshLoginWorkspaceChooser,
} from '../authNavigation';
import {accountSectionFromLocation} from '../../components/stellar/StellarAccountHeading';

beforeEach(()=>{
  window.history.replaceState({},'', '/');
  window.sessionStorage.clear();
});

it('removes another identity\'s sessions sheet, Kite deep link and prior history state on sign-out',()=>{
  window.history.replaceState({sterlingInfoReturn:'kite',sterlingReleasesEntry:true},'', '/kite?account=sessions&page=positions&tab=security');
  sessionStorage.setItem('sterling.page.workspace.nav','"positions"');
  resetSignedOutBrowserRoute();
  expect(window.location.pathname).toBe('/login');
  expect(window.location.search).toBe('?sterling_login=1');
  expect(accountSectionFromLocation()).toBeUndefined();
  expect(window.history.state).toEqual({});
  expect(sessionStorage.getItem('sterling.page.workspace.nav')).toBeNull();
});
it('routes a newly verified user to a clean one-time chooser, not the previous user\'s workspace',()=>{
  window.history.replaceState({},'', '/login?next=%2Fkite%3Faccount%3Dsessions%26page%3Dpositions');
  enterFreshLoginWorkspaceChooser();
  expect(window.location.pathname).toBe('/hub');
  expect(window.location.search).toBe('');
  expect(accountSectionFromLocation()).toBeUndefined();
  expect(isFreshLoginWorkspaceChooser()).toBe(true);
  consumeFreshLoginWorkspaceChooser();
  expect(isFreshLoginWorkspaceChooser()).toBe(false);
  expect(window.history.state).toEqual({});
});
