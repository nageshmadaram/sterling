import {useRef, useState} from 'react';
import {fireEvent, render, screen} from '@testing-library/react';
import {expect, it} from 'vitest';
import {useModalLayer} from '../useModalLayer';

function DisclosureDialog() {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLDivElement>(null);
  useModalLayer(open, panel, () => setOpen(false));
  return <>
    <button onClick={() => setOpen(true)}>Open dialog</button>
    {open && <div role="dialog" tabIndex={-1} ref={panel}>
      <div inert><button>Inactive</button></div>
      <fieldset disabled><button tabIndex={0}>Disabled</button></fieldset>
      <details><summary>More</summary><button>Inside</button></details>
      <button>Last</button>
    </div>}
  </>;
}

it('includes the disclosure summary in the focus loop and restores the opener on Escape', () => {
  render(<DisclosureDialog/>);
  const opener = screen.getByRole('button', {name: 'Open dialog'});
  opener.focus();
  fireEvent.click(opener);
  expect(screen.getByText('More')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Tab', shiftKey: true});
  expect(screen.getByText('Last')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Tab'});
  expect(screen.getByText('More')).toHaveFocus();
  fireEvent.keyDown(document.activeElement!, {key: 'Escape'});
  expect(opener).toHaveFocus();
});
