import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { KiteSearchBar } from '../SterlingWatchList';

afterEach(() => cleanup());

it('does not automatically focus or highlight watchlist search on desktop mount', () => {
  const originalWidth=window.innerWidth;
  Object.defineProperty(window, 'innerWidth', { configurable:true, value:1440 });
  try {
    render(<div><button type="button">Other KITE control</button><KiteSearchBar
      query="" setQuery={vi.fn()} watchCount={0}
      searchSettingsOpen={false} setSearchSettingsOpen={vi.fn()}
    /></div>);
    const field=screen.getByPlaceholderText('Search');
    expect(field).not.toHaveFocus();
    expect(field).not.toHaveAttribute('autofocus');
    // Explicit user/keyboard activation still works normally.
    field.focus();
    expect(field).toHaveFocus();
  } finally {
    Object.defineProperty(window,'innerWidth',{configurable:true,value:originalWidth});
  }
});
