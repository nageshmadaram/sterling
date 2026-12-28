import {useArcPageTitle} from '../../studio/arc/pageTitles';
import {useEditionStore} from '../../studio/editionStore';
import {StudioDisclosure} from '../../studio/StudioDisclosure';
import {StudioChartDialog as StudioSourceDialog} from '../../studio/arc/StudioChartDialog';
import {StudioOverflow} from '../../studio/StudioOverflow';
import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../utils/api';
import { Button, Segmented, Switch } from '../../sdl/components';
import './TodoPane.css';

/**
 * To-do: what is planned, running, done and left for later, organised by
 * topic, with a full history. People add items here; AI sessions add and move
 * items with scripts/sterling_todo.py (shown as "AI").
 */
export type TodoStatus = 'next' | 'in_progress' | 'done' | 'later';
export interface TodoItem {
  id: string; title: string; details: string; status: TodoStatus; topic: string;
  source: 'user' | 'ai'; position: number; created_ms: number; updated_ms: number;
  done_ms: number | null; archived: boolean;
}
export interface TodoEvent {
  id: number; item_id: string; ts_ms: number; actor: 'user' | 'ai';
  kind: 'created' | 'status' | 'edited' | 'archived' | 'restored'; title: string;
  changes: Record<string, unknown>;
}

export const STATUS_META: Record<TodoStatus, { label: string; section: string; hint: string }> = {
  in_progress: { label: 'In progress', section: 'In progress', hint: 'Being worked on now' },
  next: { label: 'Next', section: 'Next', hint: 'Planned, not started' },
  later: { label: 'Later', section: 'Later', hint: 'Follow-ups and open items' },
  done: { label: 'Done', section: 'Done', hint: 'Finished' },
};
const ORDER: TodoStatus[] = ['in_progress', 'next', 'later', 'done'];
const NO_TOPIC = 'General';
const OVERRIDDEN_RULES_TOPIC = 'Overridden Rules';
const KEY = ['todo'];
const HISTORY_KEY = ['todo', 'history'];
const PREFS = 'sterling.todo.view.v1';

function relative(ms: number | null | undefined, now = Date.now()): string {
  if (!ms) return '';
  const s = Math.round((now - ms) / 1000);
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  if (s < 7 * 86400) return `${Math.round(s / 86400)}d ago`;
  return new Date(ms).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}
const exact = (ms: number) => new Date(ms).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

function readPrefs(): { group: 'topic' | 'status'; showDone: boolean } {
  try {
    const raw = JSON.parse(localStorage.getItem(PREFS) || '{}');
    return { group: raw.group === 'status' ? 'status' : 'topic', showDone: raw.showDone !== false };
  } catch { return { group: 'topic', showDone: true }; }
}

function useTodo() {
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: [...KEY, 'items'],
    queryFn: () => api.get<{ items: TodoItem[]; topics: string[] }>('/api/v1/todo?include_archived=true'),
    // AI sessions add items from the terminal; show them without a reload.
    refetchInterval: 15_000,
  });
  const invalidate = () => qc.invalidateQueries({ queryKey: KEY });
  const create = useMutation({
    mutationFn: (body: { title: string; details?: string; status: TodoStatus; topic: string }) => api.post<TodoItem>('/api/v1/todo', body),
    onSuccess: invalidate,
  });
  const patch = useMutation({
    mutationFn: ({ id, ...body }: { id: string } & Partial<Pick<TodoItem, 'title' | 'details' | 'status' | 'topic' | 'archived'>>) =>
      api.patch<TodoItem>(`/api/v1/todo/${encodeURIComponent(id)}`, body),
    // Optimistic: the row moves at once; the server answer settles it.
    onMutate: async ({ id, ...body }) => {
      await qc.cancelQueries({ queryKey: [...KEY, 'items'] });
      const before = qc.getQueryData<{ items: TodoItem[]; topics: string[] }>([...KEY, 'items']);
      if (before) qc.setQueryData([...KEY, 'items'], { ...before, items: before.items.map(i => (i.id === id ? { ...i, ...body } : i)) });
      return { before };
    },
    onError: (_e, _v, ctx) => { if (ctx?.before) qc.setQueryData([...KEY, 'items'], ctx.before); },
    onSettled: invalidate,
  });
  return { list, create, patch };
}

