import {signOutThisBrowser} from '../../utils/signOut';
import {resetSignedOutBrowserRoute} from '../../utils/authNavigation';
import { useModalLayer } from '../../hooks/useModalLayer';
import { useAppearance } from '../../appearance/store';
import { useStore } from '../../store/useStore';
import {useAppInstall} from '../../store/useAppInstall';
import {Glyph} from '../../art/glyphs/Glyph';
import { isActiveWorkbenchAppearance } from '../../styles/workbenchTheme';
import { ACCOUNT_SECTIONS, StellarAccountHeading, accountSectionFromLocation, setAccountLocation, type AccountSection } from '../stellar/StellarAccountHeading';
import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import {MobileSheetPanel} from '../navigation/MobileSheetPanel';
import { ProfilePhotoCropper } from './ProfilePhotoCropper';

import { Icons8Icon } from '../icons8/Icons8Icon';
import { useIcons8Experience } from '../../store/useIcons8Experience';
import { createPortal } from 'react-dom';
import { disconnectPushDevice } from './PushSettings';
import { lazy, Suspense, useState, useEffect, useRef } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { setAuthTokens, clearAuthTokens, clearBrowserNavigationSession, type SterlingTokens } from '../../utils/auth';
import type { List, User } from './SterlingUsersPanel';
// The 1,393-entry SVG catalog is only needed when Appearance is opened.
const Icons8ProfileSection = lazy(() =>
  import('../icons8/Icons8ProfileSection').then(module => ({ default: module.Icons8ProfileSection })));
const AppearanceSettings = lazy(() =>
  import('./AppearanceSettings').then(module => ({default: module.AppearanceSettings})));
const NavigationSettings = lazy(() =>
  import('./NavigationSettings').then(module => ({default: module.NavigationSettings})));
const MobileBottomBarSettings = lazy(() =>
  import('./MobileBottomBarSettings').then(module => ({default: module.MobileBottomBarSettings})));

type Profile = { username: string; display_name: string; photo: string; role: string; user_id: string };

export function useSterlingProfile() {
  return useQuery({ queryKey: ['sterling-profile'], queryFn: () => api.get<Profile>('/api/v1/auth/profile'), staleTime: 30000 });
}

// ─── Guarded Icon helper ──────────────────────────────────────────────────────
function PI({ name, size = 16 }: { name: string; size?: number }) {
  const { options } = useIcons8Experience();
  if (!options.enabled || !options.icons) return null;
  return <Icons8Icon name={name} size={size} />;
}

// ─── Section header row ───────────────────────────────────────────────────────
function SectionHeader({ icon, label }: { icon: string; label: string }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 'var(--sdl-type-caption-size)', fontWeight: 750, color: 'var(--k-dim)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: 10 }}>
      <PI name={icon} size={13} />
      {label}
    </div>
  );
}

