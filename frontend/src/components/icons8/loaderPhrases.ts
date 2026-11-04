/**
 * Loading words for every workspace, in simple everyday English.
 *
 * Rules for adding entries:
 * - Keep them short and friendly: one verb ("Humming") or a small sentence
 *   ("Dusting off the vinyl"). No jargon, no exclamation marks.
 * - Stay in the workspace's world: KITE is charts and desks, Echo is sound,
 *   Space is screens, snacks and outer space.
 * - KITE copy describes getting the screen ready only. It must never suggest
 *   a broker connection, live prices, orders or results.
 */
export type PhraseWorkspace = 'kite' | 'radio' | 'tv' | 'data' | 'astro';

export interface PhraseSet {
  /** Shown as "Verb…" */
  verbs: string[];
  /** Shown as written, with a trailing ellipsis */
  lines: string[];
}

export const LOADER_PHRASES: Record<PhraseWorkspace, PhraseSet> = {
  kite: {
    verbs: ['Charting', 'Plotting', 'Sketching', 'Tallying', 'Sorting', 'Stacking', 'Polishing', 'Tidying', 'Arranging', 'Measuring',
      'Doodling', 'Graphing', 'Balancing', 'Pondering', 'Crunching', 'Squinting', 'Zooming', 'Scribbling', 'Organising', 'Dusting',
      'Shuffling', 'Stretching', 'Focusing', 'Mapping', 'Framing', 'Ruminating', 'Lining up', 'Straightening', 'Labelling', 'Sharpening',
      'Colouring in', 'Double-checking', 'Ruling lines', 'Folding', 'Unfolding', 'Gathering', 'Neatening', 'Penciling', 'Squaring up', 'Mulling'],
    lines: ['Lining up the candles', 'Sharpening the pencils', 'Dusting off the watchlist', 'Drawing the gridlines', 'Straightening the columns',
      'Polishing every number', 'Warming up the charts', 'Stacking the bars neatly', 'Sorting your favourites', 'Fetching a fresh notebook',
      'Tidying the dashboard', 'Laying out the panels', 'Unrolling the graph paper', 'Pouring a strong coffee', 'Tuning the colours',
      'Finding the best seat', 'Opening the shutters', 'Wiping the whiteboard', 'Setting out the rulers', 'Lining up the tabs',
      'Fluffing the cushions on the desk', 'Counting the sticky notes', 'Clearing a little space', 'Rolling up the sleeves', 'Squaring the corners',
      'Finding the calculator', 'Turning on the desk lamp', 'Making room for the charts', 'Pinning up the timetable', 'Cleaning the glasses'],
  },
  radio: {
    verbs: ['Tuning', 'Humming', 'Whistling', 'Strumming', 'Drumming', 'Grooving', 'Swaying', 'Spinning', 'Dialling', 'Crooning',
      'Jamming', 'Bopping', 'Tapping toes', 'Rocking', 'Riffing', 'Echoing', 'Harmonising', 'Vibing', 'Noodling', 'Listening',
      'Rewinding', 'Mixing', 'Fading in', 'Looping', 'Shimmying', 'Snapping', 'Bouncing', 'Serenading', 'Yodelling', 'Head-bobbing',
      'Beatboxing', 'Clapping along', 'Toe-tapping', 'Twirling', 'Lip-syncing', 'Finger-snapping', 'Swinging', 'Waltzing', 'Chiming', 'Warbling'],
    lines: ['Untangling the headphones', 'Warming up the speakers', 'Turning the big dial', 'Dusting off the vinyl', 'Finding a cosy frequency',
      'Tapping the microphone', 'Clearing our throat', 'Raising the antenna', 'Humming the jingle', 'Polishing the knobs',
      'Lighting the On Air sign', 'Picking the next song', 'Nudging the volume', 'Flipping the cassette', 'Shooing away the static',
      'Setting the mood', 'Stretching the sound waves', 'Tuning the guitar', 'Fluffing the earmuffs', 'Dimming the studio lights',
      'Cueing up the next track', 'Waking up the DJ', 'Counting in, one two three', 'Finding the right groove', 'Plugging in the amp',
      'Spinning the record', 'Brewing some studio tea', 'Testing, testing', 'Collecting the good songs', 'Following the melody'],
  },
  tv: {
    verbs: ['Launching', 'Orbiting', 'Beaming', 'Zooming', 'Rewinding', 'Popping', 'Stargazing', 'Projecting', 'Focusing', 'Framing',
      'Channel-surfing', 'Lounging', 'Snacking', 'Gliding', 'Drifting', 'Docking', 'Warping', 'Twinkling', 'Spotlighting', 'Rolling',
      'Panning', 'Scrolling', 'Sparkling', 'Counting down', 'Blasting off', 'Hovering', 'Moon-walking', 'Space-walking', 'Cosying up', 'Binge-prepping',
      'Unwinding', 'Settling in', 'Reclining', 'Teleporting', 'Cruising', 'Floating', 'Glimmering', 'Shining', 'Rolling credits', 'Cueing'],
    lines: ['Popping the popcorn', 'Fluffing the couch cushions', 'Adjusting the antenna', 'Dimming the lights', 'Finding the remote',
      'Counting the stars', 'Polishing the big screen', 'Rolling out the red carpet', 'Fuelling the rocket', 'Waving at the satellites',
      'Unwrapping the snacks', 'Saving you the best seat', 'Warming up the projector', 'Rewinding the tape', 'Plotting a course through space',
      'Checking under the sofa for the remote', 'Pouring a fizzy drink', 'Fetching a cosy blanket', 'Lining up the channels', 'Tilting the dish just so',
      'Asking the UFO to move aside', 'Charging the space boots', 'Tuning the big screen', 'Shushing the audience', 'Buttering the popcorn',
      'Counting down from ten', 'Docking at the space station', 'Warming the remote batteries', 'Turning down the hallway lights', 'Plumping the bean bag'],
  },
  data: {
    verbs: ['Sorting', 'Filing', 'Indexing', 'Stacking', 'Labelling', 'Counting', 'Tidying', 'Gathering', 'Shelving', 'Collating',
      'Organising', 'Cataloguing', 'Arranging', 'Checking', 'Tallying'],
    lines: ['Opening the filing cabinet', 'Stacking the folders', 'Labelling the boxes', 'Finding the right drawer', 'Dusting the shelves',
      'Sorting the paperwork', 'Sharpening the pencils', 'Counting the files twice'],
  },
  astro: {
    verbs: ['Stargazing', 'Moon-watching', 'Aligning', 'Twinkling', 'Wondering', 'Dreaming', 'Charting stars', 'Orbiting', 'Musing', 'Gazing'],
    lines: ['Polishing the telescope', 'Connecting the stars', 'Waiting for the moon', 'Unrolling the sky map', 'Wishing on a star',
      'Counting the planets', 'Finding the north star'],
  },
};

