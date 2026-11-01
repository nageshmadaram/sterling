import { useState } from "react";
import { describeFlow, formatHhmm12, formatPcr, isValidPrint, slotObservationLabel, FLOW_MOVE_MIN } from "../../lib/pcr/slots";
import type { PcrIndex, PcrMetric, PcrSlot } from "../../lib/pcr/types";
import { ideaKind } from "./pcrWidgets";

type IndexColumn = { id: PcrIndex; label: string; short: string };

/** One chronological timeline for PCR readings and their 15-minute delta flows.
 * The union of time slots is retained: missing prints stay missing, not shifted
 * to adjacent indices, and older rows remain accessible by scrolling.
 */
export function CombinedPcrTimeTable({
  cols, slots, boards, metric, sortOrder, onToggleSort,
}: {
  cols: IndexColumn[];
  slots: PcrSlot[];
  boards: Record<PcrIndex, PcrSlot[]> | null;
  metric: PcrMetric;
  sortOrder: "desc" | "asc";
  onToggleSort: () => void;
}) {
  // Only user-initiated Why toggles are persisted in component state. A live
  // refresh must not close a manually expanded explanation.
  const [reasonOverrides, setReasonOverrides] = useState<Record<string, boolean>>({});
  const timeMaps = new Map<PcrIndex, Map<string, PcrSlot>>(
    cols.map(u => [
      u.id, new Map<string, PcrSlot>(
        (boards?.[u.id] ?? []).map(slot => [slot.hhmm, slot] as const),
      ),
    ] as const),
  );
  // A selected index must have a valid print. Never populate the newest-first
  // viewport with placeholder slots merely because an unrelated index exists.
  const visibleSlots = slots.filter(slot => cols.some(u => {
    const observation = timeMaps.get(u.id)?.get(slot.hhmm);
    return observation?.pcr != null && isValidPrint(observation.pcr, metric);
  }));
  const ordered = sortOrder === "desc" ? [...visibleSlots].reverse() : visibleSlots;
  const liveTimes = new Set(visibleSlots.filter(slot => cols.some(u =>
    timeMaps.get(u.id)?.get(slot.hhmm)?.live,
  )).map(slot => slot.hhmm));
  // Prefer the live forming interval. Outside market hours (or with no live
  // print), "current" means the newest available observation, not wall time.
  // Resolve independently of sort order so Oldest first remains correct.
  const currentTime = [...visibleSlots].reverse().find(slot => liveTimes.has(slot.hhmm))?.hhmm
    ?? visibleSlots[visibleSlots.length - 1]?.hhmm;
  return (
    <section className="kp-sheet kp-sheet-combined" data-columns={cols.length} aria-label="Combined PCR and Flow Tape">
      <div className="kp-sheet-head">
        <div>
          <h2 className="kp-sheet-title">PCR &amp; Flow Tape</h2>
          <p className="kp-sub" style={{ margin: "2px 0 0" }}>
            Shared 15-minute timeline · PCR, action and delta
          </p>
        </div>
        <button type="button" className="kp-sort-toggle" onClick={onToggleSort} title="Toggle time order">
          {sortOrder === "desc" ? "Newest first ↓" : "Oldest first ↑"}
        </button>
      </div>
      <div className="kp-combined-viewport" role="region" aria-label="Combined PCR time entries" tabIndex={0}>
        <table className="kp-combined-table" aria-label="Combined 15-minute PCR and Flow Tape"
          style={{ minWidth: `${96 + cols.length * 250}px` }}>
          <colgroup>
            <col className="c-time" />
            {cols.map(u => <col key={u.id} />)}
          </colgroup>
          <thead>
            <tr>
              <th scope="col">Time</th>
              {cols.map(u => <th key={u.id} scope="col" title={u.label}>{u.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {ordered.length === 0 && <tr><td colSpan={cols.length + 1} className="kp-heat-empty">
              No 15-minute PCR observations for these indices.
            </td></tr>}
            {ordered.map(slot => (
              <tr key={slot.hhmm} className="kp-combined-row" data-live={liveTimes.has(slot.hhmm)}>
                <th scope="row" title={liveTimes.has(slot.hhmm) ? `Forming until ${slot.hhmm}` : slot.hhmm}>
                  {formatHhmm12(slot.hhmm)}
                  {liveTimes.has(slot.hhmm) && <small className="kp-heat-live" aria-label="Forming interval">Live</small>}
                </th>
                {cols.map(u => {
                  const mark = timeMaps.get(u.id)?.get(slot.hhmm);
                  const valid = mark?.pcr != null && isValidPrint(mark.pcr, metric);
                  const flow = mark && valid && mark.pcr != null
                    && mark.delta != null && Math.abs(mark.delta) >= FLOW_MOVE_MIN
                    ? describeFlow(u.short, mark.hhmm, mark.pcr, mark.delta, metric)
                    : null;
                  const action = flow
                    ? flow.action === "Buy CE" ? "CE" : flow.action === "Buy PE" ? "PE" : "WAIT"
                    : null;
                  const label = valid ? formatPcr(mark!.pcr!) : "—";
                  const reasonKey = `${u.id}:${slot.hhmm}`;
                  const reasonOpen = reasonOverrides[reasonKey] ?? slot.hhmm === currentTime;
                  return (
                    <td key={u.id} className={flow ? `kp-flow-${ideaKind(flow.action)}` : undefined} aria-label={`${u.label}: ${valid ? label : "no reading"}. ${flow?.action ?? "No new flow"}. ${mark ? slotObservationLabel(mark) : "No observation"}`}>
                      <div className="kp-combined-cell">
                        <span className={`kp-combined-value kp-band-${valid ? mark?.band ?? "empty" : "empty"}`}>{label}</span>
                        {flow ? (
                          <span className={`kp-combined-action kp-act ${ideaKind(flow.action)}`} title={flow.action}>{action}</span>
                        ) : <span className="kp-combined-action kp-muted" aria-hidden="true">—</span>}
                        <span className="kp-combined-delta" title={flow?.why ?? "No notable 15-minute PCR change"}>
                          {flow?.move != null ? `${flow.move > 0 ? "+" : ""}${flow.move.toFixed(2)}` : "—"}
                        </span>
                        {flow ? (
                          <details className="kp-tape-reason kp-combined-reason" open={reasonOpen}>
                            <summary
                              aria-label={`Explain ${u.short} flow at ${slot.hhmm}`}
                              aria-expanded={reasonOpen}
                              onClick={event => {
                                // Keep the current interval automatically open, while
                                // allowing the user to close it or open older reasons.
                                event.preventDefault();
                                setReasonOverrides(prev => ({
                                  ...prev, [reasonKey]: !(prev[reasonKey] ?? slot.hhmm === currentTime),
                                }));
                              }}
                            >Why</summary>
                            <span>
                              {flow.from != null && flow.to != null
                                ? `${flow.from.toFixed(2)} → ${flow.to.toFixed(2)} · `
                                : ""}
                              {flow.why}
                            </span>
                          </details>
                        ) : null}
                      </div>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ordered.length > 5 && (
        <p className="kp-tape-scroll-hint">
          Showing 5 of {ordered.length} time rows · Scroll for {sortOrder === "desc" ? "older" : "newer"} observations
        </p>
      )}
    </section>
  );
}
