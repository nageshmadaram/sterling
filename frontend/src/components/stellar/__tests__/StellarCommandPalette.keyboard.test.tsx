import {fireEvent, render, screen} from '@testing-library/react';
import {expect, it, vi} from 'vitest';
import {StellarCommandPalette} from '../StellarCommandPalette';

it('keeps composition keys in the search field and navigates from the visible selection', () => {
  const onClose = vi.fn();
  const commands = ['One', 'Two', 'Three', 'Four'].map(title => ({
    id: title, title, description: '', group: 'Tools', icon: 'search', run: vi.fn(),
  }));
  const scroll = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollIntoView');
  Object.defineProperty(Element.prototype, 'scrollIntoView', {configurable: true, value: vi.fn()});
  try {
    const ui = render(<StellarCommandPalette open commands={commands} onClose={onClose}/>);
    const input = screen.getByRole('combobox');
    for (const key of ['ArrowDown', 'Enter', 'Escape']) {
      fireEvent.keyDown(input, {key, isComposing: true});
    }
    expect(onClose).not.toHaveBeenCalled();
    expect(input).toHaveAttribute('aria-activedescendant', 'st-command-One');
    fireEvent.keyDown(input, {key: 'ArrowUp'});
    ui.rerender(<StellarCommandPalette open commands={commands.slice(0, 3)} onClose={onClose}/>);
    expect(input).toHaveAttribute('aria-activedescendant', 'st-command-Three');
    fireEvent.keyDown(input, {key: 'ArrowDown'});
    expect(input).toHaveAttribute('aria-activedescendant', 'st-command-One');
  } finally {
    if (scroll) Object.defineProperty(Element.prototype, 'scrollIntoView', scroll);
    else Reflect.deleteProperty(Element.prototype, 'scrollIntoView');
  }
});
