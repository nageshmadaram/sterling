import React, { useMemo } from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export type LoaderScenario =
  | 'launch'
  | 'workspace-kite'
  | 'workspace-radio'
  | 'workspace-tv'
  | 'workspace-astro'
  | 'workspace-pcr'
  | 'workspace-backtest'
  | 'workspace-data'
  | 'random'
  | 'generic';

interface Icons8LoaderProps {
  scenario?: LoaderScenario;
  text?: string;
  size?: 'small' | 'medium' | 'large' | 'fullscreen';
  random?: boolean;
  className?: string;
}

const QUOTES = [
  'Synthesizing order book depth & market liquidity…',
  'Calibrating option Greeks and volatility surface…',
  'Tuning high-precision audio and broadcast streams…',
  'Harmonizing celestial transits and planetary cycles…',
  'Streaming tick-by-tick market depth from live feeds…',
  'Analyzing gamma exposure and delta-neutral zones…',
  'Synchronizing quantum backtest simulation engines…',
  'Filtering noise, extracting institutional alpha…',
  'Connecting secure broker communication pipeline…',
  'Optimizing layout geometry and workspace canvas…',
];

const SCENARIOS: LoaderScenario[] = [
  'workspace-kite',
  'workspace-radio',
  'workspace-tv',
  'workspace-astro',
  'workspace-pcr',
  'workspace-backtest',
  'workspace-data',
];

