import { useModalLayer } from '../../hooks/useModalLayer';
import { useMobileBackLayer } from '../../hooks/useMobileBackLayer';
import { useDesktopDrawingsAvailability } from '../../hooks/useDesktopDrawingsAvailability';
import { ProfilePhotoCropper } from './ProfilePhotoCropper';

import { Icons8Icon } from '../icons8/Icons8Icon';
import { useIcons8Experience } from '../../store/useIcons8Experience';
import { createPortal } from 'react-dom';
import { disconnectPushDevice } from './PushSettings';
import { lazy, Suspense, useState, useEffect, useRef } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { setAuthTokens, clearAuthTokens, type SterlingTokens } from '../../utils/auth';
import type { List, User } from './SterlingUsersPanel';
// The 1,393-entry SVG catalog is only needed when Appearance is opened.
const Icons8ProfileSection = lazy(() =>
  import('../icons8/Icons8ProfileSection').then(module => ({ default: module.Icons8ProfileSection })));
const DimensionalDrawingViewer = lazy(() => import('../dimensional/DimensionalDrawingViewer'));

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
    <div style={{ display: 'flex', alignItems: 'center', gap: 7, fontSize: 11, fontWeight: 750, color: 'var(--k-dim)', letterSpacing: '.06em', textTransform: 'uppercase', marginBottom: 10 }}>
      <PI name={icon} size={13} />
      {label}
    </div>
  );
}

