import { useEffect, useRef, useState } from 'react';
import { useIcons8Experience, type LoaderMode } from '../../store/useIcons8Experience';
import { loaderAnimationsFor, loaderAsset, nextLoaderAnimation, type LoaderAnimation, type LoaderWorkspace } from './loaderLibrary';
import { LONG_WAIT_LINES, phraseSequence, rememberPhrase, type PhraseWorkspace } from './loaderPhrases';
import './icons8Loader.css';

export type WorkspaceType = 'kite' | 'radio' | 'tv' | 'astro' | 'data';

/** Legacy scenario names still select the workspace; the art comes from the library. */
export type LoaderScenario =
  | 'launch' | 'random' | 'generic'
  | 'workspace-kite' | 'workspace-kite-candles' | 'workspace-kite-delta' | 'workspace-kite-depth' | 'workspace-kite-terminal'
  | 'workspace-radio' | 'workspace-radio-turntable' | 'workspace-radio-antenna' | 'workspace-radio-reels'
  | 'workspace-tv' | 'workspace-tv-radar' | 'workspace-tv-satellite' | 'workspace-tv-cinema'
  | 'workspace-astro' | 'workspace-pcr' | 'workspace-backtest' | 'workspace-data';

export interface Icons8LoaderProps {
  scenario?: LoaderScenario;
  workspace?: WorkspaceType;
  /** What is loading ("Loading orders…"). Shown under the playful line, or alone in simple mode. */
  text?: string;
  size?: 'small' | 'medium' | 'large' | 'fullscreen';
  /** Kept for compatibility; every loader now draws from the shuffled library. */
  random?: boolean;
  className?: string;
  /** Preview a mode without changing the saved preference (settings screen). */
  modeOverride?: LoaderMode;
}

const PHRASE_MS = 2200;
const LONG_WAIT_MS = 7000;

export function resolveWorkspace(explicit?: WorkspaceType, scenario?: LoaderScenario): WorkspaceType {
  if (explicit) return explicit;
  if (scenario?.startsWith('workspace-kite') || scenario === 'workspace-pcr') return 'kite';
  if (scenario?.startsWith('workspace-radio')) return 'radio';
  if (scenario?.startsWith('workspace-tv')) return 'tv';
  if (scenario === 'workspace-astro') return 'astro';
  if (scenario === 'workspace-data' || scenario === 'workspace-backtest') return 'data';
  if (typeof window !== 'undefined') {
    const path = window.location?.pathname || '';
    if (path.startsWith('/radio')) return 'radio';
    if (path.startsWith('/tv')) return 'tv';
    try {
      const stored = localStorage.getItem('sterling_current_workspace') || localStorage.getItem('sterling.workspace');
      if (stored === 'radio' || stored === 'tv' || stored === 'kite') return stored;
    } catch { /* storage unavailable */ }
  }
  return 'kite';
}

/** Data and astrology screens borrow KITE's desk-and-chart art. */
const artWorkspace = (ws: WorkspaceType): LoaderWorkspace => (ws === 'radio' || ws === 'tv' ? ws : 'kite');

function useReducedMotion(): boolean {
  const query = '(prefers-reduced-motion: reduce)';
  const [reduced, setReduced] = useState(() => typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(query).matches);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return;
    const media = window.matchMedia(query);
    const update = () => setReduced(media.matches);
    media.addEventListener?.('change', update);
    return () => media.removeEventListener?.('change', update);
  }, []);
  return reduced;
}

/**
 * VP9 alpha video plays transparently in Chromium and Firefox. Safari and every
 * iOS browser (all WebKit) would draw it on black, so they get the still frame.
 */
function supportsAlphaWebm(): boolean {
  if (typeof navigator === 'undefined') return false;
  const ua = navigator.userAgent || '';
  const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const safari = /AppleWebKit/.test(ua) && !/Chrome|Chromium|Edg|Firefox|OPR/.test(ua);
  return !ios && !safari;
}