export function Icons8Loader({
  scenario = 'random',
  text,
  size = 'medium',
  random = scenario === 'random',
  className = '',
}: Icons8LoaderProps) {
  const { options } = useIcons8Experience();

  // Pick random scenario and quote on each mount, avoiding consecutive repeats
  const chosenScenario = useMemo(() => {
    if (random || scenario === 'random') {
      let last = '';
      try { last = sessionStorage.getItem('sterling_last_loader_scenario') || ''; } catch {}
      const pool = SCENARIOS.filter(s => s !== last);
      const choice = pool.length ? pool[Math.floor(Math.random() * pool.length)] : SCENARIOS[Math.floor(Math.random() * SCENARIOS.length)];
      try { sessionStorage.setItem('sterling_last_loader_scenario', choice); } catch {}
      return choice;
    }
    return scenario;
  }, [scenario, random]);

  const chosenQuote = useMemo(() => {
    if (text) return text;
    let last = '';
    try { last = sessionStorage.getItem('sterling_last_loader_quote') || ''; } catch {}
    const pool = QUOTES.filter(q => q !== last);
    const choice = pool.length ? pool[Math.floor(Math.random() * pool.length)] : QUOTES[Math.floor(Math.random() * QUOTES.length)];
    try { sessionStorage.setItem('sterling_last_loader_quote', choice); } catch {}
    return choice;
  }, [text]);

  // Dimension scaling
  const dim = size === 'small' ? 56 : size === 'large' ? 140 : size === 'fullscreen' ? 160 : 96;

  // If Icons8 experience is toggled off or illustrations disabled, render minimal native spinner
  if (!options.enabled || !options.illustrations) {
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
          padding: size === 'fullscreen' ? '60px 20px' : size === 'small' ? '12px' : '32px 16px',
          width: '100%',
          height: size === 'fullscreen' ? '100%' : 'auto',
          color: 'var(--k-dim)',
          textAlign: 'center',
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
            <animateTransform
              attributeName="transform"
              type="rotate"
              from="0 14 14"
              to="360 14 14"
              dur="0.8s"
              repeatCount="indefinite"
            />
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
              @keyframes i8-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              @keyframes i8-spin-rev { from { transform: rotate(360deg); } to { transform: rotate(0deg); } }
              @keyframes i8-pulse { 0%, 100% { transform: scale(1); opacity: 0.9; } 50% { transform: scale(1.12); opacity: 1; } }
              @keyframes i8-sparkle { 0%, 100% { opacity: 0.3; } 50% { opacity: 1; } }
              .i8-l-ring1 { transform-origin: 80px 80px; animation: i8-spin 9s linear infinite; }
              .i8-l-ring2 { transform-origin: 80px 80px; animation: i8-spin-rev 6s linear infinite; }
              .i8-l-core { transform-origin: 80px 80px; animation: i8-pulse 2.2s ease-in-out infinite; }
              .i8-l-spark { animation: i8-sparkle 1.8s ease-in-out infinite; }
            `}</style>
            {/* Outer constellation rings */}
            <circle cx="80" cy="80" r="66" stroke="var(--k-brand)" strokeWidth="1.2" strokeDasharray="6 8" opacity="0.45" className="i8-l-ring1" />
            <circle cx="80" cy="80" r="48" stroke="var(--k-brand)" strokeWidth="1.6" strokeDasharray="18 10" opacity="0.65" className="i8-l-ring2" />
            {/* Floating satellite nodes */}
            <circle cx="80" cy="14" r="4" fill="var(--k-brand)" className="i8-l-ring1" />
            <circle cx="80" cy="146" r="3" fill="var(--k-brand)" opacity="0.6" className="i8-l-ring1" />
            <circle cx="32" cy="80" r="3.5" fill="var(--k-brand)" className="i8-l-ring2" />
            <circle cx="128" cy="80" r="4.5" fill="var(--k-brand)" className="i8-l-ring2" />
            {/* Center diamond spark */}
            <g className="i8-l-core">
              <circle cx="80" cy="80" r="22" fill="var(--k-brand)" opacity="0.14" />
              <path d="M80 62 L85 75 L98 80 L85 85 L80 98 L75 85 L62 80 L75 75 Z" fill="var(--k-brand)" />
              <circle cx="80" cy="80" r="3.5" fill="#ffffff" />
            </g>
          </svg>
        );

      case 'workspace-kite':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-k-spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              @keyframes i8-k-spin-rev { from { transform: rotate(360deg); } to { transform: rotate(0deg); } }
              @keyframes i8-k-pulse { 0%, 100% { transform: scale(1); opacity: 0.9; } 50% { transform: scale(1.08); opacity: 1; } }
              @keyframes i8-k-tail-float { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(4px); } }
              @keyframes i8-k-dash { 0% { stroke-dashoffset: 140; } 100% { stroke-dashoffset: 0; } }
              .i8-k-ring1 { transform-origin: 80px 80px; animation: i8-k-spin 12s linear infinite; }
              .i8-k-ring2 { transform-origin: 80px 80px; animation: i8-k-spin-rev 8s linear infinite; }
              .i8-k-core { transform-origin: 80px 72px; animation: i8-k-pulse 2.2s ease-in-out infinite; }
              .i8-k-tail { animation: i8-k-tail-float 2.5s ease-in-out infinite; }
              .i8-k-sweep { stroke-dasharray: 140; animation: i8-k-dash 2.4s ease-in-out infinite alternate; }
            `}</style>
            {/* Circular stage matching Echo & Space */}
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Outer coordinate reticles */}
            <circle cx="80" cy="80" r="50" stroke="var(--k-brand)" strokeWidth="1.2" strokeDasharray="4 6" opacity="0.45" className="i8-k-ring1" />
            <circle cx="80" cy="80" r="36" stroke="var(--k-border)" strokeWidth="1" strokeDasharray="8 8" opacity="0.6" className="i8-k-ring2" />
            {/* Satellite data nodes */}
            <circle cx="80" cy="30" r="3.5" fill="var(--k-brand)" className="i8-k-ring1" />
            <circle cx="130" cy="80" r="3" fill="var(--k-brand)" opacity="0.7" className="i8-k-ring1" />
            <circle cx="44" cy="80" r="3.5" fill="var(--k-brand)" opacity="0.8" className="i8-k-ring2" />
            {/* The Kite geometric diamond emblem */}
            <g className="i8-k-core">
              <polygon points="80,44 108,72 80,108 52,72" fill="var(--k-brand)" opacity="0.16" />
              <polygon points="80,44 108,72 80,108 52,72" stroke="var(--k-brand)" strokeWidth="2.2" strokeLinejoin="round" />
              {/* Internal cross-spars */}
              <line x1="80" y1="44" x2="80" y2="108" stroke="var(--k-brand)" strokeWidth="1.5" strokeDasharray="3 2" />
              <line x1="52" y1="72" x2="108" y2="72" stroke="var(--k-brand)" strokeWidth="1.5" />
              {/* Glowing center spark */}
              <circle cx="80" cy="72" r="4.5" fill="var(--k-brand)" />
              <circle cx="80" cy="72" r="2" fill="#ffffff" />
            </g>
            {/* Animated aerodynamic ribbon tail with spark knots */}
            <g className="i8-k-tail">
              <path d="M80 108 Q 88 118 78 128 T 84 138" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" fill="none" className="i8-k-sweep" />
              <polygon points="76,122 80,120 78,125" fill="var(--k-brand)" />
              <polygon points="82,132 86,130 84,135" fill="var(--k-brand)" opacity="0.8" />
              <circle cx="84" cy="138" r="2.5" fill="var(--k-brand)" />
            </g>
          </svg>
        );

      case 'workspace-radio':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-eq-wave {
                0%, 100% { height: 16px; y: 72px; }
                50% { height: 72px; y: 44px; }
              }
              @keyframes i8-note-fly {
                0% { transform: translate(0, 0) scale(0.6); opacity: 0; }
                50% { opacity: 1; }
                100% { transform: translate(18px, -24px) scale(1.1); opacity: 0; }
              }
              .i8-r-w1 { animation: i8-eq-wave 1.1s ease-in-out infinite; }
              .i8-r-w2 { animation: i8-eq-wave 1.3s ease-in-out 0.2s infinite; }
              .i8-r-w3 { animation: i8-eq-wave 0.9s ease-in-out 0.4s infinite; }
              .i8-r-w4 { animation: i8-eq-wave 1.4s ease-in-out 0.1s infinite; }
              .i8-r-w5 { animation: i8-eq-wave 1.2s ease-in-out 0.3s infinite; }
              .i8-r-w6 { animation: i8-eq-wave 1.0s ease-in-out 0.5s infinite; }
              .i8-r-note { animation: i8-note-fly 2.5s ease-out infinite; }
            `}</style>
            <circle cx="80" cy="80" r="62" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Audio Waveform bars */}
            <rect x="36" y="65" width="7" height="30" rx="3.5" fill="var(--k-brand)" opacity="0.6" className="i8-r-w1" />
            <rect x="49" y="55" width="7" height="50" rx="3.5" fill="var(--k-brand)" opacity="0.8" className="i8-r-w2" />
            <rect x="62" y="44" width="7" height="72" rx="3.5" fill="var(--k-brand)" className="i8-r-w3" />
            <rect x="75" y="40" width="7" height="80" rx="3.5" fill="var(--k-brand)" className="i8-r-w4" />
            <rect x="88" y="50" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.85" className="i8-r-w5" />
            <rect x="101" y="60" width="7" height="40" rx="3.5" fill="var(--k-brand)" opacity="0.7" className="i8-r-w6" />
            <rect x="114" y="68" width="7" height="24" rx="3.5" fill="var(--k-brand)" opacity="0.5" className="i8-r-w1" />
            {/* Floating music glyph */}
            <g className="i8-r-note" transform="translate(100, 40)">
              <path d="M12 4v10a3 3 0 1 1-2-2.83V6l6-1.5v6a3 3 0 1 1-2-2.83V2z" fill="var(--k-brand)" />
            </g>
          </svg>
        );

      case 'workspace-tv':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-tv-scan {
                0% { transform: translateY(0); opacity: 0.15; }
                50% { opacity: 0.6; }
                100% { transform: translateY(68px); opacity: 0.15; }
              }
              @keyframes i8-tv-signal {
                0%, 100% { transform: scale(1); opacity: 0.7; }
                50% { transform: scale(1.08); opacity: 1; }
              }
              .i8-tv-line { animation: i8-tv-scan 2.2s linear infinite; }
              .i8-tv-antenna { transform-origin: 80px 24px; animation: i8-tv-signal 2s ease-in-out infinite; }
            `}</style>
            {/* TV casing */}
            <rect x="22" y="36" width="116" height="84" rx="12" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.8" />
            {/* Screen */}
            <rect x="30" y="44" width="86" height="68" rx="6" fill="var(--k-bg)" stroke="var(--k-border)" strokeWidth="1" />
            {/* Controls knob */}
            <circle cx="126" cy="56" r="4.5" fill="var(--k-border)" />
            <circle cx="126" cy="72" r="4.5" fill="var(--k-border)" />
            <rect x="122" y="86" width="8" height="18" rx="2" fill="var(--k-border)" opacity="0.6" />
            {/* Antenna */}
            <line x1="80" y1="36" x2="56" y2="16" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" className="i8-tv-antenna" />
            <line x1="80" y1="36" x2="104" y2="16" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" className="i8-tv-antenna" />
            <circle cx="56" cy="16" r="2.5" fill="var(--k-brand)" />
            <circle cx="104" cy="16" r="2.5" fill="var(--k-brand)" />
            {/* Scanline */}
            <g clipPath="url(#tv-screen-clip)">
              <line x1="30" y1="44" x2="116" y2="44" stroke="var(--k-brand)" strokeWidth="2.5" className="i8-tv-line" />
            </g>
            <defs>
              <clipPath id="tv-screen-clip">
                <rect x="30" y="44" width="86" height="68" rx="6" />
              </clipPath>
            </defs>
            {/* Play triangle */}
            <polygon points="68,66 68,90 88,78" fill="var(--k-brand)" opacity="0.85" />
          </svg>
        );

      case 'workspace-astro':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-astro-orbit { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              @keyframes i8-astro-rev { from { transform: rotate(360deg); } to { transform: rotate(0deg); } }
              .i8-a-orb1 { transform-origin: 80px 80px; animation: i8-astro-orbit 14s linear infinite; }
              .i8-a-orb2 { transform-origin: 80px 80px; animation: i8-astro-rev 8s linear infinite; }
            `}</style>
            {/* Concentric planetary orbits */}
            <circle cx="80" cy="80" r="62" stroke="var(--k-border)" strokeWidth="1.2" strokeDasharray="3 4" />
            <circle cx="80" cy="80" r="45" stroke="var(--k-brand)" strokeWidth="1.4" strokeDasharray="8 6" opacity="0.6" className="i8-a-orb1" />
            <circle cx="80" cy="80" r="28" stroke="var(--k-brand)" strokeWidth="1.5" className="i8-a-orb2" />
            {/* Orbiting celestial planets */}
            <circle cx="80" cy="18" r="5" fill="var(--k-brand)" className="i8-a-orb1" />
            <circle cx="125" cy="80" r="4" fill="#38bdf8" className="i8-a-orb2" />
            <circle cx="80" cy="108" r="3.5" fill="#facc15" className="i8-a-orb2" />
            {/* Sun / Core star */}
            <circle cx="80" cy="80" r="14" fill="var(--k-brand)" opacity="0.2" />
            <circle cx="80" cy="80" r="9" fill="var(--k-brand)" />
            {/* Radiant ray accents */}
            <line x1="80" y1="58" x2="80" y2="62" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" />
            <line x1="80" y1="98" x2="80" y2="102" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" />
            <line x1="58" y1="80" x2="62" y2="80" stroke="var(--k-border)" strokeWidth="2" strokeLinecap="round" />
            <line x1="98" y1="80" x2="102" y2="80" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" />
          </svg>
        );

      case 'workspace-pcr':
        return (
          <svg viewBox="0 0 160 160" width={dim} height={dim} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes i8-scale-rock {
                0%, 100% { transform: rotate(-8deg); }
                50% { transform: rotate(8deg); }
              }
              .i8-p-scale { transform-origin: 80px 52px; animation: i8-scale-rock 2.6s ease-in-out infinite; }
            `}</style>
            {/* Pillar */}
            <line x1="80" y1="52" x2="80" y2="124" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <rect x="54" y="122" width="52" height="8" rx="4" fill="var(--k-border)" />
            {/* Rocking beam & pans */}
            <g className="i8-p-scale">
              <line x1="30" y1="52" x2="130" y2="52" stroke="var(--k-brand)" strokeWidth="2.8" strokeLinecap="round" />
              <circle cx="80" cy="52" r="5" fill="var(--k-brand)" />
              {/* Left pan: Call */}
              <line x1="35" y1="52" x2="35" y2="76" stroke="var(--k-border)" strokeWidth="1.2" />
              <path d="M20 76 Q 35 88 50 76 Z" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.4" />
              <circle cx="35" cy="72" r="4" fill="#10b981" />
              {/* Right pan: Put */}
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
                0% { transform: translateY(-40px); opacity: 0; }
                50% { opacity: 1; }
                100% { transform: translateY(40px); opacity: 0; }
              }
              @keyframes i8-gear-turn { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
              .i8-d-flow { animation: i8-data-flow 2s linear infinite; }
              .i8-d-gear { transform-origin: 80px 80px; animation: i8-gear-turn 6s linear infinite; }
            `}</style>
            {/* Database storage cylinders */}
            <ellipse cx="80" cy="40" rx="42" ry="14" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 40 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 64 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            <path d="M38 88 v24 c0 8 18 14 42 14 s42 -6 42 -14 v-24" fill="none" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Glowing active node indicator */}
            <circle cx="106" cy="40" r="4" fill="var(--k-brand)" />
            <circle cx="106" cy="64" r="4" fill="var(--k-brand)" opacity="0.8" />
            <circle cx="106" cy="88" r="4" fill="var(--k-brand)" opacity="0.6" />
            {/* Floating circuit pulse */}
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
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: size === 'fullscreen' ? '60px 24px' : size === 'small' ? '12px 8px' : '32px 16px',
        width: '100%',
        height: size === 'fullscreen' ? '100%' : 'auto',
        textAlign: 'center',
        boxSizing: 'border-box',
      }}
    >
      <div style={{ position: 'relative', display: 'grid', placeItems: 'center', marginBottom: size === 'small' ? 6 : 14 }}>
        {renderAnimationSvg()}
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
            <span>Sterling Engine</span>
          </div>
        </div>
      )}
    </div>
  );
}
