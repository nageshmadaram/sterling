import React from 'react';
import {render,screen,cleanup} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {afterEach,expect,it} from 'vitest';
import {SterlingPublicFrame} from '../SterlingPublicFrame';

afterEach(cleanup);

it('displays an entitlement-neutral public entry regardless of sign-in phase',()=>{
 for(const phase of ['login','mfa','backup'] as const) {
  const view=render(<SterlingPublicFrame phase={phase}><form aria-label="Credential form"><input aria-label="Username"/></form></SterlingPublicFrame>);
  expect(screen.getByRole('main')).toHaveAttribute('data-auth-phase',phase);
  expect(screen.getByRole('form',{name:'Credential form'})).toBeVisible();
  expect(screen.queryByText(/NIFTY|options|broker|KITE/i)).toBeNull();
  view.unmount();
 }
});
