import type { ConfirmOptions } from '../ConfirmDialog';
import type { BoardSignal } from './boardTypes';

const inr = (v: number) => `₹${Math.round(v).toLocaleString('en-IN')}`;
const px = (v: number) => v.toLocaleString('en-IN', { maximumFractionDigits: 2 });

/**
 * The review step before a Gamma Unwind entry is submitted (audit UI-ST-08-1).
 *
 * One click on B used to post the entry straight away. Snapback and SuperTrend both
 * show a ticket first. This names the contract, size, premium outlay and the money at
 * risk at the stop, and says whose money it is: LIVE (your Zerodha account, real money)
 * or PRACTICE (the virtual account).
 */
export function gammaEntryReview(sig: BoardSignal, simulation: boolean): ConfirmOptions {
  const { lots, quantity, deployedInr, atRiskInr } = sig.sizing;
  const { entry, stop } = sig.levels;
  const parts: string[] = [];
  const size = lots != null && quantity != null ? `${lots} lot(s) · ${quantity} qty` : 'the configured execution lots';
  parts.push(`Buy ${sig.instrument.symbol} · ${size}${entry != null ? ` near ₹${px(entry)}` : ''}.`);
  if (deployedInr != null) parts.push(`Premium outlay ≈ ${inr(deployedInr)}.`);
  parts.push(stop != null
    ? `Stop ₹${px(stop)}${atRiskInr != null ? ` · ≈ ${inr(atRiskInr)} at risk if the stop is honoured` : ''}.`
    : 'No stop is shown for this row; the entry gates decide whether one is in force.');
  parts.push(simulation
    ? 'PRACTICE: this goes to the virtual account. No real order is sent.'
    : 'LIVE: this places a REAL order on your Zerodha account with real money. Losses are real.');
  parts.push('Entry gates still apply and can refuse the order.');
  return simulation
    ? { title: 'Review Gamma Unwind practice entry', body: parts.join(' '), confirmLabel: 'Place practice order', cancelLabel: 'Cancel' }
    : { title: 'Review Gamma Unwind REAL entry', body: parts.join(' '), confirmLabel: 'Place real order', cancelLabel: 'Cancel', danger: true };
}
