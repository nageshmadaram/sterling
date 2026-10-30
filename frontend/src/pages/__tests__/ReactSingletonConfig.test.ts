import {describe,expect,it} from 'vitest';
import viteConfig from '../../../vite.config.ts?raw';
import lock from '../../../package-lock.json';

describe('single React dispatcher for lazy TV and Radio workspaces',()=>{
  it('keeps one matching React and React DOM installation in the committed dependency graph',()=>{
    const packages=lock.packages as Record<string,{version?:string}>;
    const copies=Object.keys(packages).filter(name=>/node_modules\/(?:react|react-dom)$/.test(name));
    expect(copies.sort()).toEqual(['node_modules/react','node_modules/react-dom']);
    expect(packages['node_modules/react'].version).toBe(packages['node_modules/react-dom'].version);
  });
  it('deduplicates the renderer and prebundles all JSX/runtime entrypoints before lazy route navigation',()=>{
    for(const entry of ['react','react-dom','react/jsx-runtime','react/jsx-dev-runtime']){
      expect(viteConfig).toContain("'" + entry + "'");
    }
    expect(viteConfig).toMatch(/dedupe:\s*\['react',\s*'react-dom'/);
    expect(viteConfig).toMatch(/optimizeDeps:\s*\{[\s\S]*include:\s*\['react',\s*'react-dom',\s*'react-dom\/client'/);
  });
});
