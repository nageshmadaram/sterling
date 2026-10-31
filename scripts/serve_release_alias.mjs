// Loopback-only URL alias. The published gateway owns auth, broker boundaries,
// static release selection and Cloudflare. Never compile a second frontend here.
// HMR worktree editing remains an explicit opt-in mode in sterling_stack.py.
import http from 'node:http';
import net from 'node:net';

const port = Number(process.env.STERLING_RELEASE_ALIAS_PORT || 5174);
const gatewayPort = Number(process.env.STERLING_WEB_PORT || 5180);
if (!Number.isInteger(port) || !Number.isInteger(gatewayPort) ||
    port < 1024 || port > 65535 || gatewayPort < 1024 ||
    gatewayPort > 65535 || port === gatewayPort) {
  throw new Error('Invalid or conflicting Sterling alias port');
}
const address = '127.0.0.1';
const fail = (res) => {
  if (res.destroyed || res.writableEnded) return;
  if (res.headersSent) {res.destroy();return;}
  res.writeHead(503, {
    'Content-Type':'application/json', 'Cache-Control':'no-store',
    'X-Sterling-URL-Mode':'published-alias'
  });
  res.end('{"detail":"Published Sterling frontend unavailable"}');
};
const server = http.createServer((req,res)=>{
  const upstream = http.request({
    hostname:address,port:gatewayPort,path:req.url,method:req.method,
    headers:{...req.headers,host:'127.0.0.1:'+gatewayPort},
    agent:false,
  },reply=>{
    // The gateway remains the source of truth for cache control, content
    // security policy, authentication and all routing behavior.
    res.writeHead(reply.statusCode||502,{
      ...reply.headers,'X-Sterling-URL-Mode':'published-alias'
    });
    reply.pipe(res);
  });
  upstream.on('error',()=>fail(res));
  req.on('aborted',()=>upstream.destroy());
  res.on('close',()=>upstream.destroy());
  req.pipe(upstream);
});
server.on('upgrade',(req,client,head)=>{
  // Websocket bytes are relayed only to our local gateway, whose existing
  // upgrade handler implements the authenticated API boundary.
  const upstream = net.connect({host:address,port:gatewayPort});
  upstream.setTimeout(30_000);
  upstream.once('connect',()=>{
    const headers={...req.headers,host:'127.0.0.1:'+gatewayPort};
    const wire=Object.entries(headers).map(([key,value])=>
      key+': '+(Array.isArray(value)?value.join(', '):String(value))).join('\r\n');
    upstream.write(req.method+' '+req.url+' HTTP/'+req.httpVersion+'\r\n'+wire+'\r\n\r\n');
    if(head.length)upstream.write(head);
    upstream.pipe(client);
    client.pipe(upstream);
    upstream.setTimeout(0);
  });
  upstream.on('error',()=>client.destroy());
  upstream.on('timeout',()=>upstream.destroy());
  client.on('error',()=>upstream.destroy());
  client.on('close',()=>upstream.destroy());
});
server.listen(port,address,()=>console.log('Sterling unified release alias ready on '+address+':'+port+' -> '+gatewayPort));
for(const sig of ['SIGTERM','SIGINT'])process.on(sig,()=>server.close(()=>process.exit(0)));
