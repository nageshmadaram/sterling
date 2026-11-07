// @vitest-environment jsdom
import {afterEach,beforeEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {useExperienceOptions,normalizeExperienceOptions,readExperienceOptions,EXPERIENCE_KEY} from '../../../store/useExperienceOptions';
import {FeatureVersionSettings} from '../FeatureVersionSettings';

const selected=(feature:string,version:string):HTMLInputElement=>{
  const radio=document.querySelector<HTMLInputElement>('input[name="feature-version-'+feature+'"][value="'+version+'"]');
  if(!radio)throw new Error('Missing feature-version radio '+feature+'/'+version);
  return radio;
};
describe('Settings / Feature Versions',()=>{
  beforeEach(()=>{localStorage.removeItem(EXPERIENCE_KEY);useExperienceOptions.setState({options:normalizeExperienceOptions({})});});
  afterEach(()=>{cleanup();});
  it('defaults existing PCR to KITE and new analyses to Sterling Enhanced',()=>{
    render(<FeatureVersionSettings/>);
    expect(screen.getByText('Feature Versions')).toBeTruthy();
    expect(selected('pcr','kite').checked).toBe(true);
    expect(selected('chain','kite').checked).toBe(true);
    expect(selected('fno','enhanced').checked).toBe(true);
    const flow=document.querySelector<HTMLInputElement>('input[name="feature-version-flow"]:disabled');
    expect(flow).not.toBeNull();
  });
  it('switches one feature without altering other feature versions',()=>{
    render(<FeatureVersionSettings/>);
    fireEvent.click(selected('pcr','enhanced'));
    expect(useExperienceOptions.getState().options.featureVersions).toEqual({
      pcr:'enhanced',chain:'kite',fno:'enhanced',
    });
    fireEvent.click(selected('chain','enhanced'));
    expect(useExperienceOptions.getState().options.featureVersions).toEqual({
      pcr:'enhanced',chain:'enhanced',fno:'enhanced',
    });
    expect(readExperienceOptions().featureVersions).toEqual({pcr:'enhanced',chain:'enhanced',fno:'enhanced'});
    expect(localStorage.getItem(EXPERIENCE_KEY)).toContain('"featureVersions"');
  });
  it('persists Commercial Use mode without changing independently selected versions',()=>{
    render(<FeatureVersionSettings/>);
    const checkbox=document.querySelector<HTMLInputElement>('input[name="commercial-use-mode"]');
    if(!checkbox)throw new Error('Missing Commercial Use switch');
    expect(checkbox.checked).toBe(false);
    fireEvent.click(selected('pcr','enhanced'));
    fireEvent.click(checkbox);
    expect(useExperienceOptions.getState().options.commercialUseEnabled).toBe(true);
    expect(readExperienceOptions().commercialUseEnabled).toBe(true);
    expect(useExperienceOptions.getState().options.featureVersions.pcr).toBe('enhanced');
    expect(selected('pcr','enhanced').checked).toBe(true);
    expect(screen.getByText(/Commercial restrictions active in this browser/)).toBeTruthy();
    fireEvent.click(checkbox);
    expect(useExperienceOptions.getState().options.commercialUseEnabled).toBe(false);
    expect(readExperienceOptions().commercialUseEnabled).toBe(false);
  });
  it('supports restoring all recommended defaults',()=>{
    render(<FeatureVersionSettings/>);
    fireEvent.click(selected('pcr','enhanced'));
    fireEvent.click(selected('fno','kite'));
    fireEvent.click(screen.getByRole('button',{name:'Reset recommended'}));
    expect(useExperienceOptions.getState().options.featureVersions).toEqual({
      pcr:'kite',chain:'kite',fno:'enhanced',
    });
  });
});