export function TodoPane() {
  const [tab, setTab] = useState<'plan' | 'overridden' | 'history'>('plan');
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  useArcPageTitle('todo',tab==='history'?'To-do · History':tab==='overridden'?'Rule exceptions':'To-do');
  const { list } = useTodo();
  const items = list.data?.items ?? [];
  const active = items.filter(i => !i.archived);
  const deferredRules = active.filter(i => i.topic === OVERRIDDEN_RULES_TOPIC).length;
  const counts = ORDER.map(s => [s, active.filter(i => i.status === s).length] as const).filter(([, n]) => n);
  return (
    <section className="td-page" aria-label="To-do">
      <header className="td-head">
        <div>
          <h2>To-do</h2>
          <p>{counts.length ? counts.map(([s, n]) => `${n} ${STATUS_META[s].label.toLowerCase()}`).join(' · ') : 'Nothing planned yet'}</p>
        </div>
        <Segmented label="To-do view" value={tab} onChange={setTab}
          options={[{ value: 'plan', label: 'Plan' }, { value: 'overridden', label: `${studio?'Rule exceptions':'Overridden Rules'} (${deferredRules})` }, { value: 'history', label: 'History' }]} />
      </header>
      {tab === 'plan' ? <PlanView /> : tab === 'overridden' ? <OverriddenRulesView /> : <HistoryView items={items} />}
    </section>
  );
}

/**
 * This is the real per-user To-do store, not a second task database. The topic
 * tracks requested development exceptions and restoration work; a row never
 * authorizes a broker or deployment control override.
 */
function OverriddenRulesView() {
  const { list, create, patch } = useTodo();
  const items = (list.data?.items ?? []).filter(
    item => item.topic === OVERRIDDEN_RULES_TOPIC && !item.archived
  );
  return (
    <section className="td-plan" aria-label="Overridden Rules">
      <StudioDisclosure currentContents label="About exceptions"><p className="td-state">
        Development exception and remediation register. Entries describe requested
        deferrals, their risks, owners, and the checks required before production.
        Adding or completing an item never changes runtime gates, broker permissions,
        SAFE_MODE, HALT, or release authorization.
      </p></StudioDisclosure>
      <AddBar topics={list.data?.topics ?? []} defaultTopic={OVERRIDDEN_RULES_TOPIC}
        busy={create.isPending} error={create.error ? (create.error as Error).message : ''}
        onAdd={body => create.mutateAsync({ ...body, topic: OVERRIDDEN_RULES_TOPIC })} />
      {list.isLoading && <p className="td-state" role="status">Loading exceptions…</p>}
      {list.isError && <p className="td-state" role="alert">Cannot load the exception register.</p>}
      {list.isSuccess && !items.length && (
        <p className="td-state">
          No exceptions recorded in your To-do database. Run the reviewed
          seed_overridden_rules_todos.py script, or add an item here.
        </p>
      )}
      {items.length > 0 && (
        <ul className="td-list">
          {items.map(item => (
            <Row key={item.id} item={item} topics={list.data?.topics ?? []}
              onChange={changes => patch.mutate({ id: item.id, ...changes })} />
          ))}
        </ul>
      )}
      {patch.isError && (
        <p className="td-state" role="alert">
          Could not save the change: {(patch.error as Error).message}
        </p>
      )}
    </section>
  );
}

