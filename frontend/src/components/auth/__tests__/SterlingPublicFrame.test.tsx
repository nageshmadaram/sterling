import React from 'react';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {afterEach,expect,it,vi} from 'vitest';
import {SterlingPublicFrame} from '../SterlingPublicFrame';

afterEach(cleanup);

it.each(['classic','experience'] as const)('keeps the %s presentation for login, MFA and recovery',presentation=>{
 for(const phase of ['login','mfa','backup'] as const) {
  const choose=vi.fn();
  const view=render(<SterlingPublicFrame phase={phase} presentation={presentation} onPresentationChange={choose}>
    <form aria-label="Credential form"><input aria-label="Username"/></form>
  </SterlingPublicFrame>);
  expect(screen.getByRole('main')).toHaveAttribute('data-auth-phase',phase);
  expect(screen.getByRole('main')).toHaveAttribute('data-login-presentation',presentation);
  expect(screen.getByRole('form',{name:'Credential form'})).toBeVisible();
  // PR802 deliberately describes the workspace product; it grants no access.
  expect(screen.queryByRole('button',{name:/Open (?:Kite|Arc|Echo|Space)/i})).toBeNull();
  expect(screen.queryByText(/NIFTY|positions|funds|portfolio|balance/i)).toBeNull();
  if(presentation==='experience')expect(screen.getByText(/only the workspaces enabled for your account/)).toBeVisible();
  expect(screen.getByRole('button',{name:'Classic design'})).toHaveAttribute('aria-pressed',String(presentation==='classic'));
  expect(screen.getByRole('button',{name:'New design'})).toHaveAttribute('aria-pressed',String(presentation==='experience'));
  fireEvent.click(screen.getByRole('button',{name:presentation==='classic'?'New design':'Classic design'}));
  expect(choose).toHaveBeenCalledWith(presentation==='classic'?'experience':'classic');
  view.unmount();
 }
});
