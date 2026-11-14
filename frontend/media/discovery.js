/* SterlingDiscovery: one relatedness engine and one exploration surface for
   both Radio and TV. Each player passes an adapter (how to read an item, play
   it, and who is current); nothing here knows about streams or storage.

   - Smart queue: "More like this" is diversified (MMR) so it is never ten
     stations of one network, plus "same language, new sound" and "same sound,
     elsewhere" sections. Every pick carries the reason it was chosen.
   - Explore: country-labelled Earth and flat map layers, compact search,
     and state-grouped results in an adjustable panel above the mini-player. */
(()=>{
 const D=window.SterlingDiscoveryData;if(!D)return;
 const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const fold=value=>String(value||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').trim().toLowerCase().replace(/\s+/g,' ');
 const placeTitle=value=>D.title(String(value||'').toLocaleLowerCase());
 const languageOrder=(a,b)=>Number(b==='telugu')-Number(a==='telugu');
 const idle=fn=>(window.requestIdleCallback||(cb=>setTimeout(cb,30)))(fn,{timeout:600});
 // Sterling Glyphs (CSS masks from /media/glyphs.css).
 const svgIcon=name=>`<i class="sg sg-${name}" aria-hidden="true"></i>`;

 // The geographic renderer is independent of station indexes and playback.
 const Earth=(()=>{
  const RAD=Math.PI/180,clamp=(n,a,b)=>Math.max(a,Math.min(b,n)),wrap=n=>((n+180)%360+360)%360-180;
  function basis(lon,lat){const a=lon*RAD,b=lat*RAD,sa=Math.sin(a),ca=Math.cos(a),sb=Math.sin(b),cb=Math.cos(b);return [ca,0,-sa,-sb*sa,cb,-sb*ca,cb*sa,sb,cb*ca];}
  function project(lat,lon,view){const m=basis(view.lon,view.lat),a=lon*RAD,b=lat*RAD,w=[Math.cos(b)*Math.sin(a),Math.sin(b),Math.cos(b)*Math.cos(a)];return {x:w[0]*m[0]+w[1]*m[1]+w[2]*m[2],y:w[0]*m[3]+w[1]*m[4]+w[2]*m[5],z:w[0]*m[6]+w[1]*m[7]+w[2]*m[8]};}
  function unproject(x,y,view){const z2=1-x*x-y*y;if(z2<0)return null;const z=Math.sqrt(z2),m=basis(view.lon,view.lat),w=[m[0]*x+m[3]*y+m[6]*z,m[1]*x+m[4]*y+m[7]*z,m[2]*x+m[5]*y+m[8]*z];return {lat:Math.asin(clamp(w[1],-1,1))/RAD,lon:Math.atan2(w[0],w[2])/RAD};}
  const mercator=(lat,lon)=>({x:(lon+180)/360,y:(1-Math.asinh(Math.tan(Math.max(-85.0511,Math.min(85.0511,lat))*RAD))/Math.PI)/2});
  const inverse=(x,y)=>({lon:wrap(x*360-180),lat:Math.atan(Math.sinh(Math.PI*(1-2*y)))/RAD});
  const countryArea=new Map((D.earthRegions||[]).map(([iso,polys])=>[iso,polys.reduce((sum,rings)=>sum+Math.abs(rings[0].reduce((a,p,i,r)=>{const q=r[(i+1)%r.length];let delta=q[0]-p[0];if(delta>180)delta-=360;if(delta< -180)delta+=360;return a+delta*(q[1]+p[1]);},0))/2,0)]));
  let geometry=null;
  function regions(){if(geometry)return geometry;return geometry=(D.earthRegions||[]).filter(([iso])=>D.countryByIso(iso)).map(([iso,polys])=>[iso,polys.map(poly=>poly.map(ring=>{let last=ring[0][0];const points=ring.map(([lng,lat])=>{let lon=lng;while(lon-last>180)lon-=360;while(lon-last< -180)lon+=360;last=lon;return [lon,lat];});const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);return {points,minX:Math.min(...xs),maxX:Math.max(...xs),minY:Math.min(...ys),maxY:Math.max(...ys)};}))]);}
  function contains(ring,lon,lat){const x=lon+360*Math.round(((ring.minX+ring.maxX)/2-lon)/360);if(x<ring.minX||x>ring.maxX||lat<ring.minY||lat>ring.maxY)return false;let hit=false;const p=ring.points;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>lat)!==(yj>lat)&&x<(xj-xi)*(lat-yi)/(yj-yi)+xi)hit=!hit;}return hit;}
  function countryAt(lat,lon){for(const [iso,polys] of regions())if(polys.some(poly=>contains(poly[0],lon,lat)&&!poly.slice(1).some(r=>contains(r,lon,lat))))return iso;return '';}
  function create(host,onCountry){
   let canvas,gl=null,ctx=null,program=null,texture=null,uniforms=null,pixels=null,imageReady=false,frame=0,active=true,animation=null,selection='',panel=false,disposed=false,lastSoftware=0;
   const view={lon:65,lat:18,zoom:1},pointers=new Map(),inputCleanups=[],tiles=new Map();let style='earth',flatZoom=2.5,tileTimer=0,tileId=0;const tilePrefix=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2,8),pendingTiles=new Map();
   const overlay=document.createElement('canvas');overlay.className='sd-geography-overlay';overlay.setAttribute('aria-hidden','true');let ink=null;try{ink=overlay.getContext('2d');}catch{}
   const tileNotice=document.createElement('span');tileNotice.className='sd-tile-notice';tileNotice.hidden=true;tileNotice.innerHTML='Tiles unavailable · outlines available <button type="button" data-retry-map>Retry</button>';host.append(overlay,tileNotice);let gesture=null,multi=false,moved=false;
   const marker=document.createElement('span');marker.className='sd-earth-marker';marker.hidden=true;marker.setAttribute('aria-hidden','true');
   const hover=document.createElement('span');hover.className='sd-earth-hover';hover.hidden=true;
   const fallback=document.createElement('p');fallback.className='sd-earth-unavailable';fallback.hidden=true;fallback.textContent='Globe unavailable. Search for a country.';
   host.append(marker,hover,fallback);
   const image=new Image();image.decoding='async';
   const reduced=()=>window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
   function layout(){const w=Math.max(1,host.clientWidth||600),h=Math.max(1,host.clientHeight||500),mobile=w<700,detail=host.parentElement?.querySelector('[data-result-panel]'),size=panel&&detail&&!detail.hidden?detail.getBoundingClientRect():null,side=size&&!mobile?size.width+28:0,bottom=size&&mobile?size.height:0;return {w,h,cx:(w-side)/2,cy:(h-bottom)/2+(mobile?16:8),r:Math.max(40,Math.min(w-side,h-bottom)*.405)*view.zoom};}
   function screen(lat,lon,b){if(style==='earth'){const p=project(lat,lon,view);return {x:b.cx+p.x*b.r,y:b.cy-p.y*b.r,z:p.z};}const c=mercator(view.lat,view.lon),p=mercator(lat,lon),scale=256*2**flatZoom,dx=p.x-c.x;return {x:b.cx+(dx-Math.round(dx))*scale,y:b.cy+(p.y-c.y)*scale,z:1};}
   function pathRing(ring,b,fill=false){let open=false,visible=0,previous=null;for(const [lon,lat] of ring){const p=screen(lat,lon,b);if(style==='earth'&&p.z<=0){if(open&&!fill)open=false;previous=p;continue;}if(!open){ink.moveTo(p.x,p.y);open=true;}else if(style!=='earth'&&previous&&Math.abs(p.x-previous.x)>256*2**flatZoom/2){ink.moveTo(p.x,p.y);}else ink.lineTo(p.x,p.y);previous=p;visible++;}if(fill&&visible>2)ink.closePath();}
   function tileURL(z,x,y){if(style==='map')return `https://tile.openstreetmap.org/${z}/${x}/${y}.png`;const layer=style==='satellite'?'BlueMarble_NextGeneration':'ASTER_GDEM_Greyscale_Shaded_Relief',level=style==='satellite'?8:12;return `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/${layer}/default/GoogleMapsCompatible_Level${level}/${z}/${y}/${x}.${style==='satellite'?'jpeg':'jpeg'}`;}
   function drawTiles(b){const z=Math.min(style==='satellite'?8:style==='terrain'?12:18,Math.floor(flatZoom)),n=2**z,k=2**(flatZoom-z),unit=256*k,c=mercator(view.lat,view.lon),left=b.cx-c.x*n*unit,top=b.cy-c.y*n*unit;let failed=0,needed=0;const wanted=[],visibleW=panel&&b.w>=700?b.cx*2:b.w,visibleH=panel&&b.w<700?(b.cy-16)*2:b.h;
    for(let y=Math.max(0,Math.floor(-top/unit));y<=Math.min(n-1,Math.floor((visibleH-top)/unit));y++)for(let x=Math.floor(-left/unit);x<=Math.floor((visibleW-left)/unit);x++){
     const xx=((x%n)+n)%n,url=tileURL(z,xx,y);needed++;let entry=tiles.get(url);if(!entry){entry={image:null,status:'waiting',at:0,url};tiles.set(url,entry);}entry.at=performance.now();if(entry.status==='ready')ink.drawImage(entry.image,left+x*unit,top+y*unit,unit+.5,unit+.5);else if(entry.status==='error')failed++;else wanted.push(entry);
    }
    // Request only the current viewport after gestures settle, with bounded concurrency/cache.
    clearTimeout(tileTimer);tileTimer=setTimeout(()=>{if(!active||disposed||style==='earth'||pointers.size)return;for(const t of wanted){if(t.status!=='waiting')continue;if([...tiles.values()].filter(x=>x.status==='loading').length>=6)break;t.status='loading';const img=new Image();t.image=img;img.referrerPolicy='origin';img.decoding='async';const complete=status=>{clearTimeout(t.timeout);t.status=status;if(t.objectURL){URL.revokeObjectURL(t.objectURL);t.objectURL=null;}schedule();};img.onload=()=>complete('ready');img.onerror=()=>complete('error');
       if(t.url.startsWith('https://tile.openstreetmap.org/')&&parent!==window){const id=tilePrefix+'-'+(++tileId),[z,x,y]=t.url.match(/\/(\d+)\/(\d+)\/(\d+)\.png$/).slice(1).map(Number);pendingTiles.set(id,t);t.timeout=setTimeout(()=>{pendingTiles.delete(id);complete('error');},12000);parent.postMessage({type:'sterling.map.osm-tile',id,z,x,y},'*');}else{if(t.url.startsWith('https://tile.openstreetmap.org/')&&!['http:','https:'].includes(location.protocol)){complete('error');continue;}t.timeout=setTimeout(()=>complete('error'),12000);img.src=t.url;}}if(tiles.size>96)for(const [url,t] of [...tiles].sort((a,b)=>a[1].at-b[1].at)){if(tiles.size<=96)break;if(t.status!=='loading')tiles.delete(url);}},140);
    tileNotice.hidden=!(needed&&failed===needed);host.dataset.tileCache=String(tiles.size);
   }
   function drawGeography(b){if(!ink)return;const d=Math.min(devicePixelRatio||1,1.5,1280/b.w);overlay.width=Math.round(b.w*d);overlay.height=Math.round(b.h*d);ink.setTransform(d,0,0,d,0,0);const flat=style!=='earth';
    if(flat){ink.fillStyle=style==='map'?'#dce8ed':'#141d28';ink.fillRect(0,0,b.w,b.h);ink.fillStyle=style==='map'?'#f2f0e9':'#4d625b';for(const [,polys] of D.earthRegions){ink.beginPath();for(const rings of polys)for(const ring of rings)pathRing(ring,b,true);ink.fill('evenodd');}drawTiles(b);}else tileNotice.hidden=true;
    ink.save();if(!flat){ink.beginPath();ink.arc(b.cx,b.cy,b.r,0,Math.PI*2);ink.clip();}
    ink.lineWidth=flat?.6:.65;ink.strokeStyle=style==='map'?'#526c8045':'#e3efff50';
    for(const [iso,polys] of D.earthRegions){ink.beginPath();for(const rings of polys)for(const ring of rings)pathRing(ring,b);ink.stroke();if(iso===selection){ink.beginPath();for(const rings of polys)for(const ring of rings)pathRing(ring,b,true);ink.fillStyle='#ffae3826';ink.fill('evenodd');ink.strokeStyle='#f6c77cb3';ink.lineWidth=1.6;ink.stroke();ink.strokeStyle=style==='map'?'#526c8045':'#e3efff50';ink.lineWidth=flat?.6:.65;}}
    ink.restore();const labels=[],countries=D.countries().sort((a,b)=>Number(b.iso===selection)-Number(a.iso===selection));ink.font='600 11px system-ui';ink.textAlign='center';ink.textBaseline='middle';
    for(const c of countries){const density=flat?(256*2**flatZoom/360):b.r*RAD;if(c.iso!==selection&&(countryArea.get(c.iso)||0)*density*density<900)continue;const p=screen(c.lat,c.lon,b);if(p.z<.25||p.x<25||p.x>b.w-25||p.y<30||p.y>b.h-20)continue;const width=ink.measureText(c.name).width+12;if(labels.some(a=>Math.abs(a.x-p.x)<(a.w+width)/2&&Math.abs(a.y-p.y)<22))continue;labels.push({x:p.x,y:p.y,w:width});ink.lineWidth=3;ink.strokeStyle=style==='map'?'#fffffff0':'#071322e6';ink.strokeText(c.name,p.x,p.y);ink.fillStyle=c.iso===selection?'#be6500':style==='map'?'#283e50':'#fff';if(c.iso===selection&&style!=='map')ink.fillStyle='#ffe0a3';ink.fillText(c.name,p.x,p.y);}
    overlay.dataset.labels=String(labels.length);overlay.dataset.selectedCountry=selection;overlay.dataset.style=style;
   }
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
    if(style==='earth'&&gl){gl.viewport(0,0,w,h);gl.useProgram(program);gl.uniform2f(uniforms.resolution,w,h);gl.uniform2f(uniforms.centre,box.cx*density,(box.h-box.cy)*density);gl.uniform1f(uniforms.radius,box.r*density);gl.uniformMatrix3fv(uniforms.rotation,false,new Float32Array(m));gl.uniform1f(uniforms.ready,imageReady?1:0);gl.drawArrays(gl.TRIANGLES,0,6);}
    else if(style==='earth'&&ctx){
     if(time-lastSoftware<60&&animation){schedule();return;}lastSoftware=time;ensurePixels();const out=ctx.createImageData(w,h),a=out.data,r=box.r*density,cx=box.cx*density,cy=box.cy*density;
     for(let y=0;y<h;y++)for(let x=0;x<w;x++){const at=(y*w+x)*4,nx=(x-cx)/r,ny=(cy-y)/r,d=nx*nx+ny*ny;a[at]=3;a[at+1]=7;a[at+2]=13;a[at+3]=255;if(d>1)continue;const nz=Math.sqrt(1-d),wx=m[0]*nx+m[3]*ny+m[6]*nz,wy=m[1]*nx+m[4]*ny+m[7]*nz,wz=m[2]*nx+m[5]*ny+m[8]*nz;let color=[6,38,66];if(pixels){const u=clamp(Math.floor((Math.atan2(wx,wz)/(Math.PI*2)+.5)*image.width),0,image.width-1),v=clamp(Math.floor((.5-Math.asin(clamp(wy,-1,1))/Math.PI)*image.height),0,image.height-1),i=(v*image.width+u)*4;color=[pixels[i],pixels[i+1],pixels[i+2]];}const shade=.58+.5*Math.max(0,(-.35*nx+.45*ny+nz)/1.15);a[at]=Math.min(255,color[0]*shade);a[at+1]=Math.min(255,color[1]*shade);a[at+2]=Math.min(255,color[2]*shade);}
     ctx.putImageData(out,0,0);
    }
    drawGeography(box);const c=D.countryByIso(selection),p=c?screen(c.lat,c.lon,box):null;marker.hidden=!p||p.z<=0;if(p&&p.z>0){marker.style.left=p.x+'px';marker.style.top=p.y+'px';}
    canvas.dataset.longitude=view.lon.toFixed(2);canvas.dataset.latitude=view.lat.toFixed(2);canvas.dataset.zoom=(style==='earth'?view.zoom:flatZoom).toFixed(2);canvas.dataset.mapStyle=style;if(animation)schedule();
   }
   function pick(clientX,clientY){const r=canvas.getBoundingClientRect(),b=layout();let point;if(style==='earth')point=unproject((clientX-r.left-b.cx)/b.r,(b.cy-(clientY-r.top))/b.r,view);else{const c=mercator(view.lat,view.lon),scale=256*2**flatZoom;point=inverse(c.x+(clientX-r.left-b.cx)/scale,c.y+(clientY-r.top-b.cy)/scale);}return point?countryAt(point.lat,point.lon):'';}
   function zoomBy(factor){animation=null;if(style==='earth')view.zoom=clamp(view.zoom*factor,.85,3.5);else flatZoom=clamp(flatZoom+Math.log2(factor),1,style==='satellite'?8:style==='terrain'?12:18);schedule();}
   function bindInput(){
    canvas.addEventListener('pointerdown',event=>{if(event.button!==0)return;canvas.focus({preventScroll:true});animation=null;pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});canvas.setPointerCapture?.(event.pointerId);multi=pointers.size>1;moved=false;gesture={x:event.clientX,y:event.clientY,lon:view.lon,lat:view.lat,zoom:view.zoom,flatZoom,start:performance.now(),distance:pointers.size===2?distance():0};hover.hidden=true;});
    function distance(){const p=[...pointers.values()];return p.length===2?Math.hypot(p[0].x-p[1].x,p[0].y-p[1].y):0;}
    canvas.addEventListener('pointermove',event=>{
     if(!pointers.has(event.pointerId)){if(event.pointerType==='mouse'){const iso=pick(event.clientX,event.clientY),c=D.countryByIso(iso);hover.hidden=!c;if(c){const r=host.getBoundingClientRect();hover.textContent=c.name;hover.style.left=clamp(event.clientX-r.left+12,8,r.width-140)+'px';hover.style.top=clamp(event.clientY-r.top+12,8,r.height-35)+'px';}}return;}
     pointers.set(event.pointerId,{x:event.clientX,y:event.clientY});if(pointers.size>1){multi=true;moved=true;if(!gesture.distance){gesture.distance=distance();gesture.zoom=view.zoom;}if(style==='earth')view.zoom=clamp(gesture.zoom*distance()/Math.max(1,gesture.distance),.85,3.5);else flatZoom=clamp(gesture.flatZoom+Math.log2(distance()/Math.max(1,gesture.distance)),1,style==='satellite'?8:style==='terrain'?12:18);}else{const dx=event.clientX-gesture.x,dy=event.clientY-gesture.y;if(Math.hypot(dx,dy)>4)moved=true;if(style==='earth'){view.lon=wrap(gesture.lon-dx*.32/view.zoom);view.lat=clamp(gesture.lat+dy*.28/view.zoom,-85,85);}else{const c=mercator(gesture.lat,gesture.lon),p=inverse(c.x-dx/(256*2**flatZoom),clamp(c.y-dy/(256*2**flatZoom),0,1));view.lon=p.lon;view.lat=p.lat;}}schedule();
    });
    const finish=event=>{if(!pointers.has(event.pointerId))return;const select=event.type==='pointerup'&&!moved&&!multi&&performance.now()-gesture.start<700;pointers.delete(event.pointerId);if(select){const iso=pick(event.clientX,event.clientY);if(iso)onCountry(iso);}if(pointers.size){const p=[...pointers.values()][0];gesture={x:p.x,y:p.y,lon:view.lon,lat:view.lat,zoom:view.zoom,flatZoom,start:performance.now(),distance:0};}else gesture=null;};
    canvas.addEventListener('pointerup',finish);canvas.addEventListener('pointercancel',finish);canvas.addEventListener('lostpointercapture',event=>{pointers.delete(event.pointerId);if(!pointers.size)gesture=null;});canvas.addEventListener('pointerleave',()=>{hover.hidden=true;});
    canvas.addEventListener('wheel',event=>{if(document.activeElement!==canvas||event.ctrlKey)return;event.preventDefault();zoomBy(Math.exp(-event.deltaY*.0015));},{passive:false});
    // Own globe navigation before the document's capture-phase playback shortcuts.
    const targetCanvas=canvas,keydown=event=>{if(event.target!==targetCanvas)return;const key=event.key,step=style==='earth'?8/view.zoom:360/(256*2**flatZoom)*80;if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','+','=','-','_','Enter',' ','Home'].includes(key))return;event.preventDefault();event.stopPropagation();animation=null;if(key==='ArrowLeft')view.lon=wrap(view.lon-step);if(key==='ArrowRight')view.lon=wrap(view.lon+step);if(key==='ArrowUp')view.lat=clamp(view.lat+step,-85,85);if(key==='ArrowDown')view.lat=clamp(view.lat-step,-85,85);if(key==='+'||key==='=')zoomBy(1.5);if(key==='-'||key==='_')zoomBy(1/1.5);if(key==='Home'){Object.assign(view,{lon:65,lat:18,zoom:1});flatZoom=2.5;}if(key==='Enter'||key===' '){const iso=countryAt(view.lat,view.lon);if(iso)onCountry(iso);}schedule();};
    window.addEventListener('keydown',keydown,true);inputCleanups.push(()=>window.removeEventListener('keydown',keydown,true));
   }
   initialize();image.onload=()=>{imageReady=true;if(gl){gl.bindTexture(gl.TEXTURE_2D,texture);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);}schedule();};image.onerror=()=>{imageReady=false;schedule();};if(D.earthTexture)image.src=D.earthTexture;
   const receiveTile=event=>{if(event.source!==parent||event.data?.type!=='sterling.map.osm-result')return;const t=pendingTiles.get(event.data.id);if(!t)return;pendingTiles.delete(event.data.id);clearTimeout(t.timeout);if(event.data.ok&&event.data.bytes instanceof ArrayBuffer&&event.data.bytes.byteLength<=1048576){t.objectURL=URL.createObjectURL(new Blob([event.data.bytes],{type:'image/png'}));t.image.src=t.objectURL;}else{t.status='error';schedule();}};window.addEventListener('message',receiveTile);
   const observer=typeof ResizeObserver==='function'?new ResizeObserver(schedule):null;observer?.observe(host);
   return {setSelection(iso,showPanel){panel=Boolean(showPanel);if(selection===iso){schedule();return;}selection=iso||'';const c=D.countryByIso(selection);if(c){flatZoom=4;const to={lon:c.lon,lat:c.lat,zoom:['ru','ca','us','cn','au','br'].includes(c.iso)?1.18:1.5};if(reduced())Object.assign(view,to);else animation={from:{...view},to,delta:wrap(to.lon-view.lon),start:performance.now()};}schedule();},setVisible(value){active=Boolean(value);if(!active&&frame){cancelAnimationFrame(frame);frame=0;}if(active)schedule();},zoom:zoomBy,getView:()=>({...view}),retry(){for(const [key,t] of tiles)if(t.status==='error')tiles.delete(key);schedule();},setStyle(next){if(!['earth','map','satellite','terrain'].includes(next))return;style=next;flatZoom=Math.min(flatZoom,style==='satellite'?8:style==='terrain'?12:18);host.dataset.style=style;schedule();},fit(){if(selection){const c=D.countryByIso(selection);if(c)Object.assign(view,{lon:c.lon,lat:c.lat,zoom:1.5});flatZoom=4;}else{Object.assign(view,{lon:65,lat:18,zoom:1});flatZoom=2.5;}schedule();},destroy(){disposed=true;window.removeEventListener('message',receiveTile);for(const t of pendingTiles.values())clearTimeout(t.timeout);pendingTiles.clear();for(const t of tiles.values())if(t.objectURL)URL.revokeObjectURL(t.objectURL);clearTimeout(tileTimer);inputCleanups.splice(0).forEach(clean=>clean());if(frame)cancelAnimationFrame(frame);observer?.disconnect();if(gl){gl.deleteTexture(texture);gl.deleteProgram(program);}host.replaceChildren();}};
  }
  return {project,unproject,mercator,inverse,countryAt,create};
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
  let canvas=null,state={lens:'atlas',iso:'',lang:'',tag:'',zoom:'',region:'',city:'',query:''},filtersOpen=false,searchTimer=0,searchPending=false,countryRequest=null,countryToken=0,searchActive=0,globe=null,composing=false,searchOpen=false,layersOpen=false,mapStyle='earth',panelSize=42;
  const openStates=new Set(),groupLimits=new Map();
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
  function suggestions(ix){
   const q=fold(state.query);if(!q)return '';
   const exact=D.country(q),tokens=q.split(' '),countries=(D.countries?.()||[]).filter(c=>exact?c.iso===exact.iso:tokens.every(t=>fold(c.name+' '+c.iso).includes(t))).sort((a,b)=>(ix.byIso.get(b.iso)?.length||0)-(ix.byIso.get(a.iso)?.length||0)).slice(0,5);
   const stations=exact?[]:selection(ix).slice(0,Math.max(0,5-countries.length));
   const countryRows=countries.map(c=>`<button type="button" role="option" id="${uid}-option-${c.iso}" data-iso="${c.iso}"><strong>${esc(c.name)}</strong><small>${(ix.byIso.get(c.iso)?.length||0)?(ix.byIso.get(c.iso).length.toLocaleString()+' '+esc(nouns)):'Country'}</small></button>`).join('');
   const stationRows=stations.map(p=>`<button type="button" role="option" class="sd-card sd-search-station" id="${uid}-option-${esc(p.key)}" data-key="${esc(p.key)}" aria-label="Play ${esc(p.title)}"><strong>${esc(p.title)}</strong><small>${esc(D.countryByIso(p.iso)?.name||D.title(p.langs[0])||noun)}</small></button>`).join('');
   return countryRows+stationRows||'<p class="sd-empty">No matches</p>';
  }
  function shelf(ix){
   const active=state.iso||state.lang||state.tag||state.region||state.city;
   if(!active||state.query)return '';
   const ranked=selection(ix);
   const title=state.iso?D.countryByIso(state.iso)?.name:state.lang?D.nativeName(state.lang):'Results';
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
   const groups=new Map();for(const p of ranked){const key=p.regionKey||'';if(!groups.has(key))groups.set(key,{label:p.region?placeTitle(p.region):'Location not supplied',items:[]});groups.get(key).items.push(p);}
   const card=p=>`<button type="button" class="sd-card" data-key="${esc(p.key)}" aria-label="Play ${esc(p.title)}"><strong>${esc(p.title)}</strong><small>${esc([p.city&&placeTitle(p.city),p.langs[0]&&D.title(p.langs[0]),p.tags[0]&&D.title(p.tags[0])].filter(Boolean).join(' · '))}</small><span aria-hidden="true">▶</span></button>`;
   const ordered=[...groups].sort((a,b)=>Number(!a[0])-Number(!b[0])||a[1].label.localeCompare(b[1].label));
   const cards=ordered.map(([key,g])=>{const open=openStates.has(key),limit=groupLimits.get(key)||24;return `<details class="sd-state-group" data-state-group="${esc(key)}"${open?' open':''}><summary id="${uid}-state-${esc(key)}"><span>${esc(g.label)}</span><small>${g.items.length.toLocaleString()}</small></summary>${open?`<div class="sd-cards">${g.items.slice(0,limit).map(card).join('')}</div>${g.items.length>limit?`<button type="button" class="sd-more" data-more-state="${esc(key)}">Show more (${(g.items.length-limit).toLocaleString()})</button>`:''}`:''}</details>`;}).join('');
   return `<div class="sd-panel-grip" data-panel-resize tabindex="0" role="separator" aria-label="Resize results" aria-orientation="horizontal" aria-valuemin="30" aria-valuemax="94" aria-valuenow="${Math.round(panelSize)}"></div><div class="sd-detail-head"><div><h3 id="${uid}-detail-title">${esc(title||'Results')}</h3><p>${subtitle?esc(subtitle)+' · ':''}${ranked.length.toLocaleString()} ${esc(ranked.length===1?noun:nouns)}</p></div><div><button type="button" data-expand-results aria-label="${panelSize>70?'Restore map':'Expand results'}" title="${panelSize>70?'Restore map':'Expand results'}">${svgIcon('maximize')}</button><button type="button" data-close-place aria-label="Close place">×</button></div></div><div class="sd-detail-tools"><button type="button" data-toggle-filters aria-expanded="${filtersOpen}" aria-controls="${uid}-filters">Filters${filterCount?' ('+filterCount+')':''}</button>${ordered.length>1?`<button type="button" data-collapse-states>${openStates.size?'Collapse states':'Expand states'}</button>`:''}</div><div id="${uid}-filters" class="sd-filter-panel"${filtersOpen?'':' hidden'}>${fields}</div>${notice}<div class="sd-state-results">${cards||(!notice?`<p class="sd-empty">No ${esc(nouns)} loaded</p>`:'')}</div>`;
  }
  let canvasKey='',canvasVisible=false,canvasAnchor='';
  function chooseCountry(iso){const country=D.countryByIso(iso);if(!country)return;Object.assign(state,{lens:'atlas',iso,zoom:country.continent,region:'',city:'',lang:'',tag:'',query:''});filtersOpen=false;searchActive=0;searchOpen=false;layersOpen=false;openStates.clear();groupLimits.clear();renderCanvas();ensureCountry();canvas.querySelector('.sd-detail-head h3')?.focus({preventScroll:true});}
  function renderCanvas(){
   if(!canvas?.isConnected||searchPending||composing)return;const ix=build();canvasKey=ix.key;const current=adapter.current?.();canvasAnchor=current?adapter.key(current):'';
   if(!canvas.querySelector('[data-discovery-search]')){
    canvas.innerHTML=`<div class="sd-head sd-sr-only"><h2>Explore</h2><p data-discovery-stats></p></div><div class="sd-explore-feedback" data-explore-feedback role="status" aria-live="polite">Choose a country on the map, or search for a place or ${esc(nouns)}.</div><div class="sd-earth-scene"><div class="sd-earth-host" data-earth-host></div><div class="sd-explore-start" data-explore-start><strong>Discover ${esc(nouns)} worldwide</strong><p>Tap a country on the map to see available ${esc(nouns)}. Use Search for a place, language or name.</p><button type="button" data-open-search>Search ${esc(nouns)} and places</button></div><div class="sd-map-actions"><button type="button" data-open-search aria-label="Search map" aria-expanded="false" title="Search map">${svgIcon('search')}</button><button type="button" data-open-layers aria-label="Map layers" aria-expanded="false" title="Map layers">${svgIcon('layers')}</button><button type="button" data-fit-place aria-label="Recenter map" title="Recenter map">${svgIcon('globe')}</button></div><div class="sd-earth-toolbar" hidden><label><span class="sd-sr-only">Search countries, states, cities or ${esc(nouns)}</span><input type="search" role="combobox" aria-autocomplete="list" aria-controls="${uid}-options" aria-expanded="false" data-discovery-search autocomplete="off" placeholder="Search places or ${esc(nouns)}" maxlength="160"></label><button type="button" data-close-search aria-label="Close map search">×</button></div><div class="sd-map-layers" role="group" aria-label="Map layers" hidden>${[['earth','Earth'],['map','Map'],['satellite','Satellite'],['terrain','Terrain']].map(([key,label])=>`<button type="button" data-map-style="${key}" aria-pressed="${key==='earth'}"><span class="sd-layer-swatch sd-layer-${key}" aria-hidden="true"></span>${label}</button>`).join('')}</div><div class="sd-search-options" id="${uid}-options" role="listbox" aria-label="Search results" data-search-options hidden></div><p class="sd-search-status sd-sr-only" data-search-status role="status" aria-live="polite"></p><section class="sd-shelf sd-result-panel" data-result-panel aria-label="${esc(D.title(nouns))} results" hidden></section><div class="sd-earth-controls"><button type="button" data-earth-zoom="in" aria-label="Zoom in">+</button><button type="button" data-earth-zoom="out" aria-label="Zoom out">−</button></div></div><div class="sd-map-footer"><span class="sd-earth-credit" data-map-credit></span></div>`;
    globe=Earth.create(canvas.querySelector('[data-earth-host]'),chooseCountry);installWorkbench();
   }
   canvas.querySelector('[data-discovery-stats]').textContent=ix.list.length.toLocaleString()+' '+nouns+' · '+ix.byIso.size+' countries';
   const input=canvas.querySelector('[data-discovery-search]');if(input.value!==state.query)input.value=state.query;
   const options=canvas.querySelector('[data-search-options]');options.innerHTML=suggestions(ix);options.hidden=!state.query;input.setAttribute('aria-expanded',String(!options.hidden));
   const rows=options.querySelectorAll('[role=option]');searchActive=Math.min(searchActive,Math.max(0,rows.length-1));rows.forEach((row,i)=>row.setAttribute('aria-selected',String(i===searchActive)));if(!options.hidden&&rows[searchActive])input.setAttribute('aria-activedescendant',rows[searchActive].id);else input.removeAttribute('aria-activedescendant');
   const content=canvas.querySelector('[data-result-panel]'),scroll=content.scrollTop,focused=content.contains(document.activeElement)?document.activeElement:null,focusId=focused?.id,focusData=focused?[...focused.attributes].find(a=>a.name.startsWith('data-')):null,detail=shelf(ix);content.innerHTML=detail;content.hidden=!detail;content.scrollTop=scroll;content.inert=false;content.removeAttribute('aria-busy');content.querySelector('h3')?.setAttribute('tabindex','-1');if(focused){const next=focusId?document.getElementById(focusId):focusData?[...content.querySelectorAll('['+focusData.name+']')].find(e=>e.getAttribute(focusData.name)===focusData.value):null;next?.focus({preventScroll:true});}
   const scene=canvas.querySelector('.sd-earth-scene');scene.dataset.hasPanel=String(Boolean(detail));scene.style.setProperty('--sd-panel-size',panelSize+'%');scene.dataset.basemap=mapStyle;scene.dataset.resultExpanded=String(panelSize>70);
   const guide=canvas.querySelector('[data-explore-start]');if(guide)guide.hidden=Boolean(state.iso||state.query||searchOpen);
   const feedback=canvas.querySelector('[data-explore-feedback]');
   if(feedback) {
    const country=state.iso?D.countryByIso(state.iso)?.name||state.iso:'';
    feedback.textContent=state.query
     ? `Searching “${state.query}” · ${rows.length} matching suggestions · Select a result to explore`
     : country
     ? `Exploring ${country} · ${ix.list.length.toLocaleString()} ${nouns} indexed globally · Choose an item or refine filters`
     : `Explore ${ix.list.length.toLocaleString()} ${nouns} in ${ix.byIso.size} countries. Select a country or open Search.`;
   }
   canvas.querySelector('.sd-earth-toolbar').hidden=!searchOpen;canvas.querySelector('.sd-map-actions [data-open-search]').setAttribute('aria-expanded',String(searchOpen));canvas.querySelector('[data-open-layers]').setAttribute('aria-expanded',String(layersOpen));canvas.querySelector('.sd-map-layers').hidden=!layersOpen;canvas.querySelectorAll('button[data-map-style]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.mapStyle===mapStyle)));
   canvas.querySelector('[data-map-credit]').innerHTML=mapStyle==='map'?'<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a>':`<a href="https://earthdata.nasa.gov/eosdis/science-system-description/eosdis-standard-products" target="_blank" rel="noopener noreferrer">${mapStyle==='terrain'?'NASA/METI ASTER GDEM terrain':mapStyle==='satellite'?'NASA Blue Marble · historical imagery':'NASA Earth Observatory'}</a>`;
   const grip=canvas.querySelector('[data-panel-resize]');grip?.setAttribute('aria-orientation',canvas.clientWidth<700?'horizontal':'vertical');
   globe.setSelection(state.iso,Boolean(detail));globe.setVisible(canvasVisible);canvas.querySelector('[data-search-status]').textContent=state.query?'Matches for “'+state.query+'”':state.iso?(D.countryByIso(state.iso)?.name||'')+' selected':'';
  }
  function setPanelSize(value){panelSize=Math.max(30,Math.min(94,value));const scene=canvas.querySelector('.sd-earth-scene');scene.style.setProperty('--sd-panel-size',panelSize+'%');scene.dataset.resultExpanded=String(panelSize>70);const grip=canvas.querySelector('[data-panel-resize]');grip?.setAttribute('aria-valuenow',String(Math.round(panelSize)));globe.setSelection(state.iso,!canvas.querySelector('[data-result-panel]').hidden);}
  function installWorkbench(){
   const fit=()=>{if(!canvas.isConnected)return;const scene=canvas.querySelector('.sd-earth-scene');if(!scene||!scene.getClientRects().length)return;const top=scene.getBoundingClientRect().top;let bottom=Math.min(innerHeight,window.visualViewport?window.visualViewport.height+window.visualViewport.offsetTop:innerHeight);for(const el of document.querySelectorAll('.solid-sp-miniplayer,.solid-sp-mob-nav,#tv-mobile-mini,#tv-mobile-nav')){const r=el.getBoundingClientRect(),css=getComputedStyle(el);if(r.width&&r.height&&css.display!=='none'&&css.visibility!=='hidden'&&css.position==='fixed')bottom=Math.min(bottom,r.top);}const h=Math.max(180,Math.floor(bottom-Math.max(0,top)-8));canvas.style.setProperty('--sd-scene-height',h+'px');globe.setSelection(state.iso,!canvas.querySelector('[data-result-panel]').hidden);};
   window.addEventListener('resize',fit);window.visualViewport?.addEventListener('resize',fit);if(typeof ResizeObserver==='function'){const ob=new ResizeObserver(fit);ob.observe(canvas);for(const el of document.querySelectorAll('.solid-sp-miniplayer,#tv-mobile-mini'))ob.observe(el);}requestAnimationFrame(fit);
   let drag=null;canvas.addEventListener('pointerdown',event=>{const handle=event.target.closest('[data-panel-resize]');if(!handle)return;event.preventDefault();handle.setPointerCapture(event.pointerId);const b=canvas.querySelector('.sd-earth-scene').getBoundingClientRect();drag={id:event.pointerId,x:event.clientX,y:event.clientY,size:panelSize,b,mobile:b.width<700};});canvas.addEventListener('pointermove',event=>{if(!drag||drag.id!==event.pointerId)return;const delta=drag.mobile?(drag.y-event.clientY)/drag.b.height:(drag.x-event.clientX)/drag.b.width;setPanelSize(drag.size+delta*100);});const stop=()=>{if(drag){drag=null;renderCanvas();}};canvas.addEventListener('pointerup',stop);canvas.addEventListener('pointercancel',stop);canvas.addEventListener('lostpointercapture',stop);
   window.addEventListener('keydown',event=>{if(!canvas.contains(event.target))return;if(event.target.matches('.sd-state-group summary')&&['Enter',' '].includes(event.key)){event.preventDefault();event.stopPropagation();event.target.parentElement.open=!event.target.parentElement.open;return;}if(!event.target.matches('[data-panel-resize]')||!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home','End'].includes(event.key))return;event.preventDefault();event.stopPropagation();setPanelSize(event.key==='Home'?30:event.key==='End'?94:panelSize+(['ArrowUp','ArrowLeft'].includes(event.key)?5:-5));},true);
   canvas.addEventListener('toggle',event=>{const el=event.target;if(!el.matches?.('[data-state-group]'))return;const key=el.dataset.stateGroup;if(openStates.has(key)===el.open)return;if(el.open)openStates.add(key);else openStates.delete(key);renderCanvas();},true);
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
   if('openSearch' in t.dataset||'closeSearch' in t.dataset){searchOpen='openSearch' in t.dataset?!searchOpen:false;layersOpen=false;if(!searchOpen)state.query='';renderCanvas();canvas.querySelector(searchOpen?'input':'.sd-map-actions [data-open-search]').focus({preventScroll:true});return;}
   if('openLayers' in t.dataset){layersOpen=!layersOpen;searchOpen=false;state.query='';renderCanvas();return;}
   if(t.dataset.mapStyle){mapStyle=t.dataset.mapStyle;globe.setStyle(mapStyle);layersOpen=false;renderCanvas();return;}
   if('retryMap' in t.dataset){globe.retry();return;}
   if('fitPlace' in t.dataset){globe.fit();return;}
   if('expandResults' in t.dataset){setPanelSize(panelSize>70?42:94);renderCanvas();return;}
   if('collapseStates' in t.dataset){const groups=canvas.querySelectorAll('[data-state-group]');if(openStates.size)openStates.clear();else for(const g of groups)openStates.add(g.dataset.stateGroup);renderCanvas();return;}
   if('moreState' in t.dataset){const key=t.dataset.moreState;groupLimits.set(key,(groupLimits.get(key)||24)+48);renderCanvas();return;}
   if(t.dataset.iso){chooseCountry(t.dataset.iso);return;}
   else if('toggleFilters' in t.dataset){filtersOpen=!filtersOpen;}
   else if('resetFilters' in t.dataset){state.lang='';state.tag='';state.region='';state.city='';}
   else if('retryCountry' in t.dataset){ensureCountry();return;}
   else if('closePlace' in t.dataset){Object.assign(state,{iso:'',zoom:'',region:'',city:'',lang:'',tag:'',query:''});countryToken++;countryRequest=null;filtersOpen=false;renderCanvas();canvas.querySelector('.sd-map-actions [data-open-search]')?.focus({preventScroll:true});return;}
   else if(t.dataset.earthZoom){globe.zoom(t.dataset.earthZoom==='in'?1.2:1/1.2);return;}
   else if(t.classList.contains('sd-card')){const keys=[...canvas.querySelectorAll('.sd-card')].map(c=>c.dataset.key);const set=new Set(keys);playKey(t.dataset.key,ix.list.filter(p=>set.has(p.key)).sort((a,b)=>keys.indexOf(a.key)-keys.indexOf(b.key)));return;}
   else return;
   renderCanvas();
  }
  function mountCanvas(el){
   canvas=el;el.classList.add('sd-canvas');el.setAttribute('aria-label','Explore '+nouns);
   const search=event=>{if(event.target.matches('[data-discovery-search]')){state.query=event.target.value.slice(0,160);filtersOpen=false;searchActive=0;Object.assign(state,{zoom:'',iso:'',region:'',city:'',lang:'',tag:''});selections.clear();clearTimeout(searchTimer);searchPending=true;canvas.querySelector('[data-search-options]').hidden=true;canvas.querySelector('[data-result-panel]').hidden=true;event.target.setAttribute('aria-expanded','false');event.target.removeAttribute('aria-activedescendant');canvas.querySelector('[data-search-status]').textContent='Searching…';searchTimer=setTimeout(flushSearch,90);}};
   el.addEventListener('compositionstart',()=>{composing=true;clearTimeout(searchTimer);});el.addEventListener('input',event=>{if(!event.isComposing&&!composing)search(event);});el.addEventListener('compositionend',event=>{composing=false;search(event);});
   el.addEventListener('change',event=>{
    const key=event.target.dataset.discoveryFilter;if(!['lang','tag','region','city'].includes(key))return;state[key]=event.target.value;if(key==='region'){state.city='';if(state[key])openStates.add(state[key]);}renderCanvas();canvas.querySelector('[data-discovery-filter="'+key+'"]')?.focus({preventScroll:true});
   });
   el.addEventListener('keydown',event=>{
    if(event.target.matches('[data-discovery-search]')&&['ArrowDown','ArrowUp','Enter','Escape'].includes(event.key)){
     event.preventDefault();event.stopPropagation();if(searchPending)flushSearch();const options=[...canvas.querySelectorAll('[data-search-options] [role=option]')];
     if(event.key==='Escape'){state.query='';searchOpen=false;renderCanvas();canvas.querySelector('.sd-map-actions [data-open-search]').focus();return;}
     if(event.key==='Enter'){options[searchActive]?.click();return;}
     if(options.length){searchActive=(searchActive+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;options.forEach((row,i)=>row.setAttribute('aria-selected',String(i===searchActive)));event.target.setAttribute('aria-activedescendant',options[searchActive].id);}return;
    }
    if(event.key==='Escape'&&!canvas.querySelector('[data-result-panel]').hidden){event.preventDefault();event.stopPropagation();canvas.querySelector('[data-close-place]')?.click();}
   });
   el.addEventListener('click',onCanvasClick);

   // Draw only while on screen; the catalogue keeps streaming in meanwhile.
   if('IntersectionObserver' in window)new IntersectionObserver(entries=>{canvasVisible=entries.some(e=>e.isIntersecting);globe?.setVisible(canvasVisible);if(canvasVisible&&(canvasKey!==indexKey||!canvas.innerHTML||canvasKey!==build().key))renderCanvas();},{rootMargin:'200px'}).observe(el);
   else{canvasVisible=true;idle(renderCanvas);}
  }

  // ── Queue rail ─────────────────────────────────────────────────────────────
  let rail=null,railSections=[],railKey='',railInputs='';
  function renderQueue(){
   if(!rail?.isConnected)return;const anchor=adapter.current?.()||null;const ix=build(),inputs=ix.key+'|'+(anchor?adapter.key(anchor):'')+'|'+(adapter.recent?.()||[]).slice(0,30).map(adapter.key).join(',')+'|'+(adapter.liked?.()||[]).map(adapter.key).join(',')+'|'+seed;if(inputs===railInputs)return;railInputs=inputs;railSections=queue(anchor);railKey=indexKey;
   const row=r=>{const p=profile(r.item);return `<button type="button" class="sd-row" data-key="${esc(r.key)}"><img alt="" loading="lazy" decoding="async" src="${esc(art(r.item))}"><span><strong>${esc(p.title)}</strong><small>${esc(r.reason)}</small></span></button>`;};
   rail.innerHTML=railSections.length?railSections.map(s=>`<section class="sd-qsec" data-section="${s.id}"><header><h3>${esc(s.title)}</h3>${s.hint?`<small>${esc(s.hint)}</small>`:''}</header>${s.items.map(row).join('')}</section>`).join('')+`<button type="button" class="sd-reshuffle" data-reshuffle>${svgIcon('shuffle')}Fresh picks</button>`:`<p class="sd-empty">Play a ${esc(noun)} to build a queue of related picks.</p>`;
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
   if(canvasVisible&&(canvasKey!==indexKey||canvasAnchor!==(current?adapter.key(current):'')))renderCanvas();});}
  let catalogPending=false;
  function catalogueChanged(){if(catalogPending)return;catalogPending=true;idle(()=>{catalogPending=false;catalogRevision++;index=null;selections.clear();const key=build().key;if(railKey!==key)renderQueue();if(canvasVisible&&canvasKey!==key)renderCanvas();});}
  return {related,queue,nextFor,mountCanvas,mountQueue,refresh,catalogueChanged,renderCanvas,state:()=>({...state})};
 }
 window.SterlingDiscovery={create};
})();
