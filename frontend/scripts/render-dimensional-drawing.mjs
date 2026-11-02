#!/usr/bin/env node
/** Encode an exported dimensional-drawing HTML sheet as an MP4, entirely locally.
 * Workflow inspired by enesozturk/dimensional-drawing's MIT headless adapter.
 */
import {readFileSync,existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {spawn,spawnSync} from 'node:child_process';
import {once} from 'node:events';
import {chromium} from 'playwright';

const args=process.argv.slice(2),get=name=>{const index=args.indexOf(name);return index<0?undefined:args[index+1];};
if(args.includes('--help')){console.log('node scripts/render-dimensional-drawing.mjs --input sheet.html --out film.mp4 [--fps 30] [--duration 11] [--overwrite]');process.exit(0);}
const input=get('--input'),output=get('--out'),fps=Number(get('--fps')||30),duration=Number(get('--duration')||11);
if(!input||!output)throw new Error('Provide --input exported-sheet.html and --out film.mp4.');
if(!Number.isInteger(fps)||fps<1||fps>60||!Number.isFinite(duration)||duration<=0||duration>11)throw new Error('FPS must be 1–60; duration must be greater than 0 and at most 11 seconds.');
if(!output.toLowerCase().endsWith('.mp4'))throw new Error('Output must end in .mp4.');
if(existsSync(output)&&!args.includes('--overwrite'))throw new Error('Output already exists. Choose a new path or explicitly pass --overwrite.');
if(spawnSync('ffmpeg',['-version'],{stdio:'ignore'}).status!==0)throw new Error('Install ffmpeg with libx264 support before exporting a film.');
const html=readFileSync(resolve(input),'utf8');
const browser=await chromium.launch({headless:true,...(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH?{executablePath:process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH}:{})});
let encoder,completed=false;
try{
 const page=await browser.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1,reducedMotion:'no-preference'});
 // Exported sheets are self-contained. Never contact brokers, CDNs or a network.
 await page.route('**/*',route=>route.abort());
 await page.setContent(html,{waitUntil:'load'});
 if(!await page.evaluate(()=>typeof window.renderDimensionalDrawing==='function'))throw new Error('Input is not an exported dimensional drawing with a frame renderer.');
 await page.addStyleTag({content:'nav{display:none!important}body{overflow:hidden!important}'});
 encoder=spawn('ffmpeg',['-hide_banner','-loglevel','error',args.includes('--overwrite')?'-y':'-n','-f','image2pipe','-framerate',String(fps),'-i','pipe:0','-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',resolve(output)],{stdio:['pipe','ignore','pipe']});
 let encoderError='';encoder.stderr.on('data',chunk=>{encoderError=(encoderError+chunk.toString()).slice(-8000);});
 const finished=once(encoder,'close');
 void finished.catch(()=>{});
 // Observe stdin failures immediately; a closed encoder must not crash the loop.
 let pipeError;encoder.stdin.on('error',error=>{pipeError=error;});
 const count=Math.ceil(duration*fps);
 for(let i=0;i<count;i++){
  await page.evaluate(time=>window.renderDimensionalDrawing(time),i/fps);
  const png=await page.screenshot({type:'png'});
  if(pipeError)throw pipeError;
  if(!encoder.stdin.write(png))await once(encoder.stdin,'drain');
 }
 encoder.stdin.end();
 const [code]=await finished;
 if(code!==0)throw new Error(`ffmpeg failed: ${encoderError}`);
 completed=true;console.log(`Rendered ${count} frames: ${resolve(output)}`);
}finally{
 if(encoder&&!completed)encoder.kill('SIGTERM');
 await browser.close();
}
