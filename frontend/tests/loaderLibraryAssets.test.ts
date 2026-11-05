import {existsSync,readdirSync,statSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect,it} from 'vitest';
import {LOADER_ANIMATIONS} from '../src/components/icons8/loaderLibrary';
import {clayScene} from '../src/art/clay/scenes';

// Lives outside src/: the release tsc build has no Node types.
it('draws every loader with an original Sterling Clay scene and ships no vendor loader media', () => {
  for(const item of LOADER_ANIMATIONS){
    const scene=clayScene(item.id);
    expect(scene,item.id).toBeTruthy();
    expect(scene!.glsl,item.id).toContain('sceneMap');
    // The generated placeholder was a single bobbing sphere; every real scene replaced it.
    expect(scene!.glsl,`${item.id} is still a placeholder`).not.toContain('sdSphere(p - vec3(0.0, 0.1 * sin(t * TAU / 6.0), 0.0), 0.8)');
  }
  expect(existsSync(resolve(process.cwd(),'public/loaders'))).toBe(false);
});

// public/clay is rendered from those scenes by scripts/clay-export.mjs.
it('ships a small pre-rendered loop and still for every scene, and nothing else', () => {
  const dir=resolve(process.cwd(),'public/clay');
  const expected=LOADER_ANIMATIONS.flatMap(item=>[`${item.id}.webm`,`${item.id}-still.webp`]).sort();
  expect(readdirSync(dir).sort()).toEqual(expected);
  for(const name of expected) expect(statSync(resolve(dir,name)).size,name).toBeLessThan(260_000);
});
