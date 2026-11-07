import { useState } from 'react';
import type {AccountTier} from '../admin/AccessTopology';
import { Glyph } from '../../art/glyphs/Glyph';
import {InitialAccessFields,newAccess,type InitialAccess} from '../admin/InitialAccess';
import {useUnsavedDraftGuard} from './config/unsavedDraftGuard';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { useIsSimulation } from '../../store/useViewStore';
export type User = { id: string; username: string; role: 'admin' | 'user'; tier?:AccountTier|null; active: boolean; password_set: boolean; primary: boolean; photo?: string };
export type Draft = { id?: string; username: string; password: string; repeat: string; role: 'admin' | 'user'; tier?:AccountTier|null; active: boolean; primary?: boolean; access?:InitialAccess };

export type List = { current_user_id: string; users: User[] };

const BASE = '/api/v1/auth/users';
const KEY  = ['sterling-users'];
const tierLabel=(tier:AccountTier|null|undefined)=>tier==='basic'?'Sterling Basic':tier==='pro'?'Sterling Pro':tier==='pro_plus'?'Sterling Pro+':'Tier unverified';
const basicAccess=():InitialAccess=>{const access=newAccess();return {...access,features:{kite:false,radio:true,tv:true},visibility:{kite:false,radio:true,tv:true}};};

