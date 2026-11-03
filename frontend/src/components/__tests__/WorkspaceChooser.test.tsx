import React from 'react';
import {beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {WorkspaceChooser} from '../WorkspaceChooser';
import {DEFAULT_ICONS8_OPTIONS,useIcons8Experience} from '../../store/useIcons8Experience';

const grants={kite:false,radio:true,tv:true} as const;
const callbacks=()=>({onSelect:vi.fn(),onAdmin:vi.fn()});

beforeEach(()=>{
  cleanup();
  useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS}});
});

describe('Workspace chooser presentation and access cues',()=>{
  it('removes introductory environment text and arrows without losing access actions',()=>{
    const actions=callbacks();
    const {container}=render(
      <WorkspaceChooser features={{...grants}} administrator={true}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    expect(screen.getByRole('heading',{name:'Choose your workspace'})).toBeVisible();
    expect(screen.queryByText(/Select an environment to start/i)).toBeNull();
    expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(0);
    expect(container.querySelector('.chooser-management')).not.toBeNull();
    const kite=container.querySelector('.chooser-kite') as HTMLElement;
    expect(within(kite).getByText('Markets, portfolios and trading')).toHaveClass('chooser-detail--blurred');
    expect(within(kite).getByText('Markets, portfolios and trading')).toHaveAttribute('aria-hidden','true');
    expect(within(kite).getByText('Manage access')).toBeVisible();
    fireEvent.click(kite);
    expect(actions.onAdmin).toHaveBeenCalledTimes(1);
  });

  it('restores a clear Kite description as soon as the authoritative feature is granted',()=>{
    const actions=callbacks();
    const {container,rerender}=render(
      <WorkspaceChooser features={{...grants}} administrator={false}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    const kite=container.querySelector('.chooser-kite') as HTMLElement;
    expect(kite).toHaveClass('is-restricted');
    expect(within(kite).getByText('Markets, portfolios and trading')).toHaveClass('chooser-detail--blurred');
    expect(within(kite).getByText('Request access')).toBeVisible();
    rerender(
      <WorkspaceChooser features={{...grants,kite:true}} administrator={false}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    const enabled=container.querySelector('.chooser-kite') as HTMLElement;
    expect(enabled).toHaveClass('is-available');
    expect(within(enabled).getByText('Markets, portfolios and trading')).not.toHaveClass('chooser-detail--blurred');
    expect(within(enabled).queryByText('Request access')).toBeNull();
    fireEvent.click(enabled);
    expect(actions.onSelect).toHaveBeenCalledWith('kite');
  });

  it('shows trading candles and a broadcast tower in Line Awesome mode, not generic aliases',()=>{
    const {container}=render(
      <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    const kite=container.querySelector('.chooser-kite .chooser-icon svg') as SVGElement;
    const echo=container.querySelector('.chooser-radio .chooser-icon svg') as SVGElement;
    const space=container.querySelector('.chooser-tv .chooser-icon svg') as SVGElement;
    expect(kite.getAttribute('viewBox')).toBe('0 0 24 24');
    expect(kite.querySelectorAll('rect')).toHaveLength(3);
    expect(kite.querySelector('path[d*="21l5.5"]')).not.toBeNull();
    expect(echo.getAttribute('viewBox')).toBe('0 0 24 24');
    expect(echo.querySelector('circle')).not.toBeNull();
    expect(echo.querySelectorAll('path')).toHaveLength(3);
    expect(space.getAttribute('viewBox')).toBe('0 0 24 24');
  });

  it('retains the same branded geometry when enhanced icons are disabled',()=>{
    useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS,enabled:false}});
    const {container}=render(
      <WorkspaceChooser features={{...grants}} administrator={false}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    const kite=container.querySelector('.chooser-kite .chooser-icon svg') as SVGElement;
    const echo=container.querySelector('.chooser-radio .chooser-icon svg') as SVGElement;
    expect(kite.getAttribute('viewBox')).toBe('0 0 24 24');
    expect(kite.querySelectorAll('rect')).toHaveLength(3);
    expect(echo.querySelector('circle')).not.toBeNull();
    expect(echo.querySelectorAll('path')).toHaveLength(3);
  });
});
