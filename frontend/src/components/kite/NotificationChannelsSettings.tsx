import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { openSettingsSection } from './config/registry';

type Severity = 'INFO' | 'WARNING' | 'CRITICAL';

export interface ChannelStatus {
  id: string;
  kind: 'in_app' | 'telegram' | 'web_push' | 'apprise';
  label: string;
  source: 'builtin' | 'env' | 'settings';
  enabled: boolean;
  min_severity: Severity;
  categories: string[];
  available: boolean;
  status: string;
  masked_url: string;
  removable: boolean;
  critical_capable: boolean;
  last_success_ms: number;
  last_failure_ms: number;
  last_error: string;
}

interface ChannelsResponse {
  channels: ChannelStatus[];
  administrator: boolean;
  apprise_installed: boolean;
  escalate_after_s: number;
  critical_ready: boolean;
}

const PATH = '/api/v1/auth/notifications/channels';
const KEY = ['notification-channels'];
const SEVERITIES: Severity[] = ['INFO', 'WARNING', 'CRITICAL'];

const EXAMPLES: { label: string; url: string }[] = [
  { label: 'ntfy (phone app)', url: 'ntfy://ntfy.sh/your-private-topic' },
  { label: 'Email', url: 'mailtos://user:app-password@gmail.com?to=you@example.com' },
  { label: 'Discord', url: 'discord://webhook_id/webhook_token' },
  { label: 'Slack', url: 'slack://TokenA/TokenB/TokenC/#alerts' },
  { label: 'Pushover', url: 'pover://user_key@app_token' },
  { label: 'Gotify', url: 'gotifys://gotify.example.com/app_token' },
];

function ago(ms: number): string {
  if (!ms) return 'never';
  const minutes = Math.max(0, Math.round((Date.now() - ms) / 60000));
  if (minutes < 1) return 'just now';
  if (minutes < 120) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  return hours < 48 ? `${hours} h ago` : `${Math.round(hours / 24)} days ago`;
}

function ChannelRow({ channel, busy, onSave, onTest, onRemove, result }: {
  channel: ChannelStatus; busy: boolean; result?: string;
  onSave: (patch: Partial<ChannelStatus>) => void; onTest: () => void; onRemove: () => void;
}) {
  const fromEnv = channel.source === 'env';
  return (
    <li aria-label={`${channel.label} channel`} style={{ listStyle: 'none', padding: '10px 0', borderBottom: '1px solid var(--k-border)' }}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
        <strong>{channel.label}</strong>
        {channel.masked_url && <code style={{ fontSize: 11 }}>{channel.masked_url}</code>}
        <span style={{ fontSize: 12, color: channel.available ? 'var(--k-green)' : 'var(--k-amber)' }}>
          {channel.available ? 'Ready' : 'Not ready'} · {channel.status}
        </span>
      </div>
      <p className="appearance-help" style={{ margin: '4px 0' }}>
        Last delivered: {ago(channel.last_success_ms)}
        {channel.last_error ? ` · Last problem: ${channel.last_error}` : ''}
        {fromEnv ? ' · Set by STERLING_NOTIFY_URLS on the server' : ''}
      </p>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <label><input type="checkbox" checked={channel.enabled} disabled={busy || fromEnv}
          onChange={(event) => onSave({ enabled: event.target.checked })} /> Enabled</label>
        <label>Send
          {' '}<select aria-label={`Minimum severity for ${channel.label}`} value={channel.min_severity} disabled={busy || fromEnv}
            onChange={(event) => onSave({ min_severity: event.target.value as Severity })}>
            {SEVERITIES.map((s) => <option key={s} value={s}>{s === 'INFO' ? 'everything' : s === 'WARNING' ? 'warnings & critical' : 'critical only'}</option>)}
          </select>
        </label>
        <button type="button" disabled={busy} onClick={onTest}>Send test notification</button>
        {channel.removable && <button type="button" disabled={busy} onClick={onRemove}>Remove</button>}
        {channel.kind === 'web_push' && <button type="button" onClick={() => openSettingsSection('push')}>Devices…</button>}
        {channel.kind === 'telegram' && <button type="button" onClick={() => openSettingsSection('notifications')}>Telegram setup…</button>}
      </div>
      {result && <p role="status" style={{ margin: '4px 0 0', fontSize: 12 }}>{result}</p>}
      {channel.kind === 'in_app' && <p className="appearance-help" style={{ margin: '4px 0 0' }}>CRITICAL alerts always appear here, even if this is switched off.</p>}
    </li>
  );
}

