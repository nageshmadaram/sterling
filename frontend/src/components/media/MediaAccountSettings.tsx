import {EditionPicker} from '../../studio/EditionPicker';
export function MediaAccountSettings({kind,onFeatures}:{
  kind:'tv'|'radio'; onFeatures?:()=>void;
}) {
  // The account menu is a native top-layer dialog. Close it before opening
  // a player dialog, otherwise the new sheet appears behind the account menu.
  const launch=(run:()=>void)=>{
    window.dispatchEvent(new Event('sterling-close-account-menu'));
    requestAnimationFrame(run);
  };
  const command=(action:string)=>launch(()=>window.dispatchEvent(new CustomEvent(
    `sterling-${kind}-command`,{detail:{action}})));
  return <div className="media-account-settings" aria-label={kind==='tv'?'Space player settings':'Echo player settings'}>
    <EditionPicker/>
    <strong className="media-account-heading">☀ {kind==='tv'?'Space':'Echo'} player</strong>
    <div className="media-account-actions">
      <button type="button" onClick={()=>command('startup')}>Default {kind==='tv'?'channel':'station'}</button>
      <button type="button" onClick={()=>command('sources')}>{kind==='tv'?'Channel':'Station'} sources</button>
      {onFeatures&&<button type="button" onClick={()=>launch(onFeatures)}>Player tools & preferences</button>}
    </div>
  </div>;
}
