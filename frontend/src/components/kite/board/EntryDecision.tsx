/**
 * "Why not traded" for one signal (audit UI-ST-03-1).
 *
 * The server records what automatic entry decided on its latest pass over each
 * signal: it entered, or the first gate that stopped it (drawdown breaker,
 * daily loss, risk caps, session, broker margin...). Before this, those reasons
 * only appeared as raw `order_blocked` lines in the Engine Terminal, unlinked to
 * the row. The chip sits on the row; the note spells it out in the detail pane.
 */
import React from 'react';
import { k, tint } from '../../../styles/kiteUI';
import { Tip } from '../InfoTooltip';
import type { BoardEntryDecision } from './boardTypes';
import { inkOf } from './warnInk';

const LABEL: Record<BoardEntryDecision['outcome'], string> = {
  entered: 'ALGO ENTERED',
  blocked: 'ALGO BLOCKED',
  failed: 'ALGO FAILED',
  not_taken: 'ALGO SKIPPED',
};

function toneOf(outcome: BoardEntryDecision['outcome']): string {
  if (outcome === 'entered') return k.green;
  if (outcome === 'failed') return k.red;
  if (outcome === 'blocked') return k.amber;
  return k.dim;
}

function timeOf(ms: number | null): string | null {
  if (!ms) return null;
  try {
    return new Date(ms).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata' });
  } catch {
    return null;
  }
}

export function headlineOf(d: BoardEntryDecision): string {
  return d.outcome === 'entered' ? 'Automatic entry took this signal' : 'Why automatic entry did not trade this signal';
}

export function EntryDecisionChip({ decision }: { decision: BoardEntryDecision | null | undefined }) {
  if (!decision) return null;
  const tone = toneOf(decision.outcome);
  return (
    <Tip text={`${decision.reason}${decision.detail ? ` (${decision.detail})` : ''}`}>
      <span
        tabIndex={0}
        data-testid="entry-decision"
        data-outcome={decision.outcome}
        aria-label={`${LABEL[decision.outcome]}: ${decision.reason}`}
        style={{
          fontSize: 9, fontWeight: 700, whiteSpace: 'nowrap', flexShrink: 0, lineHeight: 1.3,
          color: inkOf(tone), border: `1px solid ${tint(tone, 45)}`, borderRadius: 2, padding: '0 3px',
        }}
      >
        {LABEL[decision.outcome]}
      </span>
    </Tip>
  );
}

export function EntryDecisionNote({ decision }: { decision: BoardEntryDecision | null | undefined }) {
  if (!decision) return null;
  const tone = toneOf(decision.outcome);
  const at = timeOf(decision.decidedMs);
  return (
    <div
      role="note"
      data-testid="entry-decision-note"
      style={{
        padding: '9px 11px', borderRadius: 4, fontSize: 11.5, lineHeight: 1.55,
        background: tint(tone, 8), border: `1px solid ${tint(tone, 30)}`, color: k.text,
      }}
    >
      <div style={{ fontWeight: 700, color: inkOf(tone) }}>
        {headlineOf(decision)}{at ? ` · ${at} IST` : ''}
      </div>
      <div>{decision.reason}</div>
      {decision.detail && decision.detail !== decision.reason && (
        <div style={{ color: k.dim, marginTop: 2 }}>Engine said: {decision.detail}</div>
      )}
    </div>
  );
}