// ─── Main export ─────────────────────────────────────────────────────────────
export function ProfileMenu({ hiddenTrigger = false, mediaKind }: { hiddenTrigger?: boolean; mediaKind?: 'tv' | 'radio' } = {}) {
  const q = useSterlingProfile();
  const qc = useQueryClient();
  const install=useAppInstall();
  const [installNote,setInstallNote]=useState('');
  const { options: icons8, setCuratedAvatar } = useIcons8Experience();
  const preset = useAppearance(state => state.settings.preset);
  const base = useStore(state => state.theme);
  // LightV2 opts into the accessible, draft-safe account hierarchy, not Stellar colours.
  const stellar = isActiveWorkbenchAppearance(preset,base) || (preset === 'lightv2' && base === 'light');

  // ── Form state ──────────────────────────────────────────────────────────────
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [photo, setPhoto] = useState('');
  const [pendingAvatarId, setPendingAvatarId] = useState<string | null>(null);
  const [username, setUsername] = useState('');
  const [current, setCurrent] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [message, setMessage] = useState('');
  const [messageKind, setMessageKind] = useState<'info' | 'error' | 'success'>('info');
  const [busy, setBusy] = useState(false);
  const [cropFile, setCropFile] = useState<File | null>(null);
  const [activeSection, setActiveSection] = useState<AccountSection>('profile');
  const [discardPrompt, setDiscardPrompt] = useState(false);
  // Clear only account links created or restored by this panel when closing.
  const [hasAccountLocation, setHasAccountLocation] = useState(false);
  const [narrowSettings, setNarrowSettings] = useState(() => window.matchMedia?.('(max-width:700px)').matches ?? false);
  const [mobileSheet,setMobileSheet]=useState(()=>window.matchMedia?.('(max-width:900px)').matches ?? false);
  const tabSections:AccountSection[]=['profile','appearance','navigation','security','sessions'];

  const trigger = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);
  const sectionStack = useRef<AccountSection[]>([]);

  // ── Effects ─────────────────────────────────────────────────────────────────

  useEffect(() => {
    // Reset the section on close, not when profile data arrives: the panel opens
    // before the query resolves, and a late reset would undo the user's tab choice.
    if (!open) { initialized.current = false; setCropFile(null); setActiveSection('profile'); return; }
    if (open && q.data && !initialized.current) {
      initialized.current = true;
      setName(q.data.display_name);
      setPhoto(q.data.photo);
      setPendingAvatarId(null);
      setUsername(q.data.username);
      setCurrent(''); setPassword(''); setConfirm(''); setMessage('');
    }
  }, [open, q.data]);

  useEffect(() => {
    const sheetMedia=window.matchMedia?.('(max-width:900px)');
    const updateSheet=()=>setMobileSheet(sheetMedia?.matches??false);
    sheetMedia?.addEventListener?.('change',updateSheet);
    return()=>sheetMedia?.removeEventListener?.('change',updateSheet);
  }, []);

  useEffect(() => {
    const media = window.matchMedia?.('(max-width:700px)');
    const update = () => setNarrowSettings(media?.matches ?? false);
    media?.addEventListener?.('change', update);
    return () => media?.removeEventListener?.('change', update);
  }, []);

  useEffect(() => {
    const show = (event:Event) => {
      const requested=(event as CustomEvent<{section?:AccountSection}>).detail?.section;
      sectionStack.current=[];
      setHasAccountLocation(stellar || !!requested);
      if (stellar || requested) {
        const section=requested && ACCOUNT_SECTIONS.includes(requested) ? requested : accountSectionFromLocation() ?? 'profile';
        setActiveSection(section); setAccountLocation(section);
      }
      setOpen(true);
    };
    window.addEventListener('sterling-open-profile', show);
    return () => window.removeEventListener('sterling-open-profile', show);
  }, [stellar]);

  useEffect(() => {
    const section = accountSectionFromLocation();
    if (section) { setActiveSection(section); setHasAccountLocation(true); setOpen(true); }
  }, [stellar]);

  const profileDirty = !!q.data && initialized.current && (name !== q.data.display_name || photo !== q.data.photo);
  const securityDirty = !!q.data && initialized.current && (username !== q.data.username || !!current || !!password || !!confirm);
  const dirty = profileDirty || securityDirty;

  useEffect(() => {
    if (!(stellar||mobileSheet) || !open || !dirty) return;
    const preventLoss = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ''; };
    window.addEventListener('beforeunload', preventLoss);
    return () => window.removeEventListener('beforeunload', preventLoss);
  }, [stellar, mobileSheet, open, dirty]);

  // ── Handlers ─────────────────────────────────────────────────────────────────
  const close = () => {
    sectionStack.current=[];
    setCropFile(null); setOpen(false); setDiscardPrompt(false); setHasAccountLocation(false); setPendingAvatarId(null); setCurrent(''); setPassword(''); setConfirm('');
    if (hasAccountLocation) setAccountLocation();
    // Notify the invoking account sheet only after all dirty/busy/crop guards
    // have allowed an actual close; never publish account field values.
    window.dispatchEvent(new Event('sterling-profile-closed'));
    // useModalLayer restores the actual opener, including the application
    // navigation trigger. Forcing the avatar here overrides that restoration.
  };

  const requestClose = () => {
    if (stellar||mobileSheet) setAccountLocation(activeSection);
    if (cropFile) { setCropFile(null); return stellar||mobileSheet ? false : undefined; }
    if (discardPrompt) { setDiscardPrompt(false); return false; }
    if ((stellar||mobileSheet) && busy) return false;
    if ((stellar||mobileSheet) && dirty) { setDiscardPrompt(true); return false; }
    close();
  };

  const selectSection = (section: AccountSection) => {
    if (section===activeSection || ((stellar||mobileSheet) && busy))return;
    if (mobileSheet && open) sectionStack.current.push(activeSection);
    setActiveSection(section);
    if (stellar||mobileSheet) setAccountLocation(section);
  };
  const handleMobileBack = () => {
    if (mobileSheet && open && !cropFile && !discardPrompt && !busy && sectionStack.current.length) {
      const previous=sectionStack.current.pop()!;
      setActiveSection(previous);
      if (stellar||mobileSheet) setAccountLocation(previous);
      // The mobile Back layer remains armed for the next nested Back press.
      return false;
    }
    return requestClose();
  };

  // Tab bodies vary greatly in length (Appearance can exceed several screens).
  // Reusing a previous scroll offset hides the next tab's heading and inputs.
  // The panel, not the dimming overlay or document, owns vertical scrolling.
  useEffect(() => {
    if (open && panelRef.current) panelRef.current.scrollTop = 0;
  }, [open, activeSection]);

  const resetProfile = () => {
    if (!q.data || busy) return;
    setName(q.data.display_name); setPhoto(q.data.photo); setPendingAvatarId(null);
    setMessage('Unsaved profile changes discarded.'); setMessageKind('info');
  };


  const run = async (action: () => Promise<void>) => {
    setBusy(true); setMessage('');
    try { await action(); }
    catch (e) { setMessage(e instanceof Error ? e.message : 'Profile update failed'); setMessageKind('error'); }
    finally { setBusy(false); }
  };

  const upload = (file?: File) => {
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size === 0 || file.size > 10000000) {
      setMessage('Choose a PNG, JPEG or WebP up to 10 MB.'); setMessageKind('error'); return;
    }
    setMessage(''); setCropFile(file);
  };

  const removePhoto = () => { setCropFile(null); setPhoto(''); setPendingAvatarId(null); setMessage('Picture removed. Save profile to apply.'); setMessageKind('info'); };

  const saveProfile = () => void run(async () => {
    const avatarToCommit = pendingAvatarId;
    const submittedPhoto = photo;
    const profile = await api.patch<Profile>('/api/v1/auth/profile', { display_name: name, photo: submittedPhoto });
    // A 2xx response alone does not prove an older backend persisted the photo.
    if (profile.photo !== submittedPhoto) {
      throw new Error('The server did not confirm the profile picture. Your picture has not been saved.');
    }
    if (profile.display_name !== name.trim()) throw new Error('The server did not confirm the display name. Your changes are still unsaved.');
    if (avatarToCommit) setCuratedAvatar(avatarToCommit);
    setPendingAvatarId(null);
    setName(profile.display_name); setPhoto(profile.photo);
    qc.setQueryData(['sterling-profile'], profile);
    qc.setQueryData<List>(['sterling-users'], (old?: List) =>
      old ? { ...old, users: old.users.map((u: User) => u.id === profile.user_id ? { ...u, photo: profile.photo } : u) } : old
    );
    setMessage('Profile saved.'); setMessageKind('success');
  });

  const saveSecure = () => void run(async () => {
    const result = await api.post<SterlingTokens & { profile: Profile }>('/api/v1/auth/profile/security', {
      current_password: current, username, new_password: password || null,
    });
    if (!result.profile || result.profile.user_id !== q.data?.user_id || !result.access_token || !result.refresh_token) throw new Error('The security response could not be confirmed. Sign in again before retrying.');
    setAuthTokens(result);
    qc.setQueryData(['sterling-profile'], result.profile);
    setCurrent(''); setPassword(''); setConfirm('');
    setMessage('Security updated. Other sessions are signed out.'); setMessageKind('success');
  });

  const label = q.data?.display_name || q.data?.username || 'SterlingHQ account';
  useMobileBackLayer(open, handleMobileBack, 'profile');
  useModalLayer(open, panelRef, requestClose);

  // ── Tab security validity ────────────────────────────────────────────────────
  const secureDisabled = busy || ((stellar||mobileSheet) && !q.data) || !current || (!password && username === q.data?.username) || password !== confirm || (!!password && password.length < 12);

  // ── Trigger button ───────────────────────────────────────────────────────────
  const triggerBtn = !hiddenTrigger && (
    <button
      ref={trigger}
      className="sterling-profile"
      aria-label="SterlingHQ account profile"
      aria-expanded={open}
      onClick={() => {
        if (open) { requestClose(); return; }
        setHasAccountLocation(stellar);
        if (stellar) setAccountLocation('profile');
        setOpen(true);
      }}
      style={{ display: 'flex', alignItems: 'center', gap: 6, border: 0, background: 'transparent', color: 'var(--k-text)', cursor: 'pointer' }}
    >
      {q.data?.photo
        ? <img src={q.data.photo} alt="" width={28} height={28} style={{ borderRadius: '50%', objectFit: 'cover', flexShrink: 0, aspectRatio: '1 / 1' }} />
        : <span style={{ borderRadius: '50%', width: 28, height: 28, minWidth: 28, flexShrink: 0, aspectRatio: '1 / 1', display: 'grid', placeItems: 'center', fontSize: 'var(--sdl-type-caption-size)', background: 'var(--k-surface-2)' }}>
            {label.slice(0, 2).toUpperCase()}
          </span>
      }
      <span>{label}</span>
    </button>
  );

  if (!open) return <>{triggerBtn}</>;

  // ── Modal ────────────────────────────────────────────────────────────────────
  return (
    <>
      {triggerBtn}
      {createPortal(
        <div
          id="sterling-profile-dialog"
          className={`appearance-modal sterling-profile-modal${mobileSheet ? " sterling-mobile-sheet-modal" : ""}`}
          role="dialog"
          aria-modal="true"
          aria-label={cropFile ? 'Crop profile picture' : discardPrompt ? 'Unsaved account changes' : 'SterlingHQ profile'}
          style={{ position: 'fixed', inset: 0, zIndex: 'var(--sdl-layer-overlay)', pointerEvents: 'auto', display: 'grid', placeItems: 'center', background: 'rgba(0,0,0,.80)', overscrollBehavior: 'contain', touchAction: 'auto' }}
          onPointerDown={e => e.stopPropagation()}
          onTouchStart={e => e.stopPropagation()}
          onClick={e => { e.stopPropagation(); if (e.target === e.currentTarget) requestClose(); }}
          onKeyDown={e => {
            if (e.key === 'Escape') { e.stopPropagation(); requestClose(); }
            if (e.key === 'Tab') {
              const controls = e.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled):not([tabindex="-1"]),input:not(:disabled),select:not(:disabled),a[href],[tabindex="0"]');
              const first = controls[0], last = controls[controls.length - 1];
              if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
              else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
            }
          }}
        >
          <MobileSheetPanel panelRef={panelRef} mobile={mobileSheet}
            label="account" initialSnap="medium" onDismiss={requestClose}
            className="profile-panel profile-panel-redesign"
            style={{ background: 'var(--k-bg)', color: 'var(--k-text)' }}>

            {/* ── Crop screen ── */}
            {cropFile ? (
              <ProfilePhotoCropper
                key={cropFile.name + cropFile.size + cropFile.lastModified}
                file={cropFile}
                onCancel={() => setCropFile(null)}
                onApply={value => { setPhoto(value); setPendingAvatarId(null); setCropFile(null); setMessage('Picture cropped. Save profile to apply.'); setMessageKind('info'); }}
              />
            ) : discardPrompt ? (
              <section className="stellar-account-discard" aria-labelledby="stellar-discard-title">
                <span className="stellar-eyebrow">Unsaved changes</span>
                <h2 id="stellar-discard-title">Keep editing your account?</h2>
                <p>Your profile or security changes haven’t been saved. Leaving now will discard them.</p>
                <div className="stellar-account-actions">
                  <button type="button" autoFocus className="profile-primary-action" onClick={() => setDiscardPrompt(false)}>Keep editing</button>
                  <button type="button" onClick={close}>Discard and close</button>
                </div>
              </section>
            ) : (
              <>
                {/* ── Panel header ── */}
                <div className="profile-panel-header">
                  <div className="profile-panel-title">
                    {mobileSheet && sectionStack.current.length>0 && <button type="button"
                      className="sterling-account-sheet-back" aria-label="Previous account section"
                      onClick={handleMobileBack}><Glyph name="chevron-left" size={18}/></button>}
                    <PI name="user" size={16} />
                    <span>Account settings</span>
                  </div>
                  <button
                    type="button"
                    onClick={requestClose}
                    disabled={(stellar||mobileSheet) && busy}
                    aria-label="Close profile"
                    className="profile-close-btn"
                  >
                    {icons8.enabled && icons8.icons
                      ? <Icons8Icon name="close" size={16} />
                      : <span aria-hidden="true" style={{ fontSize: 'var(--sdl-type-title-size)', lineHeight: 1 }}>×</span>
                    }
                  </button>
                </div>

                {activeSection!=='overview' && <p className="profile-panel-intro">Manage your identity, appearance, security and active sessions.</p>}

                {/* ── Hero: avatar + name + role ── */}
                <div className="profile-hero">
                  <div className="profile-hero-avatar">
                    {photo
                      ? <img src={photo} alt="Profile picture" width={72} height={72} style={{ width: 72, height: 72, borderRadius: '50%', objectFit: 'cover', display: 'block' }} />
                      : <span role="img" aria-label="No profile picture" className="profile-hero-initials">
                          {(name || username || '?').slice(0, 2).toUpperCase()}
                        </span>
                    }
                  </div>
                  <div className="profile-hero-meta">
                    <div className="profile-hero-name">{name || username || 'Your Name'}</div>
                    {q.data?.username && <div className="profile-hero-username">@{q.data.username}</div>}
                    {q.data?.role && <span className="profile-role-badge">{q.data.role}</span>}
                  </div>
                </div>

                {/* ── Error banner ── */}
                {q.isError && (
                  <div role="alert" className="profile-error-banner">
                    <PI name="alert" size={14} />
                    <span>Profile unavailable.</span>
                    <button type="button" className="sterling-retry-button" onClick={() => void q.refetch()}>Retry</button>
                  </div>
                )}

                {/* ── Section tabs ── */}
                {activeSection!=='overview' && <div className="profile-tabs" role="tablist" aria-label="Account settings sections"
                  aria-orientation={stellar && !narrowSettings ? 'vertical' : 'horizontal'}
                  onKeyDown={event => {
                    if ((stellar||mobileSheet) && busy) return;
                    const previous = stellar && !narrowSettings ? 'ArrowUp' : 'ArrowLeft';
                    const next = stellar && !narrowSettings ? 'ArrowDown' : 'ArrowRight';
                    if (![previous, next, 'Home', 'End'].includes(event.key)) return;
                    event.preventDefault();
                    const sections=tabSections;
                    const currentIndex = sections.indexOf(activeSection);
                    const nextIndex = event.key === 'Home' ? 0 : event.key === 'End' ? sections.length - 1
                      : (currentIndex + (event.key === next ? 1 : -1) + sections.length) % sections.length;
                    selectSection(sections[nextIndex]);
                    const tabs = event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]');
                    tabs[nextIndex]?.focus();
                  }}>
                  {tabSections.map(s => (
                    <button
                      key={s}
                      role="tab"
                      aria-selected={activeSection === s}
                      id={`sterling-profile-tab-${s}`}
                      aria-controls={`sterling-profile-panel-${s}`}
                      tabIndex={activeSection === s ? 0 : -1}
                      type="button"
                      disabled={(stellar||mobileSheet) && busy}
                      className={`profile-tab${activeSection === s ? ' is-active' : ''}`}
                      onClick={() => selectSection(s)}
                    >
                      <PI name={s === 'profile' ? 'user' : s === 'appearance' ? 'sparkles' : s === 'navigation' ? 'settings' : s === 'security' ? 'shield' : 'lock'} size={13} />
                      {s.charAt(0).toUpperCase() + s.slice(1)}
                    </button>
                  ))}
                </div>}

                {/* Every tab keeps a live ARIA controls target. Inactive panels
                    are empty and hidden, so no expensive subtree remains mounted. */}
                {tabSections
                  .filter(section => section !== activeSection)
                  .map(section => (
                    <div
                      key={section}
                      hidden
                      role="tabpanel"
                      id={`sterling-profile-panel-${section}`}
                      aria-labelledby={`sterling-profile-tab-${section}`}
                    />
                  ))}

                {activeSection==='overview' && mobileSheet && <section className="sterling-account-overview"
                  aria-label="SterlingHQ account overview">
                  <h2>Account</h2>
                  <p className="profile-section-description">Manage settings and account access without leaving the current workspace.</p>
                  <div className="sterling-account-overview-links" role="group" aria-label="Account destinations">
                    {([
                      ['profile','My profile','user'],
                      ['appearance','Appearance Studio','sparkles'],
                      ['navigation','Navigation & shortcuts','settings'],
                      ['security','Account security','shield'],
                      ['sessions','Active sessions','lock'],
                    ] as const).map(([section,label,icon])=><button key={section} type="button"
                      onClick={()=>selectSection(section)}><Glyph name={icon} size={18}/><span>{label}</span><Glyph name="chevron-right" size={16}/></button>)}
                  </div>
                  <div className="sterling-account-overview-links" role="group" aria-label="Application actions">
                    <button type="button" onClick={()=>{close();requestAnimationFrame(()=>window.dispatchEvent(new Event('sterling-select-workspace')));}}>
                      <Glyph name="workspace-switch" size={18}/><span>Switch workspace</span><Glyph name="chevron-right" size={16}/>
                    </button>
                    <button type="button" onClick={()=>{close();requestAnimationFrame(()=>window.dispatchEvent(
                      new CustomEvent('sterling-open-information',{detail:'help'})));}}>
                      <Glyph name="help" size={18}/><span>Help & access</span><Glyph name="chevron-right" size={16}/>
                    </button>
                    {!install.installed && <button type="button" onClick={()=>{
                      if(install.prompt)void install.prompt.prompt();
                      else setInstallNote(/iPhone|iPad/.test(navigator.userAgent)
                        ?'Safari → Share → Add to Home Screen':'Browser menu → Install app / Add to Home screen');
                    }}><Glyph name="download" size={18}/><span>Install app</span><Glyph name="chevron-right" size={16}/></button>}
                  </div>
                  {installNote&&<p role="status" className="profile-section-description">{installNote}</p>}
                </section>}

                {activeSection==='navigation' && <div className="profile-section-body"
                  role="tabpanel" id="sterling-profile-panel-navigation" aria-labelledby="sterling-profile-tab-navigation">
                  <StellarAccountHeading section="navigation"/>
                  <Suspense fallback={<p role="status">Loading navigation preferences…</p>}>
                    <NavigationSettings/>
                  </Suspense>
                  <Suspense fallback={<p role="status">Loading mobile footer preferences…</p>}>
                    <MobileBottomBarSettings/>
                  </Suspense>
                </div>}

                {/* ════════════════════════════════
                    TAB: Profile
                    ════════════════════════════════ */}
                {activeSection === 'profile' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-profile" aria-labelledby="sterling-profile-tab-profile">
                    {stellar && <StellarAccountHeading section="profile"/>}
                    <SectionHeader icon="photo" label="Profile Picture" />
                    <div className="sterling-profile-photo-editor">
                      <div className="sterling-profile-photo-actions">
                        <label className="sterling-profile-photo-pick">
                          <input
                            type="file"
                            aria-label="Choose profile picture"
                            accept="image/png,image/jpeg,image/webp"
                            disabled={busy || !q.data}
                            onChange={e => { const selected = e.currentTarget.files?.[0]; e.currentTarget.value = ''; upload(selected); }}
                          />
                          <span>{photo ? 'Change picture' : 'Add picture'}</span>
                        </label>
                        <button type="button" aria-label="Remove picture" disabled={busy || !q.data || !photo} onClick={removePhoto}>
                          <PI name="trash" size={13} />
                          Remove
                        </button>
                      </div>
                      <small style={{ color: 'var(--k-dim)', fontSize: 'var(--sdl-type-caption-size)', marginTop: 4, display: 'block' }}>PNG, JPEG or WebP · up to 10 MB · crop before saving</small>
                    </div>

                    <div className="profile-divider" />
                    <SectionHeader icon="user" label="Display Name" />
                    <label className="profile-field-label">
                      Display name
                      <input
                        aria-label="Profile display name"
                        maxLength={80}
                        value={name}
                        onChange={e => {setName(e.target.value);setMessage('');}}
                        className="profile-field-input"
                        placeholder="Your display name"
                        disabled={stellar && (busy || !q.data)}
                        aria-describedby={stellar ? 'stellar-profile-save-state' : undefined}
                      />
                    </label>

                    {stellar && <p id="stellar-profile-save-state" role="status" className="stellar-account-save-state">
                      {!q.data ? q.isError ? 'Profile could not be loaded.' : 'Loading your profile…' : busy ? 'Saving your profile…' : profileDirty ? 'You have unsaved profile changes.' : 'Your profile is up to date.'}
                    </p>}
                    <div className={stellar ? 'stellar-account-actions' : undefined}>
                    <button
                      type="button"
                      className="profile-primary-action"
                      disabled={busy || !q.data || (stellar && (!profileDirty || !name.trim()))}
                      onClick={saveProfile}
                    >
                      <PI name="check" size={15} />
                      {busy ? 'Saving…' : 'Save profile'}
                    </button>
                    {stellar && <button type="button" disabled={busy || !profileDirty} onClick={resetProfile}>Discard changes</button>}
                    </div>
                  </div>
                )}

                {/* Presentation preferences are separate from personal identity. */}
                {activeSection === 'appearance' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-appearance" aria-labelledby="sterling-profile-tab-appearance">
                    {stellar && <StellarAccountHeading section="appearance"/>}
                    <Suspense fallback={<p role="status">Loading appearance settings…</p>}><AppearanceSettings embedded/></Suspense>
                    {mobileSheet && <section aria-label="Appearance Studio navigation" className="sterling-appearance-navigation">
                      <div className="profile-divider"/>
                      <SectionHeader icon="settings" label="Navigation & Bookmarks"/>
                      <p className="profile-section-description">Configure the mobile footer, desktop bookmarks and drawer pins independently without changing your access permissions.</p>
                      <Suspense fallback={<p role="status">Loading navigation settings…</p>}><NavigationSettings/></Suspense>
                      <Suspense fallback={<p role="status">Loading mobile footer preferences…</p>}><MobileBottomBarSettings/></Suspense>
                    </section>}
                    <div className="profile-divider"/>
                    <SectionHeader icon="sparkles" label="Icons & Presentation" />
                    <p className="profile-section-description">
                      Choose locally available icons, illustrations, profile avatars and optional sounds.
                      This does not change trading permissions or your broker connection.
                    </p>
                    <Suspense fallback={<p role="status">Loading icon preferences…</p>}>
                    <Icons8ProfileSection onSelectPhoto={(value, avatarId) => {
                      setPhoto(value);
                      setPendingAvatarId(avatarId);
                      setMessage('Illustrated avatar ready. Save your profile to apply.');
                      setMessageKind('info');
                      selectSection('profile');
                    }} />
                    </Suspense>
                    
                  </div>
                )}

                {/* ════════════════════════════════
                    TAB: Security
                    ════════════════════════════════ */}
                {activeSection === 'security' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-security" aria-labelledby="sterling-profile-tab-security">
                    {stellar && <StellarAccountHeading section="security"/>}
                    <SectionHeader icon="shield" label="Username &amp; Password" />
                    <p style={{ fontSize: 'var(--sdl-type-footnote-size)', color: 'var(--k-dim)', margin: '0 0 14px', lineHeight: 1.5 }}>
                      Current password is required to update. Changes sign out your other sessions.
                    </p>

                    <label className="profile-field-label">
                      Username
                      <input aria-label="New SterlingHQ username" value={username} disabled={stellar && (busy || !q.data)} onChange={e => setUsername(e.target.value)} autoComplete="username" className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      Current password
                      <input aria-label="Current SterlingHQ password" type="password" autoComplete="current-password" disabled={stellar && (busy || !q.data)} value={current} onChange={e => setCurrent(e.target.value)} className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      New password <small style={{ color: 'var(--k-dim)', fontWeight: 400 }}>(min 12 chars)</small>
                      <input aria-label="New SterlingHQ password" type="password" autoComplete="new-password" disabled={stellar && (busy || !q.data)} value={password} onChange={e => setPassword(e.target.value)} className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      Confirm new password
                      <input aria-label="Confirm SterlingHQ password" type="password" autoComplete="new-password" disabled={stellar && (busy || !q.data)} aria-invalid={stellar && !!password && !!confirm && password !== confirm || undefined} aria-describedby={stellar && !!password && !!confirm && password !== confirm ? 'stellar-password-mismatch' : undefined} value={confirm} onChange={e => setConfirm(e.target.value)} className="profile-field-input" />
                    </label>
                    {password && confirm && password !== confirm && (
                      <p id="stellar-password-mismatch" role="alert" style={{ fontSize: 'var(--sdl-type-caption-size)', color: 'var(--k-red, #ef4444)', margin: '4px 0 8px' }}>Passwords do not match</p>
                    )}

                    <button
                      type="button"
                      className="profile-primary-action"
                      disabled={secureDisabled}
                      onClick={saveSecure}
                    >
                      <PI name="shield" size={15} />
                      {busy ? 'Updating…' : 'Update security'}
                    </button>
                  </div>
                )}

                {/* ════════════════════════════════
                    TAB: Sessions
                    ════════════════════════════════ */}
                {activeSection === 'sessions' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-sessions" aria-labelledby="sterling-profile-tab-sessions">
                    {stellar && <StellarAccountHeading section="sessions"/>}
                    <SectionHeader icon="lock" label="Sessions &amp; Sign Out" />
                    <p style={{ fontSize: 'var(--sdl-type-footnote-size)', color: 'var(--k-dim)', margin: '0 0 16px', lineHeight: 1.5 }}>
                      Sign out from this browser or revoke all active sessions everywhere.
                    </p>
                    <div className="profile-session-actions">
                      <button
                        type="button"
                        className="profile-session-btn"
                        disabled={busy}
                        onClick={() => void run(async () => {
                          await signOutThisBrowser(disconnectPushDevice); window.location.reload();
                        })}
                      >
                        <PI name="lock" size={14} />
                        Sign out this browser
                      </button>
                      <button
                        type="button"
                        className="profile-session-btn profile-session-btn--danger"
                        disabled={busy}
                        onClick={() => {
                          if (!window.confirm('Sign out every SterlingHQ session on all devices? This action cannot be undone.')) return;
                          void run(async () => {
                            await api.post('/api/v1/auth/profile/revoke-sessions');
                            clearAuthTokens();
                            await clearBrowserNavigationSession();
                            resetSignedOutBrowserRoute();
                            window.location.reload();
                          });
                        }}
                      >
                        <PI name="alert" size={14} />
                        Sign out all sessions
                      </button>
                    </div>
                  </div>
                )}

                {/* ── Status message ── */}
                {message && (
                  <p
                    role={messageKind === 'error' ? 'alert' : 'status'}
                    aria-live={messageKind === 'error' ? 'assertive' : 'polite'}
                    style={{
                      margin: '12px 0 0',
                      padding: '8px 12px',
                      borderRadius: 'var(--sdl-radius-sm)',
                      fontSize: 'var(--sdl-type-footnote-size)',
                      background: messageKind === 'success' ? 'rgba(16,185,129,.12)' : messageKind === 'error' ? 'rgba(239,68,68,.12)' : 'var(--k-surface-2)',
                      color: messageKind === 'success' ? 'var(--k-green, #10b981)' : messageKind === 'error' ? 'var(--k-red, #ef4444)' : 'var(--k-text)',
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                    }}
                  >
                    <PI name={messageKind === 'success' ? 'check' : messageKind === 'error' ? 'alert' : 'bell'} size={13} />
                    {message}
                  </p>
                )}
              </>
            )}
          </MobileSheetPanel>
        </div>,
        document.body
      )}
    </>
  );
}
