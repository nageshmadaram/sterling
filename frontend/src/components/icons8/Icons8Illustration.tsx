import React from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export type IllustrationMotif =
  | 'empty-orders'
  | 'empty-watchlist'
  | 'empty-positions'
  | 'no-signals'
  | 'broker-connected'
  | 'broker-disconnected'
  | 'access-denied'
  | 'ambient-soundscape'
  | 'market-analysis'
  | 'search-empty';

interface Icons8IllustrationProps {
  motif: IllustrationMotif;
  title?: string;
  subtitle?: string;
  className?: string;
  width?: number;
  height?: number;
  animated?: boolean;
  action?: React.ReactNode;
}

/**
 * Sterling's original empty-state and banner illustrations (authored here,
 * not taken from any illustration library).
 * Single cohesive art style: 1.5px strokes, geometric radii, dual-tone emerald/slate palette.
 * Fully animates when motion is active, with zero runtime CPU cost.
 */
export function Icons8Illustration({
  motif,
  title,
  subtitle,
  className = '',
  width = 180,
  height = 140,
  animated = true,
  action,
}: Icons8IllustrationProps) {
  const { options } = useIcons8Experience();

  // If master toggle or illustrations sub-toggle is disabled, render minimal text fallback
  if (!options.enabled || !options.illustrations) {
    if (!title && !subtitle) return null;
    return (
      <div className={`icons8-illustration-fallback ${className}`} style={{ textAlign: 'center', padding: '16px 8px' }}>
        {title && <h3 style={{ fontSize: 14, fontWeight: 600, margin: '0 0 4px', color: 'var(--k-text)' }}>{title}</h3>}
        {subtitle && <p style={{ fontSize: 12, color: 'var(--k-dim)', margin: '0 0 12px' }}>{subtitle}</p>}
        {action}
      </div>
    );
  }

  const renderMotif = () => {
    switch (motif) {
      case 'empty-orders':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-shield-float {
                0%, 100% { transform: translateY(0); }
                50% { transform: translateY(-4px); }
              }
              .ouch-anim-shield { animation: ${animated ? 'ouch-shield-float 3s ease-in-out infinite' : 'none'}; }
            `}</style>
            <rect x="25" y="30" width="150" height="100" rx="12" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <line x1="45" y1="55" x2="115" y2="55" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <line x1="45" y1="75" x2="95" y2="75" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <line x1="45" y1="95" x2="135" y2="95" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            {/* Glowing check shield */}
            <g className="ouch-anim-shield">
              <circle cx="150" cy="55" r="18" fill="var(--k-brand)" opacity="0.14" />
              <circle cx="150" cy="55" r="13" fill="var(--k-brand)" />
              <path d="M144 55 L148 59 L156 51" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            </g>
            <rect x="45" y="112" width="28" height="4" rx="2" fill="var(--k-brand)" opacity="0.6" />
          </svg>
        );

      case 'empty-watchlist':
      case 'no-signals':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-radar-rot {
                from { transform: rotate(0deg); }
                to { transform: rotate(360deg); }
              }
              @keyframes ouch-blip-pulse {
                0%, 100% { opacity: 0.2; transform: scale(0.8); }
                50% { opacity: 1; transform: scale(1.3); }
              }
              .ouch-anim-radar { transform-origin: 100px 80px; animation: ${animated ? 'ouch-radar-rot 7s linear infinite' : 'none'}; }
              .ouch-anim-blip { transform-origin: 125px 58px; animation: ${animated ? 'ouch-blip-pulse 2.2s ease-in-out infinite' : 'none'}; }
            `}</style>
            <circle cx="100" cy="80" r="62" stroke="var(--k-border)" strokeWidth="1.2" strokeDasharray="4 5" />
            <circle cx="100" cy="80" r="42" stroke="var(--k-border)" strokeWidth="1.2" />
            <circle cx="100" cy="80" r="22" fill="var(--k-brand)" opacity="0.08" />
            {/* Sweeping line */}
            <g className="ouch-anim-radar">
              <line x1="100" y1="80" x2="142" y2="46" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" />
              <circle cx="142" cy="46" r="3" fill="var(--k-brand)" />
            </g>
            {/* Blips */}
            <circle cx="125" cy="58" r="4.5" fill="var(--k-brand)" className="ouch-anim-blip" />
            <circle cx="74" cy="98" r="3" fill="var(--k-brand)" opacity="0.4" />
            <circle cx="100" cy="80" r="3.5" fill="var(--k-brand)" />
          </svg>
        );

      case 'empty-positions':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-vault-pulse {
                0%, 100% { transform: scale(1); opacity: 0.9; }
                50% { transform: scale(1.05); opacity: 1; }
              }
              .ouch-anim-vault { transform-origin: 100px 75px; animation: ${animated ? 'ouch-vault-pulse 3s ease-in-out infinite' : 'none'}; }
            `}</style>
            <rect x="36" y="32" width="128" height="92" rx="10" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Vault dial */}
            <g className="ouch-anim-vault">
              <circle cx="100" cy="75" r="26" stroke="var(--k-border)" strokeWidth="2" />
              <circle cx="100" cy="75" r="18" fill="var(--k-brand)" opacity="0.14" />
              <circle cx="100" cy="75" r="6" fill="var(--k-brand)" />
              <line x1="100" y1="52" x2="100" y2="58" stroke="var(--k-brand)" strokeWidth="2.5" strokeLinecap="round" />
              <line x1="100" y1="92" x2="100" y2="98" stroke="var(--k-brand)" strokeWidth="2.5" strokeLinecap="round" />
              <line x1="77" y1="75" x2="83" y2="75" stroke="var(--k-brand)" strokeWidth="2.5" strokeLinecap="round" />
              <line x1="117" y1="75" x2="123" y2="75" stroke="var(--k-brand)" strokeWidth="2.5" strokeLinecap="round" />
            </g>
          </svg>
        );

      case 'broker-connected':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-node-beat {
                0%, 100% { transform: scale(1); }
                50% { transform: scale(1.08); }
              }
              .ouch-anim-node { transform-origin: 100px 74px; animation: ${animated ? 'ouch-node-beat 2.4s ease-in-out infinite' : 'none'}; }
            `}</style>
            <rect x="35" y="38" width="130" height="84" rx="10" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <g className="ouch-anim-node">
              <circle cx="100" cy="74" r="24" fill="var(--k-brand)" opacity="0.14" />
              <path d="M100 58 C88 58 84 68 84 78 C84 90 100 98 100 98 C100 98 116 90 116 78 C116 68 112 58 100 58 Z" fill="var(--k-brand)" />
              <path d="M95 77 L98 80 L106 72" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            </g>
          </svg>
        );

      case 'broker-disconnected':
      case 'access-denied':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-lock-shake {
                0%, 100% { transform: rotate(0deg); }
                20% { transform: rotate(-6deg); }
                40% { transform: rotate(6deg); }
                60% { transform: rotate(-3deg); }
                80% { transform: rotate(3deg); }
              }
              .ouch-anim-lock { transform-origin: 100px 80px; animation: ${animated ? 'ouch-lock-shake 4s ease-in-out infinite' : 'none'}; }
            `}</style>
            <circle cx="100" cy="80" r="54" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <g className="ouch-anim-lock">
              <rect x="80" y="72" width="40" height="32" rx="6" fill="#f43f5e" />
              <path d="M88 72 V58 A12 12 0 0 1 112 58 V72" stroke="var(--k-border)" strokeWidth="3.5" strokeLinecap="round" />
              <circle cx="100" cy="86" r="3.5" fill="#ffffff" />
              <line x1="100" y1="89" x2="100" y2="95" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" />
            </g>
          </svg>
        );

      case 'ambient-soundscape':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-eq-scale {
                0%, 100% { transform: scaleY(0.25); }
                50%       { transform: scaleY(1); }
              }
              /* Each bar has its own transform-origin set inline so it scales from its bottom */
              .ouch-eq-1 { animation: ${animated ? 'ouch-eq-scale 1.1s cubic-bezier(0.05,0.7,0.1,1) infinite' : 'none'}; }
              .ouch-eq-2 { animation: ${animated ? 'ouch-eq-scale 1.4s cubic-bezier(0.05,0.7,0.1,1) 0.2s infinite' : 'none'}; }
              .ouch-eq-3 { animation: ${animated ? 'ouch-eq-scale 0.9s cubic-bezier(0.05,0.7,0.1,1) 0.4s infinite' : 'none'}; }
              .ouch-eq-4 { animation: ${animated ? 'ouch-eq-scale 1.3s cubic-bezier(0.05,0.7,0.1,1) 0.1s infinite' : 'none'}; }
              .ouch-eq-5 { animation: ${animated ? 'ouch-eq-scale 1.0s cubic-bezier(0.05,0.7,0.1,1) 0.3s infinite' : 'none'}; }
              @media (prefers-reduced-motion: reduce) {
                .ouch-eq-1,.ouch-eq-2,.ouch-eq-3,.ouch-eq-4,.ouch-eq-5 { animation: none !important; }
              }
            `}</style>
            {/* Bars anchor at y=95 (bottom baseline), scaleY from bottom via transform-origin */}
            <rect x="42"  y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.4"  className="ouch-eq-1" style={{transformOrigin:'45.5px 95px'}} />
            <rect x="56"  y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.6"  className="ouch-eq-2" style={{transformOrigin:'59.5px 95px'}} />
            <rect x="70"  y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)"                className="ouch-eq-3" style={{transformOrigin:'73.5px 95px'}} />
            <rect x="84"  y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.75" className="ouch-eq-4" style={{transformOrigin:'87.5px 95px'}} />
            <rect x="98"  y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.9"  className="ouch-eq-5" style={{transformOrigin:'101.5px 95px'}} />
            <rect x="112" y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)"                className="ouch-eq-1" style={{transformOrigin:'115.5px 95px'}} />
            <rect x="126" y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.8"  className="ouch-eq-2" style={{transformOrigin:'129.5px 95px'}} />
            <rect x="140" y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.5"  className="ouch-eq-3" style={{transformOrigin:'143.5px 95px'}} />
            <rect x="154" y="35" width="7" height="60" rx="3.5" fill="var(--k-brand)" opacity="0.3"  className="ouch-eq-4" style={{transformOrigin:'157.5px 95px'}} />
          </svg>
        );

      case 'search-empty':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-search-float {
                0%, 100% { transform: translate(0, 0); }
                50% { transform: translate(4px, -4px); }
              }
              .ouch-anim-lens { animation: ${animated ? 'ouch-search-float 3s ease-in-out infinite' : 'none'}; }
            `}</style>
            <circle cx="90" cy="72" r="38" stroke="var(--k-border)" strokeWidth="1.5" strokeDasharray="3 3" />
            <g className="ouch-anim-lens">
              <circle cx="95" cy="72" r="26" fill="var(--k-surface-2)" stroke="var(--k-brand)" strokeWidth="2.5" />
              <line x1="114" y1="91" x2="136" y2="113" stroke="var(--k-brand)" strokeWidth="3.5" strokeLinecap="round" />
              <circle cx="88" cy="65" r="3" fill="var(--k-brand)" opacity="0.5" />
            </g>
          </svg>
        );

      case 'market-analysis':
      default:
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <style>{`
              @keyframes ouch-chart-sweep {
                0% { stroke-dashoffset: 200; }
                100% { stroke-dashoffset: 0; }
              }
              .ouch-anim-trend { stroke-dasharray: 200; animation: ${animated ? 'ouch-chart-sweep 3s ease-in-out infinite alternate' : 'none'}; }
            `}</style>
            <rect x="28" y="28" width="144" height="104" rx="10" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <line x1="28" y1="62" x2="172" y2="62" stroke="var(--k-border)" strokeWidth="0.8" strokeDasharray="3 3" />
            <line x1="28" y1="96" x2="172" y2="96" stroke="var(--k-border)" strokeWidth="0.8" strokeDasharray="3 3" />
            {/* Candlesticks */}
            <line x1="55" y1="50" x2="55" y2="105" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="49" y="65" width="12" height="26" rx="2" fill="var(--k-brand)" />
            <line x1="85" y1="45" x2="85" y2="110" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="79" y="55" width="12" height="36" rx="2" fill="var(--k-brand)" opacity="0.85" />
            <line x1="115" y1="40" x2="115" y2="98" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="109" y="48" width="12" height="32" rx="2" fill="var(--k-brand)" />
            <line x1="145" y1="36" x2="145" y2="88" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="139" y="42" width="12" height="24" rx="2" fill="var(--k-brand)" opacity="0.9" />
            {/* Trend line */}
            <path d="M40 98 Q 85 70 115 50 T 160 38" stroke="var(--k-brand)" strokeWidth="2.5" strokeLinecap="round" fill="none" className="ouch-anim-trend" />
          </svg>
        );
    }
  };

  return (
    <div
      className={`icons8-illustration ${className}`}
      data-motif={motif}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '24px 16px',
        textAlign: 'center',
      }}
    >
      <div style={{ marginBottom: 12 }}>{renderMotif()}</div>
      {title && (
        <h3
          style={{
            fontSize: 15,
            fontWeight: 650,
            margin: '0 0 4px',
            color: 'var(--k-text)',
            letterSpacing: '-0.01em',
          }}
        >
          {title}
        </h3>
      )}
      {subtitle && (
        <p
          style={{
            fontSize: 12.5,
            color: 'var(--k-dim)',
            margin: '0 0 16px',
            maxWidth: 320,
            lineHeight: 1.45,
          }}
        >
          {subtitle}
        </p>
      )}
      {action && <div>{action}</div>}
    </div>
  );
}
