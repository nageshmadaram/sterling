// @vitest-environment jsdom
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {WorkspaceChooser,WorkspaceDialog} from '../WorkspaceChooser';

const features={kite:true,radio:true,tv:false};
beforeEach(()=>{
  HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');};
});
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();});

function setMobile(mobile:boolean){
  vi.stubGlobal('matchMedia',vi.fn((_query:string)=>({
    matches:mobile,addEventListener:vi.fn(),removeEventListener:vi.fn(),
  })));
}
const choices=<WorkspaceChooser features={features} administrator={false}
  onSelect={()=>{}} onAdmin={()=>{}} dialogMode currentWorkspace="kite"/>;

it('provides the same permission-filtered chooser in a resizable mobile sheet',()=>{
  setMobile(true);
  render(<WorkspaceDialog open onClose={()=>{}}>{choices}</WorkspaceDialog>);
  expect(screen.getByRole('dialog',{name:'Choose your workspace'})).toHaveClass('sterling-workspace-sheet-modal');
  const handle=screen.getByRole('slider',{name:'Resize workspace chooser sheet'});
  fireEvent.keyDown(handle,{key:'End'});
  expect(handle).toHaveAttribute('aria-valuetext','expanded');
  // Enhanced interface guidelines may render real anchors instead of buttons.
  expect(screen.getByLabelText('Open Kite')).toBeInTheDocument();
  expect(screen.queryByLabelText('Open Space')).toBeNull();
  expect(screen.getByLabelText('Open Kite')).toHaveAttribute('aria-current','page');
  // Selection is conveyed through accessible state and styling, not a
  // repeated visible status badge in the chooser cards.
  expect(screen.queryByText('Current workspace')).toBeNull();
});

it('retains the original desktop dialog DOM and close action',()=>{
  setMobile(false);
  const close=vi.fn();
  render(<WorkspaceDialog open onClose={close}>{choices}</WorkspaceDialog>);
  const dialog=screen.getByRole('dialog',{name:'Choose your workspace'});
  expect(dialog).not.toHaveClass('sterling-workspace-sheet-modal');
  expect(dialog.querySelector('.sterling-mobile-sheet-panel')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Close workspace selector'}));
  expect(close).toHaveBeenCalledOnce();
});
