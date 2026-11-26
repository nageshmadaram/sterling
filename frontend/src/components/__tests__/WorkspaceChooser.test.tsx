import React from 'react';
import {beforeEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import {WorkspaceChooser,WORKSPACE_GLYPHS} from '../WorkspaceChooser';
import {DEFAULT_ICONS8_OPTIONS,useIcons8Experience} from '../../store/useIcons8Experience';
import {GLYPHS} from '../../art/glyphs';

/** The card icon is the workspace's own Sterling glyph, path for path. */
function expectWorkspaceGlyph(svg:SVGElement|null,glyph:string){
  expect(svg).not.toBeNull();
  expect(svg!.getAttribute('viewBox')).toBe('0 0 24 24');
  expect(svg!).toHaveClass(`sg-glyph--${glyph}`);
  expect(svg!.getAttribute('aria-hidden')).toBe('true');
  const def=GLYPHS[glyph];
  const drawn=Array.from(svg!.querySelectorAll('path')).map(path=>path.getAttribute('d'));
  expect(drawn).toEqual([...(def.stroke??[]),...(def.fill??[])]);
}

const grants={kite:false,radio:true,tv:true} as const;
const callbacks=()=>({onSelect:vi.fn(),onAdmin:vi.fn()});

beforeEach(()=>{
  cleanup();
  useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS}});
});

describe('Workspace chooser presentation and access cues',()=>{
  it('hides unassigned trading completely, while retaining media and administration navigation',()=>{
    const actions=callbacks();
    const {container}=render(
      <WorkspaceChooser features={{...grants}} administrator={true}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    expect(screen.getByRole('heading',{name:'Choose your workspace'})).toBeVisible();
    expect(screen.queryByText(/Select an environment to start/i)).toBeNull();
    expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(0);
    expect(container.querySelector('.chooser-management')).not.toBeNull();
    expect(container.querySelector('.chooser-kite')).toBeNull();
    expect(screen.queryByText(/Markets, portfolios and trading/)).toBeNull();
    expect(screen.getByRole('button',{name:/Open Echo/})).toBeVisible();
    expect(screen.getByRole('button',{name:/Open Space/})).toBeVisible();
  });

  it('restores a clear Kite description as soon as the authoritative feature is granted',()=>{
    const actions=callbacks();
    const {container,rerender}=render(
      <WorkspaceChooser features={{...grants}} administrator={false}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    expect(container.querySelector('.chooser-kite')).toBeNull();
    rerender(
      <WorkspaceChooser features={{...grants,kite:true}} administrator={false}
        onSelect={actions.onSelect} onAdmin={actions.onAdmin}/>
    );
    const enabled=container.querySelector('.chooser-kite') as HTMLElement;
    expect(enabled).toHaveClass('is-available');
    expect(within(enabled).getByText('Markets, portfolios and trading')).toBeVisible();
    expect(within(enabled).queryByText('Request access')).toBeNull();
    fireEvent.click(within(enabled).getByRole('button',{name:'Open Kite'}));
    expect(actions.onSelect).toHaveBeenCalledWith('kite');
  });

  it('identifies each workspace card with its own distinct Sterling glyph',()=>{
    const {container}=render(
      <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={true}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    expect(WORKSPACE_GLYPHS).toEqual({kite:'kite',radio:'radio',tv:'tv'});
    for(const id of ['kite','radio','tv'] as const){
      expectWorkspaceGlyph(container.querySelector(`.chooser-${id} .chooser-icon svg`),WORKSPACE_GLYPHS[id]);
    }
    expect(new Set(Object.values(WORKSPACE_GLYPHS)).size).toBe(3);
    expectWorkspaceGlyph(container.querySelector('.chooser-management-icon svg'),'settings');
  });

  it('keeps icons, decorative models and copy in one predictable card structure',()=>{
    const {container}=render(
      <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    for(const id of ['kite','radio','tv']){
      const card=container.querySelector(`.chooser-${id}`)!;
      expect(card.firstElementChild).toHaveClass('chooser-card-top');
      expect(card.children[1]).toHaveClass('st-workspace-model');
      expect(card.children[2]).toHaveClass('chooser-copy');
      expect(card.querySelector('.chooser-card-top .chooser-icon svg')).not.toBeNull();
      expect(card.querySelector('.chooser-card-top > strong')).not.toBeNull();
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
    expect(container.querySelectorAll('.chooser-arrow svg.sg-glyph--arrow-up-right')).toHaveLength(3);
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
    expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(2);
    expect(container.querySelectorAll('.chooser-reference-svg')).toHaveLength(2);
    expect(container.querySelector('.chooser-kite')).toBeNull();
    expect(select).not.toHaveBeenCalled();
    expect(container.querySelector('.chooser-radio')).toHaveAttribute('aria-current','page');
  });

  it('retains the same workspace glyphs when enhanced icons are disabled',()=>{
    useIcons8Experience.setState({options:{...DEFAULT_ICONS8_OPTIONS,enabled:false}});
    const {container}=render(
      <WorkspaceChooser features={{...grants,kite:true}} administrator={true}
        onSelect={vi.fn()} onAdmin={vi.fn()}/>
    );
    for(const id of ['kite','radio','tv'] as const){
      expectWorkspaceGlyph(container.querySelector(`.chooser-${id} .chooser-icon svg`),WORKSPACE_GLYPHS[id]);
    }
    expectWorkspaceGlyph(container.querySelector('.chooser-management-icon svg'),'settings');
  });
});

it('renders compact dialog arrows only for the two visible media choices',()=>{
 const {container}=render(<WorkspaceChooser features={{kite:false,radio:true,tv:true}}
  administrator={false} dialogMode onSelect={vi.fn()} onAdmin={vi.fn()}/>);
 expect(container.querySelector('.chooser-kite')).toBeNull();
 expect(container.querySelectorAll('.chooser-arrow')).toHaveLength(2);
 expect(container.querySelector('.chooser-radio .chooser-icon svg')).toHaveAttribute('viewBox','0 0 32 32');
 expect(screen.getByText('Echo')).toBeInTheDocument();
 expect(screen.getByText('Space')).toBeInTheDocument();
});

it('marks only the active workspace in the full overview',()=>{
  const {container,rerender}=render(
    <WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
      onSelect={vi.fn()} onAdmin={vi.fn()} currentWorkspace="kite"/>
  );
  expect(container.querySelector('.chooser-kite')).toHaveAttribute('aria-current','page');
  expect(container.querySelectorAll('[aria-current="page"]')).toHaveLength(1);
  rerender(<WorkspaceChooser features={{kite:true,radio:true,tv:true}} administrator={false}
    onSelect={vi.fn()} onAdmin={vi.fn()} currentWorkspace="tv"/>);
  expect(container.querySelector('.chooser-kite')).not.toHaveAttribute('aria-current');
  expect(container.querySelector('.chooser-tv')).toHaveAttribute('aria-current','page');
  expect(container.querySelectorAll('[aria-current="page"]')).toHaveLength(1);
});
