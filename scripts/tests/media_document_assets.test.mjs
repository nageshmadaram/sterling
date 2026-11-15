import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {inlineMediaDocumentAssets} from '../media_document_assets.mjs';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
const assetRoot=path.join(root,'frontend/public');
const nonce='originalCspNonce123456';
const release='a'.repeat(40);
const html=feature=>fs.readFileSync(path.join(root,'backend/app/media_templates',feature+'.html'),'utf8');

test('both production media templates become self-contained, CSP nonce-preserving player documents',()=>{
 for (const kind of ['tv','radio']) {
   const stamped=html(kind).replace(/((?:src|href)=")(\/(?:media\/[^"?#]+|(?:tv|radio)\/[^"/?#]+\.css))(")/g,
     (_,prefix,url,end)=>prefix+url+'?v='+release+end);
   // The backend already nonce-stamps every inline and external script.
   const authorized=stamped.replace(/<script\b/g,'<script nonce="'+nonce+'"');
   const result=inlineMediaDocumentAssets(authorized,assetRoot,release,nonce);
   assert.ok(result.includes('.hidden{display:none'),kind+' has Tailwind hidden rule');
   assert.ok(result.includes('data-sterling-media-asset="/media/interface.css"'),kind);
   assert.ok(result.includes('data-sterling-media-asset="/media/glyphs.css"'),kind);
   assert.ok(result.includes('data-sterling-media-asset="/media/hls.min.js"'),kind);
   assert.ok(result.includes('<script nonce="'+nonce+'" data-sterling-media-asset="/media/hls.min.js">'),kind);
   assert.doesNotMatch(result,/<(?:link|script)\b[^>]*(?:src|href)="\/(?:media\/|tv\/|radio\/)/,kind);
   assert.doesNotMatch(result,/<link\b[^>]*rel="preload"[^>]*href="\/(?:media\/|tv\/|radio\/)/,kind);
   assert.doesNotMatch(result, /allow-same-origin/);
   assert.ok(result.length>html(kind).length,kind);
 }
});

test('stale release, missing assets, private app bundles and forged URLs are refused',()=>{
 const base='<html><body><link rel="stylesheet" href="/media/interface.css"><script src="/media/hls.min.js"></script></body></html>';
 const output=inlineMediaDocumentAssets(base,assetRoot,release,nonce);
 assert.match(output,/data-sterling-media-asset="\/media\/interface.css"/);
 for(const malicious of [
   '/assets/trading.js', '/media/../../src/secrets.js', '/media/not-found.css',
   '//other.example/media/hls.min.js','/media/hls.min.js?v='+('b'.repeat(40)),
   '/media/hls.min.js?v='+release+'&extra=1'
 ]) {
   const ext=malicious.includes('.css') ? 'stylesheet' : 'script';
   const fixture=ext==='script' ?
     '<html><body><script src="'+malicious+'"></script></body></html>' :
     '<html><body><link rel="stylesheet" href="'+malicious+'"><script src="/media/hls.min.js"></script></body></html>';
   assert.throws(()=>inlineMediaDocumentAssets(fixture,assetRoot,release,nonce),Error,malicious);
 }
 assert.throws(()=>inlineMediaDocumentAssets(base,assetRoot,release,'not a nonce'));
});
