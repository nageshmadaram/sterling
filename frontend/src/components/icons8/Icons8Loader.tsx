import React, { useEffect, useMemo, useState } from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export type WorkspaceType = 'kite' | 'radio' | 'tv' | 'astro' | 'data';

export type LoaderScenario =
  | 'launch'
  | 'workspace-kite'
  | 'workspace-kite-candles'
  | 'workspace-kite-delta'
  | 'workspace-kite-depth'
  | 'workspace-kite-terminal'
  | 'workspace-radio'
  | 'workspace-radio-turntable'
  | 'workspace-radio-antenna'
  | 'workspace-radio-reels'
  | 'workspace-tv'
  | 'workspace-tv-radar'
  | 'workspace-tv-satellite'
  | 'workspace-tv-cinema'
  | 'workspace-astro'
  | 'workspace-pcr'
  | 'workspace-backtest'
  | 'workspace-data'
  | 'random'
  | 'generic';

export interface Icons8LoaderProps {
  scenario?: LoaderScenario;
  workspace?: WorkspaceType;
  text?: string;
  size?: 'small' | 'medium' | 'large' | 'fullscreen';
  random?: boolean;
  className?: string;
}

export const WORKSPACE_SCENARIOS: Record<WorkspaceType, LoaderScenario[]> = {
  kite: [
    'workspace-kite',
    'workspace-kite-terminal',
    'workspace-kite-candles',
    'workspace-kite-delta',
    'workspace-kite-depth',
    'workspace-pcr',
    'workspace-backtest',
  ],
  radio: [
    'workspace-radio',
    'workspace-radio-turntable',
    'workspace-radio-antenna',
    'workspace-radio-reels',
  ],
  tv: [
    'workspace-tv',
    'workspace-tv-radar',
    'workspace-tv-satellite',
    'workspace-tv-cinema',
  ],
  astro: ['workspace-astro'],
  data: ['workspace-data', 'workspace-backtest'],
};

export const WORKSPACE_QUOTES: Record<WorkspaceType, string[]> = {
  kite: [
    'Synthesizing order book depth & market liquidity…',
    'Calibrating option Greeks and volatility surface…',
    'Streaming tick-by-tick market depth from live feeds…',
    'Analyzing gamma exposure and delta-neutral zones…',
    'Synchronizing quantum backtest simulation engines…',
    'Filtering noise, extracting institutional alpha…',
    'Connecting secure broker communication pipeline…',
    'Aligning multi-leg options execution architecture…',
    'Validating pre-trade risk boundaries and margin leverage…',
    'Tracing institutional order flow and volume profile…',
  ],
  radio: [
    'Tuning high-precision audio and broadcast streams…',
    'Initializing real-time stream acoustic harmonics…',
    'Calibrating lossless stereophonic stream buffer…',
    'Synchronizing live radio stations and sonic spectrum…',
    'Synthesizing frequency resonance and analog acoustics…',
    'Filtering ambient interference for crisp broadcast clarity…',
    'Connecting low-latency audio transmission pipeline…',
    'Modulating live station feed and track metadata…',
  ],
  tv: [
    'Calibrating orbital broadcast transponders…',
    'Tuning ultra-HD video stream raster and frame buffer…',
    'Locking satellite downlink carrier frequency…',
    'Synchronizing multichannel IPTV and live media feeds…',
    'Decoding high-efficiency video transport packets…',
    'Aligning orbital communication telemetry and feeds…',
    'Buffering low-jitter video stream and playback pipeline…',
    'Scanning space satellite spectrum for active broadcast channels…',
  ],
  astro: [
    'Harmonizing celestial transits and planetary cycles…',
    'Calculating ephemeris coordinates and lunar node ingress…',
  ],
  data: [
    'Synchronizing persistent market historical storage…',
    'Indexing tick data partitions and compressed blocks…',
  ],
};

const ALL_SCENARIOS: LoaderScenario[] = [
  ...WORKSPACE_SCENARIOS.kite,
  ...WORKSPACE_SCENARIOS.radio,
  ...WORKSPACE_SCENARIOS.tv,
  ...WORKSPACE_SCENARIOS.astro,
  ...WORKSPACE_SCENARIOS.data,
];

function resolveWorkspace(explicitWs?: WorkspaceType, explicitScenario?: LoaderScenario): WorkspaceType {
  if (explicitWs) return explicitWs;
  if (explicitScenario?.startsWith('workspace-kite') || explicitScenario === 'workspace-pcr') return 'kite';
  if (explicitScenario?.startsWith('workspace-radio')) return 'radio';
  if (explicitScenario?.startsWith('workspace-tv')) return 'tv';
  if (explicitScenario?.startsWith('workspace-astro')) return 'astro';
  if (explicitScenario?.startsWith('workspace-data') || explicitScenario === 'workspace-backtest') return 'data';

  if (typeof window !== 'undefined') {
    const path = window.location?.pathname || '';
    if (path.startsWith('/radio')) return 'radio';
    if (path.startsWith('/tv')) return 'tv';
    if (path.startsWith('/kite')) return 'kite';
    try {
      const stored = localStorage.getItem('sterling_current_workspace') || localStorage.getItem('sterling.workspace');
      if (stored === 'radio' || stored === 'tv' || stored === 'kite') return stored;
    } catch {}
  }
  return 'kite';
}

function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(() =>
    typeof window !== 'undefined' && typeof window.matchMedia === 'function'
      ? window.matchMedia('(prefers-reduced-motion: reduce)').matches
      : false);
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener?.('change', update);
    return () => media.removeEventListener?.('change', update);
  }, []);
  return reduced;
}

