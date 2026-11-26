import { useState } from 'react';
import { Glyph } from '../../art/glyphs/Glyph';
import {InitialAccessFields,newAccess,presetForTier,TIER_LABELS,TIER_DETAILS,type SterlingTier,type InitialAccess} from '../admin/InitialAccess';
import {useUnsavedDraftGuard} from './config/unsavedDraftGuard';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import {reactivateSterlingAccount} from '../admin/reactivateSterlingAccount';
import { useIsSimulation } from '../../store/useViewStore';
export type User = { id: string; username: string; role: 'admin' | 'user'; active: boolean; password_set: boolean; primary: boolean; photo?: string; mfa?: {enrolled: boolean; enrollment_pending: boolean; last_verified_ms: number|null};
 account_type?: 'administrator'|'sterling_basic'|'sterling_pro'|'sterling_pro_plus'|'suspended'|'custom' };
export type Draft = { id?: string; username: string; password: string; repeat: string; role: 'admin' | 'user'; active: boolean; primary?: boolean; access?:InitialAccess };

export type List = { current_user_id: string; users: User[] };

const BASE = '/api/v1/auth/users';
const KEY  = ['sterling-users'];

/** Do not silently strip permissions to accommodate an old API. */
export function explainSterlingUserError(message: string): string {
  if (/extra_forbidden/i.test(message) &&
      /features/i.test(message) && /configuration/i.test(message)) {
    return 'This SterlingHQ server is running an outdated Add User API. ' +
      'It rejects workspace and settings grants supported by the current app. ' +
      'Nothing was created; deploy the matching backend release and retry. ' +
      'Permissions were not removed from the request.';
  }
  return message;
}

function EyeIcon() {
  return <Glyph name="eye" size={14} weight={1.8} />;
}
function EyeOffIcon() {
  return <Glyph name="eye-off" size={14} weight={1.8} />;
}
function ShieldIcon() {
  return <Glyph name="shield" size={11} weight={2.2} />;
}

