/** Geometry-only snapshots. Never copy control values, visible copy or credentials. */
export type DrawingSlot = { x:number; y:number; width:number; height:number; label:string };
export type DrawingSpec = {
  id:string; title:string; source:string; theme:string; viewport:number;
  values:Record<string,number|null>; slots:DrawingSlot[]; shadow:string;
};
export const DRAWING_DURATION=11;
const numeric=(value:string):number|null => /^-?\d+(?:\.\d+)?px$/.test(value.trim()) ? Number.parseFloat(value) : null;
export function measureDrawing(element:HTMLElement, meta:Pick<DrawingSpec,'id'|'title'|'source'|'theme'>):DrawingSpec {
  const style=getComputedStyle(element), rect=element.getBoundingClientRect();
  const width=numeric(style.width),height=numeric(style.height);
  if(!width || !height || !rect.width || !rect.height) throw new Error('This element has no visible layout box. Choose a rendered component.');
  const scaleX=rect.width/width,scaleY=rect.height/height;
  const border=numeric(style.borderTopWidth);
  const uniform=[style.borderRightWidth,style.borderBottomWidth,style.borderLeftWidth].every(v=>numeric(v)===border);
  const radius=numeric(style.borderTopLeftRadius);
  // First outer shadow only. Multiple/inset shadows remain unknown, never guessed.
  let shadow:number[]|null=style.boxShadow==='none'?[0,0,0,0]:null;
  const stripped=style.boxShadow.replace(/(?:rgba?|hsla?)\([^)]*\)/g,'').replace(/#[\da-f]+/gi,'').trim();
  if(stripped && !stripped.includes(',') && !stripped.includes('inset')) {
    const parts=stripped.split(/\s+/).map(numeric);
    if(parts.length>=2 && parts.length<=4 && parts.every(n=>n!==null)) shadow=[...parts as number[],0,0].slice(0,4);
  }
  const values:DrawingSpec['values']={W:width,H:height,S1:numeric(style.paddingTop),S2:numeric(style.paddingRight),
    S3:numeric(style.paddingBottom),S4:numeric(style.paddingLeft),G:numeric(style.rowGap),B:uniform?border:null,
    R1:radius,R2:radius!==null&&uniform&&border!==null?Math.max(0,radius-border):null,
    X:shadow?.[0]??null,Y:shadow?.[1]??null,BL:shadow?.[2]??null,SP:shadow?.[3]??null,V1:null};
  values.E1=shadow?Math.max(0,shadow[2]+shadow[3]-shadow[1]):null;
  values.E2=shadow?Math.max(0,shadow[2]+shadow[3]+Math.abs(shadow[0])):null;
  values.E3=shadow?Math.max(0,shadow[2]+shadow[3]+shadow[1]):null;
  const slots=[...element.children].filter((child):child is HTMLElement=>child instanceof HTMLElement)
    .filter(child=>!['STYLE','SCRIPT'].includes(child.tagName)).slice(0,8).flatMap(child=>{
      const r=child.getBoundingClientRect();
      if(!r.width || !r.height || getComputedStyle(child).display==='none')return [];
      const control=child.matches('button,a,input,select,textarea');
      return [{x:(r.left-rect.left)/scaleX,y:(r.top-rect.top)/scaleY,width:r.width/scaleX,height:r.height/scaleY,
        label:control?'CONTROL · HUG':child.matches('h1,h2,h3,h4')?'TITLE SLOT · FLEX':child.querySelector('svg')?'LEAD SLOT':'CONTENT SLOT · FILL'}];
    });
  return {...meta,viewport:window.innerWidth,values,slots,shadow:style.boxShadow};
}
export const drawingValue=(n:number|null|undefined):string=>n==null?'[TBD]':new Intl.NumberFormat('en',{maximumFractionDigits:2}).format(n);
export const escapeDrawingText=(value:string):string=>value.replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[char]!));

