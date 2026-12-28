import React,{useEffect,useState} from 'react';
import {afterEach,beforeEach,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {useEditionStore} from '../../studio/editionStore';
import {PcrResearchTools} from './PcrResearchTools';
const lifecycle=vi.hoisted(()=>({mounted:0,unmounted:0}));
vi.mock('./PcrPositioning',()=>({PcrPositioning:()=>null}));
vi.mock('./PcrDataCoverage',()=>({PcrDataCoverage:()=> <div>Native coverage</div>}));
vi.mock('./PcrReplay',()=>({PcrReplay:()=>null}));
vi.mock('./PcrOperationalReadiness',()=>({PcrOperationalReadiness:()=> <div>Readiness owner</div>}));
vi.mock('./PcrDurableRecorder',()=>({PcrDurableRecorder:()=> <div>Recorder owner</div>}));
vi.mock('./PcrArchiveExport',()=>({PcrArchiveExport:()=>{
 const [value,setValue]=useState('');useEffect(()=>{lifecycle.mounted++;return()=>{lifecycle.unmounted++;};},[]);
 return <input aria-label="Native archive draft" value={value} onChange={e=>setValue(e.target.value)}/>;
}}));
beforeEach(()=>{lifecycle.mounted=0;lifecycle.unmounted=0;useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}}));});
afterEach(cleanup);
const props={expiry:'',marketDate:'2026-12-28',now:Date.parse('2026-12-28T06:00:00Z'),archiveScope:{account:'account-a',underlying:'NIFTY 50',venue:'NFO' as const}};
it('keeps native archive state mounted across Studio tool switches and Current switching',()=>{
 render(<PcrResearchTools {...props}/>);fireEvent.click(screen.getByRole('button',{name:'Data coverage'}));
 const draft=screen.getByRole('textbox',{name:'Native archive draft',hidden:true});fireEvent.change(draft,{target:{value:'Keep this source-owned draft'}});
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'studio'}})));
 const picker=screen.getByRole('combobox',{name:'PCR recording tool',hidden:true});
 fireEvent.change(picker,{target:{value:'readiness'}});expect(draft.closest('.su-pcr-tool')).toHaveAttribute('hidden');
 fireEvent.change(picker,{target:{value:'export'}});
 expect(screen.getByRole('textbox',{name:'Native archive draft',hidden:true})).toBe(draft);expect(draft).toHaveValue('Keep this source-owned draft');
 act(()=>useEditionStore.setState(s=>({pref:{...s.pref,edition:'current'}})));
 expect(draft).toHaveValue('Keep this source-owned draft');expect(lifecycle).toEqual({mounted:1,unmounted:0});
});
it('retains the original account-keyed archive reset when the account changes',()=>{
 const view=render(<PcrResearchTools {...props}/>);fireEvent.click(screen.getByRole('button',{name:'Data coverage'}));fireEvent.change(screen.getByRole('textbox',{name:'Native archive draft',hidden:true}),{target:{value:'Account A only'}});
 view.rerender(<PcrResearchTools {...props} archiveScope={{...props.archiveScope,account:'account-b'}}/>);
 expect(screen.getByRole('textbox',{name:'Native archive draft',hidden:true})).toHaveValue('');expect(lifecycle).toEqual({mounted:2,unmounted:1});
});
