/* SterlingDiscovery: one relatedness engine and one exploration surface for
   both Radio and TV. Each player passes an adapter (how to read an item, play
   it, and who is current); nothing here knows about streams or storage.

   - Smart queue: "More like this" is diversified (MMR) so it is never ten
     stations of one network, plus "same language, new sound" and "same sound,
     elsewhere" sections. Every pick carries the reason it was chosen.
   - Explore canvas: three linked lenses instead of filter fields.
     Globe (where), Voices (which language, in its own script), Orbit (what is
     alike). Details stay hidden until a place or language is chosen. */
(()=>{
 const D=window.SterlingDiscoveryData;if(!D)return;
 const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const fold=value=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase().replace(/\s+/g,' ');
 const placeTitle=value=>D.title(String(value||'').toLocaleLowerCase());
 const languageOrder=(a,b)=>Number(b==='telugu')-Number(a==='telugu');
 const idle=fn=>(window.requestIdleCallback||(cb=>setTimeout(cb,30)))(fn,{timeout:600});
 // Sterling Glyphs (CSS masks from /media/glyphs.css).
 const svgIcon=name=>`<i class="sg sg-${name}" aria-hidden="true"></i>`;
 const ICON={atlas:'globe',voices:'chat',orbit:'astro',shuffle:'shuffle',play:'play',close:'close',back:'chevron-left'};

 // The geographic renderer is independent of station indexes and playback.
 const Earth=(()=>{
  const RAD=Math.PI/180,clamp=(n,a,b)=>Math.max(a,Math.min(b,n)),wrap=n=>((n+180)%360+360)%360-180;
  function basis(lon,lat){const a=lon*RAD,b=lat*RAD,sa=Math.sin(a),ca=Math.cos(a),sb=Math.sin(b),cb=Math.cos(b);return [ca,0,-sa,-sb*sa,cb,-sb*ca,cb*sa,sb,cb*ca];}
  function project(lat,lon,view){const m=basis(view.lon,view.lat),a=lon*RAD,b=lat*RAD,w=[Math.cos(b)*Math.sin(a),Math.sin(b),Math.cos(b)*Math.cos(a)];return {x:w[0]*m[0]+w[1]*m[1]+w[2]*m[2],y:w[0]*m[3]+w[1]*m[4]+w[2]*m[5],z:w[0]*m[6]+w[1]*m[7]+w[2]*m[8]};}
  function unproject(x,y,view){const z2=1-x*x-y*y;if(z2<0)return null;const z=Math.sqrt(z2),m=basis(view.lon,view.lat),w=[m[0]*x+m[3]*y+m[6]*z,m[1]*x+m[4]*y+m[7]*z,m[2]*x+m[5]*y+m[8]*z];return {lat:Math.asin(clamp(w[1],-1,1))/RAD,lon:Math.atan2(w[0],w[2])/RAD};}
  let geometry=null;
  function regions(){if(geometry)return geometry;return geometry=(D.earthRegions||[]).filter(([iso])=>D.countryByIso(iso)).map(([iso,polys])=>[iso,polys.map(poly=>poly.map(ring=>{let last=ring[0][0];const points=ring.map(([lng,lat])=>{let lon=lng;while(lon-last>180)lon-=360;while(lon-last< -180)lon+=360;last=lon;return [lon,lat];});const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);return {points,minX:Math.min(...xs),maxX:Math.max(...xs),minY:Math.min(...ys),maxY:Math.max(...ys)};}))]);}
  function contains(ring,lon,lat){const x=lon+360*Math.round(((ring.minX+ring.maxX)/2-lon)/360);if(x<ring.minX||x>ring.maxX||lat<ring.minY||lat>ring.maxY)return false;let hit=false;const p=ring.points;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>lat)!==(yj>lat)&&x<(xj-xi)*(lat-yi)/(yj-yi)+xi)hit=!hit;}return hit;}
  function countryAt(lat,lon){for(const [iso,polys] of regions())if(polys.some(poly=>contains(poly[0],lon,lat)&&!poly.slice(1).some(r=>contains(r,lon,lat))))return iso;return '';}
  function create(host,onCountry){
   let canvas,gl=null,ctx=null,program=null,texture=null,uniforms=null,pixels=null,imageReady=false,frame=0,active=true,animation=null,selection='',panel=false,disposed=false,lastSoftware=0;
   const view={lon:65,lat:18,zoom:1},pointers=new Map(),inputCleanups=[];let gesture=null,multi=false,moved=false;
   const marker=document.createElement('span');marker.className='sd-earth-marker';marker.hidden=true;marker.setAttribute('aria-hidden','true');
   const hover=document.createElement('span');hover.className='sd-earth-hover';hover.hidden=true;
   const fallback=document.createElement('p');fallback.className='sd-earth-unavailable';fallback.hidden=true;fallback.textContent='Globe unavailable. Search for a country.';
   host.append(marker,hover,fallback);
   const image=new Image();image.decoding='async';
   const reduced=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
   function layout(){const w=Math.max(1,host.clientWidth||600),h=Math.max(1,host.clientHeight||500),mobile=w<700,side=panel&&!mobile?Math.min(340,w*.36):0,bottom=panel&&mobile?Math.min(h*.42,310):0;return {w,h,cx:(w-side)/2,cy:(h-bottom)/2+(mobile?20:12),r:Math.min(w-side,h-bottom)*.405*view.zoom};}
   function schedule(){if(disposed||!active||frame)return;frame=requestAnimationFrame(draw);}
   function compile(type,source){const shader=gl.createShader(type);gl.shaderSource(shader,source);gl.compileShader(shader);if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS)){gl.deleteShader(shader);throw Error('Globe shader unavailable');}return shader;}
   function initialize(){
    canvas=document.createElement('canvas');canvas.dataset.earthCanvas='';canvas.tabIndex=0;canvas.setAttribute('role','application');canvas.setAttribute('aria-label','Earth globe. Drag or use arrow keys to rotate. Plus and minus zoom. Enter selects the centre country.');host.prepend(canvas);
    try{gl=canvas.getContext('webgl',{alpha:false,antialias:false,preserveDrawingBuffer:true,powerPreference:'low-power'});}catch{}
    if(gl)try{
     const vertex=compile(gl.VERTEX_SHADER,'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}');
     const fragment=compile(gl.FRAGMENT_SHADER,`precision highp float;uniform vec2 resolution;uniform vec2 centre;uniform float radius;uniform mat3 rotation;uniform sampler2D earth;uniform float ready;void main(){vec2 pixel=gl_FragCoord.xy;vec2 q=(pixel-centre)/radius;float d=dot(q,q);vec3 bg=mix(vec3(.010,.019,.035),vec3(.023,.045,.078),clamp(1.-length((pixel-resolution*.5)/resolution),0.,1.));float halo=exp(-abs(sqrt(d)-1.)*48.)*.35;vec3 color=bg+vec3(.09,.3,.55)*halo;if(d<1.){vec3 n=vec3(q,sqrt(max(0.,1.-d)));vec3 w=rotation*n;vec2 uv=vec2(atan(w.x,w.z)/6.28318530718+.5,.5-asin(clamp(w.y,-1.,1.))/3.14159265359);vec3 land=texture2D(earth,uv).rgb;float light=.58+.5*max(0.,dot(n,normalize(vec3(-.35,.45,1.))));color=mix(vec3(.025,.14,.26),land,ready)*light;float rim=pow(1.-n.z,3.)*.33;color=mix(color,vec3(.1,.36,.6),rim);}gl_FragColor=vec4(color,1.);}`);
     program=gl.createProgram();gl.attachShader(program,vertex);gl.attachShader(program,fragment);gl.linkProgram(program);gl.deleteShader(vertex);gl.deleteShader(fragment);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error('Globe program unavailable');gl.useProgram(program);
     const buffer=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,buffer);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,-1,1,1,-1,1,1]),gl.STATIC_DRAW);const attr=gl.getAttribLocation(program,'a');gl.enableVertexAttribArray(attr);gl.vertexAttribPointer(attr,2,gl.FLOAT,false,0,0);
     uniforms=Object.fromEntries(['resolution','centre','radius','rotation','ready'].map(k=>[k,gl.getUniformLocation(program,k)]));texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,1,1,0,gl.RGB,gl.UNSIGNED_BYTE,new Uint8Array([5,30,60]));canvas.dataset.renderer='webgl';
    }catch{gl=null;canvas.remove();canvas=null;}
    if(!gl){if(!canvas){canvas=document.createElement('canvas');canvas.dataset.earthCanvas='';canvas.tabIndex=0;canvas.setAttribute('role','application');canvas.setAttribute('aria-label','Earth globe. Arrow keys rotate; plus and minus zoom; Enter selects.');host.prepend(canvas);}try{ctx=canvas.getContext('2d');}catch{}canvas.dataset.renderer=ctx?'software':'unavailable';fallback.hidden=Boolean(ctx);}
    canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();inputCleanups.splice(0).forEach(clean=>clean());gl=null;program=null;texture=null;ctx=null;canvas.remove();canvas=null;initializeSoftware();});
    bindInput();schedule();
   }
   function initializeSoftware(){canvas=document.createElement('canvas');canvas.dataset.earthCanvas='';canvas.dataset.renderer='software';canvas.tabIndex=0;canvas.setAttribute('role','application');canvas.setAttribute('aria-label','Earth globe. Arrow keys rotate; plus and minus zoom; Enter selects.');host.prepend(canvas);try{ctx=canvas.getContext('2d');}catch{}fallback.hidden=Boolean(ctx);if(!ctx)canvas.dataset.renderer='unavailable';pointers.clear();bindInput();schedule();}
   function ensurePixels(){if(pixels||!imageReady)return;const source=document.createElement('canvas');source.width=image.width;source.height=image.height;const context=source.getContext('2d');if(context){context.drawImage(image,0,0);pixels=context.getImageData(0,0,image.width,image.height).data;}}
   function draw(time){
    frame=0;if(disposed||!active||!host.isConnected)return;
    if(animation){const t=clamp((time-animation.start)/450,0,1),ease=1-Math.pow(1-t,3);view.lon=animation.from.lon+animation.delta*ease;view.lat=animation.from.lat+(animation.to.lat-animation.from.lat)*ease;view.zoom=animation.from.zoom+(animation.to.zoom-animation.from.zoom)*ease;if(t===1)animation=null;}
    const box=layout(),density=gl?Math.min(window.devicePixelRatio||1,1.5,1280/box.w):Math.min(1,360/box.w),w=Math.max(1,Math.round(box.w*density)),h=Math.max(1,Math.round(box.h*density));
    if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
    const m=basis(view.lon,view.lat);
    if(gl){gl.viewport(0,0,w,h);gl.useProgram(program);gl.uniform2f(uniforms.resolution,w,h);gl.uniform2f(uniforms.centre,box.cx*density,(box.h-box.cy)*density);gl.uniform1f(uniforms.radius,box.r*density);gl.uniformMatrix3fv(uniforms.rotation,false,new Float32Array(m));gl.uniform1f(uniforms.ready,imageReady?1:0);gl.drawArrays(gl.TRIANGLES,0,6);}
    else if(ctx){
     if(time-lastSoftware<60&&animation){schedule();return;}lastSoftware=time;ensurePixels();const out=ctx.createImageData(w,h),a=out.data,r=box.r*density,cx=box.cx*density,cy=box.cy*density;
     for(let y=0;y<h;y++)for(let x=0;x<w;x++){const at=(y*w+x)*4,nx=(x-cx)/r,ny=(cy-y)/r,d=nx*nx+ny*ny;a[at]=3;a[at+1]=7;a[at+2]=13;a[at+3]=255;if(d>1)continue;const nz=Math.sqrt(1-d),wx=m[0]*nx+m[3]*ny+m[6]*nz,wy=m[1]*nx+m[4]*ny+m[7]*nz,wz=m[2]*nx+m[5]*ny+m[8]*nz;let color=[6,38,66];if(pixels){const u=clamp(Math.floor((Math.atan2(wx,wz)/(Math.PI*2)+.5)*image.width),0,image.width-1),v=clamp(Math.floor((.5-Math.asin(clamp(wy,-1,1))/Math.PI)*image.height),0,image.height-1),i=(v*image.width+u)*4;color=[pixels[i],pixels[i+1],pixels[i+2]];}const shade=.58+.5*Math.max(0,(-.35*nx+.45*ny+nz)/1.15);a[at]=Math.min(255,color[0]*shade);a[at+1]=Math.min(255,color[1]*shade);a[at+2]=Math.min(255,color[2]*shade);}
     ctx.putImageData(out,0,0);
    }
    const c=D.countryByIso(selection),p=c?project(c.lat,c.lon,view):null;marker.hidden=!p||p.z<=0;if(p&&p.z>0){marker.style.left=(box.cx+p.x*box.r)+'px';marker.style.top=(box.cy-p.y*box.r)+'px';}
    canvas.dataset.longitude=view.lon.toFixed(2);canvas.dataset.latitude=view.lat.toFixed(2);canvas.dataset.zoom=view.zoom.toFixed(2);if(animation)schedule();
   }
   function pick(clientX,clientY){const r=canvas.getBoundingClientRect(),b=layout(),point=unproject((clientX-r.left-b.cx)/b.r,(b.cy-(clientY-r.top))/b.r,view);return point?countryAt(point.lat,point.lon):'';}
   function bindInput(){
    canvas.addEventListener('pointerdown',event=>{if(event.button!==0)return;canvas.focus({preventScroll:true});animation=null;pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});canvas.setPointerCapture?.(event.pointerId);multi=pointers.size>1;moved=false;gesture={x:event.clientX,y:event.clientY,lon:view.lon,lat:view.lat,zoom:view.zoom,start:performance.now(),distance:pointers.size===2?distance():0};hover.hidden=true;});
    function distance(){const p=[...pointers.values()];return p.length===2?Math.hypot(p[0].x-p[1].x,p[0].y-p[1].y):0;}
    canvas.addEventListener('pointermove',event=>{
     if(!pointers.has(event.pointerId)){if(event.pointerType==='mouse'){const iso=pick(event.clientX,event.clientY),c=D.countryByIso(iso);hover.hidden=!c;if(c){const r=host.getBoundingClientRect();hover.textContent=c.name;hover.style.left=clamp(event.clientX-r.left+12,8,r.width-140)+'px';hover.style.top=clamp(event.clientY-r.top+12,8,r.height-35)+'px';}}return;}
     pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});if(pointers.size>1){multi=true;moved=true;if(!gesture.distance){gesture.distance=distance();gesture.zoom=view.zoom;}view.zoom=clamp(gesture.zoom*distance()/Math.max(1,gesture.distance),.85,3.5);}else{const dx=event.clientX-gesture.x,dy=event.clientY-gesture.y;if(Math.hypot(dx,dy)>4)moved=true;view.lon=wrap(gesture.lon-dx*.32/view.zoom);view.lat=clamp(gesture.lat+dy*.28/view.zoom,-85,85);}schedule();
    });
    const finish=event=>{if(!pointers.has(event.pointerId))return;const select=event.type==='pointerup'&&!moved&&!multi&&performance.now()-gesture.start<700;pointers.delete(event.pointerId);if(select){const iso=pick(event.clientX,event.clientY);if(iso)onCountry(iso);}if(pointers.size){const p=[...pointers.values()][0];gesture={x:p.x,y:p.y,lon:view.lon,lat:view.lat,zoom:view.zoom,start:performance.now(),distance:0};}else gesture=null;};
    canvas.addEventListener('pointerup',finish);canvas.addEventListener('pointercancel',finish);canvas.addEventListener('lostpointercapture',event=>{pointers.delete(event.pointerId);if(!pointers.size)gesture=null;});canvas.addEventListener('pointerleave',()=>{hover.hidden=true;});
    canvas.addEventListener('wheel',event=>{if(document.activeElement!==canvas||event.ctrlKey)return;event.preventDefault();animation=null;view.zoom=clamp(view.zoom*Math.exp(-event.deltaY*.0015),.85,3.5);schedule();},{passive:false});
    // Own globe navigation before the document's capture-phase playback shortcuts.
    const targetCanvas=canvas,keydown=event=>{if(event.target!==targetCanvas)return;const key=event.key;if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','_','Enter',' ','Home'].includes(key))return;event.preventDefault();event.stopPropagation();animation=null;if(key==='ArrowLeft')view.lon=wrap(view.lon-8/view.zoom);if(key==='ArrowRight')view.lon=wrap(view.lon+8/view.zoom);if(key==='ArrowUp')view.lat=clamp(view.lat+8/view.zoom,-85,85);if(key==='ArrowDown')view.lat=clamp(view.lat-8/view.zoom,-85,85);if(key==='+'||key==='=')view.zoom=clamp(view.zoom*1.2,.85,3.5);if(key==='-'||key==='_')view.zoom=clamp(view.zoom/1.2,.85,3.5);if(key==='Home')Object.assign(view,{lon:65,lat:18,zoom:1});if(key==='Enter'||key===' '){const iso=countryAt(view.lat,view.lon);if(iso)onCountry(iso);}schedule();};
    window.addEventListener('keydown',keydown,true);inputCleanups.push(()=>window.removeEventListener('keydown',keydown,true));
   }
   initialize();image.onload=()=>{imageReady=true;if(gl){gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);}schedule();};image.onerror=()=>{imageReady=false;schedule();};if(D.earthTexture)image.src=D.earthTexture;
   const observer=typeof ResizeObserver==='function'?new ResizeObserver(schedule):null;observer?.observe(host);
   return {setSelection(iso,showPanel){panel=Boolean(showPanel);if(selection===iso){schedule();return;}selection=iso||'';const c=D.countryByIso(selection);if(c){const to={lon:c.lon,lat:c.lat,zoom:['ru','ca','us','cn','au','br'].includes(c.iso)?1.18:1.5};if(reduced())Object.assign(view,to);else animation={from:{...view},to,delta:wrap(to.lon-view.lon),start:performance.now()};}schedule();},setVisible(value){active=Boolean(value);if(!active&&frame){cancelAnimationFrame(frame);frame=0;}if(active)schedule();},zoom(factor){animation=null;view.zoom=clamp(view.zoom*factor,.85,3.5);schedule();},getView:()=>({...view}),destroy(){disposed=true;inputCleanups.splice(0).forEach(clean=>clean());if(frame)cancelAnimationFrame(frame);observer?.disconnect();if(gl){gl.deleteTexture(texture);gl.deleteProgram(program);}host.replaceChildren();}};
  }
  return {project,unproject,countryAt,create};
 })();
 window.SterlingEarth=Earth;

 function create(adapter){
  const noun=adapter.noun||'station',nouns=adapter.nouns||noun+'s',uid='sd-'+(adapter.kind||'media');
  const profiles=new WeakMap(),artworks=new WeakMap();
  function art(raw){const source=(raw.artwork||raw.logo||'')+'|'+adapter.title(raw),saved=artworks.get(raw);if(saved?.source===source)return saved.value;const value=adapter.art(raw)||'';artworks.set(raw,{source,value});return value;}
  let index=null,indexKey='',seed=0,catalogRevision=0;
  function profile(raw){
   let p=profiles.get(raw);const stamp=[adapter.title(raw),adapter.country(raw),adapter.region?.(raw),adapter.city?.(raw),adapter.pop?.(raw),adapter.facet?.(raw),(adapter.languages(raw)||[]).join(','),(adapter.tags(raw)||[]).join(',')].join('|');if(p?.stamp===stamp)return p;
   const c=D.country(adapter.country(raw));
   const rawTags=adapter.tags(raw)||[];
   const langs=[...new Set([...(adapter.languages(raw)||[]),...rawTags.filter(D.isLanguage)].map(D.language).filter(Boolean))].sort(languageOrder);
   const region=String(adapter.region?.(raw)||'').trim(),city=String(adapter.city?.(raw)||'').trim();
   const tags=[...new Set(rawTags.filter(t=>!D.isLanguage(t)).map(D.tag).filter(Boolean))].slice(0,12);
   p={raw,stamp,word:firstWord(adapter.title(raw)),region,city,regionKey:fold(region),cityKey:fold(city),search:fold([adapter.title(raw),c?.name,c?.iso,region,city,...langs,...langs.map(D.nativeName)].join(' ')),key:adapter.key(raw),title:adapter.title(raw)||'',iso:c?.iso||'',continent:c?.continent||'',langs,tags,network:'',pop:+adapter.pop?.(raw)||0,facet:adapter.facet?.(raw)||''};
   profiles.set(raw,p);return p;
  }
  const firstWord=title=>(String(title).toLowerCase().match(/^[\p{L}\p{N}]+(?:\s+[\p{L}\p{N}]+)?/u)||[''])[0];
  function build(){
   const items=adapter.items()||[];
   const key=items.length+'|'+(items[0]&&adapter.key(items[0]))+'|'+(items.at(-1)&&adapter.key(items.at(-1)))+'|'+catalogRevision;
   if(index&&key===indexKey)return index;
   const byLang=new Map(),byIso=new Map(),byTag=new Map(),networks=new Map(),list=[];
   const push=(map,k,p)=>{let a=map.get(k);if(!a)map.set(k,a=[]);a.push(p);};
   for(const raw of items){if(!raw)continue;const p=profile(raw);list.push(p);
    for(const l of p.langs)push(byLang,l,p);if(p.iso)push(byIso,p.iso,p);for(const t of p.tags)push(byTag,t,p);
    const w=p.word;if(w)networks.set(w,(networks.get(w)||0)+1);}
   // A leading word shared by several items (AIR, BBC, SomaFM, Zee) is a network.
   for(const p of list){const w=p.word;p.network=w&&networks.get(w)>=3?w:'';}
   const byPop=(a,b)=>b.pop-a.pop;for(const map of [byLang,byIso,byTag])for(const a of map.values())a.sort(byPop);
   list.sort(byPop);
   index={list,byLang,byIso,byTag,key};indexKey=key;neighbourCache.clear();return index;
  }
  function taste(){
   const weights=new Map();
   for(const [raw,w] of [...(adapter.liked?.()||[]).map(r=>[r,2]),...(adapter.recent?.()||[]).slice(0,30).map(r=>[r,1])]){
    if(!raw)continue;const p=profile(raw);for(const t of p.tags)weights.set(t,(weights.get(t)||0)+w);for(const l of p.langs)weights.set('lang:'+l,(weights.get('lang:'+l)||0)+w);}
   return weights;
  }
  // Score and explain one candidate against an anchor.
  function score(a,b,personal){
   let s=0,reason='',best=0;const note=(v,text)=>{s+=v;if(v>best){best=v;reason=text;}};
   const sharedLang=a.langs.find(l=>b.langs.includes(l));const shared=a.tags.filter(t=>b.tags.includes(t));
   const flavour=b.tags.find(t=>!shared.includes(t));
   // Language alone is the weakest explanation; add what makes this pick different.
   if(sharedLang)note(4,D.nativeName(sharedLang)+(flavour?' · '+D.title(flavour):b.iso&&b.iso!==a.iso?' · '+(D.countryByIso(b.iso)?.name||''):''));
   if(shared.length)note(4.2*shared.length/Math.sqrt(Math.max(1,a.tags.length)*Math.max(1,b.tags.length))+(sharedLang?.01:0),(sharedLang?D.nativeName(sharedLang)+' · ':'')+shared.slice(0,2).map(D.title).join(' · '));
   if(a.iso&&a.iso===b.iso)note(2,'Also from '+(D.countryByIso(a.iso)?.name||a.iso.toUpperCase()));
   else if(a.continent&&a.continent===b.continent)s+=.5;
   if(a.network&&a.network===b.network)note(1.5,'Same network · '+D.title(a.network));
   if(a.facet&&a.facet===b.facet)s+=1;
   s+=Math.log1p(Math.max(0,b.pop))*.15;
   if(personal?.size){let bonus=0;for(const t of b.tags)bonus+=Math.min(.5,(personal.get(t)||0)*.1);if(bonus>.6)note(Math.min(1.5,bonus),'Matches your taste');}
   return {s,reason:reason||'Popular pick'};
  }
  const likeness=(a,b)=>(a.network&&a.network===b.network?1:0)+(a.tags.some(t=>b.tags.includes(t))?.5:0)+(a.iso&&a.iso===b.iso?.3:0);
  function candidates(anchor,ix,cap=2600){
   const out=new Set();const take=(arr,n)=>{if(!arr)return;for(let i=0;i<arr.length&&i<n;i++)out.add(arr[i]);};
   for(const l of anchor.langs)take(ix.byLang.get(l),1400);
   for(const t of anchor.tags.slice(0,6))take(ix.byTag.get(t),500);
   if(anchor.iso)take(ix.byIso.get(anchor.iso),700);
   if(out.size<300)take(ix.list,600);
   out.delete(anchor);const list=[...out];return list.length>cap?list.slice(0,cap):list;
  }
  /** Diversified related items: [{item, reason}] */
  function related(anchorRaw,{limit=12,exclude=new Set(),lambda=.72,pool=null}={}){
   const ix=build();if(!anchorRaw&&!ix.list.length)return [];
   const anchor=anchorRaw?profile(anchorRaw):ix.list[0];const personal=taste();
   const scored=(pool||candidates(anchor,ix)).filter(p=>p!==anchor&&p.key!==anchor.key&&!exclude.has(p.key)).map(p=>({p,...score(anchor,p,personal)}));
   scored.sort((x,y)=>y.s-x.s);const top=scored.slice(0,Math.max(60,limit*8));if(!top.length)return [];
   const max=top[0].s||1,picked=[];
   // Rotate among near-ties so "Shuffle" and each anchor give fresh picks.
   if(seed)for(let i=top.length-1;i>0;i--){const j=Math.max(0,i-((seed*7+i)%3));[top[i],top[j]]=[top[j],top[i]];}
   while(picked.length<limit&&top.length){
    let bi=0,bv=-Infinity;
    for(let i=0;i<top.length;i++){const c=top[i];let sim=0;for(const q of picked)sim=Math.max(sim,likeness(c.p,q.p));const v=lambda*c.s/max-(1-lambda)*sim;if(v>bv){bv=v;bi=i;}}
    picked.push(top.splice(bi,1)[0]);
   }
   return picked.map(x=>({item:x.p.raw,reason:x.reason,key:x.p.key}));
  }
  /** Queue sections for the side rail. */
  function queue(anchorRaw){
   const ix=build();const anchor=anchorRaw?profile(anchorRaw):ix.list[0];if(!anchor)return [];
   const recent=new Set((adapter.recent?.()||[]).slice(0,6).map(adapter.key));const used=new Set([anchor.key,...recent]);
   const take=rows=>{const out=rows.filter(r=>!used.has(r.key));out.forEach(r=>used.add(r.key));return out;};
   const sections=[{id:'like',title:'More like this',hint:anchor.title,items:take(related(anchorRaw,{limit:8,exclude:used}))}];
   const lang=anchor.langs[0];
   if(lang){const pool=(ix.byLang.get(lang)||[]).slice(0,1500).filter(p=>!p.tags.some(t=>anchor.tags.includes(t))&&p.network!==anchor.network);
    sections.push({id:'lang',title:'Same language, new sound',hint:D.nativeName(lang),items:take(related(anchorRaw,{limit:6,exclude:used,pool,lambda:.45}).map(r=>({...r,reason:(profile(r.item).tags[0]?D.title(profile(r.item).tags[0])+' · ':'')+D.nativeName(lang)})))});}
   const spread=t=>{const set=new Set();for(const p of (ix.byTag.get(t)||[]).slice(0,2000))if(p.iso)set.add(p.iso);return set.size;};
   const tag=anchor.tags.map(t=>[t,spread(t)]).filter(([,n])=>n>=3).sort((x,y)=>y[1]-x[1])[0]?.[0];
   if(tag){const pool=(ix.byTag.get(tag)||[]).slice(0,1500).filter(p=>p.iso!==anchor.iso);
    sections.push({id:'world',title:D.title(tag)+' around the world',hint:'Same sound, elsewhere',items:take(related(anchorRaw,{limit:6,exclude:used,pool,lambda:.4}).map(r=>{const c=D.countryByIso(profile(r.item).iso);return {...r,reason:c?D.flag(c.iso)+' '+c.name:r.reason};}))});}
   const personal=taste();
   if(personal.size){const favourite=[...personal].filter(([k])=>!k.startsWith('lang:')&&!anchor.tags.includes(k)).sort((a,b)=>b[1]-a[1])[0]?.[0];
    if(favourite){const pool=(ix.byTag.get(favourite)||[]).slice(0,600);sections.push({id:'taste',title:'Because you like '+D.title(favourite),hint:'From your listening',items:take(related(pool[0]?.raw||anchorRaw,{limit:4,exclude:used,pool}).map(r=>({...r,reason:'Your taste · '+D.title(favourite)})))});}}
   return sections.filter(s=>s.items.length);
  }

  // ── Explore canvas ─────────────────────────────────────────────────────────
  const neighbourCache=new Map();
  function languageNeighbours(lang,ix){
   if(neighbourCache.has(lang))return neighbourCache.get(lang);
   const vector=l=>{const v=new Map();for(const p of (ix.byLang.get(l)||[]).slice(0,4000))if(p.iso)v.set(p.iso,(v.get(p.iso)||0)+1);return v;};
   const base=vector(lang),norm=v=>Math.sqrt([...v.values()].reduce((s,x)=>s+x*x,0))||1,bn=norm(base);
   const out=[...ix.byLang].filter(([l,list])=>l!==lang&&list.length>=3).sort((a,b)=>b[1].length-a[1].length).slice(0,90).map(([l])=>{const v=vector(l);let dot=0;for(const [k,x] of v)dot+=x*(base.get(k)||0);return [l,dot/(bn*norm(v))];}).filter(([,s])=>s>.05).sort((a,b)=>languageOrder(a[0],b[0])||b[1]-a[1]).slice(0,5).map(([l])=>l);
   neighbourCache.set(lang,out);return out;
  }
  let canvas=null,state={lens:'atlas',iso:'',lang:'',tag:'',zoom:'',region:'',city:'',query:''},shelfLimit=24,voiceLimit=6,filtersOpen=false,orbitCards=[],searchTimer=0,searchPending=false,countryRequest=null,countryToken=0,searchActive=0,globe=null,composing=false,orbitAnchor=null,orbitShown='';
  const selections=new Map();let selectionIndex='';
  function selection(ix,omit=[]){
   if(selectionIndex!==ix.key){selections.clear();selectionIndex=ix.key;}
   const filter=Object.fromEntries(['zoom','iso','region','city','lang','tag','query'].map(k=>[k,omit.includes(k)?'':state[k]]));
   const key=JSON.stringify(filter);if(selections.has(key))return selections.get(key);
   const q=fold(filter.query),country=D.country(q),tokens=q.split(' ').filter(Boolean);
   const pool=filter.iso?ix.byIso.get(filter.iso)||[]:filter.lang?ix.byLang.get(filter.lang)||[]:filter.tag?ix.byTag.get(filter.tag)||[]:ix.list;
   const list=pool.filter(p=>(!filter.zoom||p.continent===filter.zoom)&&(!filter.iso||p.iso===filter.iso)
    &&(!filter.region||p.regionKey===filter.region)&&(!filter.city||p.cityKey===filter.city)
    &&(!filter.lang||p.langs.includes(filter.lang))&&(!filter.tag||p.tags.includes(filter.tag))
    &&(!q||(country?p.iso===country.iso:tokens.every(token=>p.search.includes(token)))));
   // Selections are shared by map counts, choices and results in this render.
   if(selections.size>24)selections.clear();selections.set(key,list);return list;
  }
  function voices(ix){
   const m=new Map();for(const p of selection(ix,['lang']))for(const l of p.langs)m.set(l,(m.get(l)||0)+1);
   const langs=[...m].sort((a,b)=>languageOrder(a[0],b[0])||b[1]-a[1]);
   const current=adapter.current?.(),mine=current?profile(current).langs:[];
   const tiles=langs.slice(0,voiceLimit).map(([l,n],i)=>`<button type="button" class="sd-voice${i<3?' is-xl':i<9?' is-l':''}${state.lang===l?' is-on':''}${mine.includes(l)?' is-live':''}" data-lang="${esc(l)}" aria-pressed="${state.lang===l}"><span class="sd-script${[...D.nativeName(l)].length>8?' is-long':''}" lang="${esc(l.slice(0,2))}">${esc(D.nativeName(l))}</span><span class="sd-voice-meta">${esc(D.title(l))} · ${n.toLocaleString()}</span></button>`).join('');
   return `<div class="sd-voices">${tiles||'<p class="sd-empty">No languages in this location.</p>'}</div>${langs.length>voiceLimit?'<button type="button" class="sd-more" data-more-voices>More languages</button>':''}`;

  }
  function orbit(ix){
   orbitCards=[];
   const selected=selection(ix),candidate=orbitAnchor||adapter.current?.();
   const anchorRaw=selected.find(p=>p.raw===candidate)?.raw||selected[0]?.raw;if(!anchorRaw)return '<p class="sd-empty">No matches in this location and language.</p>';
   const anchor=profile(anchorRaw);orbitShown=anchor.key;const pool=selected.slice(0,2500);
   const ring=related(anchorRaw,{limit:24,pool,lambda:.6});orbitCards=ring.map(r=>profile(r.item));
   const rings=[ring.slice(0,6),ring.slice(6,14),ring.slice(14,24)],R=[118,200,280],size=640,cx=size/2;
   const node=(r,i,n,radius,k)=>{const a=-Math.PI/2+i*2*Math.PI/n+(k*.35),x=cx+Math.cos(a)*radius,y=cx+Math.sin(a)*radius,s=[30,24,19][k];const p=profile(r.item);
    return `<g class="sd-orb" role="button" tabindex="0" data-key="${esc(r.key)}" data-reason="${esc(r.reason)}" aria-label="${esc(p.title)}: ${esc(r.reason)}" transform="translate(${x.toFixed(1)} ${y.toFixed(1)})"><circle r="${s+3}" class="sd-orb-ring"/><image href="${esc(art(r.item))}" x="${-s}" y="${-s}" width="${s*2}" height="${s*2}" clip-path="url(#${uid}-c${k})" preserveAspectRatio="xMidYMid slice"/></g>`;};
   const body=rings.map((list,k)=>list.map((r,i)=>node(r,i,list.length,R[k],k)).join('')).join('');
   return `<div class="sd-orbit"><svg viewBox="0 0 ${size} ${size}" role="group" aria-label="${esc(nouns)} similar to ${esc(anchor.title)}"><defs>${[30,24,19].map((s,k)=>`<clipPath id="${uid}-c${k}"><circle r="${s}"/></clipPath>`).join('')}<clipPath id="${uid}-core"><circle r="48"/></clipPath></defs>${R.map((r,k)=>`<circle class="sd-ring" cx="${cx}" cy="${cx}" r="${r}"/><text class="sd-ring-label" x="${cx}" y="${cx+r+15}">${['Closest','Similar','Further out'][k]}</text>`).join('')}<g class="sd-core" transform="translate(${cx} ${cx})"><circle r="52"/><image href="${esc(art(anchorRaw))}" x="-48" y="-48" width="96" height="96" clip-path="url(#${uid}-core)" preserveAspectRatio="xMidYMid slice"/></g>${body}</svg><div class="sd-orbit-caption" aria-live="polite"><strong>${esc(anchor.title)}</strong><span>Choose a ${esc(noun)} to play.</span></div></div>`;
  }
  function suggestions(ix){
   const q=fold(state.query);if(!q)return '';
   const exact=D.country(q),tokens=q.split(' '),countries=(D.countries?.()||[]).filter(c=>exact?c.iso===exact.iso:tokens.every(t=>fold(c.name+' '+c.iso).includes(t))).sort((a,b)=>(ix.byIso.get(b.iso)?.length||0)-(ix.byIso.get(a.iso)?.length||0)).slice(0,5);
   const stations=exact?[]:selection(ix).slice(0,Math.max(0,5-countries.length));
   const countryRows=countries.map(c=>`<button type="button" role="option" id="${uid}-option-${c.iso}" data-iso="${c.iso}"><strong>${esc(c.name)}</strong><small>${(ix.byIso.get(c.iso)?.length||0)?(ix.byIso.get(c.iso).length.toLocaleString()+' '+esc(nouns)):'Country'}</small></button>`).join('');
   const stationRows=stations.map(p=>`<button type="button" role="option" class="sd-card sd-search-station" id="${uid}-option-${esc(p.key)}" data-key="${esc(p.key)}" aria-label="Play ${esc(p.title)}"><strong>${esc(p.title)}</strong><small>${esc(D.countryByIso(p.iso)?.name||D.title(p.langs[0])||noun)}</small></button>`).join('');
   return countryRows+stationRows||'<p class="sd-empty">No matches</p>';
  }
  function shelf(ix){
   const active=state.iso||state.lang||state.tag||state.region||state.city||state.lens==='orbit';
   if(!active||state.query)return '';
   const list=selection(ix),ranked=state.lens==='orbit'?orbitCards:list;
   const title=state.iso?D.countryByIso(state.iso)?.name:state.lang?D.nativeName(state.lang):state.lens==='orbit'?'Similar picks':'Results';
   const subtitle=[state.region&&placeTitle(state.region),state.city&&placeTitle(state.city)].filter(Boolean).join(' · ');
   const notice=countryNotice(),filterCount=['lang','tag','region','city'].filter(k=>state[k]).length;
   let fields='';
   if(filtersOpen){
    const languages=new Map(),tags=new Map(),regions=new Map(),cities=new Map();
    const add=(m,k,label)=>{if(!k)return;const row=m.get(k)||{label,n:0};row.n++;m.set(k,row);};
    for(const p of selection(ix,['lang','tag']))for(const l of p.langs)add(languages,l,D.nativeName(l)+(D.nativeName(l)!==D.title(l)?' · '+D.title(l):''));
    for(const p of selection(ix,['tag']))for(const tag of p.tags)add(tags,tag,D.title(tag));
    for(const p of selection(ix,['lang','tag','region','city']))add(regions,p.regionKey,placeTitle(p.region));
    for(const p of selection(ix,['lang','tag','city']))add(cities,p.cityKey,placeTitle(p.city));
    const field=(key,label,rows,first)=>{if(state[key]&&!rows.has(state[key]))rows.set(state[key],{label:key==='lang'?D.title(state[key]):placeTitle(state[key]),n:0});return `<label>${label}<select aria-label="${label}" data-discovery-filter="${key}"><option value="">${first}</option>${[...rows].sort((a,b)=>(key==='lang'?languageOrder(a[0],b[0]):0)||b[1].n-a[1].n).map(([value,row])=>`<option value="${esc(value)}"${state[key]===value?' selected':''}>${esc(row.label)} (${row.n.toLocaleString()})</option>`).join('')}</select></label>`;};
    fields=field('lang','Language',languages,'All languages')+field('tag','Category',tags,'All categories')+(state.iso&&regions.size?field('region','State / region',regions,'All regions'):'')+(state.iso&&cities.size?field('city','City',cities,'All cities'):'')+(state.iso&&!regions.size&&!cities.size?'<p class="sd-location-note">Location detail is not supplied.</p>':'')+(filterCount?'<button type="button" data-reset-filters>Clear filters</button>':'');
   }
   const cards=ranked.slice(0,shelfLimit).map(p=>`<button type="button" class="sd-card" data-key="${esc(p.key)}" aria-label="Play ${esc(p.title)}"><strong>${esc(p.title)}</strong><small>${esc([p.langs[0]&&D.title(p.langs[0]),p.tags[0]&&D.title(p.tags[0])].filter(Boolean).join(' · '))}</small><span aria-hidden="true">▶</span></button>`).join('');
   return `<div class="sd-detail-head"><div><h3 id="${uid}-detail-title">${esc(title||'Results')}</h3><p>${subtitle?esc(subtitle)+' · ':''}${ranked.length.toLocaleString()} ${esc(ranked.length===1?noun:nouns)}</p></div><button type="button" data-close-place aria-label="Close place">×</button></div><div class="sd-detail-tools"><button type="button" data-toggle-filters aria-expanded="${filtersOpen}" aria-controls="${uid}-filters">Filters${filterCount?' ('+filterCount+')':''}</button></div><div id="${uid}-filters" class="sd-filter-panel"${filtersOpen?'':' hidden'}>${fields}</div>${notice}<div class="sd-cards">${cards||(!notice?`<p class="sd-empty">No ${esc(nouns)} loaded</p>`:'')}</div>${ranked.length>shelfLimit?`<button type="button" class="sd-more" data-more>More ${esc(nouns)}</button>`:''}`;
  }
  let canvasKey='',canvasVisible=false,canvasAnchor='';
  function chooseCountry(iso){const country=D.countryByIso(iso);if(!country)return;Object.assign(state,{lens:'atlas',iso,zoom:country.continent,region:'',city:'',lang:'',tag:'',query:''});shelfLimit=24;filtersOpen=false;searchActive=0;renderCanvas();ensureCountry();canvas.querySelector('.sd-detail-head h3')?.focus({preventScroll:true});}
  function renderCanvas(){
   if(!canvas?.isConnected||searchPending||composing)return;const ix=build();canvasKey=ix.key;const current=adapter.current?.();canvasAnchor=current?adapter.key(current):'';
   if(!canvas.querySelector('[data-discovery-search]')){
    canvas.innerHTML=`<div class="sd-head sd-sr-only"><h2>Explore</h2><p data-discovery-stats></p></div><div class="sd-earth-scene"><div class="sd-earth-host" data-earth-host></div><div class="sd-earth-toolbar"><label><span class="sd-sr-only">Search countries, states, cities or ${esc(nouns)}</span><input type="search" role="combobox" aria-autocomplete="list" aria-controls="${uid}-options" aria-expanded="false" data-discovery-search autocomplete="off" placeholder="Search Earth" maxlength="160"></label><label class="sd-view"><span class="sd-sr-only">Explore view</span><select aria-label="Explore view" data-explore-view><option value="atlas">Globe</option><option value="voices">Voices</option><option value="orbit">Orbit</option></select></label></div><div class="sd-search-options" id="${uid}-options" role="listbox" aria-label="Search results" data-search-options hidden></div><p class="sd-search-status sd-sr-only" data-search-status role="status" aria-live="polite"></p><div class="sd-alternate" data-alternate hidden></div><section class="sd-shelf sd-result-panel" data-result-panel aria-label="${esc(D.title(nouns))} results" hidden></section><div class="sd-earth-controls"><button type="button" data-earth-zoom="in" aria-label="Zoom in">+</button><button type="button" data-earth-zoom="out" aria-label="Zoom out">−</button></div><a class="sd-earth-credit" href="https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/" target="_blank" rel="noopener noreferrer" title="Historical NASA Blue Marble imagery; country picking uses Natural Earth geometry.">NASA Earth Observatory</a></div>`;
    globe=Earth.create(canvas.querySelector('[data-earth-host]'),chooseCountry);
   }
   canvas.querySelector('[data-discovery-stats]').textContent=ix.list.length.toLocaleString()+' '+nouns+' · '+ix.byIso.size+' countries';
   const input=canvas.querySelector('[data-discovery-search]');if(input.value!==state.query)input.value=state.query;
   const options=canvas.querySelector('[data-search-options]');options.innerHTML=suggestions(ix);options.hidden=!state.query;input.setAttribute('aria-expanded',String(!options.hidden));
   const rows=options.querySelectorAll('[role=option]');searchActive=Math.min(searchActive,Math.max(0,rows.length-1));rows.forEach((row,i)=>row.setAttribute('aria-selected',String(i===searchActive)));if(!options.hidden&&rows[searchActive])input.setAttribute('aria-activedescendant',rows[searchActive].id);else input.removeAttribute('aria-activedescendant');
   const alternate=canvas.querySelector('[data-alternate]');alternate.hidden=state.lens==='atlas';if(state.lens!=='atlas')alternate.innerHTML=state.lens==='voices'?voices(ix):orbit(ix);
   const content=canvas.querySelector('[data-result-panel]'),scroll=content.scrollTop,focused=content.contains(document.activeElement)?document.activeElement:null,focusId=focused?.id,focusData=focused?[...focused.attributes].find(a=>a.name.startsWith('data-')):null,detail=shelf(ix);content.innerHTML=detail;content.hidden=!detail;content.scrollTop=scroll;content.inert=false;content.removeAttribute('aria-busy');content.querySelector('h3')?.setAttribute('tabindex','-1');if(focused){const next=focusId?document.getElementById(focusId):focusData?[...content.querySelectorAll('['+focusData.name+']')].find(e=>e.getAttribute(focusData.name)===focusData.value):null;next?.focus({preventScroll:true});}
   canvas.querySelector('[data-explore-view]').value=state.lens;canvas.querySelector('[data-earth-host]').hidden=state.lens!=='atlas';canvas.querySelector('.sd-earth-controls').hidden=state.lens!=='atlas';canvas.querySelector('.sd-earth-credit').hidden=state.lens!=='atlas';
   canvas.querySelector('.sd-earth-scene').dataset.hasPanel=String(Boolean(detail));canvas.querySelector('.sd-earth-scene').dataset.lens=state.lens;
   globe.setSelection(state.iso,Boolean(detail));globe.setVisible(state.lens==='atlas'&&canvasVisible);canvas.querySelector('[data-search-status]').textContent=state.query?'Matches for “'+state.query+'”':state.iso?(D.countryByIso(state.iso)?.name||'')+' selected':'';
  }
  function selectedCountry(){return state.iso||D.country(state.query)?.iso||'';}
  function ensureCountry(){
   const iso=selectedCountry();if(!iso||!adapter.ensureCountry)return;
   if(countryRequest?.iso===iso&&countryRequest.status==='loading')return;
   const token=++countryToken;countryRequest={iso,status:'loading'};renderCanvas();
   Promise.resolve().then(()=>adapter.ensureCountry(iso)).then(result=>{
    if(token!==countryToken||selectedCountry()!==iso)return;
    countryRequest={iso,status:result?.status||'error'};if(['loaded','partial'].includes(countryRequest.status))catalogueChanged();else renderCanvas();
   },()=>{if(token===countryToken){countryRequest={iso,status:'error'};renderCanvas();}});
  }
  function countryNotice(){
   if(!countryRequest||selectedCountry()!==countryRequest.iso)return '';
   const name=esc(D.countryByIso(countryRequest.iso)?.name||countryRequest.iso),status=countryRequest.status;
   if(status==='loading')return `<p class="sd-country-status" role="status">Loading ${name} stations…</p>`;
   if(['error','cancelled'].includes(status))return `<div class="sd-country-status" role="status">Couldn’t load more stations. <button type="button" class="sd-more" data-retry-country>Retry country</button></div>`;
   if(status==='disabled'&&!selection(build(),['lang','tag']).length)return '<p class="sd-country-status">The world directory is off. Enable it in Station sources.</p>';
   if(status==='empty')return `<p class="sd-country-status" role="status">No working stations returned for ${name}.</p>`;
   return '';
  }
  function flushSearch(){clearTimeout(searchTimer);searchPending=false;renderCanvas();ensureCountry();}
  const playKey=(key,list)=>{const ix=build();const p=ix.list.find(x=>x.key===key);if(p)adapter.play(p.raw,(list||[p]).map(x=>x.raw));};
  function onCanvasClick(event){
   const t=event.target.closest('button,[role="button"]');if(!t||!canvas.contains(t))return;const ix=build();
   if(searchPending)flushSearch();
   if(t.dataset.iso){chooseCountry(t.dataset.iso);return;}
   else if(t.dataset.lang){state.lang=state.lang===t.dataset.lang?'':t.dataset.lang;shelfLimit=24;}
   else if('moreVoices' in t.dataset){voiceLimit+=12;}
   else if('toggleFilters' in t.dataset){filtersOpen=!filtersOpen;}
   else if('resetFilters' in t.dataset){state.lang='';state.tag='';state.region='';state.city='';shelfLimit=24;}
   else if('retryCountry' in t.dataset){ensureCountry();return;}
   else if('closePlace' in t.dataset){Object.assign(state,{iso:'',zoom:'',region:'',city:'',lang:'',tag:'',query:''});countryToken++;countryRequest=null;filtersOpen=false;if(state.lens==='orbit')state.lens='atlas';renderCanvas();canvas.querySelector('[data-discovery-search]').focus({preventScroll:true});return;}
   else if(t.dataset.earthZoom){globe.zoom(t.dataset.earthZoom==='in'?1.2:1/1.2);return;}
   else if('more' in t.dataset){shelfLimit+=24;}
   else if(t.classList.contains('sd-card')){const keys=[...canvas.querySelectorAll('.sd-card')].map(c=>c.dataset.key);const set=new Set(keys);playKey(t.dataset.key,ix.list.filter(p=>set.has(p.key)).sort((a,b)=>keys.indexOf(a.key)-keys.indexOf(b.key)));return;}
   else if(t.classList.contains('sd-orb')){const p=ix.list.find(x=>x.key===t.dataset.key);if(p){orbitAnchor=p.raw;adapter.play(p.raw,[p.raw,...related(p.raw,{limit:24,pool:selection(ix)}).map(r=>r.item)]);}}
   else return;
   renderCanvas();
  }
  function onCanvasHover(event){
   const orb=event.target.closest?.('.sd-orb');const cap=canvas.querySelector('.sd-orbit-caption');if(!orb||!cap)return;
   const p=build().list.find(x=>x.key===orb.dataset.key);if(p)cap.innerHTML=`<strong>${esc(p.title)}</strong><span>${esc(orb.dataset.reason)}</span>`;
  }
  function mountCanvas(el){
   canvas=el;el.classList.add('sd-canvas');el.setAttribute('aria-label','Explore '+nouns);
   const search=event=>{if(event.target.matches('[data-discovery-search]')){state.query=event.target.value.slice(0,160);filtersOpen=false;searchActive=0;Object.assign(state,{zoom:'',iso:'',region:'',city:'',lang:'',tag:''});shelfLimit=24;selections.clear();clearTimeout(searchTimer);searchPending=true;canvas.querySelector('[data-search-options]').hidden=true;canvas.querySelector('[data-result-panel]').hidden=true;event.target.setAttribute('aria-expanded','false');event.target.removeAttribute('aria-activedescendant');canvas.querySelector('[data-search-status]').textContent='Searching…';searchTimer=setTimeout(flushSearch,90);}};
   el.addEventListener('compositionstart',()=>{composing=true;clearTimeout(searchTimer);});el.addEventListener('input',event=>{if(!event.isComposing&&!composing)search(event);});el.addEventListener('compositionend',event=>{composing=false;search(event);});
   el.addEventListener('change',event=>{
    if(event.target.matches('[data-explore-view]')){state.lens=event.target.value;state.query='';orbitAnchor=null;renderCanvas();return;}
    const key=event.target.dataset.discoveryFilter;if(!['lang','tag','region','city'].includes(key))return;state[key]=event.target.value;if(key==='region')state.city='';shelfLimit=24;renderCanvas();canvas.querySelector('[data-discovery-filter="'+key+'"]')?.focus({preventScroll:true});
   });
   el.addEventListener('keydown',event=>{
    if(event.target.matches('[data-discovery-search]')&&['ArrowDown','ArrowUp','Enter','Escape'].includes(event.key)){
     event.preventDefault();event.stopPropagation();if(searchPending)flushSearch();const options=[...canvas.querySelectorAll('[data-search-options] [role=option]')];
     if(event.key==='Escape'){state.query='';renderCanvas();return;}
     if(event.key==='Enter'){options[searchActive]?.click();return;}
     if(options.length){searchActive=(searchActive+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;options.forEach((row,i)=>row.setAttribute('aria-selected',String(i===searchActive)));event.target.setAttribute('aria-activedescendant',options[searchActive].id);}return;
    }
    if(event.key==='Escape'&&!canvas.querySelector('[data-result-panel]').hidden){event.preventDefault();event.stopPropagation();canvas.querySelector('[data-close-place]')?.click();}
   });
   el.addEventListener('click',onCanvasClick);el.addEventListener('pointerover',onCanvasHover);el.addEventListener('focusin',onCanvasHover);

   // Draw only while on screen; the catalogue keeps streaming in meanwhile.
   if('IntersectionObserver' in window)new IntersectionObserver(entries=>{canvasVisible=entries.some(e=>e.isIntersecting);globe?.setVisible(canvasVisible&&state.lens==='atlas');if(canvasVisible&&(canvasKey!==indexKey||!canvas.innerHTML||canvasKey!==build().key))renderCanvas();},{rootMargin:'200px'}).observe(el);
   else{canvasVisible=true;idle(renderCanvas);}
  }

  // ── Queue rail ─────────────────────────────────────────────────────────────
  let rail=null,railSections=[],railKey='',railInputs='';
  function renderQueue(){
   if(!rail?.isConnected)return;const anchor=adapter.current?.()||null;const ix=build(),inputs=ix.key+'|'+(anchor?adapter.key(anchor):'')+'|'+(adapter.recent?.()||[]).slice(0,30).map(adapter.key).join(',')+'|'+(adapter.liked?.()||[]).map(adapter.key).join(',')+'|'+seed;if(inputs===railInputs)return;railInputs=inputs;railSections=queue(anchor);railKey=indexKey;
   const row=r=>{const p=profile(r.item);return `<button type="button" class="sd-row" data-key="${esc(r.key)}"><img alt="" loading="lazy" decoding="async" src="${esc(art(r.item))}"><span><strong>${esc(p.title)}</strong><small>${esc(r.reason)}</small></span></button>`;};
   rail.innerHTML=railSections.length?railSections.map(s=>`<section class="sd-qsec" data-section="${s.id}"><header><h3>${esc(s.title)}</h3>${s.hint?`<small>${esc(s.hint)}</small>`:''}</header>${s.items.map(row).join('')}</section>`).join('')+`<button type="button" class="sd-reshuffle" data-reshuffle>${svgIcon(ICON.shuffle)}Fresh picks</button>`:`<p class="sd-empty">Play a ${esc(noun)} to build a queue of related picks.</p>`;
  }
  function mountQueue(el){
   rail=el;el.classList.add('sd-queue');
   el.addEventListener('click',event=>{const t=event.target.closest('button');if(!t)return;
    if('reshuffle' in t.dataset){seed++;renderQueue();return;}
    const section=railSections.find(s=>s.items.some(r=>r.key===t.dataset.key));if(!section)return;
    const r=section.items.find(x=>x.key===t.dataset.key);adapter.play(r.item,section.items.map(x=>x.item));});
   idle(renderQueue);
  }
  /** Items to play after `raw` when nothing else defines the queue. */
  const nextFor=raw=>queue(raw).flatMap(s=>s.items.map(r=>r.item));
  let pending=0;
  function refresh(){if(pending)return;pending=requestAnimationFrame(()=>{pending=0;renderQueue();const current=adapter.current?.();
   // Orbit follows whatever is playing; a selection made inside Orbit already re-centred it.
   if(state.lens==='orbit'&&current&&adapter.key(current)!==canvasAnchor){orbitAnchor=null;if(canvasVisible)renderCanvas();}
   else if(canvasVisible&&(canvasKey!==indexKey||canvasAnchor!==(current?adapter.key(current):'')))renderCanvas();});}
  let catalogPending=false;
  function catalogueChanged(){if(catalogPending)return;catalogPending=true;idle(()=>{catalogPending=false;catalogRevision++;index=null;selections.clear();const key=build().key;if(railKey!==key)renderQueue();if(canvasVisible&&canvasKey!==key)renderCanvas();});}
  return {related,queue,nextFor,mountCanvas,mountQueue,refresh,catalogueChanged,renderCanvas,state:()=>({...state})};
 }
 window.SterlingDiscovery={create};
})();