/** Pure time-based frame renderer, deliberately self-contained for HTML/MP4 export. */
export function applyDrawingFrame(svg:SVGSVGElement,seconds:number):void {
  const t=Math.max(0,Math.min(11,Number.isFinite(seconds)?seconds:11));
  const ease=(v:number)=>{const x=Math.max(0,Math.min(1,v));return x*x*(3-2*x);};
  const w=Number(svg.dataset.ddWidth)||400,h=Number(svg.dataset.ddHeight)||250;
  const keys=[[0,650+w/3,320+Math.min(45,h/3),3.4],[2.3,600+w/2,320+h/2,1.65],
    [4.2,600+w/2,320+h/2,1.65],[7.2,350,790,1.5],[9.2,850,530,1],[11,850,530,1]];
  let a=keys[0],b=keys[1];
  for(let i=1;i<keys.length;i++){a=keys[i-1];b=keys[i];if(t<=b[0])break;}
  const u=ease((t-a[0])/(b[0]-a[0]));
  const cx=a[1]+(b[1]-a[1])*u,cy=a[2]+(b[2]-a[2])*u,z=Math.exp(Math.log(a[3])+(Math.log(b[3])-Math.log(a[3]))*u);
  svg.querySelector('[data-dd-camera]')?.setAttribute('transform',`translate(${850-cx*z} ${530-cy*z}) scale(${z})`);
  svg.querySelectorAll<SVGElement>('[data-dd-start]').forEach(element=>{
    const start=Number(element.dataset.ddStart),p=ease((t-start)/.8);
    element.style.opacity=String(p);
    if(element.hasAttribute('data-dd-draw')){
      element.setAttribute('pathLength','1');element.style.strokeDasharray='1 2';element.style.strokeDashoffset=String(1-p);
      element.style.fillOpacity=String(ease((t-start-.4)/.6));
    }
  });
  svg.querySelectorAll<SVGElement>('[data-dd-layer]').forEach(element=>{
    const layer=Number(element.dataset.ddLayer),p=ease((t-4.2-layer*.12)/2.2);
    element.setAttribute('transform',`matrix(${1-.06*p} ${.17*p} ${-.34*p} ${1-.53*p} ${600-400*p} ${320+(850-layer*52-320)*p})`);
  });
}