function PlanView() {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const { list, create, patch } = useTodo();
  const [prefs, setPrefs] = useState(readPrefs);
  const [query, setQuery] = useState('');
  const [topic, setTopic] = useState('all');
  const [archived, setArchived] = useState(false);
  useEffect(() => { try { localStorage.setItem(PREFS, JSON.stringify(prefs)); } catch { /* per-device convenience only */ } }, [prefs]);

  const items = list.data?.items ?? [];
  const topics = list.data?.topics ?? [];
  const words = query.trim().toLowerCase();
  const shown = items.filter(i => i.archived === archived
    && (topic === 'all' || (i.topic || NO_TOPIC) === topic)
    && (prefs.showDone || archived || i.status !== 'done')
    && (!words || `${i.title} ${i.details} ${i.topic}`.toLowerCase().includes(words)));
  const archivedCount = items.filter(i => i.archived).length;

  const groups = useMemo(() => {
    if (prefs.group === 'status') {
      return ORDER.map(status => ({ key: status, title: STATUS_META[status].section, hint: STATUS_META[status].hint,
        sections: [{ status, items: shown.filter(i => i.status === status) }] })).filter(g => g.sections[0].items.length);
    }
    const names = [...new Set(shown.map(i => i.topic || NO_TOPIC))]
      .sort((a, b) => (a === NO_TOPIC ? 1 : b === NO_TOPIC ? -1 : a.localeCompare(b)));
    return names.map(name => ({ key: name, title: name, hint: '',
      sections: ORDER.map(status => ({ status, items: shown.filter(i => (i.topic || NO_TOPIC) === name && i.status === status) }))
        .filter(s => s.items.length) }));
  }, [shown, prefs.group]);

  return (
    <div className="td-plan">
      <AddBar topics={topics} defaultTopic={topic === 'all' || topic === NO_TOPIC ? '' : topic}
        busy={create.isPending} error={create.error ? (create.error as Error).message : ''}
        onAdd={body => create.mutateAsync(body)} />
      <div className="td-tools" role="toolbar" aria-label="Filter to-do">
        <input type="search" className="td-input td-search" aria-label="Search to-do" placeholder="Search"
          value={query} onChange={e => setQuery(e.target.value)} />
        <select className="td-input" aria-label="Filter by topic" value={topic} onChange={e => setTopic(e.target.value)}>
          <option value="all">All topics</option>
          {topics.map(t => <option key={t} value={t}>{t}</option>)}
          {items.some(i => !i.topic) && <option value={NO_TOPIC}>{NO_TOPIC}</option>}
        </select>
        <div className="su-todo-filters" style={studio?undefined:{display:'contents'}}><StudioDisclosure currentContents label="Filters">
        <Segmented label="Group by" value={prefs.group} onChange={group => setPrefs(p => ({ ...p, group }))}
          options={[{ value: 'topic', label: 'By topic' }, { value: 'status', label: 'By status' }]} />
        <label className="td-toggle"><Switch checked={prefs.showDone} label="Show done" onChange={showDone => setPrefs(p => ({ ...p, showDone }))} />Show done</label>
        {(archivedCount > 0 || archived) && <button type="button" className="td-link" aria-pressed={archived} onClick={() => setArchived(a => !a)}>
          {archived ? 'Back to the list' : `Archived (${archivedCount})`}</button>}
        </StudioDisclosure></div>
      </div>

      {list.isLoading && <p className="td-state" role="status">Loading…</p>}
      {list.isError && <div className="td-state" role="alert"><p>The to-do list could not load.</p>
        <Button variant="secondary" size="compact" onClick={() => void list.refetch()}>Retry</Button></div>}
      {list.isSuccess && !groups.length && <p className="td-state">{studio?(items.length?'No matching tasks.':'No tasks yet.'):(items.length ? 'Nothing matches these filters.' : 'Add the first item above. AI sessions can add items too.')}</p>}

      {groups.map(group => (
        <section key={group.key} className="td-group" aria-label={group.title}>
          <h3>{group.title}{group.hint && <small>{group.hint}</small>}</h3>
          {group.sections.map(section => (
            <div key={section.status} className="td-section">
              {prefs.group === 'topic' && <h4 data-status={section.status}>{STATUS_META[section.status].section}<span>{section.items.length}</span></h4>}
              <ul className="td-list">
                {section.items.map(item => <Row key={item.id} item={item} topics={topics}
                  onChange={changes => patch.mutate({ id: item.id, ...changes })} />)}
              </ul>
            </div>
          ))}
        </section>
      ))}
      {patch.isError && <p className="td-state" role="alert">That change did not save: {(patch.error as Error).message}</p>}
    </div>
  );
}

