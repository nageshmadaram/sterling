import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {useEditionStore} from '../../../studio/editionStore';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { TodoPane, type TodoItem } from '../TodoPane';
import { NAV_OPTIONS, normalizeExperienceOptions, orderedNavigation } from '../../../store/useExperienceOptions';

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), patch: vi.fn() }));
vi.mock('../../../utils/api', () => ({ api }));

const item = (over: Partial<TodoItem>): TodoItem => ({
  id: 'a', title: 'Draw icons', details: '', status: 'next', topic: 'Licence-free art', source: 'ai', position: 1,
  created_ms: Date.now() - 60_000, updated_ms: Date.now() - 60_000, done_ms: null, archived: false, ...over,
});
let items: TodoItem[];
function show() {
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><TodoPane /></QueryClientProvider>);
}
beforeEach(() => {
  localStorage.clear();
  items = [item({}), item({ id: 'b', title: 'Remove Font Awesome', status: 'done', done_ms: Date.now() }),
    item({ id: 'c', title: 'Chart engine', status: 'later', source: 'user' }), item({ id: 'd', title: 'Buy milk', topic: '', status: 'in_progress', source: 'user' })];
  api.get.mockImplementation(async (path: string) => path.includes('history')
    ? { events: [{ id: 2, item_id: 'b', ts_ms: Date.now(), actor: 'ai', kind: 'status', title: 'Remove Font Awesome', changes: { status: { from: 'in_progress', to: 'done' } } },
      { id: 1, item_id: 'a', ts_ms: Date.now() - 5000, actor: 'user', kind: 'created', title: 'Draw icons', changes: { status: 'next', topic: 'Licence-free art' } }] }
    : { items, topics: ['Licence-free art'] });
  api.post.mockImplementation(async (_p: string, body: Partial<TodoItem>) => { const created = item({ id: 'n', source: 'user', ...body }); items = [...items, created]; return created; });
  api.patch.mockImplementation(async (path: string, body: Partial<TodoItem>) => { const id = path.split('/').pop(); items = items.map(i => (i.id === id ? { ...i, ...body } : i)); return items.find(i => i.id === id); });
});
afterEach(() => { cleanup(); useEditionStore.getState().clear(); vi.clearAllMocks(); });

describe('To-do pane', () => {
  it('groups by topic, then by status in working order, and marks who added each item', async () => {
    show();
    const art = await screen.findByRole('region', { name: 'Licence-free art' });
    const headings = within(art).getAllByRole('heading', { level: 4 }).map(h => h.textContent);
    expect(headings).toEqual(['Next1', 'Later1', 'Done1']);
    expect(screen.getByRole('region', { name: 'General' })).toHaveTextContent('Buy milk');
    expect(within(art).getAllByText('AI').length).toBe(2);
    expect(screen.getByText(/1 in progress · 1 next · 1 later · 1 done/)).toBeInTheDocument();
  });

  it('adds an item with topic and status', async () => {
    show();
    await screen.findByText('Draw icons');
    fireEvent.change(screen.getByRole('textbox', { name: 'New to-do' }), { target: { value: 'Seed release plan' } });
    fireEvent.change(screen.getByRole('combobox', { name: 'Topic for new to-do' }), { target: { value: 'Release' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/api/v1/todo', { title: 'Seed release plan', details: undefined, status: 'next', topic: 'Release' }));
  });

  it('marks done and archives, and archived items can be restored', async () => {
    show();
    fireEvent.click(await screen.findByRole('checkbox', { name: 'Mark Draw icons done' }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('/api/v1/todo/a', { status: 'done' }));
    fireEvent.click(within(screen.getByText('Chart engine').closest('li')!).getByRole('button', { name: 'Archive' }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('/api/v1/todo/c', { archived: true }));
    fireEvent.click(await screen.findByRole('button', { name: 'Archived (1)' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Restore' }));
    await waitFor(() => expect(api.patch).toHaveBeenCalledWith('/api/v1/todo/c', { archived: false }));
  });

  it('groups by status and can hide done items', async () => {
    show();
    await screen.findByText('Draw icons');
    fireEvent.click(screen.getByRole('radio', { name: 'By status' }));
    expect(screen.getAllByRole('heading', { level: 3 }).map(h => h.childNodes[0].textContent)).toEqual(['In progress', 'Next', 'Later', 'Done']);
    fireEvent.click(screen.getByRole('switch', { name: 'Show done' }));
    expect(screen.queryByText('Remove Font Awesome')).toBeNull();
  });

  it('shows history as plain sentences grouped by day', async () => {
    show();
    await screen.findByText('Draw icons');
    fireEvent.click(screen.getByRole('radio', { name: 'History' }));
    expect(await screen.findByText('Moved from In progress to Done')).toBeInTheDocument();
    expect(screen.getByText('Added to Next in Licence-free art')).toBeInTheDocument();
  });
});

describe('To-do navigation', () => {
  it('sits right after Release notes and cannot be hidden', () => {
    expect(NAV_OPTIONS.map(([id]) => id)).toContain('todo');
    const options = normalizeExperienceOptions({ navOrder: ['todo', 'dashboard'], navHidden: ['todo'] });
    expect(options.navHidden).not.toContain('todo');
    const order = orderedNavigation(NAV_OPTIONS.map(([id]) => ({ id })), options).map(i => i.id);
    expect(order.slice(order.indexOf('changelog'), order.indexOf('changelog') + 3)).toEqual(['changelog', 'todo', 'pr-report']);
  });
});

it('keeps an unsaved composer and its input owner through Studio and Current changes',async()=>{
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));show();await screen.findByText('Draw icons');
  const summary=screen.getByText('Add a to-do',{selector:'summary'}),disclosure=summary.closest('details')!;
  act(()=>{disclosure.open=true;fireEvent(disclosure,new Event('toggle'));});
  const title=screen.getByRole('textbox',{name:'New to-do'});fireEvent.change(title,{target:{value:'Keep my local draft'}});
  act(()=>useEditionStore.getState().clear());expect(screen.getByRole('textbox',{name:'New to-do'})).toBe(title);expect(title).toHaveValue('Keep my local draft');
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));expect(screen.getByRole('textbox',{name:'New to-do'})).toBe(title);expect(title).toHaveValue('Keep my local draft');expect(api.post).not.toHaveBeenCalled();
});

it('keeps an unsaved task edit when the same source owner changes interface edition',async()=>{
  show();await screen.findByText('Draw icons');fireEvent.click(screen.getByRole('button',{name:'Draw icons'}));
  fireEvent.change(screen.getByRole('textbox',{name:'Title'}),{target:{value:'Unsubmitted task edit'}});
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
  expect(within(screen.getByRole('dialog',{name:'Edit task'})).getByRole('textbox',{name:'Title'})).toHaveValue('Unsubmitted task edit');
  act(()=>useEditionStore.getState().clear());expect(screen.queryByRole('dialog',{name:'Edit task'})).toBeNull();expect(screen.getByRole('textbox',{name:'Title'})).toHaveValue('Unsubmitted task edit');
  act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
  fireEvent.click(within(screen.getByRole('dialog',{name:'Edit task'})).getByRole('button',{name:'Cancel'}));expect(screen.queryByRole('dialog',{name:'Edit task'})).toBeNull();expect(api.patch).not.toHaveBeenCalled();
});