export function renderDrawing(spec:DrawingSpec):string {
  const e=escapeDrawingText,v=spec.values,scale=Math.min(2,500/(v.W||500),320/(v.H||320));
  const w=(v.W||500)*scale,h=(v.H||320)*scale,r=Math.min((v.R1||0)*scale,w/2,h/2),x=600,y=320;
  const text=(tx:number,ty:number,value:string,size=13)=>`<text x="${tx}" y="${ty}" font-size="${size}">${e(value)}</text>`;
  const line=(x1:number,y1:number,x2:number,y2:number,extra='')=>`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${extra}/>`;
  const dimH=(x1:number,x2:number,dy:number,label:string)=>`${line(x1,dy,x2,dy,'marker-start="url(#dd-arrow)" marker-end="url(#dd-arrow)"')}${line(x1,dy-12,x1,dy+20)}${line(x2,dy-12,x2,dy+20)}${text((x1+x2)/2-8,dy-9,label)}`;
  const rows:[string,string,string][]=[['W','width',drawingValue(v.W)],['H','height',drawingValue(v.H)],
    ['S1','padding-top',drawingValue(v.S1)],['S2','padding-right',drawingValue(v.S2)],['S3','padding-bottom',drawingValue(v.S3)],['S4','padding-left',drawingValue(v.S4)],
    ['G','row-gap',drawingValue(v.G)],['B','uniform border',drawingValue(v.B)],['R1','outer radius',drawingValue(v.R1)],
    ['R2','max(0, R1 − B)',drawingValue(v.R2)],['X','shadow offset-x',drawingValue(v.X)],['Y','shadow offset-y',drawingValue(v.Y)],
    ['BL','shadow blur',drawingValue(v.BL)],['SP','shadow spread',drawingValue(v.SP)],
    ['E1','max(0, BL+SP−Y)',drawingValue(v.E1)],['E2','max(0, BL+SP+|X|)',drawingValue(v.E2)],['E3','max(0, BL+SP+Y)',drawingValue(v.E3)],['V1','viewport keep-out','[TBD]']];
  const table=rows.map(([code,name,value],index)=>{
    const ry=256+index*27;return `${line(1190,ry+9,1630,ry+9)}${text(1200,ry,code)}${text(1250,ry,name,12)}${text(1530,ry,value,12)}`;
  }).join('');
  const cornerScale=4,cornerR=v.R1===null?48:Math.min(100,(v.R1||0)*cornerScale);
  const cornerB=v.B===null?null:Math.min(20,(v.B||0)*cornerScale);
  const innerR=v.R2===null?null:Math.max(0,cornerR-(cornerB||0));
  const envelopeScale=Math.min(1,260/(v.W||260),100/(v.H||100));
  const ew=(v.W||260)*envelopeScale,eh=(v.H||100)*envelopeScale;
  const es=Math.min(20,(v.E2||0)*envelopeScale),et=Math.min(15,(v.E1||0)*envelopeScale),eb=Math.min(15,(v.E3||0)*envelopeScale);
  const slots=spec.slots.map(slot=>{
    const sx=x+slot.x*scale,sy=y+slot.y*scale,sw=slot.width*scale,sh=slot.height*scale;
    return `<rect class="slot" x="${sx}" y="${sy}" width="${sw}" height="${sh}"/>${sw>30&&sh>18?text(sx+6,sy+Math.min(sh/2+4,20),sw>100?slot.label:slot.label.includes('LEAD')?'LEAD':slot.label.includes('HUG')?'HUG':'FILL',10):''}`;
  }).join('');
  const padL=(v.S4||0)*scale,padR=(v.S2||0)*scale,padT=(v.S1||0)*scale,padB=(v.S3||0)*scale;
  const layers=['CANVAS','CONTAINER','INSET / SURFACE','SLOTS & CONTROLS'].map((label,index)=>`
    <g data-dd-layer="${index}" data-dd-start="${4.2+index*.15}" transform="matrix(.94 .17 -.34 .47 200 ${850-index*52})">
      <rect data-dd-draw data-dd-start="${4.2+index*.15}" x="0" y="0" width="${w}" height="${h}" rx="${r}" fill="${index===0?'url(#dd-hatch)':index%2?'#fff':'#f1f1f1'}"/>
      ${index===3?`<rect class="slot" x="${padL}" y="${padT}" width="${Math.max(0,w-padL-padR)}" height="${Math.max(0,h-padT-padB)}"/>`:''}
    </g><g data-dd-start="6.7">${text(50,864-index*52,`L${index} · ${label}`,11)}${line(160,858-index*52,200,850-index*52)}</g>`).join('');
  return `<svg class="dd-sheet" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1700 1060" role="img" aria-labelledby="dd-title dd-description" data-dd-width="${w}" data-dd-height="${h}">
    <metadata id="dd-measurements">${e(JSON.stringify({source:spec.source,theme:spec.theme,viewport:spec.viewport,values:spec.values}))}</metadata>
    <title id="dd-title">${e(spec.title)} dimensional drawing</title><desc id="dd-description">Measured architecture in CSS pixels. ${rows.map(row=>e(row.join(': '))).join('; ')}. Slots replace content. Unknown values are marked TBD. Exploded layer gaps are schematic.</desc>
    <style>.dd-sheet text{font-family:Arial,Helvetica,sans-serif;fill:#111;stroke:none;font-weight:400}.dd-sheet :is(line,path,rect,circle){stroke:#222;stroke-width:1;vector-effect:non-scaling-stroke}.dd-sheet line{fill:none}.dd-sheet .slot{fill:none;stroke:#666;stroke-dasharray:5 4;stroke-width:.8}.dd-sheet .caption{letter-spacing:1.4px}.dd-sheet .paper{fill:#fff}.dd-sheet .fine{stroke:#aaa}.dd-sheet text{paint-order:stroke;stroke:#fff;stroke-width:2px;stroke-linejoin:round}</style>
    <defs><marker id="dd-arrow" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M10 0L0 5L10 10Z" fill="#222" style="stroke:none"/></marker><pattern id="dd-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#fff" style="stroke:none"/><line x1="0" y1="0" x2="0" y2="7" stroke="#bbb" stroke-width=".6"/></pattern></defs>
    <rect width="1700" height="1060" fill="#fff" style="stroke:none"/>
    <g data-dd-camera>
    <g data-dd-start="7.4"><rect x="26" y="24" width="1648" height="1010" rx="16" fill="none"/>
      ${line(26,174,1674,174)}${line(700,24,700,174)}${line(1040,24,1040,174)}${line(1350,24,1350,174)}
      ${text(48,53,'UI COMPONENT · DIMENSIONAL DRAWING',12)}${text(48,106,spec.title.toUpperCase(),34)}${text(48,146,'ARCHITECTURE ONLY · SLOTS, SPACING, RADII & LAYERS',11)}
      ${text(720,53,'DWG NO. / SHEETS',11)}${text(720,84,`${spec.id} · 1 / 1`,16)}${text(720,123,'UNITS / SCALE',11)}${text(720,151,'CSS PX · SCHEMATIC',14)}
      ${text(1060,53,'REFERENCE',11)}${text(1060,83,`VIEWPORT ${spec.viewport} CSS PX`,13)}${text(1060,123,'APPEARANCE',11)}${text(1060,151,spec.theme,13)}
      ${text(1370,53,'SOURCE',11)}${text(1370,83,spec.source.split('/').at(-1)||'[TBD]',12)}${text(1370,123,'CONTENT',11)}${text(1370,151,'REPLACED BY SLOTS',12)}
    </g>
    <g data-dd-start="7.6">${text(50,219,'NOTES · UNLESS OTHERWISE SPECIFIED',13)}
      ${text(50,253,'[1] READ THE TABLES. DO NOT SCALE FROM SCREEN.',11)}${text(50,281,'[2] VALUES COME FROM THE RENDERED COMPONENT.',11)}${text(50,309,'[3] HUG = CONTENT; FLEX / FILL = REMAINING SPACE.',11)}${text(50,337,'[4] UNKNOWN VALUES STAY [TBD].',11)}${text(50,365,'[5] EXPLODED Z GAPS ARE SCHEMATIC.',11)}${text(50,393,'[6] SHADOW ENVELOPE USES ONE OUTER SHADOW.',11)}
    </g>
    <g data-dd-start="0"><rect data-dd-draw data-dd-start="0" x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="#fff" style="stroke-width:1.6"/></g>
    <g data-dd-start="1.1">${slots}<rect class="slot" x="${x+padL}" y="${y+padT}" width="${Math.max(0,w-padL-padR)}" height="${Math.max(0,h-padT-padB)}"/></g>
    <g data-dd-start="2">${dimH(x,x+w,y-36,'W')}${dimH(x,x+padL,y+h+32,'S4')}${dimH(x+w-padR,x+w,y+h+32,'S2')}
      ${line(x-30,y,x-30,y+h,'marker-start="url(#dd-arrow)" marker-end="url(#dd-arrow)"')}${text(x-51,y+h/2,'H')}${!spec.slots.length&&w>150&&h>50?text(x+padL+6,y+padT+18,'CONTENT SLOT · FILL',11):''}${text(x,y+h+67,'PLAN VIEW · PROPORTIONAL SCHEMATIC',12)}
      <circle cx="${x+r}" cy="${y+r}" r="20" fill="none" stroke-dasharray="4 3"/>${text(x+r+26,y+r-20,'DETAIL C · R1',11)}
    </g>
    <g data-dd-start="7.8">${text(1190,219,'VARIABLES · CSS PX',13)}<rect x="1190" y="232" width="440" height="${rows.length*27+8}" fill="none"/>${line(1240,232,1240,240+rows.length*27)}${line(1510,232,1510,240+rows.length*27)}${table}</g>
    <g data-dd-start="7.9">${text(90,459,'SHADOW ENVELOPE · SCHEMATIC',12)}<rect x="100" y="490" width="${ew+es*2}" height="${eh+et+eb}" fill="url(#dd-hatch)" stroke-dasharray="10 3 2 3"/><rect x="${100+es}" y="${490+et}" width="${ew}" height="${eh}" rx="${Math.min((v.R1||0)*envelopeScale,ew/2,eh/2)}" fill="#fff"/>${text(106,656,'E1 = MAX(0, BL + SP − Y)',11)}${text(106,680,'E2 / E3: SEE TABLE',11)}</g>
    ${layers}
    <g data-dd-start="8.2">${text(160,1010,'EXPLODED VIEW · Z GAPS NOT TO SCALE',12)}
      ${text(770,761,'DETAIL C · NESTED CORNER',13)}<path d="M770 798 V${976-cornerR} Q770 976 ${770+cornerR} 976 H950" fill="none" style="stroke-width:2"/>${innerR!==null&&cornerB!==null&&cornerB>0?`<path d="M${770+cornerB} 798 V${976-cornerB-innerR} Q${770+cornerB} ${976-cornerB} ${770+cornerB+innerR} ${976-cornerB} H950" fill="none"/>`:""}
      ${text(806,835,'R1',14)}${text(806,865,'B',14)}${text(806,897,'R2 = MAX(0, R1 − B)',12)}${text(770,1010,'ENLARGED · PROPORTIONAL SCHEMATIC',11)}
      <rect x="1190" y="826" width="440" height="165" fill="url(#dd-hatch)"/><rect x="1230" y="861" width="360" height="95" fill="#fff" stroke-dasharray="8 4"/>${text(1250,897,'VIEWPORT PLACEMENT',14)}${text(1250,925,'V1 / KEEP-OUT · [TBD]',13)}
    </g>
    </g>
  </svg>`;
}

