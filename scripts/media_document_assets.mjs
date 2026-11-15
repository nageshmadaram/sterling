// The player is an authenticated, opaque-origin sandbox. It cannot use the
// parent application's navigation cookie for static assets protected by the
// gateway. Inline ONLY the immutable media CSS/JS into its authorized document.
// The media iframe, its CSP, and every app-asset authorization gate stay intact.
import fs from 'node:fs';
import {publicStaticFile} from './public_static_asset.mjs';

const MEDIA_ASSET = /^\/(?:media\/[A-Za-z0-9_./-]+|(?:tv|radio)\/appearance\.css)$/;
const MAX_ASSET_BYTES = 2 * 1024 * 1024;
const MAX_DOCUMENT_BYTES = 3 * 1024 * 1024;

function loadMediaAsset(root, rawUrl, ext, releaseSha) {
  if (!rawUrl.startsWith('/') || rawUrl.startsWith('//')) {
    throw new Error('Unsupported media asset URL');
  }
  const url = new URL(rawUrl, 'https://sterling.invalid');
  if (url.origin !== 'https://sterling.invalid' ||
      !MEDIA_ASSET.test(url.pathname) || !url.pathname.endsWith(ext)) {
    throw new Error('Unsupported media asset path');
  }
  const queryKeys = [...url.searchParams.keys()];
  if (queryKeys.length &&
     (queryKeys.length !== 1 || queryKeys[0] !== 'v' ||
      !releaseSha || url.searchParams.get('v') !== releaseSha)) {
    throw new Error('Media asset release mismatch');
  }
  const file = publicStaticFile(root, url.pathname);
  if (!file || fs.statSync(file).size > MAX_ASSET_BYTES)
    throw new Error('Missing or oversized media asset');
  const body = fs.readFileSync(file, 'utf8');
  if (/<\/(?:script|style)\b/i.test(body))
    throw new Error('Unsafe inline media asset closing tag');
  return {path:url.pathname,body};
}

/** Replace only first-party CSS/JS asset tags; fail closed on missing assets. */
export function inlineMediaDocumentAssets(html, staticRoot, releaseSha, nonce) {
  if (!nonce || !/^[a-zA-Z0-9+/=_-]{12,128}$/.test(nonce) ||
      Buffer.byteLength(html) > MAX_DOCUMENT_BYTES ||
      !/<html\b/i.test(html) || !/<\/body\s*>/i.test(html))
    throw new Error('Invalid authorized media document');
  let cssCount=0, jsCount=0;
  // The media preload URLs otherwise issue uncredentialed iframe requests.
  html = html.replace(/<link\b[^>]*\brel="preload"[^>]*>/gi, tag =>
    /\bhref="\/(?:media\/|tv\/|radio\/)/i.test(tag) ? '' : tag);
  html = html.replace(/<link\b[^>]*\brel="stylesheet"[^>]*>/gi, tag => {
    const rawUrl = tag.match(/\bhref="([^"]+)"/i)?.[1];
    if (!rawUrl?.startsWith('/')) return tag;
    const asset = loadMediaAsset(staticRoot,rawUrl,'.css',releaseSha);
    cssCount++;
    return '<style data-sterling-media-asset="'+asset.path+'">\n'+asset.body+'\n</style>';
  });
  html = html.replace(/<script\b([^>]*)\bsrc="([^"]+)"([^>]*)>\s*<\/script\s*>/gi,
    (tag, before, rawUrl, after) => {
      if (!rawUrl.startsWith('/')) return tag;
      const asset=loadMediaAsset(staticRoot,rawUrl,'.js',releaseSha);
      // The backend provides a nonce for its own inline scripts. Mirror that
      // nonce for copied scripts, including when original script had no nonce.
      // Inline execution is sequential; self-deferred media scripts already
      // register DOMContentLoaded handlers when encountered before body end.
      jsCount++;
      return '<script nonce="'+nonce+'" data-sterling-media-asset="'+asset.path+'">\n'+
        asset.body+'\n</script>';
    });
  if (!cssCount || !jsCount || /<(?:script|link)\b[^>]*(?:src|href)="\/(?:media\/|tv\/|radio\/)/i.test(html))
    throw new Error('Media document references unresolved private assets');
  return html;
}