/** Small seasonal touch by time of day; still workspace-flavoured. */
export const TIME_OF_DAY_LINES: Record<PhraseWorkspace, Record<'morning' | 'evening' | 'night', string[]>> = {
  kite: { morning: ['Opening the blinds', 'Brewing the morning coffee'], evening: ['Tidying up the day', 'Switching on the warm lamp'], night: ['Tiptoeing past the charts', 'Working by moonlight'] },
  radio: { morning: ['Humming the morning tune', 'Stretching with the sunrise'], evening: ['Spinning some evening tunes', 'Turning down the lights'], night: ['Playing it soft and low', 'Whispering into the mic'] },
  tv: { morning: ['Cartoons and cereal time', 'Opening the curtains'], evening: ['Getting the movie night ready', 'Grabbing the comfy blanket'], night: ['Keeping it quiet for the late show', 'Finding the midnight snack'] },
  data: { morning: ['Opening the office'], evening: ['Filing the last papers'], night: ['Working by lamplight'] },
  astro: { morning: ['Saying goodbye to the stars'], evening: ['Waiting for the first star'], night: ['Watching the night sky'] },
};

/** After a few seconds, reassure instead of joking. */
export const LONG_WAIT_LINES = ['Almost there', 'Still on it, promise', 'Good things take a moment', 'Nearly ready', 'Just a little longer', 'Thanks for waiting'];

export function timeOfDay(date = new Date()): 'morning' | 'evening' | 'night' | null {
  const h = date.getHours();
  if (h >= 5 && h < 11) return 'morning';
  if (h >= 17 && h < 22) return 'evening';
  if (h >= 22 || h < 5) return 'night';
  return null;
}

/** Every phrase available to a workspace right now, as display strings. */
export function phrasesFor(workspace: PhraseWorkspace, date = new Date()): string[] {
  const set = LOADER_PHRASES[workspace] || LOADER_PHRASES.kite;
  const moment = timeOfDay(date);
  return [
    ...set.verbs.map(verb => verb + '…'),
    ...set.lines.map(line => line + '…'),
    ...(moment ? TIME_OF_DAY_LINES[workspace]?.[moment] || [] : []).map(line => line + '…'),
  ];
}

/** A shuffled, non-repeating sequence; the first item avoids the last one shown. */
export function phraseSequence(workspace: PhraseWorkspace, random: () => number = Math.random): string[] {
  const list = phrasesFor(workspace);
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [list[i], list[j]] = [list[j], list[i]];
  }
  let last = '';
  try { last = sessionStorage.getItem('sterling.loader.phrase.' + workspace) || ''; } catch { /* ignore */ }
  if (list.length > 1 && list[0] === last) list.push(list.shift()!);
  return list;
}

export function rememberPhrase(workspace: PhraseWorkspace, phrase: string) {
  try { sessionStorage.setItem('sterling.loader.phrase.' + workspace, phrase); } catch { /* ignore */ }
}
