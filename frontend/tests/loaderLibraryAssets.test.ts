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
    // The generated placeholder was a single bobbing sphere; every real scene replaced it.
    expect(scene!.glsl,`${item.id} is still a placeholder`).not.toContain('sdSphere(p - vec3(0.0, 0.1 * sin(t * TAU / 6.0), 0.0), 0.8)');
  }
  expect(existsSync(resolve(process.cwd(),'public/loaders'))).toBe(false);
});
