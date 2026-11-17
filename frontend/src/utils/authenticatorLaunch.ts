/** Best-effort handoff to the phone's registered authenticator handler.
 * Bare otpauth has no universal existing-account launch guarantee. Never attach
 * an enrolled secret: full provisioning URIs belong to new enrollment only.
 */
export function verificationAppLauncher(userAgent: string, touchPoints = 0): {href: string; title: string} | null {
  const mobile = /Android|iPhone|iPod|iPad/i.test(userAgent) || (/Macintosh/i.test(userAgent) && touchPoints > 1);
  return mobile ? {href: 'otpauth://', title: 'Open authenticator'} : null;
}
