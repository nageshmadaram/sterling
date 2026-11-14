import {afterEach,beforeEach,expect,it} from 'vitest';
import {cleanup,render} from '@testing-library/react';
import {useAppearance,DEFAULT_APPEARANCE,APPEARANCE_KEY,validateAppearance} from '../../../appearance/store';
import {useStellarPreferences} from '../stellarPreferences';
import {WorkbenchPreferenceOwner} from '../WorkbenchPreferenceOwner';
import {WORKBENCH_LEGACY_KEY,WORKBENCH_LEGACY_OWNER_KEY,normalizeWorkbenchPreferences} from '../workbenchPreferences';
beforeEach(()=>{localStorage.clear();useAppearance.setState({settings:{...DEFAULT_APPEARANCE}});});
afterEach(cleanup);
it('migrates the original owner layout into the existing saved appearance without rewriting the legacy record',()=>{
 const old={collapsed:true,density:'compact',expandedGroups:{Trading:false,Research:true,System:false}};
 localStorage.setItem(WORKBENCH_LEGACY_KEY,JSON.stringify(old));localStorage.setItem(WORKBENCH_LEGACY_OWNER_KEY,'alice');
 render(<WorkbenchPreferenceOwner userId="alice"/>);
 expect(useStellarPreferences.getState().collapsed).toBe(true);
 expect(useAppearance.getState().settings.workbench).toMatchObject({collapsed:true,density:'compact',controlGroups:{Trading:false,'Work & Delivery':false}});
 expect(JSON.parse(localStorage.getItem(WORKBENCH_LEGACY_KEY)!)).toEqual(old);
 expect(JSON.parse(localStorage.getItem(APPEARANCE_KEY)!).workbench.collapsed).toBe(true);
});
it('resets another owner to defaults and restores each owner only from their own hydrated package',()=>{
 localStorage.setItem(WORKBENCH_LEGACY_KEY,JSON.stringify({collapsed:true,terminal:true}));localStorage.setItem(WORKBENCH_LEGACY_OWNER_KEY,'alice');
 const a=normalizeWorkbenchPreferences({collapsed:true,terminal:true});useAppearance.setState({settings:{...DEFAULT_APPEARANCE,workbench:a}});
 const {rerender}=render(<WorkbenchPreferenceOwner userId="alice"/>);expect(useStellarPreferences.getState().collapsed).toBe(true);
 useAppearance.getState().replace({...DEFAULT_APPEARANCE});rerender(<WorkbenchPreferenceOwner userId="bob"/>);
 expect(useStellarPreferences.getState()).toMatchObject({collapsed:false,terminal:false});
 useStellarPreferences.getState().update({density:'compact'});const b=useAppearance.getState().settings.workbench!;
 expect(b).toMatchObject({density:'compact',collapsed:false});
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,workbench:a});rerender(<WorkbenchPreferenceOwner userId="alice"/>);expect(useStellarPreferences.getState()).toMatchObject({collapsed:true,terminal:true});
 useAppearance.getState().replace({...DEFAULT_APPEARANCE,workbench:b});rerender(<WorkbenchPreferenceOwner userId="bob"/>);expect(useStellarPreferences.getState()).toMatchObject({collapsed:false,terminal:false,density:'compact'});
});
it('validates portable layout and never persists transient replay/terminal navigation or drafts',()=>{
 const packageValue=validateAppearance({...DEFAULT_APPEARANCE,workbench:{density:'invalid',collapsed:'yes',view:'replay',draft:'secret',controlGroups:{Research:'yes'}}});
 expect(packageValue.workbench).toMatchObject({density:'comfortable',collapsed:false});
 expect(packageValue.workbench).not.toHaveProperty('view');expect(packageValue.workbench).not.toHaveProperty('draft');
 useAppearance.getState().replace(packageValue);const before=localStorage.getItem(APPEARANCE_KEY);
 useStellarPreferences.getState().update({view:'replay'});expect(localStorage.getItem(APPEARANCE_KEY)).toBe(before);
});
