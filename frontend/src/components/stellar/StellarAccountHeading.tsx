export const ACCOUNT_SECTIONS = ['overview', 'profile', 'appearance', 'navigation', 'security', 'sessions'] as const;
export type AccountSection = typeof ACCOUNT_SECTIONS[number];

const CONTENT: Record<AccountSection, {title: string; description: string}> = {
  overview: {title:'Account overview',description:'Manage your SterlingHQ profile, appearance, account protection and sessions.'},
  navigation: {title: 'Navigation & shortcuts',description: 'Configure the left navigation, desktop bookmarks and mobile footer without changing workspace permissions.'},
  profile: {title: 'Your profile', description: 'A familiar face across Kite, Echo and Space. Choose how you appear in SterlingHQ.'},
  appearance: {title: 'Appearance', description: 'Choose your theme, type and motion. Appearance changes save automatically; profile pictures save with your profile.'},
  security: {title: 'Account security', description: 'Manage your SterlingHQ sign-in. Broker credentials and trading permissions stay separate.'},
  sessions: {title: 'Where you’re signed in', description: 'Manage access to your SterlingHQ account on this browser and other devices.'},
};

/** Original SterlingHQ account copy; no external layout, assets or runtime data. */
export function StellarAccountHeading({section}: {section: AccountSection}) {
  const content = CONTENT[section];
  return <header className="stellar-account-heading">
    <span className="stellar-eyebrow" style={{textTransform:"none"}}>SterlingHQ / Account</span>
    <h2>{content.title}</h2>
    <p>{content.description}</p>
  </header>;
}

export function accountSectionFromLocation(): AccountSection | undefined {
  const value = new URL(window.location.href).searchParams.get('account');
  return ACCOUNT_SECTIONS.find(section => section === value);
}

export function setAccountLocation(section?: AccountSection) {
  const url = new URL(window.location.href);
  if (section) url.searchParams.set('account', section);
  else url.searchParams.delete('account');
  // Keep the current workspace, its query parameters, hash and router state.
  window.history.replaceState(window.history.state, '', url);
}
