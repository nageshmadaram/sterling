import {Glyph} from '../../art/glyphs/Glyph';

export type MediaNavigationKind='radio'|'tv';
type MediaAction='section'|'explore'|'sources';
type Item={label:string;icon:string;action:MediaAction;value?:string};

// All entries open a destination that exists in the protected media player.
// Keep TV and radio terminology, labels and commands separate.
const RADIO_ITEMS:readonly Item[]=[
  {label:'Radio home',icon:'home',action:'section',value:'home'},
  {label:'Explore stations',icon:'globe',action:'explore'},
  {label:'Search stations',icon:'search',action:'section',value:'search'},
  {label:'Your Library',icon:'layers',action:'section',value:'library'},
  {label:'Liked stations',icon:'heart',action:'section',value:'liked'},
  {label:'Station sources',icon:'settings',action:'sources'},
];
const TV_ITEMS:readonly Item[]=[
  {label:'All channels',icon:'home',action:'section',value:'channels'},
  {label:'Explore channels',icon:'globe',action:'explore'},
  {label:'Search channels',icon:'search',action:'section',value:'search'},
  {label:'Following channels',icon:'heart',action:'section',value:'liked'},
  {label:'Programme guide',icon:'clock',action:'section',value:'guide'},
  {label:'Channel sources',icon:'settings',action:'sources'},
];

/** The media iframe remains opaque-origin; navigation crosses only the
 * authenticated host's bounded display-command bridge. */
export function MediaNavigationItems({kind,variant,onSelect}:{
  kind:MediaNavigationKind;
  variant:'classic'|'stellar';
  onSelect:()=>void;
}){
  const items=kind==='radio'?RADIO_ITEMS:TV_ITEMS;
  const heading=kind==='radio'?'Echo · Radio':'Space · TV';
  const activate=(item:Item)=>{
    onSelect();
    window.dispatchEvent(new CustomEvent(`sterling-${kind}-command`,{
      detail:{action:item.action,...(item.value?{value:item.value}:{})}
    }));
  };
  const content=<>
    <h2 className="sterling-media-nav-heading">{heading}</h2>
    {items.map(item=><button key={item.label} type="button" onClick={()=>activate(item)}>
      <Glyph name={item.icon} size={18}/><span>{item.label}</span>
    </button>)}
  </>;
  return variant==='stellar'
    ?<nav className="st-nav st-media-nav" aria-label={`${heading} destinations`}>{content}</nav>
    :<section className="sterling-legacy-nav-group sterling-media-nav" aria-label={`${heading} destinations`}>{content}</section>;
}
