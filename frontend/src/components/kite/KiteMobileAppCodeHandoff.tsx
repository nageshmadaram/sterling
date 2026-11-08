/**
 * Two mobile-only shortcuts to the operator's own verification apps.
 *
 * This is NOT a broker auth integration: no verification codes or credentials
 * are sent to either link. Browser app-launch support varies. The Android
 * intents target the installed app by package and fall back to the official
 * app store; a browser may block the intent even if the app is installed.
 * Do not use otpauth:// here; it would trigger account import, not code viewing.
 */
const apps = [
  {
    label: 'Google Authenticator',
    androidPackage: 'com.google.android.apps.authenticator2',
    androidStore: 'https://play.google.com/store/apps/details?id=com.google.android.apps.authenticator2',
    iosStore: 'https://apps.apple.com/in/app/google-authenticator/id388497605',
  },
  {
    label: 'Kite',
    androidPackage: 'com.zerodha.kite3',
    androidStore: 'https://play.google.com/store/apps/details?id=com.zerodha.kite3',
    iosStore: 'https://apps.apple.com/in/app/zerodha-kite-trade-invest/id1449453802',
  },
] as const;

function androidAppIntent(packageId: string, fallbackUrl: string): string {
  // User-tap only. Some browsers require a BROWSABLE activity and will use
  // the fallback store URL instead of opening an app's launcher activity.
  return `intent://#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;package=${packageId};S.browser_fallback_url=${encodeURIComponent(fallbackUrl)};end`;
}

export function KiteMobileAppCodeHandoff() {
  const userAgent = typeof navigator === 'undefined' ? '' : navigator.userAgent;
  const android = /Android/i.test(userAgent);
  const ios = /iPhone|iPad|iPod/i.test(userAgent);
  if (!android && !ios) return null;

  return (
    <div aria-label="Verification app shortcuts" style={{
      display: 'grid', gap: 8, padding: 10,
      border: '1px solid var(--k-border)', borderRadius: 8,
      background: 'var(--k-surface-2)',
    }}>
      <span style={{ fontSize: 12 }}>Need your six-digit code? Open the app you use for Kite verification.</span>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {apps.map(app => (
          <a
            key={app.androidPackage}
            className="account-secondary"
            href={android ? androidAppIntent(app.androidPackage, app.androidStore) : app.iosStore}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Open ${app.label}`}
            style={{ display: 'inline-flex', alignItems: 'center', minHeight: 40, textDecoration: 'none' }}
          >
            Open {app.label}
          </a>
        ))}
      </div>
      <span className="account-caption">
        App launch may not work in every browser. If the app store opens, use its Open button
        or switch to the installed app. Return to Sterling and enter the code before it expires.
      </span>
    </div>
  );
}
