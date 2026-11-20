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
  const enableExtended=()=> {
    const checkbox=document.querySelector<HTMLInputElement>('input[name="extended-version-mode"]');
    if(!checkbox)throw new Error('Missing Extended Version control');
    fireEvent.click(checkbox);
    return checkbox;
  };
  afterEach(()=>{cleanup();});
  it('defaults to Classic and hides Commercial Use, version choices and new feature controls',()=>{
    render(<FeatureVersionSettings/>);
    expect(useExperienceOptions.getState().options.extendedVersionEnabled).toBe(false);
    expect(document.querySelector('input[name="commercial-use-mode"]')).toBeNull();
    expect(document.querySelector('input[name="feature-version-pcr"]')).toBeNull();
    expect(document.querySelector('input[name="feature-version-flow"]')).toBeNull();
    expect(screen.getByText(/Classic SterlingHQ is active/)).toBeTruthy();
    expect(screen.queryByText('View license-controlled reference inventory')).toBeNull();
    expect(readExperienceOptions().extendedVersionEnabled).toBe(false);
  });
  it('hides and restores Commercial Use without clearing its saved restriction',()=>{
    render(<FeatureVersionSettings/>);
    const extended=enableExtended();
    expect(extended.checked).toBe(true);
    const commercial=document.querySelector<HTMLInputElement>('input[name="commercial-use-mode"]');
    if(!commercial)throw new Error('Missing Commercial Use control in Extended');
    fireEvent.click(commercial);
    expect(readExperienceOptions().commercialUseEnabled).toBe(true);
    fireEvent.click(selected('pcr','enhanced'));
    fireEvent.click(extended);
    expect(document.querySelector('input[name="commercial-use-mode"]')).toBeNull();
    expect(document.querySelector('input[name="feature-version-pcr"]')).toBeNull();
    expect(readExperienceOptions().extendedVersionEnabled).toBe(false);
    expect(readExperienceOptions().commercialUseEnabled).toBe(true);
    expect(readExperienceOptions().featureVersions.pcr).toBe('enhanced');
    fireEvent.click(extended);
    expect(document.querySelector<HTMLInputElement>('input[name="commercial-use-mode"]')?.checked).toBe(true);
    expect(selected('pcr','enhanced').checked).toBe(true);
  });
  it('defaults existing PCR to KITE and new analyses to SterlingHQ Enhanced',()=>{
    render(<FeatureVersionSettings/>);
    expect(screen.getByText('Feature Versions')).toBeTruthy();
    enableExtended();
    expect(selected('pcr','kite').checked).toBe(true);
    expect(selected('chain','kite').checked).toBe(true);
    expect(selected('fno','enhanced').checked).toBe(true);
    const flow=document.querySelector<HTMLInputElement>('input[name="feature-version-flow"]:disabled');
    expect(flow).not.toBeNull();
  });
  it('switches one feature without altering other feature versions',()=>{
    render(<FeatureVersionSettings/>);
    enableExtended();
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
    enableExtended();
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
    enableExtended();
    fireEvent.click(selected('pcr','enhanced'));
    fireEvent.click(selected('fno','kite'));
    fireEvent.click(screen.getByRole('button',{name:'Reset recommended'}));
    expect(useExperienceOptions.getState().options.featureVersions).toEqual({
      pcr:'kite',chain:'kite',fno:'enhanced',
    });
  });
});
