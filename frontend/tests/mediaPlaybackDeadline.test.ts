import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import vm from 'node:vm';
import {describe,it,expect,vi,afterEach} from 'vitest';
const template=(kind:string)=>readFileSync(resolve('..','backend/app/media_templates',kind+'.html'),'utf8');
afterEach(()=>vi.useRealTimers());

function radioEngine(){
 const source=template('radio');
 const engines:any[]=[];
 class Hls {
  static isSupported=()=>true;
  static Events={MANIFEST_PARSED:'manifest',LEVEL_LOADED:'level',ERROR:'error'};
  handlers:Record<string,Function>={};
  constructor(public config:any){engines.push(this);}
  on(name:string,fn:Function){this.handlers[name]=fn;}
  destroy=vi.fn();loadSource=vi.fn();attachMedia=vi.fn();
 }
 const audio={pause:vi.fn(),removeAttribute:vi.fn(),load:vi.fn(),play:vi.fn(()=>Promise.resolve()),canPlayType:()=>'',paused:true,readyState:0};
 const context:any={Date,radioHostActive:true,playbackRevision:0,activeStream:null,catalogItems:[],audio,
  userPaused:false,watchdogTimer:null,hlsInstance:null,radioWorkingStreams:new Map(),radioAttemptedStreams:new Set(),
  radioAttemptUrl:'',appConfig:{qualityProfile:'hifi'},Hls,window:{Hls,matchMedia:()=>({matches:true})},
  navigator:{userAgent:'test'},document:{getElementById:()=>null},setTimeout,clearTimeout,
  safeHaptic:vi.fn(),showToast:vi.fn(),applyAcousticContourToAudio:vi.fn(),updateAmbientColorFromId:vi.fn(),
  getStationIdentityThumbnail:()=>'',syncPlayerUI:vi.fn(),refreshStationArtwork:vi.fn(),updateMediaSession:vi.fn(),
  pendingBootStation:null};
 vm.createContext(context);
 vm.runInContext(source.slice(source.indexOf('    function startPlayback('),source.indexOf('    function refreshNowPlayingArtwork(')),context);
 return {context,audio,engines};
}
describe('media startup and rapid tuning',()=>{
 it('releases old radio connections and ignores stale HLS callbacks',()=>{
  vi.useFakeTimers();const {context:c,audio,engines}=radioEngine();
  const a={id:'a',streamUrl:'https://a/live.m3u8',backupUrls:['https://a/backup.m3u8']};
  const b={id:'b',streamUrl:'https://b/live.m3u8',backupUrls:['https://b/backup.m3u8']};
  c.startPlayback(a);c.startPlayback(b);
  expect(engines[0].destroy).toHaveBeenCalledOnce();expect(audio.load).toHaveBeenCalledTimes(2);
  engines[0].handlers.error(null,{fatal:true});expect(engines).toHaveLength(2);
  engines[1].handlers.error(null,{fatal:true});expect(engines).toHaveLength(3);
  expect(engines[2].loadSource).toHaveBeenCalledWith(b.backupUrls[0]);
  expect(engines[2].config.manifestLoadingMaxRetry).toBe(0);
  engines[1].handlers.error(null,{fatal:true});expect(engines).toHaveLength(3);
 });
 it('fails over a stalled boot station without waiting for a first gesture',()=>{
  vi.useFakeTimers();const {context:c,engines}=radioEngine();
  const station={id:'boot',streamUrl:'https://a/live.m3u8',backupUrls:['https://a/backup.m3u8']};
  c.pendingBootStation=station;c.startPlayback(station,null,true);
  vi.advanceTimersByTime(8000);
  expect(engines).toHaveLength(2);
  expect(engines[1].loadSource).toHaveBeenCalledWith(station.backupUrls[0]);
 });
 it('allows healthy radio manifest progress while bounding total startup time',()=>{
  vi.useFakeTimers();const {context:c,engines}=radioEngine();
  const station={id:'progress',streamUrl:'https://a/live.m3u8',backupUrls:['https://a/backup.m3u8']};
  c.startPlayback(station);
  vi.advanceTimersByTime(6000);engines[0].handlers.manifest();
  vi.advanceTimersByTime(6000);engines[0].handlers.level();
  vi.advanceTimersByTime(6000);engines[0].handlers.level();
  vi.advanceTimersByTime(1999);expect(engines).toHaveLength(1);
  vi.advanceTimersByTime(1);expect(engines).toHaveLength(2);
 });
 it('tries each radio URL once and reuses a previously working backup',()=>{
  vi.useFakeTimers();const {context:c,engines}=radioEngine();
  const station={id:'a',streamUrl:'https://a/live.m3u8',backupUrls:['https://a/backup.m3u8']};
  c.radioWorkingStreams.set('a',station.backupUrls[0]);c.startPlayback(station);
  expect(engines[0].loadSource).toHaveBeenCalledWith(station.backupUrls[0]);
  engines[0].handlers.error(null,{fatal:true});
  expect(engines[1].loadSource).toHaveBeenCalledWith(station.streamUrl);
  engines[1].handlers.error(null,{fatal:true});
  expect(engines).toHaveLength(2);expect(c.userPaused).toBe(true);
 });
 it.each([0,3])('enforces the TV deadline at readyState %i, cancels on playing and stale generations',(readyState)=>{
  vi.useFakeTimers();const source=template('tv');const listeners=new Map<string,Function>();
  const video={readyState,addEventListener:(name:string,fn:Function)=>listeners.set(name,fn),removeEventListener:(name:string)=>listeners.delete(name)};
  const channel={url:'test'},fallback=vi.fn(),hidden=vi.fn();
  const c:any={Date,playbackGeneration:1,activeChannel:channel,tvUserPaused:false,setTimeout,clearTimeout,document:{getElementById:()=>({classList:{add:hidden}})}};
  vm.createContext(c);vm.runInContext(source.slice(source.indexOf('    let tvStartupTimer ='),source.indexOf('    function resetVideoInstance()')),c);
  c.watchTvStartup(channel,video,fallback);vi.advanceTimersByTime(7999);expect(fallback).not.toHaveBeenCalled();
  vi.advanceTimersByTime(1);expect(fallback).toHaveBeenCalledOnce();
  fallback.mockClear();c.watchTvStartup(channel,video,fallback);listeners.get('playing')!();
  vi.advanceTimersByTime(8000);expect(fallback).not.toHaveBeenCalled();expect(hidden).toHaveBeenCalledWith('hidden');
  const progress=c.watchTvStartup(channel,video,fallback);
  vi.advanceTimersByTime(6000);progress();
  vi.advanceTimersByTime(6000);progress();
  vi.advanceTimersByTime(6000);progress();
  vi.advanceTimersByTime(1999);expect(fallback).not.toHaveBeenCalled();
  vi.advanceTimersByTime(1);expect(fallback).toHaveBeenCalledOnce();
  fallback.mockClear();
  c.watchTvStartup(channel,video,fallback);c.playbackGeneration++;vi.advanceTimersByTime(8000);expect(fallback).not.toHaveBeenCalled();
 });
});


