// Run from frontend. Reuse an isolated Playwright fixture's Page as the first argument.
import {fileURLToPath} from 'node:url'
import {mkdir,writeFile} from 'node:fs/promises'
import {resolve} from 'node:path'

const reference = fileURLToPath(new URL('./index.html',import.meta.url))
const styling = ['display','gridTemplateColumns','gap','backgroundColor','borderRadius',
  'padding','fontSize','fontWeight','letterSpacing','lineHeight','color','boxShadow']
const workspaceParts = {
  ARC: ['.three','.hero.lime','.hero.sky','.hero.peach','.big','.inset','.grid','.grid>.card','.chartbox'],
  Space: ['.cinema','.cinema .art','.rail','.cover'],
  Echo: ['.pair','.pair .lime','.pair .peach','.rail','.cover','.player']
}

async function read(root,parts){
  return root.evaluate((el,{parts,styling})=>{
    const out={}
    for(const selector of parts){
      const node=el.querySelector(selector)
      if(!node){out[selector]=null;continue}
      const css=getComputedStyle(node)
      out[selector]=Object.fromEntries(styling.map(k=>[k,css[k]]))
      out[selector].width=node.getBoundingClientRect().width
    }
    return out
  },{parts,styling})
}

// navigate must select Studio, reset to the requested workspace home, and await fixture readiness.
// For an iframe, pass a root locator for its content via mediaRoot.
export async function compareStudio(page,navigate,{workspace='ARC',width=1440,height=900,
  dest='test-results/studio-parity',mediaRoot}={}){
  if(!Object.hasOwn(workspaceParts,workspace))throw Error('Unknown workspace')
  const referencePage=await page.context().newPage()
  const before=page.viewportSize()
  const path=resolve(dest,workspace+'-'+width+'x'+height)
  await mkdir(path,{recursive:true})
  try {
    await page.setViewportSize({width,height})
    await referencePage.setViewportSize({width,height})
    await referencePage.goto(new URL('./index.html',import.meta.url).href)
    await referencePage.getByRole('button',{name:workspace,exact:true}).click()
    await navigate(page,workspace)
    const actual=page.locator('[data-studio-preview="v1"]:visible').first()
    await actual.waitFor({state:'visible',timeout:8000})
    const expected=referencePage.locator('#app')
    for(const [label,target] of [['target',referencePage],['actual',page]]){
      await target.evaluate(()=>document.fonts.ready.then(()=>undefined))
      await target.screenshot({path:resolve(path,label+'.png'),animations:'disabled'})
    }
    const common=['header','.layout','aside','main','main h1','.dock']
    const extra=workspaceParts[workspace]
    const want=await read(expected,[...common,...extra])
    const have={...await read(actual,common),...await read(mediaRoot||actual,extra)}
    const changes=[]
    for(const [selector,values] of Object.entries(want)){
      if(!values||!have[selector]){changes.push({selector,error:'Missing '+(!values?'reference':'implementation')});continue}
      if(values.display==='none'&&have[selector].display==='none')continue
      for(const [property,value] of Object.entries(values)){
        const got=have[selector][property]
        if(property==='width'?Math.abs(got-value)>1:got!==value)
          changes.push({selector,property,expected:value,actual:got})
      }
    }
    await writeFile(resolve(path,'comparison.json'),JSON.stringify({reference,workspace,width,height,changes},null,2))
    if(changes.length)throw Error(changes.length+' Studio differences. See '+path)
  } finally {
    await referencePage.close()
    if(before)await page.setViewportSize(before)
  }
}

/** Atlas reviews compare native viewports without equating different source data.
 * Original strict preview comparison above remains available unchanged. */
export async function compareDesignView(page,{referenceURL,width,height,dest,referencePage:sharedReference}){
  const referencePage=sharedReference||await page.context().newPage()
  await mkdir(dest,{recursive:true})
  try{
    await page.setViewportSize({width,height})
    await referencePage.setViewportSize({width,height})
    await referencePage.goto(referenceURL)
    await referencePage.locator('h1').first().waitFor()
    await Promise.all([page.evaluate(()=>document.fonts.ready.then(()=>undefined)),referencePage.evaluate(()=>document.fonts.ready.then(()=>undefined))])
    for(const [name,target] of [['actual',page],['design',referencePage]])await target.screenshot({path:resolve(dest,name+'.png'),animations:'disabled'})
    const inspect=target=>target.locator('h1:visible').first().evaluate(el=>{const s=getComputedStyle(el),r=el.getBoundingClientRect();return {text:el.textContent,fontFamily:s.fontFamily,fontSize:s.fontSize,fontWeight:s.fontWeight,letterSpacing:s.letterSpacing,x:r.x,y:r.y,documentOverflow:document.documentElement.scrollWidth-innerWidth}})
    const actual=await inspect(page),design=await inspect(referencePage)
    const report={width,height,referenceURL,actual,design,limits:'Illustrative reference values and intercepted application reads differ. Geometry and visual review are not pixel parity or runtime acceptance.'}
    await writeFile(resolve(dest,'comparison.json'),JSON.stringify(report,null,2))
    return report
  }finally{if(!sharedReference)await referencePage.close()}
}
