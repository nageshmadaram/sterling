/** Pure, device-independent MFA input policy; never log or store an OTP. */
export function cleanMfaInput(value: string, recoveryMode: boolean): string {
  return value.replace(/\s/g, '').slice(0, recoveryMode ? 24 : 6);
}

export function validMfaInput(code: string, recoveryMode: boolean): boolean {
  return recoveryMode ? /^[a-f0-9]{24}$/i.test(code) : /^[0-9]{6}$/.test(code);
}

/** Only an ordinary six-digit TOTP auto-verifies; recovery always requires a tap. */
export function mfaAutoAttempt(ticket: string, code: string, setup: boolean, recoveryMode: boolean): string {
  return !recoveryMode && ticket && /^[0-9]{6}$/.test(code)
    ? `${ticket}:${setup ? 'setup' : 'verify'}:${code}` : '';
}