export function NotificationChannelsSettings() {
  const q = useQuery({ queryKey: KEY, queryFn: () => api.get<ChannelsResponse>(PATH) });
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [results, setResults] = useState<Record<string, string>>({});
  const [url, setUrl] = useState('');
  const [label, setLabel] = useState('');
  const [minSeverity, setMinSeverity] = useState<Severity>('WARNING');

  const perform = async (fn: () => Promise<void>) => {
    setBusy(true);
    setMessage('');
    try {
      await fn();
      await qc.invalidateQueries({ queryKey: KEY });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'That did not work. Try again.');
    } finally {
      setBusy(false);
    }
  };

  const save = (channel: ChannelStatus, patch: Partial<ChannelStatus>) => void perform(async () => {
    const next = { ...channel, ...patch };
    await api.put(`${PATH}/${encodeURIComponent(channel.id)}`, {
      enabled: next.enabled, min_severity: next.min_severity, categories: next.categories,
    });
    setMessage('Saved.');
  });
  const test = (channel: ChannelStatus) => void perform(async () => {
    const result = await api.post<{ delivered: boolean; detail: string }>(`${PATH}/${encodeURIComponent(channel.id)}/test`, {});
    setResults((previous) => ({ ...previous, [channel.id]: result.delivered ? 'Test delivered. Check that it arrived.' : `Not delivered: ${result.detail}` }));
  });
  const remove = (channel: ChannelStatus) => void perform(async () => {
    await api.delete(`${PATH}/${encodeURIComponent(channel.id)}`);
    setMessage('Channel removed.');
  });
  const add = () => void perform(async () => {
    await api.post(PATH, { url: url.trim(), label: label.trim(), min_severity: minSeverity, categories: [] });
    setUrl('');
    setLabel('');
    setMessage('Channel added. Press “Send test notification” to verify it.');
  });

  const data = q.data;
  return (
    <section className="appearance-settings" aria-label="Alert channels">
      <h2>Alert channels</h2>
      <p>
        Every Sterling alert — kill switch, daily-loss halt, broker login, unknown order state, storage failure and trade
        updates — goes to every channel below that accepts its severity. A CRITICAL alert is retried on every channel until
        one delivers it, and stays in the red banner until you acknowledge it.
      </p>
      {q.isLoading && <p>Loading channels…</p>}
      {q.isError && <p role="alert">Channels could not be loaded.</p>}
      {data && (
        <>
          <p role="status" style={{ fontWeight: 650, color: data.critical_ready ? 'var(--k-green)' : 'var(--k-red-strong)' }}>
            {data.critical_ready
              ? 'At least one channel has delivered and can reach you with CRITICAL alerts.'
              : 'No channel has proved it can reach you outside this screen. Set one up and send a test.'}
            {' '}Undelivered CRITICAL alerts escalate after {Math.round(data.escalate_after_s / 60)} min.
          </p>
          <ul style={{ padding: 0, margin: 0 }}>
            {data.channels.map((channel) => (
              <ChannelRow key={channel.id} channel={channel} busy={busy} result={results[channel.id]}
                onSave={(patch) => save(channel, patch)} onTest={() => test(channel)} onRemove={() => remove(channel)} />
            ))}
          </ul>
          <h3>Add a channel</h3>
          {!data.apprise_installed && <p role="alert">The Apprise library is not installed on the server, so URL channels cannot send yet.</p>}
          {data.administrator ? (
            <form onSubmit={(event) => { event.preventDefault(); add(); }} aria-label="Add notification channel"
              style={{ display: 'grid', gap: 8, maxWidth: 560 }}>
              <label>Notification URL
                <input type="password" autoComplete="off" spellCheck={false} value={url} required
                  placeholder="ntfy://ntfy.sh/your-private-topic" onChange={(event) => setUrl(event.target.value)}
                  style={{ display: 'block', width: '100%' }} />
              </label>
              <label>Name (optional)
                <input value={label} maxLength={80} placeholder="My phone" onChange={(event) => setLabel(event.target.value)}
                  style={{ display: 'block', width: '100%' }} />
              </label>
              <label>Send
                {' '}<select aria-label="Minimum severity for the new channel" value={minSeverity} onChange={(event) => setMinSeverity(event.target.value as Severity)}>
                  {SEVERITIES.map((s) => <option key={s} value={s}>{s === 'INFO' ? 'everything' : s === 'WARNING' ? 'warnings & critical' : 'critical only'}</option>)}
                </select>
              </label>
              <button type="submit" disabled={busy || url.trim().length < 4}>Add channel</button>
              <p className="appearance-help" style={{ margin: 0 }}>
                Any service supported by Apprise works: email, Slack, Discord, Teams, ntfy, Gotify, Pushover, Signal,
                Matrix, Telegram, SMS and 100+ more. The URL is stored encrypted and only shown masked. Examples:
              </p>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12 }}>
                {EXAMPLES.map((example) => <li key={example.label}>{example.label}: <code>{example.url}</code></li>)}
              </ul>
            </form>
          ) : (
            <p className="appearance-help">Only the administrator can add URL channels. Telegram and push devices are set in their own sections.</p>
          )}
        </>
      )}
      {message && <p role="status">{message}</p>}
    </section>
  );
}
