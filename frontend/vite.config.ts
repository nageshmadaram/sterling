import { execFileSync } from 'node:child_process';
import {readFileSync} from 'node:fs';
import { defineConfig } from 'vite';
import { resolveBuildSha } from './buildIdentity';
import {createReleaseHistory} from './buildChangelog';
import {committedBackendSourceFingerprint} from './buildBackendFingerprint';
import react from '@vitejs/plugin-react';
import path from 'node:path';
import {LOADER_ANIMATIONS} from './src/components/icons8/loaderLibrary';
import {LOADER_PHRASES} from './src/components/icons8/loaderPhrases';

function retirePlayerDocuments(req: { url?: string }, res: { writeHead: (status: number, headers: Record<string,string>) => unknown; end: (body?: string) => unknown }, next: () => void) {
  let pathname: string;
  try { pathname = path.posix.normalize(decodeURIComponent(new URL(req.url || '/', 'http://localhost').pathname)); }
  catch { res.writeHead(400, { 'Cache-Control': 'no-store' }); res.end(); return; }
  if (/(?:^|\/)(?:(?:tv|radio)\/.*\.html|media_templates\/(?:tv|radio)\.html)$/i.test(pathname)) {
    res.writeHead(410, { 'Cache-Control': 'no-store', 'Content-Type': 'text/plain' });
    res.end('Open this player from the Sterling launcher.'); return;
  }
  next();
}

const buildSha=resolveBuildSha(() => {
      const root = execFileSync('git', ['rev-parse', '--show-toplevel'], { encoding: 'utf8' }).trim();
      // Archives inside another checkout must use their publisher's immutable SHA.
      if (path.resolve(root, 'frontend') !== path.resolve(import.meta.dirname)) throw new Error('Archived frontend build');
      return execFileSync('git', ['rev-parse', 'HEAD'], { encoding: 'utf8' });
    }, process.env.STERLING_BUILD_SHA);

// Bind frontend preference compatibility to the exact committed backend
// Python source tree. A missing Git tree produces '' and cannot prove safety.
const backendSourceFingerprint=(()=>{
 try{
  const root=execFileSync('git',['rev-parse','--show-toplevel'],{
   cwd:import.meta.dirname,encoding:'utf8',timeout:5000,
  }).trim();
  return committedBackendSourceFingerprint(buildSha,root);
 }catch{return '';}
})();

// Only Vite's Node build process can run Git; the parser shared with the UI
// remains pure, so the frontend tsconfig does not require @types/node.
function buildReleaseHistory(buildSha:string,version:string,root:string){
  return createReleaseHistory(buildSha,version,args=>execFileSync('git',args,{
    cwd:root,encoding:'utf8',maxBuffer:64*1024*1024,timeout:15_000,
  }));
}

