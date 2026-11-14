import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import type {Plugin} from 'vite';

// Hosted players load the release-owned asset through their existing protected
// document and CSP. Standalone exports contain no Sterling command host.
export const STELLAR_MEDIA_COMMANDS = `
/* Sterling hosted Stellar commands */
(()=>{
  addEventListener('keydown',event=>{
    if(!/^(?:stellar|sterling-control)(?:-dark)?$/.test(document.documentElement.dataset.material||''))return;
    if((event.ctrlKey||event.metaKey)&&!event.altKey&&event.key.toLowerCase()==='k'&&parent!==window){
      event.preventDefault();event.stopImmediatePropagation();
      parent.postMessage({type:'sterling.media.command-palette'},'*');
    }
  },true);
})();
`;

export function withStellarMediaCommands(source: string): string {
  return source.includes(STELLAR_MEDIA_COMMANDS) ? source : source + STELLAR_MEDIA_COMMANDS;
}

/** Apply the same host-only extension in Vite dev and immutable releases. */
export function stellarMediaCommands(): Plugin {
  let sourcePath = '';
  let builtPath = '';
  return {
    name:'sterling-hosted-media-commands',
    configResolved(config) {
      sourcePath = resolve(config.root, 'public/media/color-scheme.js');
      builtPath = resolve(config.root, config.build.outDir, 'media/color-scheme.js');
    },
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const path = (request.url || '').split('?')[0];
        if (path !== '/media/color-scheme.js' || !['GET','HEAD'].includes(request.method || '')) {next(); return;}
        try {
          const source = withStellarMediaCommands(readFileSync(sourcePath, 'utf8'));
          response.statusCode = 200;
          response.setHeader('Content-Type', 'text/javascript; charset=utf-8');
          response.setHeader('Cache-Control', 'no-cache');
          response.end(request.method === 'HEAD' ? '' : source);
        } catch (error) {next(error as Error);}
      });
    },
    writeBundle() {
      writeFileSync(builtPath, withStellarMediaCommands(readFileSync(builtPath, 'utf8')));
    },
  };
}
