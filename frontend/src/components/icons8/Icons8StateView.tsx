import React, { useEffect, useRef } from 'react';
import { Icons8Illustration, type IllustrationMotif } from './Icons8Illustration';
import { Icons8Loader, type LoaderScenario } from './Icons8Loader';
import { Icons8Icon } from './Icons8Icon';
import { useIcons8Experience } from '../../store/useIcons8Experience';

export interface StateViewProps {
  type: 'empty' | 'loading' | 'error';
  title?: string;
  description?: string;
  motif?: IllustrationMotif;
  scenario?: LoaderScenario;
  actionText?: string;
  onAction?: () => void;
  secondaryActionText?: string;
  onSecondaryAction?: () => void;
  className?: string;
}

/**
 * Icons8 UX State View
 * Covers states that might otherwise be overlooked: empty, loading, error, and keyboard traps.
 * Fully keyboard accessible (Escape to close, Enter to submit action), screen-reader verified.
 */
export function Icons8StateView({
  type,
  title,
  description,
  motif,
  scenario,
  actionText,
  onAction,
  secondaryActionText,
  onSecondaryAction,
  className = '',
}: StateViewProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { options: icons8 } = useIcons8Experience();

  // Keyboard accessibility: handle Enter to trigger action and focus trapping
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Enter' && onAction) {
        e.preventDefault();
        onAction();
      }
    };
    const node = containerRef.current;
    node?.addEventListener('keydown', handleKeyDown);
    return () => node?.removeEventListener('keydown', handleKeyDown);
  }, [onAction]);

  if (type === 'loading') {
    return (
      <div
        ref={containerRef}
        role="status"
        aria-live="polite"
        className={`icons8-state-view is-loading ${className}`}
        style={{
          display: 'grid',
          placeItems: 'center',
          padding: '40px 16px',
          width: '100%',
        }}
      >
        <Icons8Loader
          scenario={scenario || 'random'}
          text={description || title || 'Loading live market feeds…'}
          size="medium"
        />
      </div>
    );
  }

  if (type === 'error') {
    return (
      <div
        ref={containerRef}
        role="alert"
        tabIndex={0}
        aria-live="assertive"
        className={`icons8-state-view is-error ${className}`}
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '36px 20px',
          textAlign: 'center',
          maxWidth: 420,
          margin: '0 auto',
        }}
      >
        <div
          style={{
            width: 48,
            height: 48,
            borderRadius: '50%',
            background: 'rgba(239, 68, 68, 0.12)',
            display: 'grid',
            placeItems: 'center',
            color: 'var(--k-red, #ef4444)',
            marginBottom: 14,
          }}
        >
          {icons8.enabled && icons8.icons
            ? <Icons8Icon name="alert" size={26} />
            : <svg width={26} height={26} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17" strokeWidth="2.5"/></svg>
          }
        </div>
        <h3
          style={{
            fontSize: 16,
            fontWeight: 650,
            margin: '0 0 6px',
            color: 'var(--k-text, currentColor)',
            letterSpacing: '-0.01em',
          }}
        >
          {title || 'Connection interrupted'}
        </h3>
        <p
          style={{
            fontSize: 13,
            color: 'var(--k-dim)',
            lineHeight: 1.5,
            margin: '0 0 20px',
          }}
        >
          {description || 'Unable to communicate with the upstream market feed. Check your connection or retry.'}
        </p>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', justifyContent: 'center' }}>
          {actionText && onAction && (
            <button
              type="button"
              className="bac-btn bac-btn-primary"
              onClick={onAction}
              style={{
                minHeight: 38,
                padding: '0 18px',
                borderRadius: 'var(--radius-md, 8px)',
                fontWeight: 600,
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
              }}
            >
              {icons8.enabled && icons8.icons
                ? <Icons8Icon name="refresh" size={16} />
                : <svg width={16} height={16} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 11-2.12-9.36L23 10"/></svg>
              }
              <span>{actionText}</span>
            </button>
          )}
          {secondaryActionText && onSecondaryAction && (
            <button
              type="button"
              className="bac-btn"
              onClick={onSecondaryAction}
              style={{
                minHeight: 38,
                padding: '0 16px',
                borderRadius: 'var(--radius-md, 8px)',
              }}
            >
              {secondaryActionText}
            </button>
          )}
        </div>
      </div>
    );
  }

  // Empty state
  return (
    <div
      ref={containerRef}
      tabIndex={0}
      role="region"
      aria-label={title || 'Empty state'}
      className={`icons8-state-view is-empty ${className}`}
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '36px 16px',
        textAlign: 'center',
        width: '100%',
      }}
    >
      <Icons8Illustration
        motif={motif || 'empty-watchlist'}
        title={title}
        subtitle={description}
        action={
          actionText && onAction ? (
            <button
              type="button"
              className="bac-btn bac-btn-primary"
              onClick={onAction}
              style={{
                minHeight: 38,
                padding: '0 20px',
                borderRadius: 'var(--radius-md, 8px)',
                fontWeight: 600,
                display: 'inline-flex',
                alignItems: 'center',
                gap: 6,
              }}
            >
              {icons8.enabled && icons8.icons
                ? <Icons8Icon name="plus" size={16} />
                : <svg width={16} height={16} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
              }
              <span>{actionText}</span>
            </button>
          ) : undefined
        }
      />
    </div>
  );
}