export default defineConfig({
  plugins: [react(), {
    // The boot screen in index.html is the first-load loader. It reads the same
    // scene library (Sterling Clay) and words as the in-app loader, injected here (one source).
    name: 'boot-loader-data',
    transformIndexHtml(html){
      const animations:Record<string,string[]>={};
      for(const item of LOADER_ANIMATIONS)(animations[item.workspace]??=[]).push(item.id);
      const phrases=Object.fromEntries(Object.entries(LOADER_PHRASES).map(([ws,set])=>[ws,[...set.verbs,...set.lines].map(p=>p+'…')]));
      const json=JSON.stringify({animations,phrases}).replace(/</g,'\\u003c');
      return html.replace('<script type="application/json" id="sterling-boot-loaders">{}</script>',
        '<script type="application/json" id="sterling-boot-loaders">'+json+'</script>');
    }},{
    name: 'private-player-document-boundary',
    transformIndexHtml:{order:'post',handler(html,context){
      if(!context.bundle)return html;
      const routes:Record<string,string>={};
      for(const chunk of Object.values(context.bundle)){
        if(chunk.type!=='chunk')continue;
        const module=chunk.facadeModuleId||'';
        if(module.endsWith('/pages/WorkspaceRouter.tsx'))routes.__router='/'+chunk.fileName;
        if(module.endsWith('/pages/MediaWorkspace.tsx'))routes['/radio']=routes['/tv']='/'+chunk.fileName;
        if(module.endsWith('/pages/KiteRuntime.tsx'))routes['/kite']='/'+chunk.fileName;
        if(module.endsWith('/pages/Administration.tsx'))routes['/administration']='/'+chunk.fileName;
      }
      if(!['__router','/radio','/tv','/kite','/administration'].every(key=>key in routes))throw new Error('Missing workspace preload chunks');
      return html.replace('<script type="application/json" id="sterling-workspace-preloads">{}</script>',
        '<script type="application/json" id="sterling-workspace-preloads">'+JSON.stringify(routes)+'</script>');
    }},
    generateBundle(){
      this.emitFile({type:'asset',fileName:'sterling-build.json',source:JSON.stringify({sha:buildSha,backendSourceSha256:backendSourceFingerprint})});
      const version=JSON.parse(readFileSync(path.resolve(import.meta.dirname,'package.json'),'utf8')).version as string;
      // Snapshot the complete first-parent history of the *actually built*
      // commit, rather than the latest remote branch. Git-less deployments
      // still show an explicitly incomplete current-build fallback.
      const history=buildReleaseHistory(buildSha,version,path.resolve(import.meta.dirname,'..'));
      this.emitFile({type:'asset',fileName:'sterling-changelog.json',source:JSON.stringify(history)});
    },
    configureServer(server) {
      // Dev uses the same SHA-anchored history contract as built releases,
      // without relying on a production-only emitted asset.
      server.middlewares.use((req,res,next)=>{
        const pathname=new URL(req.url||'/', 'http://localhost').pathname;
        if(pathname!=='/sterling-changelog.json'||!['GET','HEAD'].includes(req.method||'')){
          next();return;
        }
        const version=JSON.parse(readFileSync(path.resolve(import.meta.dirname,'package.json'),'utf8')).version as string;
        const history=buildReleaseHistory(buildSha,version,path.resolve(import.meta.dirname,'..'));
        res.writeHead(200,{'Cache-Control':'no-store','Content-Type':'application/json; charset=utf-8'});
        res.end(req.method==='HEAD'?'':JSON.stringify(history));
      });
      server.middlewares.use(retirePlayerDocuments);
    },
    configurePreviewServer(server) { server.middlewares.use(retirePlayerDocuments); },
  }],
  // Every browser request uses the same origin; API_TARGET selects the local upstream.
  define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify(''),
    'import.meta.env.VITE_BUILD_SHA': JSON.stringify(buildSha),
    'import.meta.env.VITE_API_CONTRACT': JSON.stringify('sterling-api-v1'),
    'import.meta.env.VITE_BACKEND_SOURCE_SHA256': JSON.stringify(backendSourceFingerprint) },
  resolve: {
    // React's hook dispatcher lives on the React module instance. A lazy
    // MediaWorkspace resolved against another instance than react-dom/client
    // throws "Cannot read properties of null (reading 'useState')" in dev.
    // Always resolve React, React DOM and automatic JSX subpaths from this
    // frontend package rather than a nested/linked dependency's copy.
    dedupe: ['react', 'react-dom', 'react/jsx-runtime', 'react/jsx-dev-runtime'],
    alias: {
      '@': path.resolve(import.meta.dirname, 'src'),
    },
  },
  optimizeDeps: {
    // MediaDeck loads the full player with React.lazy. Prebundle all renderer
    // and JSX entrypoints on startup instead of discovering them after the
    // first TV/Radio navigation, which can split dev dependency generations.
    include: ['react', 'react-dom', 'react-dom/client', 'react/jsx-runtime', 'react/jsx-dev-runtime'],
  },
  // Preserve hashed assets still referenced by open tabs during local rebuilds.
  build: {
    emptyOutDir: false,
    reportCompressedSize: false,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (/node_modules\/(react|react-dom|scheduler)\//.test(id)) return 'vendor-react';
          if (id.includes('/node_modules/@tanstack/')) return 'vendor-query';
          if (id.includes('/node_modules/lightweight-charts/')) return 'vendor-charts';
        },
      },
    },
  },
  server: {
    fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '**/media_templates/**'] },
    allowedHosts: true,
    port: parseInt(process.env.PORT || '5173', 10),
    proxy: {
      '/api': { target: process.env.API_TARGET || 'http://localhost:8000', ws: true },
      '/tma': { target: process.env.API_TARGET || 'http://localhost:8000' },
      '/health': process.env.API_TARGET || 'http://localhost:8000',
    },
  },
});
