import { useState } from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it } from 'vitest';
import { InitialAccessFields, newAccess, presetForTier, observedTier, hasDelegatedEditing } from './InitialAccess';

afterEach(cleanup);

function Form() {
  const [draft, setDraft] = useState(newAccess());
  return <div>
    <InitialAccessFields value={draft} onChange={setDraft} />
    <output data-testid="access">{JSON.stringify(draft)}</output>
  </div>;
}

it('defaults all workspace cards visible but without grants', () => {
  const policy = newAccess();
  expect(policy.features).toEqual({kite:false,radio:false,tv:false});
  expect(policy.visibility).toEqual({kite:true,radio:true,tv:true});
});

it('allows admin to hide ungranted Kite without hiding Echo and Space', () => {
  render(<Form />);
  fireEvent.click(screen.getByRole('checkbox', {name:'Show kite in workspace chooser'}));
  const result = JSON.parse(screen.getByTestId('access').textContent!);
  expect(result.visibility).toEqual({kite:false,radio:true,tv:true});
  expect(result.features).toEqual({kite:false,radio:false,tv:false});
});

it('does not grant access when toggling only menu visibility', () => {
  render(<Form />);
  fireEvent.click(screen.getByRole('checkbox', {name:'Show kite in workspace chooser'}));
  fireEvent.click(screen.getByRole('checkbox', {name:'Allow tv access'}));
  const result = JSON.parse(screen.getByTestId('access').textContent!);
  expect(result.features).toEqual({kite:false,radio:false,tv:true});
  expect(result.visibility).toEqual({kite:false,radio:true,tv:true});
});

it('Basic is strictly media-only and does not expose Kite in the chooser',()=>{
 const policy=presetForTier('basic');
 expect(policy.features).toEqual({kite:false,radio:true,tv:true});
 expect(policy.visibility).toEqual({kite:false,radio:true,tv:true});
 expect(Object.values(policy.configuration).every(section=>!section.visible&&section.grants.length===0)).toBe(true);
 expect(observedTier({role:'user',active:true,features:policy.features},false)).toBe('SterlingHQ Basic');
});
it('Pro has granted workspaces with no configuration mutation grants',()=>{
 const policy=presetForTier('pro');
 expect(policy.features).toEqual({kite:true,radio:true,tv:true});
 expect(hasDelegatedEditing(policy.configuration)).toBe(false);
 expect(observedTier({role:'user',active:true,features:policy.features},false)).toBe('SterlingHQ Pro');
});
it('Pro+ may edit only expressly scoped owned connections, never reveal raw secrets',()=>{
 const policy=presetForTier('pro-plus');
 expect(hasDelegatedEditing(policy.configuration)).toBe(true);
 const grants=Object.values(policy.configuration).flatMap(section=>section.grants);
 expect(grants.length).toBeGreaterThan(0);
 expect(grants.every(grant=>grant.resource_id==='own'&&grant.expires_at_ms===null)).toBe(true);
 expect(grants.some(grant=>['reveal','merge'].includes(grant.action))).toBe(false);
 expect(policy.configuration.integrations.visible).toBe(false);
 expect(observedTier({role:'user',active:true,features:policy.features},true)).toBe('SterlingHQ Pro+');
});
it('expired, hidden and missing configuration rights never indicate Pro+ editing',()=>{
 const features={kite:true,radio:true,tv:true};
 const account={role:'user' as const,active:true,features};
 expect(hasDelegatedEditing(undefined)).toBe(false);
 expect(hasDelegatedEditing({brokers:{visible:false,grants:[{action:'update',resource_id:'own',expires_at_ms:null}]}})).toBe(false);
 expect(hasDelegatedEditing({brokers:{visible:true,grants:[{action:'update',resource_id:'own',expires_at_ms:1000}]}},1001)).toBe(false);
 expect(observedTier({...account,active:false},true)).toBe('Suspended');
 expect(observedTier({...account,role:'admin'},false)).toBe('Administrator');
 expect(observedTier({...account,features:{kite:true,radio:false,tv:true}},false)).toBe('Custom / restricted');
});