function AddBar({ topics, defaultTopic, busy, error, onAdd }: { topics: string[]; defaultTopic: string; busy: boolean; error: string;
  onAdd: (body: { title: string; details?: string; status: TodoStatus; topic: string }) => Promise<unknown> }) {
  const [title, setTitle] = useState('');
  const [details, setDetails] = useState('');
  const [topic, setTopic] = useState(defaultTopic);
  const [status, setStatus] = useState<TodoStatus>('next');
  const [more, setMore] = useState(false);
  const titleRef = useRef<HTMLInputElement>(null);
  useEffect(() => setTopic(defaultTopic), [defaultTopic]);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!title.trim() || busy) return;
    try {
      await onAdd({ title: title.trim(), details: details.trim() || undefined, status, topic: topic.trim() });
      setTitle(''); setDetails(''); titleRef.current?.focus();
    } catch { /* error is shown below */ }
  };
  return (
    <StudioDisclosure currentContents label="Add a to-do"><form className="td-add" onSubmit={submit} aria-label="Add a to-do">
      <div className="td-add__row">
        <input ref={titleRef} className="td-input td-add__title" aria-label="New to-do" placeholder="Add a to-do…" maxLength={200}
          value={title} onChange={e => setTitle(e.target.value)} />
        <input className="td-input td-add__topic" aria-label="Topic for new to-do" placeholder="Topic" list="td-topics" maxLength={60}
          value={topic} onChange={e => setTopic(e.target.value)} />
        <datalist id="td-topics">{topics.map(t => <option key={t} value={t} />)}</datalist>
        <select className="td-input" aria-label="Status for new to-do" value={status} onChange={e => setStatus(e.target.value as TodoStatus)}>
          {ORDER.map(s => <option key={s} value={s}>{STATUS_META[s].label}</option>)}
        </select>
        <Button type="submit" variant="primary" size="compact" disabled={!title.trim()} loading={busy}>Add</Button>
      </div>
      {more
        ? <textarea className="td-input td-add__details" aria-label="Details" placeholder="Details (optional)" maxLength={4000} rows={3}
            value={details} onChange={e => setDetails(e.target.value)} />
        : <button type="button" className="td-link" onClick={() => setMore(true)}>Add details</button>}
      {error && <p className="td-error" role="alert">{error}</p>}
    </form></StudioDisclosure>
  );
}