describe('Radio runtime recovery after startup',()=>{
 function recoveryHarness(){
  const source=readFileSync(resolve('media','stream-health.js'),'utf8');
  const start=source.indexOf(' function installRadioPlaybackRecovery(){');
  const end=source.indexOf(' window.SterlingStreamHealth=Object.freeze(',start);
  expect(start).toBeGreaterThan(0);expect(end).toBeGreaterThan(start);
  const listeners=new Map<string,Function[]>(),documentListeners=new Map<string,Function[]>();
  const on=(map:Map<string,Function[]>,event:string,fn:Function)=>map.set(event,[...(map.get(event)||[]),fn]);
  const station={id:'r1',streamUrl:'https://radio.test/live',backupUrls:['https://backup.test/live']};
  const audio:any={dataset:{},isConnected:true,paused:false,readyState:2,
   addEventListener:(event:string,fn:Function)=>on(listeners,event,fn),pause:vi.fn()};
  const context:any={Date,setTimeout,clearTimeout,
   config:{kind:'radio'},document:{getElementById:()=>audio,hidden:false,
     addEventListener:(event:string,fn:Function)=>on(documentListeners,event,fn)},
   addEventListener:vi.fn(),radioHostActive:true,userPaused:false,activeStream:station,
   playbackRevision:1,radioAttemptUrl:station.streamUrl,
   radioAttemptedStreams:new Set([station.streamUrl]),switchBackupServer:vi.fn(),
   startPlayback:vi.fn(),showToast:vi.fn()};
  vm.createContext(context);
  vm.runInContext(source.slice(start,end)+'\ninstallRadioPlaybackRecovery();',context);
  const fire=(event:string)=>(listeners.get(event)||[]).forEach(fn=>fn());
  return {context,station,audio,fire,documentListeners};
 }
 it('retunes to an untried backup after a persistent mid-stream stall',()=>{
  vi.useFakeTimers();const {context:c,fire}=recoveryHarness();
  fire('stalled');vi.advanceTimersByTime(11999);
  expect(c.switchBackupServer).not.toHaveBeenCalled();
  vi.advanceTimersByTime(1);expect(c.switchBackupServer).toHaveBeenCalledOnce();
  expect(c.startPlayback).not.toHaveBeenCalled();
 });
 it('cancels stall recovery when playback resumes or the user pauses',()=>{
  vi.useFakeTimers();const {context:c,fire}=recoveryHarness();
  fire('waiting');vi.advanceTimersByTime(4000);fire('playing');
  vi.advanceTimersByTime(20000);expect(c.switchBackupServer).not.toHaveBeenCalled();
  fire('stalled');c.userPaused=true;fire('pause');vi.advanceTimersByTime(12000);
  expect(c.switchBackupServer).not.toHaveBeenCalled();
 });
 it('does not retune a stale station or a deactivated workspace',()=>{
  vi.useFakeTimers();const {context:c,fire}=recoveryHarness();
  fire('waiting');c.playbackRevision++;vi.advanceTimersByTime(12000);
  expect(c.switchBackupServer).not.toHaveBeenCalled();
  fire('stalled');c.radioHostActive=false;vi.advanceTimersByTime(12000);
  expect(c.switchBackupServer).not.toHaveBeenCalled();
 });
 it('reopens a single-source station but has a bounded retry budget',()=>{
  vi.useFakeTimers();const {context:c,station,audio,fire}=recoveryHarness();
  station.backupUrls=[];fire('stalled');vi.advanceTimersByTime(12000);
  expect(c.startPlayback).toHaveBeenCalledWith(station,station.streamUrl);
  fire('stalled');vi.advanceTimersByTime(12000);
  expect(c.startPlayback).toHaveBeenCalledTimes(2);
  fire('stalled');vi.advanceTimersByTime(12000);
  expect(c.startPlayback).toHaveBeenCalledTimes(2);
  expect(audio.pause).toHaveBeenCalledOnce();
  expect(c.userPaused).toBe(true);
 });
 it('does not recover when the browser resumes buffering successfully',()=>{
  vi.useFakeTimers();const {context:c,audio,fire}=recoveryHarness();
  fire('waiting');audio.readyState=4;vi.advanceTimersByTime(12000);
  expect(c.switchBackupServer).not.toHaveBeenCalled();
  expect(c.startPlayback).not.toHaveBeenCalled();
 });
});
