import { useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../../utils/api';

type Props = {
  accountId: string;
  initialUserId: string;
  onSaved: () => void;
};

/**
 * The assisted-login caller mounts this ONLY for the backend's explicit
 * credentials_rejected error code. Never renders on generic login failures.
 *
 * Credentials exist only in controlled, masked form fields; they are sent to
 * the existing owner-scoped encrypted vault, never placed in a URL, retained
 * in storage or included in a client error/notice.
 */
export function KiteRejectedCredentialsEditor({ accountId, initialUserId, onSaved }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [username, setUsername] = useState(initialUserId);
  const [password, setPassword] = useState('');
  const [repeatPassword, setRepeatPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const [error, setError] = useState('');

  const clearPasswords = () => {
    setPassword('');
    setRepeatPassword('');
  };
  const collapse = () => {
    clearPasswords();
    setError('');
    setExpanded(false);
  };
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving.current) return;
    setError('');
    const nextUserId = username.trim().toUpperCase();
    if (!/^[A-Z0-9]{1,64}$/.test(nextUserId)) {
      setError('Enter a valid Kite user ID using letters and numbers.');
      clearPasswords();
      return;
    }
    if (!password || password !== repeatPassword) {
      setError(!password ? 'Enter your new Kite password.' : 'Passwords do not match.');
      clearPasswords();
      return;
    }
    saving.current = true;
    setBusy(true);
    try {
      await api.put(
        `/api/v1/kite/accounts/${encodeURIComponent(accountId)}/login-credentials`,
        { username: nextUserId, password },
      );
      clearPasswords();
      setExpanded(false);
      onSaved();
    } catch (cause) {
      // Do not display a raw server error that could include a password.
      const status = (cause as Error & { status?: number }).status;
      setError(status === 403
        ? 'You do not have permission to update this broker account.'
        : status === 409
          ? 'This Kite user ID is linked to another account. Use the linked ID or add a separate Kite account.'
          : status === 422
            ? 'Kite login details were not accepted. Check the user ID and password.'
            : 'Could not save these login details. Check your connection and try again.');
      clearPasswords();
    } finally {
      saving.current = false;
      setBusy(false);
    }
  };

  return (
    <div className="kite-rejected-credentials" aria-label="Rejected Kite login recovery">
      {!expanded ? (
        <button type="button" className="account-primary kite-rejected-credentials__trigger" onClick={() => setExpanded(true)}>
          Update saved Kite login
        </button>
      ) : (
        <form className="kite-rejected-credentials__form" aria-label="Update rejected Kite login" onSubmit={event => void submit(event)} autoComplete="off">
          <strong>Update saved Kite login</strong>
          <p>Enter the correct Kite user ID and a new password. This only updates the encrypted copy saved in Sterling.</p>
          <label>
            Kite user ID
            <input aria-label="Recovery Kite user ID" type="text" value={username} onChange={event => setUsername(event.target.value)} autoComplete="off" autoCapitalize="characters" spellCheck={false} maxLength={64} required disabled={busy} />
          </label>
          <label>
            New Kite password
            <input aria-label="Recovery new Kite password" type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="new-password" maxLength={512} required disabled={busy} />
          </label>
          <label>
            Confirm new password
            <input aria-label="Recovery confirm Kite password" type="password" value={repeatPassword} onChange={event => setRepeatPassword(event.target.value)} autoComplete="new-password" maxLength={512} required disabled={busy} />
          </label>
          {error && <p role="alert">{error}</p>}
          <div className="kite-rejected-credentials__actions">
            <button type="submit" className="account-primary" disabled={busy}>{busy ? 'Saving…' : 'Save login details'}</button>
            <button type="button" className="account-secondary" disabled={busy} onClick={collapse}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}
