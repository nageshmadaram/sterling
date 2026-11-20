import { useState } from 'react';
import './KiteVerificationLayout.css';

/**
 * These are user-initiated *attempts* to switch to installed apps.
 * The web cannot invoke an unexported Android launcher activity. Chromium
 * requires a BROWSABLE activity and an actual user gesture. Never route a
 * failed attempt to Play Store: the user already has the app installed.
 * Neither link receives or sends a credential, code, or account identifier.
 */
const apps = [
  {
    label: 'Google Authenticator',
    initial: 'G',
    androidPackage: 'com.google.android.apps.authenticator2',
    iosStore: 'https://apps.apple.com/in/app/google-authenticator/id388497605',
  },
  {
    label: 'Kite',
    initial: 'K',
    androidPackage: 'com.zerodha.kite3',
    iosStore: 'https://apps.apple.com/in/app/zerodha-kite-trade-invest/id1449453802',
  },
] as const;

function androidAppIntent(packageId: string): string {
  // No browser_fallback_url: never silently send an installed-app user to
  // Play Store. Android browsers can still refuse this unsupported intent.
  return `intent://#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;package=${packageId};end`;
}

export function KiteMobileAppCodeHandoff() {
  const userAgent = typeof navigator === 'undefined' ? '' : navigator.userAgent;
  const android = /Android/i.test(userAgent);
  const ios = /iPhone|iPad|iPod/i.test(userAgent);
  const [attempted, setAttempted] = useState<string | null>(null);
  if (!android && !ios) return null;

  return (
    <div className="kite-verification-shortcuts" role="group" aria-label="Verification app shortcuts">
      <div className="kite-verification-shortcuts__label">Get a verification code</div>
      <div className="kite-verification-shortcuts__actions">
        {apps.map(app => (
          <a
            key={app.androidPackage}
            className="kite-verification-app-button"
            href={android ? androidAppIntent(app.androidPackage) : app.iosStore}
            rel="noopener noreferrer"
            aria-label={`Open ${app.label}`}
            onClick={() => setAttempted(app.label)}
          >
            <span className="kite-verification-app-button__icon" aria-hidden="true">{app.initial}</span>
            <span>Open {app.label}</span>
            <span className="kite-verification-app-button__arrow" aria-hidden="true">↗</span>
          </a>
        ))}
      </div>
      <small className="kite-verification-shortcuts__hint" role={attempted ? 'status' : undefined}>
        {attempted
          ? `If ${attempted} did not open, switch to its installed app manually using your phone's recent apps. Return here to enter the code.`
          : 'Tap the app you use, then return to SterlingHQ. Browser security may prevent direct app opening.'}
      </small>
    </div>
  );
}
