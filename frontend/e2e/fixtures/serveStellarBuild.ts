import {readFile} from 'node:fs/promises';
import path from 'node:path';
import type {Page} from '@playwright/test';

/** Serve the real production build through browser interception, without a server socket. */
export async function serveStellarBuild(page: Page) {
  const root=process.env.ARC_REVIEW_DIST?path.resolve(process.env.ARC_REVIEW_DIST):path.resolve(import.meta.dirname,'../../dist');
  const types:Record<string,string>={'.js':'application/javascript','.css':'text/css','.json':'application/json','.svg':'image/svg+xml','.png':'image/png','.woff2':'font/woff2','.html':'text/html'};
  await page.route('http://stellar.test/**',async route=>{
    const pathname=decodeURIComponent(new URL(route.request().url()).pathname);
    if(pathname.startsWith('/api/'))return route.fulfill({status:503,json:{detail:'No live backend in browser validation'}});
    const relative=path.extname(pathname)?pathname.replace(/^\//,''):'index.html';
    const filename=path.resolve(root,relative);
    if(!filename.startsWith(root+path.sep))return route.fulfill({status:400});
    try{return route.fulfill({body:await readFile(filename),contentType:types[path.extname(filename)]||'application/octet-stream'});}
    catch{return route.fulfill({status:404,body:'Fixture asset not found'});}
  });
}
