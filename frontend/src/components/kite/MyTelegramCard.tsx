import { useQuery } from '@tanstack/react-query';
import { api } from '../../utils/api';

type OwnChat = { linked: boolean; chat_id_masked: string; reachable: boolean; paused: boolean; bot_username: string; bot_link: string };

/** Read-only: the administrator decides which Telegram chat receives this user's alerts. */
export function MyTelegramCard() {
  const query = useQuery({ queryKey: ['telegram-me'], queryFn: () => api.get<OwnChat>('/api/v1/kite/telegram/me'), retry: false });
  const me = query.data;
  return <section className="bac-card" aria-label="Telegram alerts" style={{ padding: 16, marginBottom: 16 }}>
    <h3 style={{ marginTop: 0 }}>Telegram alerts</h3>
    {query.isLoading && <p role="status">Loading…</p>}
    {query.isError && <p role="alert">{query.error.message}</p>}
    {me?.linked && <>
      <p>Your trade alerts go to Telegram chat <strong>{me.chat_id_masked}</strong>
        {me.paused ? ', but they are paused.' : me.reachable ? '.' : ', but Telegram has not delivered to it yet.'}</p>
      {!me.paused && !me.reachable && me.bot_link && <p>Open <a href={me.bot_link} target="_blank" rel="noreferrer">@{me.bot_username}</a> and tap Start, then ask your administrator to send a test.</p>}
      <p style={{ color: 'var(--k-dim)', fontSize: 12 }}>Managed by your administrator. Ask them to change the chat, pause or stop these alerts.</p>
    </>}
    {me && !me.linked && <>
      <p>Telegram alerts are not set up for you.</p>
      <ol style={{ paddingLeft: 18, lineHeight: 1.6 }}>
        <li>Request a Sterling-user bot invitation from your administrator. The admin bot is not your trading or authentication bot.</li>
        <li>Open the separate user bot and press <strong>Start</strong>. Share your Telegram ID with your administrator for approval.</li>
        <li>After approval and identity verification, only the permissions granted to your Sterling account will become available.</li>
      </ol>
      <p>Authenticator setup QR codes, secret keys and recovery codes are never delivered in Telegram messages. Access them only after signing in to Sterling.</p>
    </>}
  </section>;
}
