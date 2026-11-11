/** Mobile-only, best-effort authenticator launch actions.
 *
 * `otpauth://totp/...` is an enrollment URI, not a way to read an existing
 * authenticator code. Never construct or expose an account secret merely to
 * launch an app on an already-enrolled account.
 *
 * Android Chrome supports an explicit package launch Intent for Google
 * Authenticator. Apple browsers may route bare `otpauth://` to the registered
 * authenticator handler, but neither platform guarantees this handoff.
 */
export function verificationAppLauncher(userAgent: string, touchPoints = 0): {href: string; title: string} | null {
  if (/Android/i.test(userAgent)) {
    return {
      href: 'intent://#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;package=com.google.android.apps.authenticator2;end',
      title: 'Open Google Authenticator',
    };
  }
  if (/iPhone|iPod|iPad/i.test(userAgent) || (/Macintosh/i.test(userAgent) && touchPoints > 1)) {
    return {href: 'otpauth://', title: 'Open authenticator'};
  }
  return null;
}
