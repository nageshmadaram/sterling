import { CLAY_SCENES } from '../../art/clay/scenes';

/**
 * Loading-screen animations: Sterling Clay scenes (original, rendered live by
 * src/art/clay; no image, video or licensed files). Ids are stable because
 * saved favourites and shuffle bags refer to them.
 */
export type LoaderWorkspace = 'kite' | 'radio' | 'tv';

export interface LoaderAnimation {
  id: string;
  workspace: LoaderWorkspace;
  title: string;
}

export const LOADER_ANIMATIONS: readonly LoaderAnimation[] = CLAY_SCENES
  .filter(scene => scene.workspace === 'kite' || scene.workspace === 'radio' || scene.workspace === 'tv')
  .map(scene => ({ id: scene.id, workspace: scene.workspace as LoaderWorkspace, title: scene.title }));

export const loaderAnimationsFor = (workspace: LoaderWorkspace) =>
  LOADER_ANIMATIONS.filter(item => item.workspace === workspace);

const BAG_KEY = 'sterling.loader.bag.v1.';

/**
 * Shuffle bag: every animation in a workspace plays once before any repeats,
 * across page loads, and the next round never starts with the last one shown.
 */
export function nextLoaderAnimation(workspace: LoaderWorkspace, random: () => number = Math.random): LoaderAnimation {
  const pool = loaderAnimationsFor(workspace);
  const ids = new Set(pool.map(item => item.id));
  let bag: string[] = [];
  let last = '';
  try {
    const saved = JSON.parse(localStorage.getItem(BAG_KEY + workspace) || '{}');
    bag = Array.isArray(saved.bag) ? saved.bag.filter((id: unknown) => typeof id === 'string' && ids.has(id)) : [];
    last = typeof saved.last === 'string' ? saved.last : '';
  } catch { /* storage unavailable: still random */ }
  if (!bag.length) {
    bag = pool.map(item => item.id);
    for (let i = bag.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      [bag[i], bag[j]] = [bag[j], bag[i]];
    }
    if (bag.length > 1 && bag[0] === last) bag.push(bag.shift()!);
  }
  const id = bag.shift()!;
  try { localStorage.setItem(BAG_KEY + workspace, JSON.stringify({ bag, last: id })); } catch { /* ignore */ }
  return pool.find(item => item.id === id) || pool[0];
}