export function pickAnimation(ws: LoaderWorkspace, variety: 'shuffle' | 'single', favourite?: string): LoaderAnimation {
  if (variety === 'single') {
    return loaderAnimationsFor(ws).find(item => item.id === favourite) || loaderAnimationsFor(ws)[0];
  }
  return nextLoaderAnimation(ws);
}

export function Icons8Loader({ scenario = 'random', workspace, text, size = 'medium', className = '', modeOverride }: Icons8LoaderProps) {
  const { options } = useIcons8Experience();
  const reducedMotion = useReducedMotion();
  const ws = resolveWorkspace(workspace, scenario);
  const artWs = artWorkspace(ws);

  // Master off, or the illustration family turned off, narrows what can show.
  let mode: LoaderMode = modeOverride || options.loaderMode;
  if (!options.enabled) mode = 'simple';
  else if (!options.illustrations && mode !== 'simple') mode = mode === 'illustration' ? 'simple' : 'words';
  const showArt = mode === 'both' || mode === 'illustration';
  const showWords = mode === 'both' || mode === 'words';

  // One pick per mount: the shuffle bag guarantees the next load looks different.
  const [animation] = useState(() => pickAnimation(artWs, options.loaderVariety, options.loaderFavourites[artWs]));
  const [phrases] = useState(() => phraseSequence(ws as PhraseWorkspace));
  const [index, setIndex] = useState(0);
  const [longWait, setLongWait] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);
  const started = useRef(Date.now());

  useEffect(() => {
    if (!showWords || reducedMotion) return;
    const timer = window.setInterval(() => {
      setIndex(i => i + 1);
      if (Date.now() - started.current > LONG_WAIT_MS) setLongWait(true);
    }, PHRASE_MS);
    return () => window.clearInterval(timer);
  }, [showWords, reducedMotion]);

  // Every third line after a long wait is a reassurance, not a joke.
  const phrase = longWait && index % 3 === 0
    ? LONG_WAIT_LINES[(index / 3) % LONG_WAIT_LINES.length] + '…'
    : phrases[index % phrases.length];
  useEffect(() => { if (showWords) rememberPhrase(ws as PhraseWorkspace, phrase); }, [phrase, showWords, ws]);

  if (mode === 'simple') {
    return (
      <div role="status" aria-live="polite" data-workspace={ws} data-mode="simple"
        className={`i8l i8l--${size} i8l--simple icons8-loader-fallback ${className}`}>
        <span className="i8l-spinner" aria-hidden="true" />
        <p className="i8l-context">{text || 'Loading…'}</p>
      </div>
    );
  }

  const still = reducedMotion || videoFailed || !supportsAlphaWebm();
  return (
    <div role="status" aria-live="polite" aria-label={text || (showWords ? phrase : 'Loading…')}
      data-workspace={ws} data-scenario={animation.id} data-mode={mode}
      className={`i8l i8l--${size} i8l--${mode} icons8-animated-loader${reducedMotion ? ' i8l--reduced' : ''} ${className}`}>
      {showArt && (
        <div className="i8l-art" aria-hidden="true">
          <span className="i8l-halo" />
          {still
            ? <img className="i8l-media i8l-still" src={loaderAsset(animation, 'webp')} alt="" decoding="async" />
            : <video className="i8l-media" src={loaderAsset(animation, 'webm')} poster={loaderAsset(animation, 'webp')}
                autoPlay loop muted playsInline preload="auto" disablePictureInPicture onError={() => setVideoFailed(true)} />}
        </div>
      )}
      <div className="i8l-copy">
        {showWords && <p className="i8l-phrase" aria-hidden="true"><span key={index} className="i8l-phrase-text">{phrase}</span></p>}
        {text && <p className="i8l-context">{text}</p>}
        {!showWords && !text && <p className="i8l-context">Loading…</p>}
      </div>
    </div>
  );
}
