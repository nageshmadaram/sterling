import {existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';
import {LOADER_ANIMATIONS} from '../src/components/icons8/loaderLibrary';
import {clayScene} from '../src/art/clay/scenes';

// Lives outside src/: the release tsc build has no Node types.
it('draws every loader with an original Sterling Clay scene and ships no loader media files', () => {
  for(const item of LOADER_ANIMATIONS){
    const scene=clayScene(item.id);
    expect(scene,item.id).toBeTruthy();
    expect(scene!.glsl,item.id).toContain('sceneMap');
    // Placeholders are one grey sphere; a finished scene has several materials.
    expect(scene!.materials.length,`${item.id} is still a placeholder`).toBeGreaterThanOrEqual(3);
  }
  expect(existsSync(resolve(process.cwd(),'public/loaders'))).toBe(false);
});
