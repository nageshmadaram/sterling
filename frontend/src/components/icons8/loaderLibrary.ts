/**
 * Licensed Icons8 (Ouch!) animated illustrations used by loading screens.
 *
 * Files live in public/loaders/<id>.webm (VP9 with alpha, 280px, 20fps) and
 * <id>.webp (transparent still: Safari/iOS and reduced motion). Only the one
 * a loader shows is fetched, so the library can keep growing.
 *
 * To add one: `scripts/icons8_loader_ingest.sh <id> <downloaded.webm>` then
 * append an entry below. `source` is the Icons8 illustration id.
 */
export type LoaderWorkspace = 'kite' | 'radio' | 'tv';

export interface LoaderAnimation {
  id: string;
  workspace: LoaderWorkspace;
  title: string;
  source: string;
  style: string;
}

export const LOADER_ANIMATIONS: readonly LoaderAnimation[] = [
  // KITE: markets, charts, money
  { id: 'kite-candles', workspace: 'kite', title: 'Candlestick chart', source: '635c3222c171a90001b9ebba', style: '3d-casual-life' },
  { id: 'kite-money', workspace: 'kite', title: 'Coins and pie chart', source: '634c4d4df40a4d0001c37f26', style: '3d-casual-life' },
  { id: 'kite-dashboard', workspace: 'kite', title: 'Analytics dashboard', source: '635c3218c171a90001b9ebb0', style: '3d-casual-life' },
  { id: 'kite-pixel', workspace: 'kite', title: 'Retro chart terminal', source: '69e7a1246686293497b4c003', style: '3d-casual-life' },
  { id: 'kite-glass-bars', workspace: 'kite', title: 'Glass growth bars', source: '68014afe519f470001a2aa9a', style: '3d-glassy' },
  { id: 'kite-cash', workspace: 'kite', title: 'Cash and coins', source: '6a5776f32f5b7e3c235e6ab9', style: '3d-stickle' },
  { id: 'kite-safe', workspace: 'kite', title: 'Vault', source: '655cd97b34634e00018d3a9c', style: '3d-techny' },
  { id: 'kite-pyramid', workspace: 'kite', title: 'Growth pyramid', source: '66cf6ad952e4a60001078569', style: '3d-hygge' },
  { id: 'kite-pie-arrow', workspace: 'kite', title: 'Pie chart and arrow', source: '697c948263ee2300018aff2e', style: '3d-techny-line' },
  { id: 'kite-analytics-app', workspace: 'kite', title: 'Analytics app', source: '69c7f8db2cf5a174575c06b9', style: '3d-blueprint' },
  // Echo (radio): sound, music, broadcasting
  { id: 'radio-player', workspace: 'radio', title: 'Music player', source: '6442a7cfbfa0870001246e73', style: '3d-casual-life' },
  { id: 'radio-wave', workspace: 'radio', title: 'Sound wave', source: '68db8b774739420001a574d0', style: '3d-fluency' },
  { id: 'radio-notes', workspace: 'radio', title: 'Music note', source: '68dde343ab99ac00018ffe98', style: '3d-fluency' },
  { id: 'radio-speaker', workspace: 'radio', title: 'Smart speaker', source: '69d009c33c8aa98f763ffad8', style: '3d-stickle' },
  { id: 'radio-headphones', workspace: 'radio', title: 'Headphones', source: '6769f4ad5504180001b358ca', style: '3d-stickle' },
  { id: 'radio-glass-note', workspace: 'radio', title: 'Glass note', source: '662490729a634100013c96f4', style: '3d-glassy' },
  { id: 'radio-guitarist', workspace: 'radio', title: 'Guitarist', source: '6823b3673adde200014e5165', style: '3d-rondi' },
  { id: 'radio-studio', workspace: 'radio', title: 'Studio desk', source: '6731b523565bcf00014b349c', style: '3d-isometric' },
  { id: 'radio-megaphone', workspace: 'radio', title: 'Megaphone', source: '6785ba4ac7909300016bcbcb', style: '3d-stickle' },
  { id: 'radio-robot', workspace: 'radio', title: 'Speaker buddy', source: '6a114723a5058cb495f2e953', style: '3d-stickle' },
  // Space (TV): space, screens, movie night
  { id: 'tv-rocket', workspace: 'tv', title: 'Rocket', source: '66961ffd418a820001dadf4c', style: '3d-casual-life' },
  { id: 'tv-ufo', workspace: 'tv', title: 'UFO', source: '66961fe4418a820001dadf35', style: '3d-casual-life' },
  { id: 'tv-console', workspace: 'tv', title: 'Handheld console', source: '6a312b088c0c5905577823e1', style: '3d-casual-life' },
  { id: 'tv-joystick', workspace: 'tv', title: 'Joystick', source: '6a312b868c0c5905577823e3', style: '3d-casual-life' },
  { id: 'tv-satellite', workspace: 'tv', title: 'Satellite', source: '678f69429881b600017aa4fa', style: '3d-business' },
  { id: 'tv-satellite-dish', workspace: 'tv', title: 'Orbiter', source: '638a124bdd8abb00013a9380', style: '3d-fluency' },
  { id: 'tv-arcade', workspace: 'tv', title: 'Arcade cabinet', source: '6a1ec1ef461b53829f0791f2', style: '3d-stickle' },
  { id: 'tv-popcorn', workspace: 'tv', title: 'Popcorn and drink', source: '69bd71885e27ff00014a765d', style: '3d-techny-line' },
  { id: 'tv-cinema-snacks', workspace: 'tv', title: 'Cinema snacks', source: '673105e81f07e4000133119c', style: '3d-techny' },
  { id: 'tv-ticket', workspace: 'tv', title: 'Movie ticket', source: '63469913b29ef8000128b266', style: '3d-fluency' },
  { id: 'tv-couch', workspace: 'tv', title: 'Couch and screen', source: '67142277f501f0000184e3f5', style: '3d-isometric' },
];

export const loaderAnimationsFor = (workspace: LoaderWorkspace) =>
  LOADER_ANIMATIONS.filter(item => item.workspace === workspace);

export const loaderAsset = (item: LoaderAnimation, kind: 'webm' | 'webp') => `/loaders/${item.id}.${kind}`;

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