function Row({ item, topics, onChange }: { item: TodoItem; topics: string[];
  onChange: (changes: Partial<Pick<TodoItem, 'title' | 'details' | 'status' | 'topic' | 'archived'>>) => void }) {
  const studio=useEditionStore(s=>s.pref.edition==='studio');
  const rowRef=useRef<HTMLLIElement>(null);
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState({ title: item.title, details: item.details, topic: item.topic });
  useEffect(() => { if (!editing) setDraft({ title: item.title, details: item.details, topic: item.topic }); }, [item, editing]);
  const closeEditor=()=>{setEditing(false);if(studio)requestAnimationFrame(()=>rowRef.current?.querySelector<HTMLElement>('.su-overflow>summary')?.focus());};
  const done = item.status === 'done';
  const save = () => {
    const changes: Partial<TodoItem> = {};
    if (draft.title.trim() && draft.title.trim() !== item.title) changes.title = draft.title.trim();
    if (draft.details.trim() !== item.details) changes.details = draft.details.trim();
    if (draft.topic.trim() !== item.topic) changes.topic = draft.topic.trim();
    if (Object.keys(changes).length) onChange(changes);
    closeEditor();
  };
  const keys = (e: KeyboardEvent) => { if (e.key === 'Escape') closeEditor(); if (e.key === 'Enter' && !e.shiftKey && (e.target as HTMLElement).tagName === 'INPUT') { e.preventDefault(); save(); } };
  const when = done ? `Done ${relative(item.done_ms)}` : item.updated_ms - item.created_ms > 1000 ? `Updated ${relative(item.updated_ms)}` : `Added ${relative(item.created_ms)}`;
  return (
    <li ref={rowRef} className="td-item" data-status={item.status} data-archived={item.archived || undefined}>
      <button type="button" className="td-check" role="checkbox" aria-checked={done} disabled={item.archived}
        aria-label={done ? `Reopen ${item.title}` : `Mark ${item.title} done`}
        onClick={() => onChange({ status: done ? 'next' : 'done' })} />
      <div className="td-item__body">
        {editing ? (
          <StudioSourceDialog title="Edit task" inlineInCurrent onClose={closeEditor} style={{}} backdropStyle={{position:'fixed',inset:0,display:'flex',justifyContent:'center'}} className="su-todo-editor">
          {studio&&<header className="su-todo-editor-heading"><h2>Edit task</h2><button type="button" aria-label="Close task editor" onClick={closeEditor}>×</button></header>}
          <div className="td-edit" onKeyDown={keys}>
            <label className="su-todo-field" style={studio?undefined:{display:'contents'}}>{studio&&<span>Title</span>}<input className="td-input" aria-label="Title" autoFocus={!studio} maxLength={200} value={draft.title} onChange={e => setDraft(d => ({ ...d, title: e.target.value }))} /></label>
            <label className="su-todo-field" style={studio?undefined:{display:'contents'}}>{studio&&<span>Details</span>}<textarea className="td-input" aria-label="Details" rows={3} maxLength={4000} value={draft.details} onChange={e => setDraft(d => ({ ...d, details: e.target.value }))} /></label>
            <label className="su-todo-field" style={studio?undefined:{display:'contents'}}>{studio&&<span>Topic</span>}<input className="td-input" aria-label="Topic" list={`td-topics-${item.id}`} maxLength={60} value={draft.topic} onChange={e => setDraft(d => ({ ...d, topic: e.target.value }))} /></label>
            <datalist id={`td-topics-${item.id}`}>{topics.map(t => <option key={t} value={t} />)}</datalist>
            <div className="td-edit__actions">
              <Button variant="primary" size="compact" onClick={save} disabled={!draft.title.trim()}>Save</Button>
              <Button variant="tertiary" size="compact" onClick={closeEditor}>Cancel</Button>
            </div>
          </div></StudioSourceDialog>
        ) : (
          <>
            <button type="button" className="td-item__title" aria-expanded={item.details ? open : undefined}
              onClick={() => (item.details ? setOpen(o => !o) : setEditing(true))}>{item.title}</button>
            {item.details && open && <p className="td-item__details">{item.details}</p>}
            <div className="td-item__meta">
              <span className={`td-badge td-badge--${item.source}`}>{item.source === 'ai' ? 'AI' : 'You'}</span>
              <time dateTime={new Date(item.done_ms ?? item.updated_ms).toISOString()} title={exact(item.done_ms ?? item.updated_ms)}>{when}</time>
              {item.details && !open && <span className="td-more" aria-hidden="true">· details</span>}
            </div>
          </>
        )}
      </div>
      {!editing && (
        <div className="td-item__actions">
          {!item.archived && <select className="td-input td-status" aria-label={`Status of ${item.title}`} value={item.status}
            onChange={e => onChange({ status: e.target.value as TodoStatus })}>
            {ORDER.map(s => <option key={s} value={s}>{STATUS_META[s].label}</option>)}
          </select>}
          {studio?<StudioOverflow compact label={`Actions for ${item.title}`}>
            {!item.archived&&<button type="button" className="td-link" onClick={()=>setEditing(true)}>Edit</button>}
            <button type="button" className="td-link" onClick={()=>onChange({archived:!item.archived})}>{item.archived?'Restore':'Archive'}</button>
          </StudioOverflow>:<>
            {!item.archived && <button type="button" className="td-link" onClick={() => setEditing(true)}>Edit</button>}
            <button type="button" className="td-link" onClick={() => onChange({ archived: !item.archived })}>{item.archived ? 'Restore' : 'Archive'}</button>
          </>}
        </div>
      )}
    </li>
  );
}

