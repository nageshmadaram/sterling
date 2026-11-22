import {expect,it} from 'vitest';
import {normalizeMediaTheme,readMediaCommand,readMediaSuggestionResponse} from '../mediaBridge';

it.each(['tv','radio'] as const)('bounds %s command payloads and strips unrelated fields',kind=>{
 expect(readMediaCommand(kind,{action:'suggest',value:'తెలుగు',requestId:'request-1',token:'private'})).toEqual({action:'suggest',value:'తెలుగు',requestId:'request-1'});
 for(const value of [{action:'suggest',value:'x'.repeat(201)},{action:'suggest',value:'BBC',requestId:{}},{action:'theme',value:'invalid'},{action:'select-suggestion',value:' '},{action:'select-suggestion',value:'x'.repeat(4097)},{action:'search',value:[]},{action:'auth',value:'token'}])expect(readMediaCommand(kind,value)).toBeNull();
 expect(readMediaCommand(kind,{action:kind==='tv'?'minimize':'collapse'})).toBeNull();
 expect(readMediaCommand(kind,{action:'explore',token:'private'})).toEqual({action:'explore'});
 expect(readMediaCommand(kind,{action:'startup',token:'private',value:{malformed:true}})).toEqual({action:'startup'});
});
it.each(['tv','radio'] as const)('accepts only the library skin for %s and migrates legacy skin ids',kind=>{
 expect(readMediaCommand(kind,{action:'theme',value:'library'})).toEqual({action:'theme',value:'library'});
 // Legacy migration: retired skin ids from saved state or older hosts become 'library'.
 for(const legacy of ['spotify','youtube','ytmusic','netflix'])expect(readMediaCommand(kind,{action:'theme',value:legacy})).toEqual({action:'theme',value:'library'});
 for(const bad of ['Library','dark','',undefined,42])expect(normalizeMediaTheme(bad)).toBeNull();
});
it('keeps correlated suggestion responses bounded and compatible with legacy display messages',()=>{
 expect(readMediaSuggestionResponse({query:'BBC',requestId:'radio-2',items:[{id:'bbc',label:'BBC'}],token:'private'})).toEqual({query:'BBC',requestId:'radio-2',items:[{id:'bbc',label:'BBC',subtitle:'',artwork:''}]});
 expect(readMediaSuggestionResponse({query:'',items:[]})).toEqual({query:'',items:[]});
 expect(readMediaSuggestionResponse({query:'x'.repeat(201),items:[]})).toBeNull();
 expect(readMediaSuggestionResponse({query:'BBC',requestId:'x'.repeat(65),items:[]})).toBeNull();
});

it('allowlists contextual media sections per workspace and rejects unsafe payloads',()=>{
 for(const section of ['home','search','liked'])
   for(const kind of ['tv','radio'] as const)
     expect(readMediaCommand(kind,{action:'section',value:section,token:'secret'}))
       .toEqual({action:'section',value:section});
 expect(readMediaCommand('radio',{action:'section',value:'library'})).toEqual({action:'section',value:'library'});
 expect(readMediaCommand('tv',{action:'section',value:'guide'})).toEqual({action:'section',value:'guide'});
 for(const value of ['https://example.org','../../secrets','script','',null,{},'library','guide'])
   for(const kind of ['tv','radio'] as const){
     if((kind==='tv'&&value==='guide')||(kind==='radio'&&value==='library'))continue;
     expect(readMediaCommand(kind,{action:'section',value})).toBeNull();
   }
});
