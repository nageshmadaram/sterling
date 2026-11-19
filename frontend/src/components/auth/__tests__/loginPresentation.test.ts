import {afterEach,expect,it,vi} from 'vitest';
import {LOGIN_PRESENTATION_KEY,readLoginPresentation,saveLoginPresentation} from '../loginPresentation';

afterEach(()=>{vi.restoreAllMocks();localStorage.clear();sessionStorage.clear();});

it('defaults to Classic, remembers explicit New, and restores Classic on both stores',()=>{
 expect(readLoginPresentation()).toBe('classic');
 saveLoginPresentation('experience');
 expect(readLoginPresentation()).toBe('experience');
 expect(localStorage.getItem(LOGIN_PRESENTATION_KEY)).toBe('experience');
 expect(sessionStorage.getItem(LOGIN_PRESENTATION_KEY)).toBe('experience');
 saveLoginPresentation('classic');
 expect(readLoginPresentation()).toBe('classic');
});

it('ignores invalid preferences and tolerates denied browser storage',()=>{
 localStorage.setItem(LOGIN_PRESENTATION_KEY,'invalid');
 sessionStorage.setItem(LOGIN_PRESENTATION_KEY,'experience');
 expect(readLoginPresentation()).toBe('experience');
 vi.spyOn(Storage.prototype,'getItem').mockImplementation(()=>{throw new Error('denied');});
 vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw new Error('denied');});
 expect(readLoginPresentation()).toBe('classic');
 expect(()=>saveLoginPresentation('experience')).not.toThrow();
});
