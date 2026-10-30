import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import searchStyles from '../MediaHeaderControls.css?raw';
import {MediaHeaderControls, type MediaTheme} from '../MediaHeaderControls';

afterEach(()=>{cleanup();document.documentElement.removeAttribute('data-theme');vi.unstubAllGlobals();});

describe('Sterling light-theme search surfaces',()=>{
  it('overrides every player skin rather than forcing black in light mode',()=>{
    expect(searchStyles).toContain(':root[data-theme="light"] .sterling-media-quick-actions[data-media-theme]');
    for(const skin of ['spotify','youtube','netflix']){
      expect(searchStyles).toContain(`.sterling-media-quick-actions[data-media-theme=${skin}]`);
    }
    for(const token of ['--media-search-bg:var(--k-bg','--media-search-bar:var(--k-surface-4',
      '--media-search-text:var(--k-ink-1','--media-search-hover:var(--k-surface-hover']){
      expect(searchStyles).toContain(token);
    }
    expect(searchStyles).toContain('color-scheme:light');
    expect(searchStyles).toContain(':root[data-theme="light"] .sterling-mobile-search-overlay .sterling-media-suggestions');
    expect(searchStyles).toContain(':root[data-theme="light"] .sterling-media-quick-actions .sterling-media-expanded-search input');
  });

  it.each(['tv','radio'] as const)('uses the same skin tokens in %s desktop header and mobile search portal',kind=>{
    document.documentElement.dataset.theme='light';
    const original=window.matchMedia;
    Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:()=>({
      matches:false,addEventListener:vi.fn(),removeEventListener:vi.fn()
    })});
    try {
      for(const theme of ['spotify','youtube','netflix'] as MediaTheme[]){
        const view=render(<MediaHeaderControls kind={kind} theme={theme} query="" onTheme={()=>{}} onQuery={()=>{}}/>);
        expect(view.container.querySelector('.sterling-media-quick-actions')).toHaveAttribute('data-media-theme',theme);
        fireEvent.click(screen.getByRole('button',{name:kind==='tv'?'Search TV channels':'Search radio stations'}));
        expect(document.querySelector('.sterling-mobile-search-overlay')).toHaveAttribute('data-media-theme',theme);
        expect(screen.getByRole('search')).toBeInTheDocument();
        view.unmount();
        expect(document.querySelector('.sterling-mobile-search-overlay')).toBeNull();
      }
    }finally{
      Object.defineProperty(window,'matchMedia',{configurable:true,writable:true,value:original});
    }
  });
});
