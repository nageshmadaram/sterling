// Loopback-only static server for isolated media browser tests.
import http from 'node:http';
import {createReadStream} from 'node:fs';
import {stat} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../public');
// An acceptance run chooses an isolated loopback port. Never silently test
// against an unrelated server left over from another checkout.
const port=Number(process.env.MEDIA_PREVIEW_PORT||'5188');
if(!Number.isSafeInteger(port)||port<1024||port>65535)
  throw new Error('MEDIA_PREVIEW_PORT must be an integer from 1024 to 65535');
const types={'.html':'text/html','.css':'text/css','.js':'text/javascript','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2','.json':'application/json'};
const server=http.createServer(async(req,res)=>{
  try{
    const pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
    if(pathname==='/'){res.writeHead(200,{'Content-Type':'text/plain'});res.end('Media preview ready');return;}
    // Test-only loopback harness reads canonical private templates. Never
    // recreate the retired, unauthenticated documents under public/.
    if(['/tv/index.html','/radio/index.html'].includes(pathname)){
      const kind=pathname.split('/')[1];
      const template=path.resolve(root,`../../backend/app/media_templates/${kind}.html`);
      res.writeHead(200,{'Content-Type':'text/html','Cache-Control':'no-store'});
      createReadStream(template).on('error',()=>res.destroy()).pipe(res);return;
    }
    const file=path.resolve(root,'.'+pathname);
    if(!file.startsWith(root+path.sep)||!(await stat(file)).isFile()){res.writeHead(404);res.end();return;}
    res.writeHead(200,{'Content-Type':types[path.extname(file)]||'application/octet-stream','Cache-Control':'no-store'});
    createReadStream(file).on('error',()=>res.destroy()).pipe(res);
  }catch{res.writeHead(404);res.end();}
});
server.listen(port,'127.0.0.1',()=>console.log(`Media preview: http://127.0.0.1:${port}`));
process.on('SIGTERM',()=>server.close(()=>process.exit(0)));
process.on('SIGINT',()=>server.close(()=>process.exit(0)));