/** Single expandable user card — same pattern as AccountCard */
function UserCard({ user, currentId, busy, onEdit, onSuspend, onReactivate, onRemove, onMfaReset }: {
  user: User; currentId: string; busy: boolean;
  onEdit: (u: User) => void; onSuspend: (u: User) => void; onReactivate:(u:User)=>void; onRemove: (user: User) => void; onMfaReset: (id: string, code: string) => Promise<unknown>;
}) {
  const [expanded, setExpanded] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [adminCode, setAdminCode] = useState('');
  const [resetError, setResetError] = useState('');
  const [showAudit, setShowAudit] = useState(false);
  const audit = useQuery<{user_id: string; events: Array<{event: string; actor_id: string; created_ms: number}>}>({
    queryKey: ['sterling-mfa-audit', user.id],
    queryFn: () => api.get(`${BASE}/${encodeURIComponent(user.id)}/mfa/audit`),
    enabled: expanded && showAudit && !!user.mfa,
  });
  const [imgError, setImgError]  = useState(false);
  const isYou    = user.id === currentId;
  const isPrimary = user.primary;
  const tierLabel:Record<NonNullable<User['account_type']>,string>={
    administrator:'Administrator',sterling_basic:'SterlingHQ Basic',sterling_pro:'SterlingHQ Pro',
    sterling_pro_plus:'SterlingHQ Pro+',suspended:'Suspended',custom:'Custom / restricted',
  };
  const tier=user.account_type?tierLabel[user.account_type]:'Tier unverified';
  // Priority: saved photo → Gravatar identicon
  const avatarUrl = user.photo || '';

  return (
    <div className="bac-card">
      {/* ── Header ── */}
      <div
        className="bac-header"
        role="button" tabIndex={0} aria-expanded={expanded}
        aria-label={`Manage ${user.username}`}
        onClick={() => setExpanded(v => !v)}
        onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setExpanded(v => !v); } }}
      >
        {/* Avatar — Gravatar with initials fallback */}
        <div className="sup-avatar" aria-hidden>
          {avatarUrl && !imgError
            ? <img src={avatarUrl} width={36} height={36} alt="" onError={() => setImgError(true)} />
            : user.username.slice(0, 2).toUpperCase()
          }
        </div>

        <div className="bac-header-text">
          <div className="bac-header-name">
            {user.username}
            {user.role === 'admin' && (
              <span className="bac-badge-active sup-badge-admin"><ShieldIcon /> Admin</span>
            )}
            {isYou && <span className="sup-badge-you">You</span>}
            <span className="admin-tier-badge">{tier}</span>
          </div>
          <div className="bac-header-meta">
            <span className={`bac-status-pill${user.active ? ' is-on' : ' is-off'}`}>
              {user.active ? 'Active' : 'Suspended'}
            </span>
            {user.primary && <span className="bac-validity">Primary</span>}
            {!user.password_set && <span className="bac-validity">No password set</span>}
            {user.mfa && <span className="bac-validity">MFA: {user.mfa.enrolled ? "Active" : "Setup required"}</span>}
          </div>
        </div>

        <Glyph name="chevron-down" className="bac-chevron" size={12} weight={2.5}
          style={{ transform: expanded ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }} />
      </div>

      {/* ── Expanded body ── */}
      {expanded && (
        <div className="bac-body">
          {/* Profile picture */}
          <div className="bac-section">
            <div className="sup-avatar-row">
              <div className="sup-avatar-lg" aria-hidden>
                {user.photo&&!imgError?<img src={user.photo} width={56} height={56} alt="" onError={()=>setImgError(true)}/>:user.username.slice(0,2).toUpperCase()}
              </div>
            </div>
          </div>

          {/* Details */}
          <div className="bac-section">
            <div className="bac-sl">Details</div>
            <div className="sup-detail-grid">
              <span className="bac-key-label">Username</span><span>{user.username}</span>
              <span className="bac-key-label">Role</span>
              <span>{tier} (stored role: {user.role})</span>
              <span className="bac-key-label">Status</span>
              <span className={user.active ? 'bac-ok' : 'bac-err'}>{user.active ? 'Login enabled' : 'Login suspended'}</span>
            </div>
          </div>

          <div className="bac-section">
            <div className="bac-sl">Authenticator security</div>
            <div className="sup-detail-grid">
              <span className="bac-key-label">TOTP</span><span>{user.mfa ? user.mfa.enrolled ? 'Active' : 'Setup required' : 'Unknown'}</span>
              <span className="bac-key-label">Last verified</span><span>{user.mfa?.last_verified_ms ? new Date(user.mfa.last_verified_ms).toLocaleString() : 'Not recorded'}</span>
            </div>
            <p>Each user has a private authenticator. Administrators may revoke enrollment, but cannot read an enrolled key.</p>
            {user.mfa && <button className="bac-btn" type="button" onClick={() => {setResetOpen(v => !v);setAdminCode('');setResetError('');}}>{resetOpen ? 'Cancel reset' : 'Reset authenticator'}</button>}
            {resetOpen && <form onSubmit={event => {event.preventDefault();setResetError('');void onMfaReset(user.id,adminCode).then(() => {setResetOpen(false);setAdminCode('');void audit.refetch();}).catch(err => setResetError(err instanceof Error ? err.message : 'Authenticator reset failed'));}}>
              <p>The user will be signed out and required to enroll a fresh authenticator on the next password login.</p>
              <label className="bac-label">Your administrator TOTP code
                <input className="bac-input" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} autoComplete="one-time-code" required value={adminCode} onChange={event=>setAdminCode(event.target.value.replace(/\D/g,''))}/>
              </label>
              <button className="bac-btn bac-btn-danger" type="submit" disabled={busy || adminCode.length !== 6}>Confirm reset</button>
              {resetError && <p role="alert">{resetError}</p>}
            </form>}
          </div>

          {user.mfa && <div className="bac-section">
            <button className="bac-btn" type="button" onClick={() => setShowAudit(v => !v)} aria-expanded={showAudit}>
              {showAudit ? 'Hide security activity' : 'View security activity'}
            </button>
            {showAudit && (audit.isLoading ? <p>Loading security activity…</p> : audit.isError ?
              <p role="alert">Unable to load account security activity.</p> :
              <ul aria-label={`Recent authenticator activity for ${user.username}`}>
                {(audit.data?.events || []).length === 0 && <li>No recorded authenticator activity.</li>}
                {(audit.data?.events || []).map((entry, index) =>
                  <li key={`${entry.created_ms}-${index}`}>{entry.event.replaceAll('_', ' ')} — {new Date(entry.created_ms).toLocaleString()} ({entry.actor_id === user.id ? 'account owner' : 'administrator'})</li>)}
              </ul>)}
          </div>}

          {/* Footer actions */}
          <div className="bac-footer">
            <button className="bac-btn bac-btn-primary" disabled={busy} onClick={() => onEdit(user)}>
              Edit user
            </button>
            {!user.active && !isPrimary && !isYou && (
              <button type="button" className="bac-btn bac-btn-primary" disabled={busy}
                onClick={() => {
                  if (window.confirm(`Reactivate ${user.username}'s sign-in? Previous workspace, settings and broker trading grants remain disabled. Review permissions separately.`)) onReactivate(user);
                }}>
                Reactivate login
              </button>
            )}
            {user.active && !isPrimary && !isYou && (
              <button
                className="bac-btn bac-btn-danger bac-btn-ghost"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`Suspend ${user.username}'s login? Sessions and feature access will be revoked. Broker connections and position protection are retained.`))
                    onSuspend(user);
                }}
              >
                Suspend login
              </button>
            )}
            {!isPrimary && !isYou && user.role === 'user' && (
              <button type="button" className="bac-btn bac-btn-danger bac-btn-ghost"
                disabled={busy} onClick={() => {
                  if (window.confirm(`Remove ${user.username} from SterlingHQ? This revokes sign-in, MFA, permissions and saved Telegram destinations. Historical audit records remain. Assigned broker accounts must be safely reassigned or removed first. This action cannot be undone.`))
                    onRemove(user);
                }}>
                Remove user
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export function SterlingUsersPanel({ standalone = false, initialCreate=false, onCreated }: { standalone?: boolean; initialCreate?:boolean; onCreated?:(id:string)=>void } = {}) {
  const selectedSimulation = useIsSimulation();
  const simulation = selectedSimulation && !standalone;
  const qc         = useQueryClient();
  const query      = useQuery({ queryKey: KEY, queryFn: () => api.get<List>(BASE), enabled: !simulation });

  const [draft,   setDraft]   = useState<Draft | null>(()=>initialCreate?{username:'',password:'',repeat:'',role:'user',active:true,access:newAccess()}:null);
  const [visible, setVisible] = useState(false);
  const [selectedTier,setSelectedTier] = useState<SterlingTier|null>(null);
  const [error,   setError]   = useState('');
  const [notice,  setNotice]  = useState('');

  const save = useMutation({
    mutationFn: (v: Draft) => {
      const {id,username,password,role,active}=v;
      const body={username:username.trim(),password,role,active,...(!id&&v.access?{features:v.access.features,configuration:v.access.configuration,visibility:v.access.visibility}:{})};
      return id ? api.put<User>(`${BASE}/${encodeURIComponent(id)}`, body)
                : api.post<User>(BASE, body);
    },
    onSuccess: (_result, v) => {
      setDraft(null); setVisible(false);
      qc.invalidateQueries({ queryKey: KEY });
      qc.invalidateQueries({ queryKey: ['admin-directory'] });
      if(!v.id)onCreated?.(_result.id);
      setNotice(v.id === query.data?.current_user_id
        ? 'SterlingHQ login updated. Sign in again with your updated credentials.'
        : 'User saved. Existing sessions for an edited user are signed out.');
    },
    onError: (e: Error) => {
      setError(explainSterlingUserError(e.message)); setVisible(false);
      setDraft(prev => prev ? { ...prev, password: '', repeat: '' } : null);
    },
  });

  const reactivate=useMutation({
    mutationFn:(user:User)=>reactivateSterlingAccount(user),
    onSuccess:result=>{
      void qc.invalidateQueries({queryKey:KEY});
      void qc.invalidateQueries({queryKey:['admin-directory']});
      setNotice(`Login reactivated for ${result.username}. Previously revoked workspace and settings permissions remain disabled.`);
    },
    onError:(e:Error)=>setError(e.message),
  });
  const suspend = useMutation({
    mutationFn: (user: User) => api.put<User>(`${BASE}/${encodeURIComponent(user.id)}`, {
      username: user.username, password: '', role: user.role, active: false,
    }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: KEY });
      void qc.invalidateQueries({ queryKey: ['admin-directory'] });
      setNotice('Login suspended. Existing sessions and access revoked; the account remains available for restoration.');
    },
    onError: (e: Error) => setError(e.message),
  });

  const remove = useMutation({
    mutationFn: async (user: User) => {
      const result = await api.post<{ok:boolean;archived?:boolean}>(`${BASE}/${encodeURIComponent(user.id)}/archive`, {confirm_username:user.username});
      if (!result?.ok || result.archived !== true)
        throw new Error('The server only suspended this login. Deploy the matching backend to remove users from the directory.');
      return result;
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: KEY });
      void qc.invalidateQueries({ queryKey: ['admin-directory'] });
      setNotice('User removed from directory. Audit identity retained.');
    },
    onError: (e: Error) => setError(e.message),
  });

  const resetMfa = useMutation({
    mutationFn: ({id, code}: {id: string; code: string}) => api.post(`${BASE}/${encodeURIComponent(id)}/mfa/reset`, {administrator_totp: code}),
    onSuccess: (_data, variables) => {
      void qc.invalidateQueries({queryKey: KEY});
      void qc.invalidateQueries({queryKey: ['admin-directory']});
      void qc.invalidateQueries({queryKey: ['sterling-mfa-audit', variables.id]});
      setNotice('Authenticator reset. Previous sessions revoked; next login requires new enrollment.');
    },
    onError: (e: Error) => setError(e.message),
  });

  const openEdit = (user?: User) => {
    setError(''); setNotice(''); setVisible(false);setSelectedTier(null);
    setDraft({ id: user?.id, username: user?.username || '', password: '', repeat: '',
               role: user?.role || 'user', active: user?.active ?? true, ...(!user?{access:newAccess()}:{}) });
  };

  const patch = (v: Partial<Draft>) => setDraft(prev => prev ? { ...prev, ...v } : null);
  useUnsavedDraftGuard('admin-user-form',!!draft&&(!!draft.username||!!draft.password||!!draft.access&&JSON.stringify(draft.access)!==JSON.stringify(newAccess())));
  const busy  = save.isPending || suspend.isPending || reactivate.isPending || remove.isPending || resetMfa.isPending;
  const locked = draft?.id === query.data?.current_user_id
              || query.data?.users.some(u => u.id === draft?.id && u.primary);

  if (simulation) return <p>User management is available in Live view.</p>;
  if ((query.error as (Error & { status?: number }) | null)?.status === 403)
    return <p>SterlingHQ user administration is available to administrators. Your linked broker accounts are managed below.</p>;

  return (
    <section className="settings-account-users account-users" style={{ padding: 0, color: 'var(--k-text)' }}>

      {/* ── Section header ── */}
      <div className="sup-heading">
        <div>
          <h2 style={{ margin: 0, fontSize: 14, fontWeight: 750 }}>SterlingHQ users</h2>

        </div>
        {query.data && (
          <button className="bac-btn bac-btn-primary" disabled={busy} onClick={() => openEdit()}>
            + Add user
          </button>
        )}
      </div>

      {/* ── Status messages ── */}
      {query.isLoading && <p className="bac-muted" role="status" style={{ padding: '12px 0' }}>Loading users…</p>}
      {query.isError   && <p className="bac-err"   role="alert">{(query.error as Error).message}</p>}
      {error           && <p className="bac-err"   role="alert"  style={{ marginBottom: 8 }}>{error}</p>}
      {notice          && <p className="bac-ok"    role="status" style={{ marginBottom: 8 }}>{notice}</p>}

      {/* ── User cards ── */}
      {query.data && (
        <div className="sup-user-list" style={{ marginTop: 10 }}>
          {query.data.users.map(user => (
            <UserCard
              key={user.id}
              user={user}
              currentId={query.data.current_user_id}
              busy={busy}
              onEdit={openEdit}
              onSuspend={user => {setError('');setNotice('');suspend.mutate(user);}}
               onReactivate={user=>{setError('');setNotice('');reactivate.mutate(user);}}
              onRemove={user => {setError('');setNotice('');remove.mutate(user);}}
             onMfaReset={(id, code) => resetMfa.mutateAsync({id,code})} />
          ))}
        </div>
      )}

      {/* ── Add / Edit form (inline modal card) ── */}
      {draft && (
        <div className="sup-form-card">
          <div className="sup-form-title">
            {draft.id ? 'Update user' : 'Add new user'}
          </div>
          <form
            className="bac-form" aria-label={draft.id?'Edit SterlingHQ user':'Create SterlingHQ user'}
            onSubmit={e => {
              e.preventDefault(); setError('');
              if (draft.password !== draft.repeat) { setError('Passwords do not match.'); return; }
              if ((!draft.id || draft.password) && draft.password.length < 12) { setError('Use at least 12 characters for the password.'); return; }
              if (draft.id === query.data?.current_user_id &&
                  !window.confirm('Update your SterlingHQ login? Existing app sessions will be signed out. Your broker session stays connected.')) return;
              save.mutate(draft);
            }}
          >
            <label className="bac-label">Username
              <input className="bac-input" required minLength={3} maxLength={64}
                value={draft.username} autoComplete="username" autoFocus pattern="[A-Za-z0-9_.@\-]{3,64}" title="3–64 letters, numbers, dots, @, underscores or dashes"
                onChange={e => patch({ username: e.target.value })} />
            </label>

            <p className="bac-muted">
              {draft.role === 'admin' ? 'Designated SterlingHQ administrator' : 'Personal SterlingHQ account'}
            </p>

            <label className="bac-label">
              {draft.id ? 'New password (blank keeps existing)' : 'Password'}
              <div className="bac-input-row">
                <input className="bac-input" type={visible ? 'text' : 'password'}
                  required={!draft.id} maxLength={256}
                  value={draft.password} autoComplete="new-password"
                  onChange={e => patch({ password: e.target.value })} />
                <button type="button" className="bac-btn bac-btn-icon"
                  aria-label={visible ? 'Hide password' : 'Show password'}
                  onClick={() => setVisible(v => !v)}>
                  {visible ? <EyeOffIcon /> : <EyeIcon />}
                </button>
              </div>
            </label>

            <label className="bac-label">Repeat password
              <input className="bac-input" type="password" maxLength={256}
                value={draft.repeat} autoComplete="new-password"
                onChange={e => patch({ repeat: e.target.value })} />
            </label>

            <label className="bac-label sup-checkbox-label">
              <input type="checkbox" checked={draft.active} disabled={!!locked}
                onChange={e => patch({ active: e.target.checked })} />
              Login enabled
            </label>

            {!draft.id&&draft.access&&<>
              <fieldset className="sterling-tier-picker">
                <legend>Account experience</legend>
                <p>Choose an initial access template. You can then refine individual workspaces and scoped settings below. This is not a trading authorization.</p>
                <div className="sterling-tier-grid">
                  {(['basic','pro','pro-plus'] as const).map(tier=><button type="button"
                    className="sterling-tier-option" key={tier} aria-pressed={selectedTier===tier}
                    onClick={()=>{setSelectedTier(tier);patch({access:presetForTier(tier)});}}>
                    <span className="sterling-tier-orbit" aria-hidden="true"><i/><i/><i/></span>
                    <strong>{TIER_LABELS[tier]}</strong><small>{TIER_DETAILS[tier]}</small>
                    <span className="sterling-tier-state">{selectedTier===tier?'Selected':'Apply template'}</span>
                  </button>)}
                </div>
              </fieldset>
              <InitialAccessFields value={draft.access} onChange={access=>{setSelectedTier(null);patch({access});}}/>
            </>}

            {save.error && <p className="bac-err" role="alert">✗ {explainSterlingUserError((save.error as Error).message)}</p>}

            <div className="bac-row-gap">
              <button type="submit" className="bac-btn bac-btn-primary" disabled={busy}>
                {save.isPending ? 'Saving…' : 'Save user'}
              </button>
              <button type="button" className="bac-btn" disabled={busy}
                onClick={() => { setDraft(null); setVisible(false); }}>
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}
    </section>
  );
}