export function Icons8Loader({
  scenario = 'random',
  workspace,
  text,
  size = 'medium',
  random = scenario === 'random',
  className = '',
}: Icons8LoaderProps) {
  const { options } = useIcons8Experience();
  const reducedMotion = useReducedMotion();
  const currentWs = resolveWorkspace(workspace, scenario);

  // Pick random scenario and quote scoped to the current workspace, avoiding consecutive repeats
  const chosenScenario = useMemo(() => {
    if (random || scenario === 'random') {
      const pool = WORKSPACE_SCENARIOS[currentWs] || WORKSPACE_SCENARIOS.kite;
      const key = `sterling_last_loader_scenario_${currentWs}`;
      let last = '';
      try { last = sessionStorage.getItem(key) || ''; } catch {}
      const candidatePool = pool.filter(s => s !== last);
      const choice = candidatePool.length
        ? candidatePool[Math.floor(Math.random() * candidatePool.length)]
        : pool[Math.floor(Math.random() * pool.length)];
      // Recorded in effect after the DOM commit.
      return choice;
    }
    return scenario;
  }, [scenario, random, currentWs]);

  const chosenQuote = useMemo(() => {
    if (text) return text;
    const quotes = WORKSPACE_QUOTES[currentWs] || WORKSPACE_QUOTES.kite;
    const key = `sterling_last_loader_quote_${currentWs}`;
    let last = '';
    try { last = sessionStorage.getItem(key) || ''; } catch {}
    const candidatePool = quotes.filter(q => q !== last);
    const choice = candidatePool.length
      ? candidatePool[Math.floor(Math.random() * candidatePool.length)]
      : quotes[Math.floor(Math.random() * quotes.length)];
    // Recorded in effect after the DOM commit.
    return choice;
  }, [text, currentWs]);

  // React render must remain pure: record random choices after commit.
  useEffect(() => {
    if (!options.enabled || !options.illustrations || reducedMotion) return;
    try {
      if (random || scenario === 'random') {
        sessionStorage.setItem(`sterling_last_loader_scenario_${currentWs}`, chosenScenario);
      }
      if (!text) {
        sessionStorage.setItem(`sterling_last_loader_quote_${currentWs}`, chosenQuote);
      }
    } catch { /* storage may be unavailable */ }
  }, [options.enabled, options.illustrations, reducedMotion, random, scenario, text, currentWs, chosenScenario, chosenQuote]);

  // Dimension scaling
  const dim = size === 'small' ? 56 : size === 'large' ? 140 : size === 'fullscreen' ? 160 : 96;

  // Fallback native spinner if Icons8 experience is toggled off
  if (!options.enabled || !options.illustrations || reducedMotion) {
    return (
      <div
        role="status"
        aria-live="polite"
        className={`icons8-loader-fallback ${className}`}
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: size === 'small' ? '12px' : '32px 16px',
          width: '100%',
          height: size === 'small' ? 'auto' : '100%',
          minHeight: size === 'small' ? 'auto' : '100%',
          flex: 1,
          margin: 'auto',
          color: 'var(--k-dim)',
          textAlign: 'center',
          boxSizing: 'border-box',
        }}
      >
        <svg
          width={size === 'small' ? 20 : 28}
          height={size === 'small' ? 20 : 28}
          viewBox="0 0 28 28"
          fill="none"
          aria-hidden="true"
        >
          <circle
            cx="14"
            cy="14"
            r="11"
            stroke="currentColor"
            strokeWidth="2.5"
            strokeDasharray="48 22"
          >
            {!reducedMotion && <animateTransform
              attributeName="transform"
              type="rotate"
              from="0 14 14"
              to="360 14 14"
              dur="0.8s"
              repeatCount="indefinite"
            />}
          </circle>
        </svg>
        <p style={{ marginTop: 10, fontSize: 12.5, color: 'var(--k-dim)' }}>
          {text || 'Loading…'}
        </p>
      </div>
    );
  }

  const renderAnimationSvg = () => {
    switch (chosenScenario) {
      case 'launch':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-spin     { from { transform: rotate(0deg);   } to { transform: rotate(360deg);  } }
              @keyframes i8-spin-rev { from { transform: rotate(360deg); } to { transform: rotate(0deg);    } }
              @keyframes i8-pulse {
                0%, 100% { transform: scale(1);    opacity: 0.88; }
                50%       { transform: scale(1.10); opacity: 1;    }
              }
              .i8-l-ring1 { transform-origin: 80px 80px; animation: i8-spin     10s linear              infinite; will-change: transform; }
              .i8-l-ring2 { transform-origin: 80px 80px; animation: i8-spin-rev  7s linear              infinite; will-change: transform; }
              .i8-l-core  { transform-origin: 80px 80px; animation: i8-pulse    2.6s ease-in-out        infinite; will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="66" stroke="var(--k-brand)" strokeWidth="1.2" strokeDasharray="6 8" opacity="0.45" className="i8-l-ring1" />
            <circle cx="80" cy="80" r="48" stroke="var(--k-brand)" strokeWidth="1.6" strokeDasharray="18 10" opacity="0.65" className="i8-l-ring2" />
            <circle cx="80" cy="14" r="4" fill="var(--k-brand)" className="i8-l-ring1" />
            <circle cx="80" cy="146" r="3" fill="var(--k-brand)" opacity="0.6" className="i8-l-ring1" />
            <circle cx="32" cy="80" r="3.5" fill="var(--k-brand)" className="i8-l-ring2" />
            <circle cx="128" cy="80" r="4.5" fill="var(--k-brand)" className="i8-l-ring2" />
            <g className="i8-l-core">
              <circle cx="80" cy="80" r="22" fill="var(--k-brand)" opacity="0.14" />
              <path d="M80 62 L85 75 L98 80 L85 85 L80 98 L75 85 L62 80 L75 75 Z" fill="var(--k-brand)" />
              <circle cx="80" cy="80" r="3.5" fill="#ffffff" />
            </g>
          </svg>
        );

      /* ── KITE (TRADING) WORKSPACE ANIMATIONS ── */
      case 'workspace-kite':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-k-grid-pulse {
                0%, 100% { opacity: 0.30; }
                50%       { opacity: 0.65; }
              }
              @keyframes i8-k-trend-flow {
                0%   { stroke-dashoffset: 160; }
                100% { stroke-dashoffset: 0;   }
              }
              @keyframes i8-k-candle-up {
                0%, 100% { transform: scaleY(1);    }
                50%       { transform: scaleY(1.18); }
              }
              @keyframes i8-k-candle-down {
                0%, 100% { transform: scaleY(1);    }
                50%       { transform: scaleY(0.84); }
              }
              @keyframes i8-k-vol-pulse {
                0%, 100% { transform: scaleY(0.55); }
                50%       { transform: scaleY(1.10); }
              }
              @keyframes i8-k-tick-ping {
                0%, 100% { transform: scale(1);    opacity: 0.85; }
                50%       { transform: scale(1.30); opacity: 0.25; }
              }
              /* harmonic durations: grid 4s, candles 2.4/2.8/3.2s, volume 1.6-2.2s staggered */
              .i8-k-grid    { animation: i8-k-grid-pulse  4s   ease-in-out infinite; }
              .i8-k-trend   { stroke-dasharray: 160; animation: i8-k-trend-flow 2.8s cubic-bezier(0.05,0.7,0.1,1) infinite alternate; will-change: stroke-dashoffset; }
              .i8-k-c1      { transform-origin: 52px 76px;  animation: i8-k-candle-up   2.4s cubic-bezier(0.2,0,0,1) infinite;         will-change: transform; }
              .i8-k-c2      { transform-origin: 76px 70px;  animation: i8-k-candle-down 2.8s cubic-bezier(0.2,0,0,1) infinite;         will-change: transform; }
              .i8-k-c3      { transform-origin: 100px 58px; animation: i8-k-candle-up   3.2s cubic-bezier(0.2,0,0,1) infinite;         will-change: transform; }
              .i8-k-v1      { transform-origin: 40px 132px; animation: i8-k-vol-pulse   1.6s ease-in-out 0s    infinite;               will-change: transform; }
              .i8-k-v2      { transform-origin: 64px 132px; animation: i8-k-vol-pulse   1.9s ease-in-out 0.25s infinite;               will-change: transform; }
              .i8-k-v3      { transform-origin: 88px 132px; animation: i8-k-vol-pulse   1.7s ease-in-out 0.5s  infinite;               will-change: transform; }
              .i8-k-v4      { transform-origin: 112px 132px;animation: i8-k-vol-pulse   2.2s ease-in-out 0.15s infinite;               will-change: transform; }
              .i8-k-beacon  { transform-origin: 122px 42px; animation: i8-k-tick-ping   1.8s cubic-bezier(0.05,0.7,0.1,1) infinite;   will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="64" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Chart Grid Lines */}
            <g className="i8-k-grid">
              <line x1="28" y1="46" x2="132" y2="46" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1="28" y1="76" x2="132" y2="76" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1="28" y1="106" x2="132" y2="106" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1="52" y1="28" x2="52" y2="132" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1="88" y1="28" x2="88" y2="132" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
              <line x1="122" y1="28" x2="122" y2="132" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="3 3" />
            </g>
            {/* Volume Bars at Bottom */}
            <rect x="36" y="118" width="8" height="14" rx="1.5" fill="var(--k-green)" opacity="0.6" className="i8-k-v1" />
            <rect x="60" y="112" width="8" height="20" rx="1.5" fill="var(--k-red)" opacity="0.6" className="i8-k-v2" />
            <rect x="84" y="108" width="8" height="24" rx="1.5" fill="var(--k-green)" opacity="0.75" className="i8-k-v3" />
            <rect x="108" y="114" width="8" height="18" rx="1.5" fill="var(--k-green)" opacity="0.65" className="i8-k-v4" />
            <line x1="28" y1="132" x2="132" y2="132" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Candlestick 1: Bullish */}
            <line x1="52" y1="60" x2="52" y2="102" stroke="var(--k-green)" strokeWidth="1.6" />
            <rect x="46" y="68" width="12" height="22" rx="2" fill="var(--k-green)" className="i8-k-c1" />
            {/* Candlestick 2: Bearish */}
            <line x1="76" y1="52" x2="76" y2="98" stroke="var(--k-red)" strokeWidth="1.6" />
            <rect x="70" y="60" width="12" height="26" rx="2" fill="var(--k-red)" className="i8-k-c2" />
            {/* Candlestick 3: Bullish breakout */}
            <line x1="100" y1="38" x2="100" y2="92" stroke="var(--k-green)" strokeWidth="1.6" />
            <rect x="94" y="46" width="12" height="34" rx="2" fill="var(--k-green)" className="i8-k-c3" />
            {/* Dynamic Trendline across chart */}
            <path d="M34 94 Q 58 84 76 72 T 122 42" stroke="var(--k-brand)" strokeWidth="2.5" fill="none" strokeLinecap="round" className="i8-k-trend" />
            {/* Live price tick beacon */}
            <circle cx="122" cy="42" r="9" stroke="var(--k-brand)" strokeWidth="1.5" fill="none" className="i8-k-beacon" />
            <circle cx="122" cy="42" r="4" fill="var(--k-brand)" />
            <circle cx="122" cy="42" r="1.8" fill="#ffffff" />
          </svg>
        );

      case 'workspace-kite-terminal':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-kt-cursor { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
              @keyframes i8-kt-scan {
                0%   { transform: translateY(0px);  opacity: 0;    }
                15%  { opacity: 0.4; }
                85%  { opacity: 0.4; }
                100% { transform: translateY(80px); opacity: 0;    }
              }
              @keyframes i8-kt-bars {
                0%, 100% { transform: scaleY(0.35); }
                50%       { transform: scaleY(1);    }
              }
              /* cursor blinks at natural 1 s cadence */
              .i8-kt-cur      { animation: i8-kt-cursor  1.0s  steps(2, start)              infinite; }
              /* scanline glides smoothly with a soft fade in/out */
              .i8-kt-scanline { animation: i8-kt-scan    3.2s  cubic-bezier(0.2, 0, 0, 1)   infinite; will-change: transform, opacity; }
              /* bar heights stagger harmonically; all use decelerate ease */
              .i8-kt-b1 { transform-origin: 48px  120px; animation: i8-kt-bars 1.4s cubic-bezier(0.05,0.7,0.1,1) 0s    infinite; will-change: transform; }
              .i8-kt-b2 { transform-origin: 64px  120px; animation: i8-kt-bars 1.8s cubic-bezier(0.05,0.7,0.1,1) 0.18s infinite; will-change: transform; }
              .i8-kt-b3 { transform-origin: 80px  120px; animation: i8-kt-bars 1.6s cubic-bezier(0.05,0.7,0.1,1) 0.36s infinite; will-change: transform; }
              .i8-kt-b4 { transform-origin: 96px  120px; animation: i8-kt-bars 2.0s cubic-bezier(0.05,0.7,0.1,1) 0.12s infinite; will-change: transform; }
              .i8-kt-b5 { transform-origin: 112px 120px; animation: i8-kt-bars 1.5s cubic-bezier(0.05,0.7,0.1,1) 0.27s infinite; will-change: transform; }
            `}</style>
            {/* Terminal Window Frame */}
            <rect x="22" y="24" width="116" height="112" rx="7" fill="var(--k-bg)" stroke="var(--k-border)" strokeWidth="1.8" />
            {/* Title Bar */}
            <rect x="22" y="24" width="116" height="22" rx="7" fill="var(--k-surface-2)" />
            <rect x="22" y="38" width="116" height="8" fill="var(--k-surface-2)" />
            <line x1="22" y1="46" x2="138" y2="46" stroke="var(--k-border)" strokeWidth="1" />
            {/* Window control dots */}
            <circle cx="34" cy="35" r="3" fill="#f43f5e" />
            <circle cx="44" cy="35" r="3" fill="#facc15" />
            <circle cx="54" cy="35" r="3" fill="#10b981" />
            {/* Terminal Title */}
            <rect x="68" y="32" width="46" height="6" rx="3" fill="var(--k-border)" opacity="0.6" />
            {/* Terminal Body Content */}
            {/* Line 1: Prompt */}
            <path d="M34 60 L40 64 L34 68" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            <rect x="46" y="59" width="36" height="6" rx="2" fill="var(--k-dim)" opacity="0.5" />
            <rect x="86" y="58" width="5" height="10" rx="1" fill="var(--k-brand)" className="i8-kt-cur" />
            {/* Line 2: Status */}
            <circle cx="36" cy="78" r="2.5" fill="#10b981" />
            <rect x="44" y="75" width="54" height="6" rx="2" fill="var(--k-dim)" opacity="0.4" />
            {/* Chart Bars inside terminal */}
            <rect x="44" y="98" width="8" height="22" rx="1.5" fill="#10b981" className="i8-kt-b1" />
            <rect x="60" y="92" width="8" height="28" rx="1.5" fill="var(--k-brand)" className="i8-kt-b2" />
            <rect x="76" y="86" width="8" height="34" rx="1.5" fill="#10b981" className="i8-kt-b3" />
            <rect x="92" y="102" width="8" height="18" rx="1.5" fill="#f43f5e" className="i8-kt-b4" />
            <rect x="108" y="90" width="8" height="30" rx="1.5" fill="#10b981" className="i8-kt-b5" />
            <line x1="34" y1="120" x2="126" y2="120" stroke="var(--k-border)" strokeWidth="1" />
            {/* CRT Scanline */}
            <g clipPath="url(#kt-screen-clip)">
              <line x1="24" y1="48" x2="136" y2="48" stroke="var(--k-brand)" strokeWidth="2.5" className="i8-kt-scanline" />
            </g>
            <defs>
              <clipPath id="kt-screen-clip">
                <rect x="24" y="47" width="112" height="87" />
              </clipPath>
            </defs>
          </svg>
        );

      case 'workspace-kite-candles':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-candle-up {
                0%, 100% { transform: scaleY(1);    }
                50%       { transform: scaleY(1.18); }
              }
              @keyframes i8-candle-down {
                0%, 100% { transform: scaleY(1);    }
                50%       { transform: scaleY(0.86); }
              }
              @keyframes i8-price-tick {
                0%, 100% { transform: translateY(0px);  }
                50%       { transform: translateY(-7px); }
              }
              .i8-c-up   { transform-origin: 50% 80px; animation: i8-candle-up   2.2s cubic-bezier(0.2,0,0,1)     infinite;       will-change: transform; }
              .i8-c-down { transform-origin: 50% 80px; animation: i8-candle-down 2.8s cubic-bezier(0.2,0,0,1)     infinite;       will-change: transform; }
              .i8-c-tick {                             animation: i8-price-tick  1.6s cubic-bezier(0.05,0.7,0.1,1) infinite;      will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Grid & moving price line */}
            <line x1="26" y1="80" x2="134" y2="80" stroke="var(--k-brand)" strokeWidth="1" strokeDasharray="4 4" opacity="0.4" />
            <line x1="26" y1="52" x2="134" y2="52" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="2 4" opacity="0.4" />
            <line x1="26" y1="108" x2="134" y2="108" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="2 4" opacity="0.4" />
            {/* Candlestick 1: Bullish */}
            <line x1="44" y1="60" x2="44" y2="108" stroke="#10b981" strokeWidth="1.6" />
            <rect x="38" y="70" width="12" height="26" rx="2" fill="#10b981" className="i8-c-up" />
            {/* Candlestick 2: Bearish */}
            <line x1="68" y1="46" x2="68" y2="114" stroke="#f43f5e" strokeWidth="1.6" />
            <rect x="62" y="56" width="12" height="38" rx="2" fill="#f43f5e" className="i8-c-down" />
            {/* Candlestick 3: Bullish */}
            <line x1="92" y1="36" x2="92" y2="120" stroke="#10b981" strokeWidth="1.6" />
            <rect x="86" y="48" width="12" height="48" rx="2" fill="#10b981" className="i8-c-up" />
            {/* Candlestick 4: Bullish */}
            <line x1="116" y1="50" x2="116" y2="98" stroke="#10b981" strokeWidth="1.6" />
            <rect x="110" y="60" width="12" height="24" rx="2" fill="#10b981" className="i8-c-down" />
            {/* Real-time price cursor spark */}
            <g className="i8-c-tick">
              <circle cx="92" cy="48" r="4.5" fill="var(--k-brand)" />
              <circle cx="92" cy="48" r="2" fill="#ffffff" />
            </g>
          </svg>
        );

      case 'workspace-kite-delta':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-delta-rot { from { transform: rotate(0deg);   } to { transform: rotate(360deg);  } }
              @keyframes i8-delta-rev { from { transform: rotate(360deg); } to { transform: rotate(0deg);    } }
              /* outer ring slow-smooth, inner diamond counters at a prime-ratio speed */
              .i8-d-rot1 { transform-origin: 80px 80px; animation: i8-delta-rot 12s linear infinite; will-change: transform; }
              .i8-d-rot2 { transform-origin: 80px 80px; animation: i8-delta-rev  8s linear infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="80" cy="80" r="50" stroke="var(--k-brand)" strokeWidth="1.4" opacity="0.4" />
            <circle cx="80" cy="80" r="36" stroke="var(--k-brand)" strokeWidth="1.6" strokeDasharray="10 6" opacity="0.7" className="i8-d-rot1" />
            {/* Call strike node (Green) */}
            <circle cx="80" cy="44" r="5" fill="#10b981" className="i8-d-rot1" />
            {/* Put strike node (Red) */}
            <circle cx="80" cy="116" r="5" fill="#f43f5e" className="i8-d-rot1" />
            {/* Delta equilibrium axis */}
            <line x1="30" y1="80" x2="130" y2="80" stroke="var(--k-border)" strokeWidth="1.4" strokeDasharray="4 4" />
            {/* Center diamond core */}
            <polygon points="80,58 96,80 80,102 64,80" fill="var(--k-brand)" opacity="0.8" className="i8-d-rot2" />
            <circle cx="80" cy="80" r="4" fill="#ffffff" />
          </svg>
        );

      case 'workspace-kite-depth':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-depth-pulse {
                0%, 100% { opacity: 0.65; transform: scale(1);    }
                50%       { opacity: 1;    transform: scale(1.08); }
              }
              .i8-dp-core { transform-origin: 80px 80px; animation: i8-depth-pulse 2.4s ease-in-out infinite; will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Bids curve (Green) */}
            <path d="M28 112 Q 54 108 80 80" stroke="#10b981" strokeWidth="3" fill="none" strokeLinecap="round" />
            {/* Asks curve (Red) */}
            <path d="M80 80 Q 106 52 132 46" stroke="#f43f5e" strokeWidth="3" fill="none" strokeLinecap="round" />
            {/* Alpha intersection spark */}
            <g className="i8-dp-core">
              <circle cx="80" cy="80" r="14" fill="var(--k-brand)" opacity="0.2" />
              <circle cx="80" cy="80" r="6" fill="var(--k-brand)" />
              <circle cx="80" cy="80" r="2.5" fill="#ffffff" />
            </g>
          </svg>
        );

      /* ── RADIO (ECHO) WORKSPACE ANIMATIONS ── */
      case 'workspace-radio':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              /* scaleY from a bottom anchor — all bars share one keyframe,
                 staggered delays and prime-ratio durations give organic feel. */
              @keyframes i8-eq-bar {
                0%, 100% { transform: scaleY(0.18); }
                50%       { transform: scaleY(1);    }
              }
              @keyframes i8-note-fly {
                0%   { transform: translate(0px,  0px)  scale(0.55); opacity: 0;   }
                40%  { opacity: 1; }
                100% { transform: translate(20px, -28px) scale(1.05); opacity: 0; }
              }
              /* anchor each bar at its bottom edge */
              .i8-r-w1 { transform-origin: 39px  95px;  animation: i8-eq-bar 1.2s cubic-bezier(0.05,0.7,0.1,1) 0s    infinite; will-change: transform; }
              .i8-r-w2 { transform-origin: 52px  105px; animation: i8-eq-bar 1.5s cubic-bezier(0.05,0.7,0.1,1) 0.15s infinite; will-change: transform; }
              .i8-r-w3 { transform-origin: 65px  116px; animation: i8-eq-bar 1.1s cubic-bezier(0.05,0.7,0.1,1) 0.30s infinite; will-change: transform; }
              .i8-r-w4 { transform-origin: 78px  120px; animation: i8-eq-bar 1.4s cubic-bezier(0.05,0.7,0.1,1) 0.08s infinite; will-change: transform; }
              .i8-r-w5 { transform-origin: 91px  110px; animation: i8-eq-bar 1.3s cubic-bezier(0.05,0.7,0.1,1) 0.22s infinite; will-change: transform; }
              .i8-r-w6 { transform-origin: 104px 100px; animation: i8-eq-bar 1.6s cubic-bezier(0.05,0.7,0.1,1) 0.38s infinite; will-change: transform; }
              .i8-r-note { animation: i8-note-fly 2.8s cubic-bezier(0.05,0.7,0.1,1) infinite; will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="36" y="65" width="7" height="30" rx="3.5" fill="var(--k-brand)" opacity="0.6" className="i8-r-w1" />
            <rect x="49" y="55" width="7" height="50" rx="3.5" fill="var(--k-brand)" opacity="0.8" className="i8-r-w2" />
            <rect x="62" y="44" width="7" height="72" rx="3.5" fill="var(--k-brand)" className="i8-r-w3" />
            <rect x="75" y="40" width="7" height="80" rx="3.5" fill="var(--k-brand)" className="i8-r-w4" />
            <rect x="88" y="50" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.85" className="i8-r-w5" />
            <rect x="101" y="60" width="7" height="40" rx="3.5" fill="var(--k-brand)" opacity="0.7" className="i8-r-w6" />
            <rect x="114" y="68" width="7" height="24" rx="3.5" fill="var(--k-brand)" opacity="0.5" className="i8-r-w1" />
            <g className="i8-r-note" transform="translate(100, 40)">
              <path d="M12 4v10a3 3 0 1 1-2-2.83V6l6-1.5v6a3 3 0 1 1-2-2.83V2z" fill="var(--k-brand)" />
            </g>
          </svg>
        );

      case 'workspace-radio-turntable':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-tt-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              @keyframes i8-tt-arm  {
                0%, 100% { transform: rotate(0deg); }
                50%       { transform: rotate(5deg); }
              }
              /* vinyl at a natural 33 rpm feel; needle breathes slowly */
              .i8-tt-vinyl  { transform-origin: 80px 80px;  animation: i8-tt-spin 4.2s linear         infinite; will-change: transform; }
              .i8-tt-needle { transform-origin: 122px 34px; animation: i8-tt-arm  4s   ease-in-out    infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <g className="i8-tt-vinyl">
              <circle cx="80" cy="80" r="48" fill="#131d27" stroke="var(--k-brand)" strokeWidth="1.4" />
              <circle cx="80" cy="80" r="40" stroke="var(--k-brand)" strokeWidth="0.8" strokeDasharray="8 6" opacity="0.5" />
              <circle cx="80" cy="80" r="30" stroke="var(--k-brand)" strokeWidth="0.8" strokeDasharray="12 8" opacity="0.6" />
              <circle cx="80" cy="80" r="20" stroke="var(--k-brand)" strokeWidth="0.8" opacity="0.5" />
              <circle cx="80" cy="80" r="14" fill="var(--k-brand)" opacity="0.9" />
              <circle cx="80" cy="80" r="3" fill="#ffffff" />
            </g>
            <g className="i8-tt-needle">
              <circle cx="122" cy="34" r="5" fill="var(--k-brand)" />
              <line x1="122" y1="34" x2="108" y2="68" stroke="var(--k-brand)" strokeWidth="2.2" strokeLinecap="round" />
              <line x1="108" y1="68" x2="96" y2="76" stroke="var(--k-brand)" strokeWidth="2.2" strokeLinecap="round" />
              <circle cx="96" cy="76" r="2.5" fill="#ffffff" />
            </g>
          </svg>
        );

      case 'workspace-radio-antenna':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-ant-wave1 {
                0%, 100% { opacity: 0.15; transform: scale(0.92); }
                50%       { opacity: 1;    transform: scale(1);    }
              }
              @keyframes i8-ant-wave2 {
                0%, 100% { opacity: 0.08; transform: scale(0.87); }
                50%       { opacity: 0.75; transform: scale(1.04); }
              }
              /* inner ring pulses first, outer 0.5 s behind — ripple effect */
              .i8-ant-w1 { transform-origin: 80px 46px; animation: i8-ant-wave1 2.0s cubic-bezier(0.05,0.7,0.1,1) 0s   infinite; will-change: transform, opacity; }
              .i8-ant-w2 { transform-origin: 80px 46px; animation: i8-ant-wave2 2.0s cubic-bezier(0.05,0.7,0.1,1) 0.5s infinite; will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <polygon points="80,56 56,128 104,128" stroke="var(--k-brand)" strokeWidth="2" fill="none" />
            <line x1="64" y1="104" x2="96" y2="104" stroke="var(--k-brand)" strokeWidth="1.6" />
            <line x1="72" y1="80" x2="88" y2="80" stroke="var(--k-brand)" strokeWidth="1.6" />
            <line x1="80" y1="46" x2="80" y2="56" stroke="var(--k-brand)" strokeWidth="3" strokeLinecap="round" />
            <circle cx="80" cy="46" r="6" fill="var(--k-brand)" />
            <circle cx="80" cy="46" r="2.5" fill="#ffffff" />
            <g className="i8-ant-w1">
              <path d="M62 34 A 24 24 0 0 0 62 58" stroke="var(--k-brand)" strokeWidth="2" fill="none" strokeLinecap="round" />
              <path d="M98 34 A 24 24 0 0 1 98 58" stroke="var(--k-brand)" strokeWidth="2" fill="none" strokeLinecap="round" />
            </g>
            <g className="i8-ant-w2">
              <path d="M48 24 A 42 42 0 0 0 48 68" stroke="var(--k-brand)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
              <path d="M112 24 A 42 42 0 0 1 112 68" stroke="var(--k-brand)" strokeWidth="1.6" fill="none" strokeLinecap="round" />
            </g>
          </svg>
        );

      case 'workspace-radio-reels':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-reel-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              /* both reels at slightly different speeds so tape tension feels real */
              .i8-reel1 { transform-origin: 58px  80px; animation: i8-reel-spin 3.2s linear infinite; will-change: transform; }
              .i8-reel2 { transform-origin: 102px 80px; animation: i8-reel-spin 3.0s linear infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="26" y="46" width="108" height="68" rx="8" stroke="var(--k-brand)" strokeWidth="1.8" fill="none" />
            <rect x="42" y="64" width="76" height="32" rx="4" stroke="var(--k-border)" strokeWidth="1.2" opacity="0.6" fill="none" />
            <g className="i8-reel1">
              <circle cx="58" cy="80" r="10" stroke="var(--k-brand)" strokeWidth="2" fill="none" />
              <circle cx="58" cy="80" r="3" fill="var(--k-brand)" />
              <line x1="58" y1="70" x2="58" y2="90" stroke="var(--k-brand)" strokeWidth="1.4" />
            </g>
            <g className="i8-reel2">
              <circle cx="102" cy="80" r="10" stroke="var(--k-brand)" strokeWidth="2" fill="none" />
              <circle cx="102" cy="80" r="3" fill="var(--k-brand)" />
              <line x1="102" y1="70" x2="102" y2="90" stroke="var(--k-brand)" strokeWidth="1.4" />
            </g>
            <line x1="58" y1="90" x2="102" y2="90" stroke="var(--k-brand)" strokeWidth="2" strokeDasharray="3 3" />
          </svg>
        );

      /* ── TV (SPACE) WORKSPACE ANIMATIONS ── */
      case 'workspace-tv':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-tv-scan {
                0%   { transform: translateY(0px);  opacity: 0;    }
                12%  { opacity: 0.55; }
                88%  { opacity: 0.55; }
                100% { transform: translateY(68px); opacity: 0;    }
              }
              @keyframes i8-tv-signal {
                0%, 100% { transform: scale(1);    opacity: 0.65; }
                50%       { transform: scale(1.06); opacity: 1;    }
              }
              /* scanline uses standard ease so it accelerates in, decelerates out */
              .i8-tv-line    { animation: i8-tv-scan    2.6s cubic-bezier(0.2,0,0,1) infinite;        will-change: transform, opacity; }
              .i8-tv-antenna { transform-origin: 80px 24px; animation: i8-tv-signal 2.4s ease-in-out infinite; will-change: transform, opacity; }
            `}</style>
            <rect x="22" y="36" width="116" height="84" rx="12" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.8" />
            <rect x="30" y="44" width="86" height="68" rx="6" fill="var(--k-bg)" stroke="var(--k-border)" strokeWidth="1" />
            <circle cx="126" cy="56" r="4.5" fill="var(--k-border)" />
            <circle cx="126" cy="72" r="4.5" fill="var(--k-border)" />
            <rect x="122" y="86" width="8" height="18" rx="2" fill="var(--k-border)" opacity="0.6" />
            <line x1="80" y1="36" x2="56" y2="16" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" className="i8-tv-antenna" />
            <line x1="80" y1="36" x2="104" y2="16" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" className="i8-tv-antenna" />
            <circle cx="56" cy="16" r="2.5" fill="var(--k-brand)" />
            <circle cx="104" cy="16" r="2.5" fill="var(--k-brand)" />
            <g clipPath="url(#tv-screen-clip)">
              <line x1="30" y1="44" x2="116" y2="44" stroke="var(--k-brand)" strokeWidth="2.5" className="i8-tv-line" />
            </g>
            <defs>
              <clipPath id="tv-screen-clip">
                <rect x="30" y="44" width="86" height="68" rx="6" />
              </clipPath>
            </defs>
            <polygon points="68,66 68,90 88,78" fill="var(--k-brand)" opacity="0.85" />
          </svg>
        );

      case 'workspace-tv-radar':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-radar-sweep { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              /* constant angular velocity — radar sweeps never stutter */
              .i8-rad-beam { transform-origin: 80px 80px; animation: i8-radar-sweep 4s linear infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="80" cy="80" r="46" stroke="var(--k-brand)" strokeWidth="1.2" opacity="0.4" />
            <circle cx="80" cy="80" r="30" stroke="var(--k-brand)" strokeWidth="1" strokeDasharray="4 4" opacity="0.5" />
            <line x1="18" y1="80" x2="142" y2="80" stroke="var(--k-brand)" strokeWidth="0.8" opacity="0.3" />
            <line x1="80" y1="18" x2="80" y2="142" stroke="var(--k-brand)" strokeWidth="0.8" opacity="0.3" />
            <path d="M80 80 L126 44 A62 62 0 0 1 142 80 Z" fill="var(--k-brand)" opacity="0.22" className="i8-rad-beam" />
            <circle cx="80" cy="80" r="5" fill="#ffffff" />
            <circle cx="118" cy="62" r="4" fill="var(--k-brand)" />
          </svg>
        );

      case 'workspace-tv-satellite':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-sat-pulse {
                0%, 100% { opacity: 0.25; transform: scale(0.92); }
                50%       { opacity: 1;   transform: scale(1.04);  }
              }
              .i8-sat-wave { transform-origin: 94px 56px; animation: i8-sat-pulse 2.4s cubic-bezier(0.05,0.7,0.1,1) infinite; will-change: transform, opacity; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Dish */}
            <path d="M42 108 Q 62 76 104 62" stroke="var(--k-brand)" strokeWidth="3" fill="none" strokeLinecap="round" />
            <line x1="73" y1="85" x2="94" y2="106" stroke="var(--k-brand)" strokeWidth="2.2" strokeLinecap="round" />
            <line x1="88" y1="106" x2="100" y2="106" stroke="var(--k-brand)" strokeWidth="3" strokeLinecap="round" />
            {/* Feed horn */}
            <line x1="62" y1="62" x2="78" y2="78" stroke="var(--k-brand)" strokeWidth="1.8" />
            <circle cx="60" cy="60" r="5" fill="var(--k-brand)" />
            {/* Satellite transponder */}
            <g className="i8-sat-wave">
              <path d="M82 44 A 24 24 0 0 1 106 68" stroke="var(--k-brand)" strokeWidth="2.2" strokeLinecap="round" fill="none" />
              <path d="M96 30 A 42 42 0 0 1 126 60" stroke="var(--k-brand)" strokeWidth="1.8" strokeLinecap="round" fill="none" />
              <circle cx="128" cy="36" r="3.5" fill="#ffffff" />
            </g>
          </svg>
        );

      case 'workspace-tv-cinema':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-iris-turn { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              /* outer dashed ring spins slowly; inner solid ring counter-spins at half rate */
              @keyframes i8-iris-rev  { from { transform: rotate(360deg); } to { transform: rotate(0deg); } }
              .i8-iris-rot  { transform-origin: 80px 80px; animation: i8-iris-turn 9s  linear infinite; will-change: transform; }
              .i8-iris-rot2 { transform-origin: 80px 80px; animation: i8-iris-rev  18s linear infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="80" cy="80" r="48" stroke="var(--k-brand)" strokeWidth="1.8" strokeDasharray="18 10" opacity="0.8" className="i8-iris-rot" />
            <circle cx="80" cy="80" r="34" stroke="var(--k-brand)" strokeWidth="1.4" strokeDasharray="10 6" opacity="0.6" className="i8-iris-rot2" />
            <circle cx="80" cy="32" r="4" fill="var(--k-brand)" className="i8-iris-rot" />
            <circle cx="128" cy="80" r="4" fill="var(--k-brand)" className="i8-iris-rot" />
            <circle cx="80" cy="128" r="4" fill="var(--k-brand)" className="i8-iris-rot" />
            <circle cx="32" cy="80" r="4" fill="var(--k-brand)" className="i8-iris-rot" />
            {/* Aperture blades */}
            <polygon points="80,62 96,72 96,88 80,98 64,88 64,72" stroke="var(--k-brand)" strokeWidth="2" fill="none" />
            <circle cx="80" cy="80" r="5" fill="var(--k-brand)" />
            <circle cx="80" cy="80" r="2" fill="#ffffff" />
          </svg>
        );

      /* ── ASTRO / PCR / DATA WORKSPACES ── */
      case 'workspace-astro':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-astro-orbit { from { transform: rotate(0deg);   } to { transform: rotate(360deg);  } }
              @keyframes i8-astro-rev   { from { transform: rotate(360deg); } to { transform: rotate(0deg);    } }
              /* outer orbit slow drift, inner orbit counter at golden-ratio speed */
              .i8-a-orb1 { transform-origin: 80px 80px; animation: i8-astro-orbit 16s linear infinite; will-change: transform; }
              .i8-a-orb2 { transform-origin: 80px 80px; animation: i8-astro-rev    9s linear infinite; will-change: transform; }
            `}</style>
            <circle cx="80" cy="80" r="62" stroke="var(--k-border)" strokeWidth="1.2" strokeDasharray="3 4" />
            <circle cx="80" cy="80" r="45" stroke="var(--k-brand)" strokeWidth="1.4" strokeDasharray="8 6" opacity="0.6" className="i8-a-orb1" />
            <circle cx="80" cy="80" r="28" stroke="var(--k-brand)" strokeWidth="1.5" className="i8-a-orb2" />
            <circle cx="80" cy="18" r="5" fill="var(--k-brand)" className="i8-a-orb1" />
            <circle cx="125" cy="80" r="4" fill="#38bdf8" className="i8-a-orb2" />
            <circle cx="80" cy="108" r="3.5" fill="#facc15" className="i8-a-orb2" />
            <circle cx="80" cy="80" r="14" fill="var(--k-brand)" opacity="0.2" />
            <circle cx="80" cy="80" r="9" fill="var(--k-brand)" />
          </svg>
        );

      case 'workspace-pcr':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-scale-rock {
                0%, 100% { transform: rotate(-7deg); }
                50%       { transform: rotate(7deg);  }
              }
              /* decelerate ease: snaps toward each extreme, hangs at the tip */
              .i8-p-scale { transform-origin: 80px 52px; animation: i8-scale-rock 3s cubic-bezier(0.05,0.7,0.1,1) infinite; will-change: transform; }
            `}</style>
            <line x1="80" y1="52" x2="80" y2="124" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <rect x="54" y="122" width="52" height="8" rx="4" fill="var(--k-border)" />
            <g className="i8-p-scale">
              <line x1="30" y1="52" x2="130" y2="52" stroke="var(--k-brand)" strokeWidth="2.8" strokeLinecap="round" />
              <circle cx="80" cy="52" r="5" fill="var(--k-brand)" />
              <line x1="35" y1="52" x2="35" y2="76" stroke="var(--k-border)" strokeWidth="1.2" />
              <path d="M20 76 Q 35 88 50 76 Z" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.4" />
              <circle cx="35" cy="72" r="4" fill="#10b981" />
              <line x1="125" y1="52" x2="125" y2="76" stroke="var(--k-border)" strokeWidth="1.2" />
              <path d="M110 76 Q 125 88 140 76 Z" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.4" />
              <circle cx="125" cy="72" r="5" fill="#f43f5e" />
            </g>
          </svg>
        );

      case 'workspace-backtest':
      case 'workspace-data':
      default:
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-data-flow {
                0%   { transform: translateY(-44px); opacity: 0; }
                20%  { opacity: 1; }
                80%  { opacity: 1; }
                100% { transform: translateY(44px);  opacity: 0; }
              }
              /* standard ease: data particle accelerates out of top, decelerates into bottom */
              .i8-d-flow { animation: i8-data-flow 2.4s cubic-bezier(0.2, 0, 0, 1) infinite; will-change: transform, opacity; }
            `}</style>
            <ellipse cx="80" cy="40" rx="42" ry="14" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 40 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 64 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 88 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="106" cy="40" r="4" fill="var(--k-brand)" />
            <circle cx="106" cy="64" r="4" fill="var(--k-brand)" opacity="0.8" />
            <circle cx="106" cy="88" r="4" fill="var(--k-brand)" opacity="0.6" />
            <circle cx="80" cy="112" r="5" fill="var(--k-brand)" className="i8-d-flow" />
          </svg>
        );
    }
  };

  return (
    <div
      role="status"
      aria-live="polite"
      className={`icons8-animated-loader ${className}`}
      data-scenario={chosenScenario}
      data-workspace={currentWs}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: size === 'small' ? '12px 8px' : '32px 16px',
        width: '100%',
        height: size === 'small' ? 'auto' : '100%',
        minHeight: size === 'small' ? 'auto' : '100%',
        flex: 1,
        margin: 'auto',
        textAlign: 'center',
        boxSizing: 'border-box',
      }}
    >
      {/* 3-D perspective stage — smooth sinusoidal holographic float */}
      <style>{`
        /* ── Material 3 easing shorthands (local) ── */
        /* standard:    cubic-bezier(0.2, 0, 0, 1)    */
        /* decelerate:  cubic-bezier(0.05, 0.7, 0.1, 1) */

        /* Slow, sinusoidal 3-D tilt: each axis on its own sine phase so
           the motion feels organic and never hits an abrupt corner.        */
        @keyframes i8-3d-tilt {
          0%   { transform: perspective(520px) rotateX(12deg) rotateY(-8deg)  rotateZ(0.6deg); }
          25%  { transform: perspective(520px) rotateX(5deg)  rotateY(10deg)  rotateZ(-0.4deg); }
          50%  { transform: perspective(520px) rotateX(14deg) rotateY(6deg)   rotateZ(0.3deg); }
          75%  { transform: perspective(520px) rotateX(6deg)  rotateY(-10deg) rotateZ(-0.3deg); }
          100% { transform: perspective(520px) rotateX(12deg) rotateY(-8deg)  rotateZ(0.6deg); }
        }
        /* Ground ellipse breathes in sync with the tilt (same period) */
        @keyframes i8-3d-shadow {
          0%   { transform: scaleX(0.80) scaleY(0.26); opacity: 0.20; }
          25%  { transform: scaleX(0.90) scaleY(0.30); opacity: 0.16; }
          50%  { transform: scaleX(0.78) scaleY(0.24); opacity: 0.22; }
          75%  { transform: scaleX(0.88) scaleY(0.28); opacity: 0.16; }
          100% { transform: scaleX(0.80) scaleY(0.26); opacity: 0.20; }
        }
        .i8-3d-stage {
          animation: i8-3d-tilt 9s ease-in-out infinite;
          transform-style: preserve-3d;
          will-change: transform;
          filter: drop-shadow(0px 16px 12px color-mix(in srgb, var(--k-brand) 28%, transparent));
          transition: filter 0.4s cubic-bezier(0.2, 0, 0, 1);
        }
        .i8-3d-ground-shadow {
          width: 60%;
          height: 12px;
          background: radial-gradient(ellipse at center,
            color-mix(in srgb, var(--k-brand) 38%, transparent) 0%,
            transparent 70%);
          border-radius: 50%;
          animation: i8-3d-shadow 9s ease-in-out infinite;
          margin-top: ${size === 'small' ? '-4px' : '-8px'};
          margin-left: auto;
          margin-right: auto;
        }
        @media (prefers-reduced-motion: reduce) {
          .i8-3d-stage {
            animation: none;
            transform: perspective(520px) rotateX(10deg) rotateY(0deg);
          }
          .i8-3d-ground-shadow { animation: none; opacity: 0.14; }
        }
      `}</style>
      <div style={{ position: 'relative', display: 'grid', placeItems: 'center', marginBottom: size === 'small' ? 6 : 14 }}>
        <div className="i8-3d-stage">
          {renderAnimationSvg()}
        </div>
        <div className="i8-3d-ground-shadow" aria-hidden="true" />
      </div>
      {chosenQuote && size !== 'small' && (
        <div style={{ maxWidth: 360, padding: '0 8px' }}>
          <p
            style={{
              fontSize: size === 'large' || size === 'fullscreen' ? 14 : 12.5,
              fontWeight: 550,
              color: 'var(--k-text, currentColor)',
              margin: '0 0 4px',
              letterSpacing: '-0.01em',
              lineHeight: 1.45,
            }}
          >
            {chosenQuote}
          </p>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 5,
              fontSize: 10.5,
              letterSpacing: '0.04em',
              textTransform: 'uppercase',
              color: 'var(--k-dim)',
              opacity: 0.85,
            }}
          >
            <span
              style={{
                width: 6,
                height: 6,
                borderRadius: '50%',
                background: 'var(--k-brand)',
                display: 'inline-block',
                boxShadow: '0 0 8px var(--k-brand)',
              }}
            />
            <span>Sterling {currentWs.toUpperCase()}</span>
          </div>
        </div>
      )}
    </div>
  );
}
