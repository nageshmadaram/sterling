/* Host-authenticated, database-backed catalogue checks. No bearer enters this frame. */
(()=>{
 let config,revision=0,sequence=0,pending=new Map(),review=new Map(),entries=new Map(),busy=false,lastSync=0,stats={total:0,due:0,interval_days:30},panel,attached=false;
  const recentReports=new Map();
  const delistedName=()=>config?.kind==='tv'?'Delisted channels':'Delisted stations';
 const request=(op,body)=>new Promise((resolve,reject)=>{
  if(parent===window)return reject(Error('Open this player in Sterling to use database checks.'));
  const requestId='health-'+(++sequence),timer=setTimeout(()=>{pending.delete(requestId);reject(Error('Stream checks are reconnecting. Try again.'));},25000);
  pending.set(requestId,{resolve,reject,timer});parent.postMessage({type:'sterling.media.health',kind:config.kind,requestId,op,body},'*');
 });
 addEventListener('message',e=>{if(e.source!==parent||e.data?.type!=='sterling.media.health.result')return;const p=pending.get(e.data.requestId);if(!p)return;clearTimeout(p.timer);pending.delete(e.data.requestId);e.data.error?p.reject(Error(e.data.error)):p.resolve(e.data.result);});
 const el=(tag,text,cls)=>{const n=document.createElement(tag);if(text)n.textContent=text;if(cls)n.className=cls;return n;};
 const key=station=>String(config.key(station));
 const norm=s=>String(s||'').toLowerCase().replace(/\b(?:\d{3,4}p|hd|live)\b/g,'').replace(/[^\p{L}\p{N}]/gu,'');
 function catalogue(){
  const items=config.catalogue()||[],groups=new Map();entries=new Map();
  for(const station of items){const k=key(station);if(!k||k.length>2048)continue;const title=config.name(station)||'Untitled';const group=norm(title)+'|'+norm(config.context?.(station));let urls=groups.get(group);if(!urls){urls=new Set();groups.set(group,urls);}for(const url of config.sources(station)||[]){try{const u=new URL(url);if(['https:','http:'].includes(u.protocol)&&!u.username&&!u.password&&u.href.length<=4096)urls.add(u.href);}catch{}}entries.set(k,{key:k,name:title.slice(0,240),group});}
  const out=[];let digest=2166136261;
  for(const entry of entries.values()){const sources=[...(groups.get(entry.group)||[])];if(!sources.length||sources.length>64)continue;const row={key:entry.key,name:entry.name,sources};out.push(row);for(const ch of row.key+row.name+sources.join('|'))digest=Math.imul(digest^ch.charCodeAt(0),16777619);}
  return {stations:out,digest:'catalogue-v1:'+out.length+':'+(digest>>>0).toString(16)};
 }
 function accept(result){const before=[...review.keys()].join('|');stats=result;review=new Map((result.review||[]).map(row=>[row.key,row]));if(before!==[...review.keys()].join('|')){revision++;config.changed?.();}render();}
 async function synchronize(force=false){
  if(busy||!config||(!force&&Date.now()-lastSync<120000))return;busy=true;
  try{
   const data=catalogue();
   const status=await request('list');accept(status);
   if(status.digest!==data.digest){
    let batch=[],bytes=0;
    const flush=async()=>{if(!batch.length)return;await request('sync',{stations:batch,digest:data.digest});batch=[];bytes=0;await new Promise(resolve=>setTimeout(resolve,100));};
    for(const station of data.stations){const size=new TextEncoder().encode(JSON.stringify(station)).length;if(batch.length>=100||bytes+size>440000)await flush();batch.push(station);bytes+=size;}await flush();
    await request('sync',{stations:[],digest:data.digest,complete:true});accept(await request('list'));
   }
   lastSync=Date.now();note('Catalogue synchronized. Checks run in the background, one stream at a time.');
  }catch(error){note(error.message);}finally{busy=false;render();}
 }
 function note(text){panel?.querySelector('[data-health-note]')?.replaceChildren(document.createTextNode(text));}
 async function action(operation,key=null,interval_days=null){
    try{
      accept(await request('action',{action:operation,key,interval_days}));
      note(operation==='refresh'?'Checks queued. Streams are tested one at a time; playback is unaffected.':operation==='interval'?'Automatic check frequency saved to your account.':'Channel list updated.');
    }catch(error){note(error.message);}
  }
 function render(){
    if(!panel?.open)return;
    const list=panel.querySelector('[data-health-list]');
    const query=panel.querySelector('[data-health-search]').value.trim().toLowerCase();
    const mode=panel.querySelector('[data-health-mode]').value;
    const isDelisted=mode==='delisted';
    panel.querySelector('[data-health-title]').textContent=delistedName();
    panel.querySelector('[data-health-summary]').textContent=`${stats.total||0} saved · ${review.size} delisted · ${stats.due||0} checks queued`;
    panel.querySelector('[data-health-interval]').value=String(stats.interval_days||30);
    list.replaceChildren();
    const rows=isDelisted?[...review.values()]:[...entries.values()].filter(row=>!review.has(row.key));
    const visible=rows.filter(row=>row.name.toLowerCase().includes(query));
    for(const row of visible.slice(0,200)){
      const removed=review.has(row.key),item=el('article'),copy=el('div');
      const explanation=removed?(row.reason||'Unavailable'):'In your available catalogue';
      const checked=row.checked_at? ` · Checked ${new Date(row.checked_at*1000).toLocaleDateString()}`:'';
      copy.append(el('strong',row.name),el('small',explanation+checked));
      const retry=el('button','Check sources');retry.type='button';
      retry.setAttribute('aria-label',`Check sources for ${row.name}`);
      retry.onclick=()=>void action('refresh',row.key);
      const toggle=el('button',removed?'Restore':'Delist');toggle.type='button';
      toggle.setAttribute('aria-label',`${removed?'Restore':'Delist'} ${row.name}`);
      toggle.onclick=()=>void action(removed?'restore':'review',row.key);
      item.append(copy,retry,toggle);list.append(item);
    }
    if(!visible.length)list.append(el('p',isDelisted?'No delisted items.':'No matching available items.'));
    if(visible.length>200)list.append(el('p','Showing the first 200 matches. Refine your search.'));
  }
  function open(){
    if(!panel){
      panel=el('dialog',null,'media-settings-dialog stream-health-dialog');
      panel.setAttribute('aria-label','Delisted streams');
      panel.innerHTML='<header><div><small>CATALOGUE MAINTENANCE</small><h2 data-health-title></h2></div><button type="button" aria-label="Close delisted streams">×</button></header><p data-health-summary role="status"></p><p data-health-note role="status">All known sources are checked before automatic delisting. Errors such as timeouts remain inconclusive.</p><div class="stream-health-actions"><button type="button" data-health-refresh>Check all sources</button><label>Auto-check <select data-health-interval aria-label="Automatic check interval"><option value="15">Every 15 days</option><option value="30">Every 30 days</option><option value="60">Every 60 days</option><option value="90">Every 90 days</option></select></label></div><div class="stream-health-actions"><label>List <select data-health-mode aria-label="Catalogue status"><option value="delisted">Delisted</option><option value="available">Available</option></select></label></div><input data-health-search type="search" aria-label="Find channel or station" placeholder="Search channels or stations"><div data-health-list></div>';
      document.body.append(panel);
      panel.querySelector('[aria-label="Close delisted streams"]').onclick=()=>panel.close();
      panel.querySelector('[data-health-refresh]').onclick=async()=>{
        await synchronize(true);
        await action('refresh');
      };
      panel.querySelector('[data-health-search]').oninput=render;
      panel.querySelector('[data-health-mode]').onchange=render;
      panel.querySelector('[data-health-interval]').onchange=e=>void action('interval',null,Number(e.target.value));
      panel.addEventListener('click',e=>{if(e.target===panel)panel.close();});
      window.SterlingSheetSwipe?.register('.stream-health-dialog[open]',()=>panel.close());
    }
    if(!panel.open)panel.showModal();
    render();void synchronize(true);
  }
  function report(station,success){
    if(!config||!station||(!success&&navigator.onLine===false))return;
    const k=key(station),tag=k+'|'+String(success),now=Date.now();
    if(now-(recentReports.get(tag)||0)<60000)return;
    recentReports.set(tag,now);
    if(recentReports.size>300)recentReports.clear();
    void (async()=>{try{
      if(!entries.has(k)){
        const sources=config.sources(station).filter(Boolean);
        if(sources.length)await request('sync',{stations:[{key:k,name:config.name(station).slice(0,240),sources}]});
      }
      accept(await request('action',{action:success?'playing':'failed',key:k}));
    }catch(error){recentReports.delete(tag);if(panel?.open)note(error.message);}})();
  }
 window.SterlingStreamHealth=Object.freeze({get revision(){return revision;},attach(options){
    config=options;if(attached)return;attached=true;
    setTimeout(()=>void synchronize(),5000);
    // Reconcile catalogue changes without repeatedly walking thousands of items on the UI thread.
    setInterval(()=>{if(!document.hidden)void synchronize();},900000);
    setInterval(()=>{if(panel?.open&&!busy)void request('list').then(accept).catch(error=>note(error.message));},10000);
  },open,report,isAvailable(station){return !config||!review.has(key(station));}});
})();