function describe(e: TodoEvent): string {
  const c = e.changes as Record<string, { from?: string; to?: string } | string>;
  const status = (v: unknown) => STATUS_META[v as TodoStatus]?.label ?? String(v);
  switch (e.kind) {
    case 'created': return `Added to ${status((c.status as string) ?? 'next')}${c.topic ? ` in ${c.topic}` : ''}`;
    case 'status': { const s = c.status as { from: string; to: string }; return `Moved from ${status(s.from)} to ${status(s.to)}`; }
    case 'edited': return `Edited ${Object.keys(c).map(k => (k === 'status' ? `status (${status((c.status as { to: string }).to)})` : k)).join(', ')}`;
    case 'archived': return 'Archived';
    case 'restored': return 'Restored';
  }
}

function HistoryView({ items }: { items: TodoItem[] }) {
  const history = useInfiniteQuery({
    queryKey: HISTORY_KEY,
    queryFn: ({ pageParam }) => api.get<{ events: TodoEvent[] }>(`/api/v1/todo/history?limit=100${pageParam ? `&before_id=${pageParam}` : ''}`),
    initialPageParam: 0,
    getNextPageParam: last => (last.events.length === 100 ? last.events[last.events.length - 1].id : undefined),
    refetchInterval: 15_000,
  });
  const events = history.data?.pages.flatMap(p => p.events) ?? [];
  const titles = new Map(items.map(i => [i.id, i.title]));
  const days: { day: string; events: TodoEvent[] }[] = [];
  for (const e of events) {
    const day = new Date(e.ts_ms).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' });
    if (days[days.length - 1]?.day !== day) days.push({ day, events: [] });
    days[days.length - 1].events.push(e);
  }
  if (history.isLoading) return <p className="td-state" role="status">Loading history…</p>;
  if (history.isError) return <div className="td-state" role="alert"><p>History could not load.</p>
    <Button variant="secondary" size="compact" onClick={() => void history.refetch()}>Retry</Button></div>;
  if (!events.length) return <p className="td-state">Every change to the list will appear here.</p>;
  return (
    <div className="td-history">
      {days.map(d => (
        <section key={d.day} aria-label={d.day}>
          <h3>{d.day}</h3>
          <ol className="td-timeline">
            {d.events.map(e => (
              <li key={e.id} data-kind={e.kind}>
                <time dateTime={new Date(e.ts_ms).toISOString()} title={exact(e.ts_ms)}>
                  {new Date(e.ts_ms).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })}</time>
                <span className={`td-badge td-badge--${e.actor}`}>{e.actor === 'ai' ? 'AI' : 'You'}</span>
                <span className="td-event"><strong>{titles.get(e.item_id) ?? e.title}</strong> {describe(e)}</span>
              </li>
            ))}
          </ol>
        </section>
      ))}
      {history.hasNextPage && <Button variant="secondary" size="compact" loading={history.isFetchingNextPage}
        onClick={() => void history.fetchNextPage()}>Show older changes</Button>}
    </div>
  );
}