export function drawingHtml(spec:DrawingSpec):string {
  const svg=renderDrawing(spec),name=escapeDrawingText(spec.title);
  // The renderer closes over no application state and is safe to seek directly.
  return `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${name} · Dimensional Drawing</title><style>body{margin:0;background:#fff;color:#111;font:14px Arial;color-scheme:light}svg{display:block;width:100%;height:100%;max-height:100vh}main{height:100vh}nav{position:fixed;bottom:8px;left:8px;background:#fff;border:1px solid #444;padding:8px}button,input{font:inherit}button:focus-visible,input:focus-visible{outline:2px solid #111}</style><main>${svg}</main><nav aria-label="Drawing animation"><button id="play">Play 11 s animation</button> <input id="seek" aria-label="Animation time" type="range" min="0" max="11" step="0.05" value="11"></nav><script>
const apply=${applyDrawingFrame.toString()};const svg=document.querySelector('svg'),seek=document.getElementById('seek'),play=document.getElementById('play');let frame=0;
window.renderDimensionalDrawing=t=>{cancelAnimationFrame(frame);frame=0;play.textContent='Play 11 s animation';apply(svg,t);seek.value=t;};
seek.oninput=()=>window.renderDimensionalDrawing(Number(seek.value));play.onclick=()=>{if(frame){cancelAnimationFrame(frame);frame=0;play.textContent='Play 11 s animation';return;}const start=performance.now();const step=now=>{const t=Math.min(11,(now-start)/1000);apply(svg,t);seek.value=t;if(t<11)frame=requestAnimationFrame(step);else{frame=0;play.textContent='Play 11 s animation';}};play.textContent='Pause animation';frame=requestAnimationFrame(step);};
const motion=matchMedia('(prefers-reduced-motion: reduce)');const update=()=>{if(motion.matches){window.renderDimensionalDrawing(11);play.disabled=true;play.textContent='Reduced motion: use the time slider';}else{play.disabled=false;play.textContent='Play 11 s animation';}};motion.addEventListener('change',update);update();
</script></html>`;
}
