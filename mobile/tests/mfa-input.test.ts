import { describe, expect, it } from 'vitest';
import { cleanMfaInput, validMfaInput, mfaAutoAttempt } from '../src/services/mfaInput';

describe('native MFA code and recovery-code boundaries', () => {
  it('normalizes pasted digits and bounds input before issuing a challenge', () => {
    expect(cleanMfaInput(' 12 34 56\n', false)).toBe('123456');
    expect(cleanMfaInput('1234567890', false)).toBe('123456');
    expect(validMfaInput('123456', false)).toBe(true);
    expect(validMfaInput('12345', false)).toBe(false);
    expect(validMfaInput('１２３４５６', false)).toBe(false);
    expect(validMfaInput('12345x', false)).toBe(false);
  });
  it('accepts only a full 24-character hexadecimal recovery code and never auto-submits it', () => {
    const recovery='a1'.repeat(12);
    expect(cleanMfaInput(' a1 '.repeat(12), true)).toBe(recovery);
    expect(validMfaInput(recovery, true)).toBe(true);
    expect(validMfaInput('g'.repeat(24), true)).toBe(false);
    expect(mfaAutoAttempt('ticket',recovery,false,true)).toBe('');
  });
  it('requires a ticket and six digits for auto-verification; setup and verification differ', () => {
    expect(mfaAutoAttempt('', '123456', false, false)).toBe('');
    expect(mfaAutoAttempt('ticket','12345', false,false)).toBe('');
    expect(mfaAutoAttempt('ticket','123456', false,false)).toBe('ticket:verify:123456');
    expect(mfaAutoAttempt('ticket','123456', true,false)).toBe('ticket:setup:123456');
    expect(mfaAutoAttempt('ticket','123456', false,true)).toBe('');
  });
});
