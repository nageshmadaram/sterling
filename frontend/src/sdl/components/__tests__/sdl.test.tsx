import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { useState } from 'react';
import { Button, Dialog, Drawer, Field, IconButton, Segmented, Switch, Tabs } from '..';

afterEach(cleanup);

describe('SDL primitives', () => {
  it('Button: variant/size classes, loading disables and announces busy', () => {
    render(<Button variant="primary" size="compact" loading>Save</Button>);
    const button = screen.getByRole('button', { name: 'Save' });
    expect(button).toHaveClass('sdl-btn', 'sdl-btn--primary', 'sdl-btn--compact');
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('aria-busy', 'true');
  });

  it('IconButton always has an accessible name and tooltip', () => {
    render(<IconButton label="Notifications" icon={<svg />} pressed />);
    const button = screen.getByRole('button', { name: 'Notifications' });
    expect(button).toHaveAttribute('title', 'Notifications');
    expect(button).toHaveAttribute('aria-pressed', 'true');
  });

  it('Switch toggles and reports state', () => {
    const Host = () => { const [on, setOn] = useState(false); return <Switch checked={on} onChange={setOn} label="Ambient audio" />; };
    render(<Host />);
    const sw = screen.getByRole('switch', { name: 'Ambient audio' });
    expect(sw).toHaveAttribute('aria-checked', 'false');
    fireEvent.click(sw);
    expect(sw).toHaveAttribute('aria-checked', 'true');
  });

  it('Segmented and Tabs move with arrow keys and move focus', () => {
    const Host = () => {
      const [theme, setTheme] = useState<'light' | 'dark' | 'system'>('light');
      const [tab, setTab] = useState<'a' | 'b'>('a');
      return <>
        <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }, { value: 'system', label: 'System' }]} />
        <Tabs label="Sections" idPrefix="t" value={tab} onChange={setTab} tabs={[{ value: 'a', label: 'Profile' }, { value: 'b', label: 'Security' }]} />
      </>;
    };
    render(<Host />);
    fireEvent.keyDown(screen.getByRole('radio', { name: 'Light' }), { key: 'ArrowRight' });
    expect(screen.getByRole('radio', { name: 'Dark' })).toHaveAttribute('aria-checked', 'true');
    expect(screen.getByRole('radio', { name: 'Dark' })).toHaveFocus();
    fireEvent.keyDown(screen.getByRole('radio', { name: 'Dark' }), { key: 'End' });
    expect(screen.getByRole('radio', { name: 'System' })).toHaveAttribute('aria-checked', 'true');
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Profile' }), { key: 'ArrowLeft' });
    expect(screen.getByRole('tab', { name: 'Security' })).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tab', { name: 'Security' })).toHaveAttribute('aria-controls', 't-panel-b');
  });

  it('Field links its error to the input', () => {
    render(<Field label="Display name" error="Required" defaultValue="" />);
    const input = screen.getByLabelText('Display name');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Required');
  });
});

describe('SDL overlay engine', () => {
  function Host({ nested = false, dismissOnScrim = true }) {
    const [open, setOpen] = useState(false);
    const [inner, setInner] = useState(false);
    return <>
      <button onClick={() => setOpen(true)}>Open</button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Confirm" dismissOnScrim={dismissOnScrim}
        footer={<Button variant="primary" onClick={() => setOpen(false)}>Done</Button>}>
        <input aria-label="Amount" />
        {nested && <button onClick={() => setInner(true)}>More</button>}
        <Drawer open={inner} onClose={() => setInner(false)} title="Details"><p>Inner</p></Drawer>
      </Dialog>
    </>;
  }

  it('opens as a labelled modal, focuses the first field, locks scroll, and restores focus on Escape', () => {
    render(<Host />);
    const opener = screen.getByRole('button', { name: 'Open' });
    opener.focus();
    fireEvent.click(opener);
    const dialog = screen.getByRole('dialog', { name: 'Confirm' });
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(screen.getByLabelText('Amount')).toHaveFocus();
    expect(document.body.style.overflow).toBe('hidden');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(document.body.style.overflow).toBe('');
    expect(opener).toHaveFocus();
  });

  it('traps Tab inside the surface', () => {
    render(<Host />);
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    const done = screen.getByRole('button', { name: 'Done' });
    done.focus();
    fireEvent.keyDown(document, { key: 'Tab' });
    expect(screen.getByRole('button', { name: 'Close' })).toHaveFocus();
  });

  it('Escape closes only the topmost overlay', () => {
    render(<Host nested />);
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    fireEvent.click(screen.getByRole('button', { name: 'More' }));
    expect(screen.getAllByRole('dialog')).toHaveLength(2);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(screen.getByRole('dialog', { name: 'Confirm' })).toBeInTheDocument();
  });

  it('scrim click closes unless disabled for forms', () => {
    const { unmount } = render(<Host />);
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    fireEvent.mouseDown(document.querySelector('.sdl-scrim')!);
    expect(screen.queryByRole('dialog')).toBeNull();
    unmount();
    render(<Host dismissOnScrim={false} />);
    fireEvent.click(screen.getByRole('button', { name: 'Open' }));
    fireEvent.mouseDown(document.querySelector('.sdl-scrim')!);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    vi.restoreAllMocks();
  });
});