/** Do not silently strip permissions to accommodate an old API. */
export function explainSterlingUserError(message: string): string {
  if (/extra_forbidden/i.test(message) &&
      /features/i.test(message) && /configuration/i.test(message)) {
    return 'This Sterling server is running an outdated Add User API. ' +
      'It rejects workspace and settings grants supported by the current app. ' +
      'Nothing was created; deploy the matching backend release and retry. ' +
      'Permissions were not removed from the request.';
  }
  if (/extra_forbidden/i.test(message)&&/tier/i.test(message))return 'This Sterling backend does not support server-enforced account tiers. No user was changed. Deploy the matching reviewed backend before retrying.';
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
function UserCard({ user, currentId, busy, onEdit, onDelete }: {
  user: User; currentId: string; busy: boolean;
  onEdit: (u: User) => void; onDelete: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [imgError, setImgError]  = useState(false);
  const isYou    = user.id === currentId;
  const isPrimary = user.primary;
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
            {user.role === 'admin' ? <span className="bac-badge-active sup-badge-admin"><ShieldIcon /> Administrator</span>:
             <span className="sup-badge-you">{tierLabel(user.tier)}</span>}
            {isYou && <span className="sup-badge-you">You</span>}
          </div>
          <div className="bac-header-meta">
            <span className={`bac-status-pill${user.active ? ' is-on' : ' is-off'}`}>
              {user.active ? 'Active' : 'Suspended'}
            </span>
            {user.primary && <span className="bac-validity">Primary</span>}
            {!user.password_set && <span className="bac-validity">No password set</span>}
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
              <span>{user.role === 'admin' ? 'Designated Administrator' : tierLabel(user.tier)}</span>
              <span className="bac-key-label">Status</span>
              <span className={user.active ? 'bac-ok' : 'bac-err'}>{user.active ? 'Login enabled' : 'Login suspended'}</span>
            </div>
          </div>

          {/* Footer actions */}
          <div className="bac-footer">
            <button className="bac-btn bac-btn-primary" disabled={busy} onClick={() => onEdit(user)}>
              Edit user
            </button>
            {user.active && !isPrimary && !isYou && (
              <button
                className="bac-btn bac-btn-danger bac-btn-ghost"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`Suspend ${user.username}'s login? Sessions and feature access will be revoked. Broker connections and position protection are retained.`))
                    onDelete(user.id);
                }}
              >
                Suspend login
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

  const [draft,   setDraft]   = useState<Draft | null>(()=>initialCreate?{username:'',password:'',repeat:'',role:'user',tier:'basic',active:true,access:basicAccess()}:null);
  const [visible, setVisible] = useState(false);
  const [error,   setError]   = useState('');
  const [notice,  setNotice]  = useState('');

  const save = useMutation({
    mutationFn: (v: Draft) => {
      const {id,username,password,role,active,tier}=v;
      const body={username:username.trim(),password,role,active,...(role==='user'&&tier?{tier}:{}),...(!id&&v.access?{features:v.access.features,configuration:v.access.configuration,visibility:v.access.visibility}:{})};
      return id ? api.put<User>(`${BASE}/${encodeURIComponent(id)}`, body)
                : api.post<User>(BASE, body);
    },
    onSuccess: (_result, v) => {
      setDraft(null); setVisible(false);
      qc.invalidateQueries({ queryKey: KEY });
      qc.invalidateQueries({ queryKey: ['admin-directory'] });
      if(!v.id)onCreated?.(_result.id);
      setNotice(v.id === query.data?.current_user_id
        ? 'Sterling login updated. Sign in again with your updated credentials.'
        : 'User saved. Existing sessions for an edited user are signed out.');
    },
    onError: (e: Error) => {
      setError(explainSterlingUserError(e.message)); setVisible(false);
      setDraft(prev => prev ? { ...prev, password: '', repeat: '' } : null);
    },
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.delete(`${BASE}/${encodeURIComponent(id)}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: KEY });
      setNotice('Login suspended. Enable the login to restore the account, then explicitly review and re-enable its access.');
    },
    onError: (e: Error) => setError(e.message),
  });

  const openEdit = (user?: User) => {
    setError(''); setNotice(''); setVisible(false);
    setDraft({ id: user?.id, username: user?.username || '', password: '', repeat: '',
               role: user?.role || 'user', tier:user?.tier??(!user?'basic':null),active: user?.active ?? true, ...(!user?{access:basicAccess()}:{}) });
  };

  const patch = (v: Partial<Draft>) => setDraft(prev => prev ? { ...prev, ...v } : null);
  useUnsavedDraftGuard('admin-user-form',!!draft&&(!!draft.username||!!draft.password||(!draft.id&&draft.tier!=='basic')||
    !!draft.access&&JSON.stringify(draft.access)!==JSON.stringify(draft.tier==='basic'?basicAccess():newAccess())));
  const busy  = save.isPending || remove.isPending;
  const locked = draft?.id === query.data?.current_user_id
              || query.data?.users.some(u => u.id === draft?.id && u.primary);

  if (simulation) return <p>User management is available in Live view.</p>;
  if ((query.error as (Error & { status?: number }) | null)?.status === 403)
    return <p>Sterling user administration is available to administrators. Your linked broker accounts are managed below.</p>;

  return (
    <section className="settings-account-users account-users" style={{ padding: 0, color: 'var(--k-text)' }}>

      {/* ── Section header ── */}
      <div className="sup-heading">
        <div>
          <h2 style={{ margin: 0, fontSize: 14, fontWeight: 750 }}>Sterling users</h2>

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
              onDelete={id => remove.mutate(id)}
            />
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
            className="bac-form" aria-label={draft.id?'Edit Sterling user':'Create Sterling user'}
            onSubmit={e => {
              e.preventDefault(); setError('');
              if (draft.password !== draft.repeat) { setError('Passwords do not match.'); return; }
              if ((!draft.id || draft.password) && draft.password.length < 12) { setError('Use at least 12 characters for the password.'); return; }
              if (draft.id === query.data?.current_user_id &&
                  !window.confirm('Update your Sterling login? Existing app sessions will be signed out. Your broker session stays connected.')) return;
              if(!draft.id&&draft.role==='user'&&!draft.tier){setError('Select an account tier before creating the login.');return;}
              if(draft.tier==='basic'&&draft.access?.features.kite){setError('Sterling Basic cannot access Kite.');return;}
              if(draft.tier!=='pro_plus'&&draft.access&&Object.values(draft.access.configuration).some(x=>x.grants.length>0)){setError('Delegated configuration actions require explicit Pro+ approval.');return;}
              save.mutate(draft);
            }}
          >
            <label className="bac-label">Username
              <input className="bac-input" required minLength={3} maxLength={64}
                value={draft.username} autoComplete="username" autoFocus pattern="[A-Za-z0-9_.@\-]{3,64}" title="3–64 letters, numbers, dots, @, underscores or dashes"
                onChange={e => patch({ username: e.target.value })} />
            </label>

            <p className="bac-muted">{draft.role==='admin'?'Designated Sterling administrator':'One personal Sterling login. Tier does not grant broker execution, secret reveal, system administration or deployment.'}</p>
            {draft.role!=='admin'&&<label className="bac-label">Account type
              <select className="bac-input" value={draft.tier||''} required={!draft.id} disabled={busy}
                onChange={event=>{
                  const tier=event.target.value as AccountTier;
                  patch({tier,...(!draft.id?{access:tier==='basic'?basicAccess():newAccess()}: {})});
                }}>
                {!draft.tier&&<option value="">Not returned by server — choose explicitly</option>}
                <option value="basic">Sterling Basic · Radio / TV only</option>
                <option value="pro">Sterling Pro · Admin-approved workspace access</option>
                <option value="pro_plus">Sterling Pro+ · Eligible for explicit editing grants</option>
              </select>
              <small>Changing tier never automatically grants Kite, integration privileges or trading authority.</small>
            </label>}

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

            {!draft.id&&draft.access&&<InitialAccessFields value={draft.access} onChange={access=>patch({access})}
               canKite={draft.tier!=='basic'} canConfigure={draft.tier==='pro_plus'}/>}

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
