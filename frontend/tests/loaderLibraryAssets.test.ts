import {existsSync,statSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';
import {LOADER_ANIMATIONS} from '../src/components/icons8/loaderLibrary';

// Lives outside src/: the release tsc build has no Node types.
it('ships every loader animation and still frame the library lists, at loader size', () => {
  for(const item of LOADER_ANIMATIONS)for(const ext of ['webm','webp']){
    const file=resolve(process.cwd(),'public/loaders',`${item.id}.${ext}`);
    expect(existsSync(file),file).toBe(true);
    expect(statSync(file).size,file).toBeLessThan(260_000);
  }
});
