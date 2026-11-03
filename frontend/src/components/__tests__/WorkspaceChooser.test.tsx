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
    expect(kite.querySelector('path[d="M3 3.5V21h18"]')).not.toBeNull();
    expect(kite.querySelector('path[d="M7 9v10M12.5 5.5v11M18 2.5v10"]')).not.toBeNull();
    expect(kite.querySelector('path[d*="8-6.5"]')).not.toBeNull();
    expect(echo.getAttribute('viewBox')).toBe('0 0 24 24');
    expect(echo.querySelector('circle')).not.toBeNull();
    expect(echo.querySelectorAll('path')).toHaveLength(3);
    expect(space.getAttribute('viewBox')).toBe('0 0 24 24');
  });

  it('keeps all card icons beside their text using one predictable row structure',()=>{
    const {container}=render(
      <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    for(const id of ['kite','radio','tv']){
      const card=container.querySelector(`.chooser-${id}`)!;
      expect(card.firstElementChild).toHaveClass('chooser-card-top');
      expect(card.children[1]).toHaveClass('chooser-copy');
      expect(card.querySelector('.chooser-card-top .chooser-icon svg')).not.toBeNull();
      expect(card.querySelector('.chooser-copy > strong')).not.toBeNull();
      expect(card.querySelector('.chooser-copy > small.chooser-detail')).not.toBeNull();
    }
    expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(0);
  });

  it('renders the reference modal design with the exact three screenshot icons and arrows',()=>{
    const select=vi.fn(),admin=vi.fn();
    const {container}=render(
      <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
        onSelect={select} onAdmin={admin} dialogMode currentWorkspace="kite"/>
    );
    expect(container.querySelector('.workspace-chooser-reference')).not.toBeNull();
    expect(container.querySelectorAll('.chooser-option')).toHaveLength(3);
    expect(container.querySelectorAll('.chooser-arrow svg')).toHaveLength(3);
    expect(container.querySelectorAll('.chooser-reference-svg')).toHaveLength(3);
    const kite=container.querySelector('.chooser-kite') as HTMLButtonElement;
    const echo=container.querySelector('.chooser-radio') as HTMLButtonElement;
    const space=container.querySelector('.chooser-tv') as HTMLButtonElement;
    expect(kite).toHaveAttribute('aria-current','page');
    expect(kite.querySelector('.chooser-reference-svg path')).toHaveAttribute('d','M5.5 16.5 12.5 23 26 9');
    expect(echo.querySelector('.chooser-reference-svg rect')).not.toBeNull();
    expect(echo.querySelector('.chooser-reference-svg circle')).not.toBeNull();
    expect(space.querySelector('.chooser-reference-svg rect')).not.toBeNull();
    expect(space.querySelector('.chooser-reference-svg path')).not.toBeNull();
    fireEvent.click(echo);
    expect(select).toHaveBeenCalledWith('radio');
    fireEvent.click(space);
    expect(select).toHaveBeenCalledWith('tv');
  });

  it('retains screenshot icons and access controls when enhanced icons are disabled',()=>{
    useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS,enabled:false}});
    const select=vi.fn(),admin=vi.fn();
    const {container}=render(
      <WorkspaceChooser features={{kite:false,radio:true,tv:true}} administrator={false}
        onSelect={select} onAdmin={admin} dialogMode currentWorkspace="radio"/>
    );
    expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(3);
    expect(container.querySelectorAll('.chooser-reference-svg')).toHaveLength(3);
    const kite=container.querySelector('.chooser-kite') as HTMLButtonElement;
    expect(within(kite).getByText('Request access')).toBeVisible();
    fireEvent.click(kite);
    expect(select).toHaveBeenCalledWith('kite');
    expect(container.querySelector('.chooser-radio')).toHaveAttribute('aria-current','page');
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
