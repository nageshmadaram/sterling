/**
 * A user-initiated, best-effort handoff to Kite while an App Code is requested.
 * Zerodha does not publish an app-authentication deep link for regular Kite Connect
 * clients. Chrome blocks gesture-free app launches, so we never auto-navigate.
 * The Android intent attempts the installed app and falls back to its official
 * store listing; the iOS fallback uses the official App Store listing.
 * This component never receives a password, App Code, token, or account identifier.
 */
const KITE_PLAY_STORE = 'https://play.google.com/store/apps/details?id=com.zerodha.kite3';
const KITE_APP_STORE = 'https://apps.apple.com/in/app/zerodha-kite-trade-invest/id1449453802';
const KITE_ANDROID_INTENT = `intent://kite.zerodha.com/#Intent;scheme=https;package=com.zerodha.kite3;S.browser_fallback_url=${encodeURIComponent(KITE_PLAY_STORE)};end`;

export function KiteMobileAppCodeHandoff() {
  const userAgent = typeof navigator === 'undefined' ? '' : navigator.userAgent;
  const android = /Android/i.test(userAgent);
  const ios = /iPhone|iPad|iPod/i.test(userAgent);
  if (!android && !ios) return null;

  return (
    <div aria-label="Kite mobile app handoff" style={{ display: 'grid', gap: 6, padding: 10, border: '1px solid var(--k-border)', borderRadius: 8, background: 'var(--k-surface-2)' }}>
      <div style={{ fontSize: 12 }}>Get the six-digit App Code from your Kite mobile app, then return to this Sterling tab.</div>
      {android ? (
        <a className="account-secondary" href={KITE_ANDROID_INTENT} target="_blank" rel="noopener noreferrer">
          Try opening Kite app
        </a>
      ) : (
        <a className="account-secondary" href={KITE_APP_STORE} target="_blank" rel="noopener noreferrer">
          Open Kite in the App Store
        </a>
      )}
      <div className="account-caption">
        App opening depends on your phone and browser. If the link opens the store or a web page,
        switch to the installed Kite app manually. Return to Sterling before the verification expires.
      </div>
    </div>
  );
}
