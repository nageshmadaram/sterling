// Synthetic browser harness only. Production continues to use vite.app.config.ts.
import {mergeConfig,type Plugin} from 'vite';
import {readFile} from 'node:fs/promises';
import config from '../../vite.app.config';

const landing:Plugin={name:'synthetic-native-broker-return',configureServer(server){
  server.middlewares.use((request,response,next)=>{
    if(!request.url?.startsWith('/kite?broker_connection='))return next();
    const url=request.url;
    void readFile(new URL('./index.html',import.meta.url),'utf8').then(html=>server.transformIndexHtml(url,html)).then(html=>{
      response.statusCode=200;response.setHeader('Content-Type','text/html');response.end(html);
    }).catch(next);
  });
}};
export default mergeConfig(config,{plugins:[landing]});
