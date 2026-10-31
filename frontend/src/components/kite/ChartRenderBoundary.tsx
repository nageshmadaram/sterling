import React from 'react';

/** Isolate a failed optional chart from the rest of the authenticated trading UI. */
type Props = { children: React.ReactNode; resetKey: string; onError?: () => void };
type State = { error: Error | null };

export class ChartRenderBoundary extends React.Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error) {
    console.error('[Sterling chart render failed]', error.message);
    this.props.onError?.();
  }

  componentDidUpdate(previous: Props) {
    // Switching instruments/timeframes is a new rendering attempt.
    if (previous.resetKey !== this.props.resetKey && this.state.error) {
      this.setState({ error: null });
    }
  }

  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div role="alert" aria-label="Chart unavailable" style={{
        minHeight: 220, height: '100%', display: 'flex', alignItems: 'center',
        justifyContent: 'center', flexDirection: 'column', gap: 10,
        padding: 16, textAlign: 'center', color: 'var(--k-text)', background: 'var(--k-bg)',
      }}>
        <strong>Chart could not be rendered</strong>
        <span style={{ color: 'var(--k-dim)', fontSize: 12 }}>
          Other KITE panels remain available. Retry this chart without reloading your workspace.
        </span>
        <button type="button" onClick={() => this.setState({ error: null })}
          style={{ minHeight: 36, padding: '6px 14px', cursor: 'pointer',
            border: '1px solid var(--k-border)', borderRadius: 6,
            background: 'var(--k-bg)', color: 'var(--k-text)' }}>
          Retry chart
        </button>
      </div>
    );
  }
}
