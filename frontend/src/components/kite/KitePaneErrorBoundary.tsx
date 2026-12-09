import React from 'react';
import { hasUnsavedDraft } from './config/unsavedDraftGuard';
import { hasPendingApiWrites } from '../../utils/api';
import { isChunkOrPreloadError, reloadAppWithFreshSession } from '../../utils/chunkRecovery';

type Props = { children: React.ReactNode; resetKey: string };
type State = { error: Error | null };

/** An optional pane must not take down navigation, trading safeguards or other panes. */
export class KitePaneErrorBoundary extends React.Component<Props, State> {
  state: State = { error: null };
  static getDerivedStateFromError(error: Error): State { return { error }; }
  componentDidCatch(error: Error) {
    console.error('[Sterling KITE pane failed]', error.message);
  }
  componentDidUpdate(previous: Props) {
    if (previous.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }
  render() {
    const error = this.state.error;
    if (!error) return this.props.children;
    const chunkFailed = isChunkOrPreloadError(error);
    return (
      <div className="st-pane-error" role="alert" aria-label="KITE pane unavailable" style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'center', padding: 24, gap: 12,
        minHeight: 150, background: 'var(--k-bg)', color: 'var(--k-text)',
        textAlign: 'center',
      }}>
        <strong>{chunkFailed ? 'Section update unavailable' : 'This KITE section could not be rendered'}</strong>
        <span style={{ fontSize: 12, color: 'var(--k-dim)' }}>
          Other KITE sections remain accessible. No order action has been triggered.
        </span>
        <button type="button" onClick={() => {
          if (chunkFailed) {
            if (hasPendingApiWrites()) return;
            if (hasUnsavedDraft() && !window.confirm('Discard unsaved settings changes and reload Sterling?')) return;
            reloadAppWithFreshSession();
          } else {
            this.setState({ error: null });
          }
        }} style={{ padding: '8px 14px', minHeight: 36,
          color: 'var(--k-text)', background: 'var(--k-bg)',
          border: '1px solid var(--k-border)', borderRadius: 6, cursor: 'pointer',
        }}>
          {chunkFailed ? 'Reload Sterling' : 'Retry section'}
        </button>
        <button type="button" onClick={() =>
          window.dispatchEvent(new CustomEvent('kite-nav-click', { detail: 'dashboard' }))
        } style={{ padding: '8px 14px', minHeight: 36, border: 0,
          color: 'var(--k-text)', background: 'transparent', cursor: 'pointer' }}>
          Back to Dashboard
        </button>
      </div>
    );
  }
}
