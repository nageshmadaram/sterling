import {render, screen} from '@testing-library/react';
import {expect, it} from 'vitest';
import {Dialog} from './Overlay';

it('opens on the first tabbable body control, including links after hidden fields', () => {
  render(<Dialog open onClose={() => {}} title="Settings">
    <input type="hidden" value="metadata" readOnly/>
    <a href="#preferences">Preferences</a>
    <button>Save</button>
  </Dialog>);
  expect(screen.getByRole('link', {name: 'Preferences'})).toHaveFocus();
});