// ─── Main export ─────────────────────────────────────────────────────────────
export function ProfileMenu({ hiddenTrigger = false, mediaKind }: { hiddenTrigger?: boolean; mediaKind?: 'tv' | 'radio' } = {}) {
  const q = useSterlingProfile();
  const qc = useQueryClient();
  const { options: icons8, setCuratedAvatar } = useIcons8Experience();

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
  const [drawingOpen, setDrawingOpen] = useState(false);
  const [activeSection, setActiveSection] = useState<'profile' | 'appearance' | 'security' | 'sessions'>('profile');

  const trigger = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const initialized = useRef(false);
  const desktopDrawings = useDesktopDrawingsAvailability();

  // ── Effects ─────────────────────────────────────────────────────────────────
  useEffect(() => { if (mediaKind || !desktopDrawings) setDrawingOpen(false); }, [mediaKind, desktopDrawings]);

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
    const show = () => setOpen(true);
    window.addEventListener('sterling-open-profile', show);
    return () => window.removeEventListener('sterling-open-profile', show);
  }, []);

  // ── Handlers ─────────────────────────────────────────────────────────────────
  const close = () => {
    setCropFile(null); setOpen(false); setPendingAvatarId(null); setCurrent(''); setPassword(''); setConfirm('');
    if (trigger.current?.getBoundingClientRect().width) trigger.current.focus();
    else document.querySelector<HTMLElement>('.account-menu-trigger')?.focus();
  };

  const openDrawings = () => { if (!desktopDrawings || mediaKind) return; close(); setDrawingOpen(true); };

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
    if (avatarToCommit && profile.photo !== submittedPhoto) {
      setPendingAvatarId(null);
      setPhoto(profile.photo);
      throw new Error('The server did not confirm the selected avatar. Please retry after updating the backend.');
    }
    if (avatarToCommit) setCuratedAvatar(avatarToCommit);
    setPendingAvatarId(null);
    setName(profile.display_name);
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
    setAuthTokens(result);
    qc.setQueryData(['sterling-profile'], result.profile);
    setCurrent(''); setPassword(''); setConfirm('');
    setMessage('Security updated. Other sessions are signed out.'); setMessageKind('success');
  });

  const label = q.data?.display_name || q.data?.username || 'Sterling account';
  useMobileBackLayer(open, () => cropFile ? setCropFile(null) : close(), 'profile');
  useModalLayer(open, panelRef, () => cropFile ? setCropFile(null) : close());

  // ── Tab security validity ────────────────────────────────────────────────────
  const secureDisabled = busy || !current || (!password && username === q.data?.username) || password !== confirm || (!!password && password.length < 12);

  // ── Trigger button ───────────────────────────────────────────────────────────
  const triggerBtn = !hiddenTrigger && (
    <button
      ref={trigger}
      className="sterling-profile"
      aria-label="Sterling account profile"
      aria-expanded={open}
      onClick={() => setOpen(!open)}
      style={{ display: 'flex', alignItems: 'center', gap: 6, border: 0, background: 'transparent', color: 'var(--k-text)', cursor: 'pointer' }}
    >
      {q.data?.photo
        ? <img src={q.data.photo} alt="" width={28} height={28} style={{ borderRadius: '50%', objectFit: 'cover', flexShrink: 0, aspectRatio: '1 / 1' }} />
        : <span style={{ borderRadius: '50%', width: 28, height: 28, minWidth: 28, flexShrink: 0, aspectRatio: '1 / 1', display: 'grid', placeItems: 'center', fontSize: 11, background: 'var(--k-surface-2)' }}>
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
          className="appearance-modal sterling-profile-modal"
          role="dialog"
          aria-modal="true"
          aria-label={cropFile ? 'Crop profile picture' : 'Sterling profile'}
          style={{ position: 'fixed', inset: 0, zIndex: 2147483000, pointerEvents: 'auto', display: 'grid', placeItems: 'center', background: 'rgba(0,0,0,.80)', overscrollBehavior: 'contain', touchAction: 'auto' }}
          onPointerDown={e => e.stopPropagation()}
          onTouchStart={e => e.stopPropagation()}
          onClick={e => { e.stopPropagation(); if (e.target === e.currentTarget) { cropFile ? setCropFile(null) : close(); } }}
          onKeyDown={e => {
            if (e.key === 'Escape') { e.stopPropagation(); cropFile ? setCropFile(null) : close(); }
            if (e.key === 'Tab') {
              const controls = e.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled):not([tabindex="-1"]),input:not(:disabled),select:not(:disabled),a[href],[tabindex="0"]');
              const first = controls[0], last = controls[controls.length - 1];
              if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
              else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
            }
          }}
        >
          <div ref={panelRef} tabIndex={-1} className="profile-panel profile-panel-redesign" style={{ background: 'var(--k-bg)', color: 'var(--k-text)' }}>

            {/* ── Crop screen ── */}
            {cropFile ? (
              <ProfilePhotoCropper
                key={cropFile.name + cropFile.size + cropFile.lastModified}
                file={cropFile}
                onCancel={() => setCropFile(null)}
                onApply={value => { setPhoto(value); setPendingAvatarId(null); setCropFile(null); setMessage('Picture cropped. Save profile to apply.'); setMessageKind('info'); }}
              />
            ) : (
              <>
                {/* ── Panel header ── */}
                <div className="profile-panel-header">
                  <div className="profile-panel-title">
                    <PI name="user" size={16} />
                    <span>Account settings</span>
                  </div>
                  <button
                    autoFocus
                    type="button"
                    onClick={close}
                    aria-label="Close profile"
                    className="profile-close-btn"
                  >
                    {icons8.enabled && icons8.icons
                      ? <Icons8Icon name="close" size={16} />
                      : <span aria-hidden="true" style={{ fontSize: 18, lineHeight: 1 }}>×</span>
                    }
                  </button>
                </div>

                <p className="profile-panel-intro">Manage your identity, appearance, security and active sessions.</p>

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

                {/* ── Drawings shortcut ── */}
                {!mediaKind && desktopDrawings && (
                  <button type="button" className="profile-drawings-btn" onClick={openDrawings}>
                    <PI name="chart" size={14} />
                    Open dimensional drawings
                  </button>
                )}

                {/* ── Section tabs ── */}
                <div className="profile-tabs" role="tablist" aria-label="Account settings sections"
                  onKeyDown={event => {
                    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
                    event.preventDefault();
                    const sections = ['profile', 'appearance', 'security', 'sessions'] as const;
                    const currentIndex = sections.indexOf(activeSection);
                    const nextIndex = event.key === 'Home' ? 0 : event.key === 'End' ? sections.length - 1
                      : (currentIndex + (event.key === 'ArrowRight' ? 1 : -1) + sections.length) % sections.length;
                    setActiveSection(sections[nextIndex]);
                    const tabs = event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="tab"]');
                    tabs[nextIndex]?.focus();
                  }}>
                  {(['profile', 'appearance', 'security', 'sessions'] as const).map(s => (
                    <button
                      key={s}
                      role="tab"
                      aria-selected={activeSection === s}
                      id={`sterling-profile-tab-${s}`}
                      aria-controls={`sterling-profile-panel-${s}`}
                      tabIndex={activeSection === s ? 0 : -1}
                      type="button"
                      className={`profile-tab${activeSection === s ? ' is-active' : ''}`}
                      onClick={() => setActiveSection(s)}
                    >
                      <PI name={s === 'profile' ? 'user' : s === 'appearance' ? 'sparkles' : s === 'security' ? 'shield' : 'lock'} size={13} />
                      {s.charAt(0).toUpperCase() + s.slice(1)}
                    </button>
                  ))}
                </div>

                {/* Every tab keeps a live ARIA controls target. Inactive panels
                    are empty and hidden, so no expensive subtree remains mounted. */}
                {(['profile', 'appearance', 'security', 'sessions'] as const)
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

                {/* ════════════════════════════════
                    TAB: Profile
                    ════════════════════════════════ */}
                {activeSection === 'profile' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-profile" aria-labelledby="sterling-profile-tab-profile">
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
                        <button type="button" disabled={busy || !q.data || !photo} onClick={removePhoto}>
                          <PI name="trash" size={13} />
                          Remove
                        </button>
                      </div>
                      <small style={{ color: 'var(--k-dim)', fontSize: 11, marginTop: 4, display: 'block' }}>PNG, JPEG or WebP · up to 10 MB · crop before saving</small>
                    </div>

                    <div className="profile-divider" />
                    <SectionHeader icon="user" label="Display Name" />
                    <label className="profile-field-label">
                      Display name
                      <input
                        aria-label="Profile display name"
                        maxLength={80}
                        value={name}
                        onChange={e => setName(e.target.value)}
                        className="profile-field-input"
                        placeholder="Your display name"
                      />
                    </label>

                    <button
                      type="button"
                      className="profile-primary-action"
                      disabled={busy || !q.data}
                      onClick={saveProfile}
                    >
                      <PI name="check" size={15} />
                      {busy ? 'Saving…' : 'Save profile'}
                    </button>
                  </div>
                )}

                {/* Presentation preferences are separate from personal identity. */}
                {activeSection === 'appearance' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-appearance" aria-labelledby="sterling-profile-tab-appearance">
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
                      setActiveSection('profile');
                    }} />
                    </Suspense>
                  </div>
                )}

                {/* ════════════════════════════════
                    TAB: Security
                    ════════════════════════════════ */}
                {activeSection === 'security' && (
                  <div className="profile-section-body" role="tabpanel" id="sterling-profile-panel-security" aria-labelledby="sterling-profile-tab-security">
                    <SectionHeader icon="shield" label="Username &amp; Password" />
                    <p style={{ fontSize: 12, color: 'var(--k-dim)', margin: '0 0 14px', lineHeight: 1.5 }}>
                      Current password is required to update. Changes sign out your other sessions.
                    </p>

                    <label className="profile-field-label">
                      Username
                      <input aria-label="New Sterling username" value={username} onChange={e => setUsername(e.target.value)} autoComplete="username" className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      Current password
                      <input aria-label="Current Sterling password" type="password" autoComplete="current-password" value={current} onChange={e => setCurrent(e.target.value)} className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      New password <small style={{ color: 'var(--k-dim)', fontWeight: 400 }}>(min 12 chars)</small>
                      <input aria-label="New Sterling password" type="password" autoComplete="new-password" value={password} onChange={e => setPassword(e.target.value)} className="profile-field-input" />
                    </label>
                    <label className="profile-field-label">
                      Confirm new password
                      <input aria-label="Confirm Sterling password" type="password" autoComplete="new-password" value={confirm} onChange={e => setConfirm(e.target.value)} className="profile-field-input" />
                    </label>
                    {password && confirm && password !== confirm && (
                      <p role="alert" style={{ fontSize: 11, color: 'var(--k-red, #ef4444)', margin: '4px 0 8px' }}>Passwords do not match</p>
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
                    <SectionHeader icon="lock" label="Sessions &amp; Sign Out" />
                    <p style={{ fontSize: 12, color: 'var(--k-dim)', margin: '0 0 16px', lineHeight: 1.5 }}>
                      Sign out from this browser or revoke all active sessions everywhere.
                    </p>
                    <div className="profile-session-actions">
                      <button
                        type="button"
                        className="profile-session-btn"
                        disabled={busy}
                        onClick={() => void run(async () => {
                          try { await disconnectPushDevice(); } finally { clearAuthTokens(); window.location.reload(); }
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
                          if (!window.confirm('Sign out every Sterling session on all devices? This action cannot be undone.')) return;
                          void run(async () => {
                            await api.post('/api/v1/auth/profile/revoke-sessions');
                            clearAuthTokens();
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
                      borderRadius: 6,
                      fontSize: 12,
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
          </div>
        </div>,
        document.body
      )}
      {!mediaKind && desktopDrawings && drawingOpen && (
        <Suspense fallback={<p role="status">Loading dimensional drawings…</p>}>
          <DimensionalDrawingViewer onClose={() => setDrawingOpen(false)} />
        </Suspense>
      )}
    </>
  );
}
