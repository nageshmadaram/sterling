import React from 'react';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export type IllustrationMotif =
  | 'empty-orders'
  | 'empty-watchlist'
  | 'broker-connected'
  | 'ambient-soundscape'
  | 'market-analysis';

interface Icons8IllustrationProps {
  motif: IllustrationMotif;
  title?: string;
  subtitle?: string;
  className?: string;
  width?: number;
  height?: number;
  action?: React.ReactNode;
}

export function Icons8Illustration({
  motif,
  title,
  subtitle,
  className = '',
  width = 180,
  height = 140,
  action,
}: Icons8IllustrationProps) {
  const { options } = useIcons8Experience();

  // If master toggle or illustrations sub-toggle is disabled, render minimal fallback or null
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
            <rect x="25" y="30" width="150" height="100" rx="12" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <line x1="45" y1="55" x2="120" y2="55" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <line x1="45" y1="75" x2="95" y2="75" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            <line x1="45" y1="95" x2="140" y2="95" stroke="var(--k-border)" strokeWidth="3" strokeLinecap="round" />
            {/* Soft glowing check shield */}
            <circle cx="150" cy="55" r="16" fill="var(--k-brand)" opacity="0.15" />
            <circle cx="150" cy="55" r="12" fill="var(--k-brand)" />
            <path d="M145 55 L149 59 L156 51" stroke="#ffffff" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
            <rect x="35" y="115" width="20" height="4" rx="2" fill="var(--k-brand)" opacity="0.6" />
          </svg>
        );

      case 'empty-watchlist':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <circle cx="100" cy="80" r="60" stroke="var(--k-border)" strokeWidth="1.5" strokeDasharray="4 4" />
            <circle cx="100" cy="80" r="40" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="100" cy="80" r="20" fill="var(--k-brand)" opacity="0.1" />
            <line x1="100" y1="80" x2="140" y2="50" stroke="var(--k-brand)" strokeWidth="2" strokeLinecap="round" />
            {/* Blips */}
            <circle cx="125" cy="62" r="4" fill="var(--k-brand)" />
            <circle cx="78" cy="95" r="3" fill="var(--k-brand)" opacity="0.5" />
            <circle cx="100" cy="80" r="3" fill="var(--k-brand)" />
          </svg>
        );

      case 'broker-connected':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <rect x="35" y="40" width="130" height="80" rx="10" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            <circle cx="100" cy="70" r="22" fill="var(--k-brand)" opacity="0.12" />
            <path d="M100 56 C90 56 86 64 86 74 C86 86 100 94 100 94 C100 94 114 86 114 74 C114 64 110 56 100 56 Z" fill="var(--k-brand)" />
            <path d="M96 73 L99 76 L105 70" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        );

      case 'ambient-soundscape':
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            {/* Waveform */}
            <rect x="40" y="70" width="6" height="20" rx="3" fill="var(--k-brand)" opacity="0.4" />
            <rect x="52" y="55" width="6" height="50" rx="3" fill="var(--k-brand)" opacity="0.6" />
            <rect x="64" y="40" width="6" height="80" rx="3" fill="var(--k-brand)" />
            <rect x="76" y="60" width="6" height="40" rx="3" fill="var(--k-brand)" opacity="0.7" />
            <rect x="88" y="50" width="6" height="60" rx="3" fill="var(--k-brand)" opacity="0.9" />
            <rect x="100" y="30" width="6" height="100" rx="3" fill="var(--k-brand)" />
            <rect x="112" y="55" width="6" height="50" rx="3" fill="var(--k-brand)" opacity="0.8" />
            <rect x="124" y="65" width="6" height="30" rx="3" fill="var(--k-brand)" opacity="0.5" />
            <rect x="136" y="72" width="6" height="16" rx="3" fill="var(--k-brand)" opacity="0.3" />
          </svg>
        );

      case 'market-analysis':
      default:
        return (
          <svg viewBox="0 0 200 160" width={width} height={height} fill="none" xmlns="http://www.w3.org/2000/svg">
            <rect x="30" y="30" width="140" height="100" rx="10" fill="var(--k-surface-2)" stroke="var(--k-border)" strokeWidth="1.5" />
            {/* Candlesticks */}
            <line x1="60" y1="50" x2="60" y2="105" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="54" y="65" width="12" height="25" rx="2" fill="var(--k-brand)" />
            <line x1="90" y1="45" x2="90" y2="110" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="84" y="55" width="12" height="35" rx="2" fill="var(--k-brand)" opacity="0.8" />
            <line x1="120" y1="40" x2="120" y2="95" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="114" y="48" width="12" height="30" rx="2" fill="var(--k-brand)" />
            <line x1="150" y1="35" x2="150" y2="85" stroke="var(--k-border)" strokeWidth="1.5" />
            <rect x="144" y="42" width="12" height="22" rx="2" fill="var(--k-brand)" opacity="0.9" />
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
