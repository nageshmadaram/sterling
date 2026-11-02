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
        <li>{me.bot_link ? <>Open <a href={me.bot_link} target="_blank" rel="noreferrer">@{me.bot_username}</a> in Telegram</> : 'Open the Sterling bot in Telegram (ask your administrator for the link)'} and tap <strong>Start</strong>.</li>
        <li>The bot replies with your chat ID. Send it to your administrator.</li>
        <li>Once they link it, your alerts arrive in that chat.</li>
      </ol>
    </>}
  </section>;
}
