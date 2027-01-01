import { HEAD_METRICS, ROW_METRICS } from "./board/signalRowSpec";

export const PCR_CSS = `
.kite-pcr{display:flex;flex-direction:column;height:100%;min-height:100%;background:var(--k-bg);color:var(--k-text);font-family:inherit;font-size:14px}
.kite-pcr *{box-sizing:border-box}
.kite-pcr .kp-desk{display:flex;flex-direction:column;height:100%;min-height:0}
.kite-pcr .kp-head{padding:8px 16px 0;border-bottom:0}
.kite-pcr .kp-head-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding-bottom:8px}
.kite-pcr .kp-kicker{margin:0;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--k-dim);font-weight:500}
.kite-pcr h1.kp-title{margin:0;margin-right:auto;font-size:16px;font-weight:600;letter-spacing:-.02em;line-height:1;color:var(--k-text)}
.kite-pcr .kp-seg{display:flex;border:0;background:transparent;overflow:hidden;height:28px}
.kite-pcr .kp-seg button{border:0;background:none;color:var(--k-dim);padding:0 10px;font-size:12px;cursor:pointer;font-family:inherit}
.kite-pcr .kp-seg button[data-on="true"]{background:transparent;color:var(--k-brand);font-weight:650}
.kite-pcr .kp-nav{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;padding-bottom:8px}
.kite-pcr .kp-idx{display:flex;flex-wrap:wrap;gap:4px}
.kite-pcr .kp-idx button{border:0;background:transparent;color:var(--k-dim);border-radius:0;padding:5px 10px;font-size:12px;cursor:pointer;font-family:inherit}
.kite-pcr .kp-idx button[data-on="true"]{background:transparent;color:var(--k-brand);font-weight:650}
.kite-pcr .kp-tabs{display:flex;border:0;background:transparent;overflow:hidden;height:32px;border-radius:0}
.kite-pcr .kp-tabs button{border:0;background:none;color:var(--k-dim);padding:0 10px;font-size:12px;cursor:pointer;font-family:inherit}
.kite-pcr .kp-tabs button[data-on="true"]{background:transparent;color:var(--k-brand);font-weight:650}
.kite-pcr .kp-body{flex:1;min-height:0;padding:10px 16px 16px;overflow:auto}
.kite-pcr .kp-card{border:0;background:var(--k-surface);border-radius:0;padding:12px}
.kite-pcr .kp-sub{margin:0;font-size:12px;color:var(--k-dim);line-height:1.45}
.kite-pcr .text-up{color:var(--k-green)}
.kite-pcr .text-down{color:var(--k-red)}
.kite-pcr .kp-act.ce{color:var(--k-green)}
.kite-pcr .kp-act.pe{color:var(--k-red)}
.kite-pcr .kp-act.wait{color:var(--k-dim)}
.kite-pcr .kp-st.agrees{color:var(--k-green)}
.kite-pcr .kp-st.fights{color:var(--k-red)}
.kite-pcr .kp-st.quiet{color:var(--k-dim)}
.kite-pcr .kp-stack{display:flex;flex-direction:column;gap:10px}
.kite-pcr .kp-sheet{overflow:auto;border:0;border-radius:0;background:var(--k-surface)}
.kite-pcr .kp-sheet:not(.kp-sheet-heat):not(.kp-sheet-tape){overflow:visible}
.kite-pcr .kp-sheet-tape{max-height:none;overflow:visible !important;border-radius:0;background:var(--k-surface)}
/* Heat table is an independently scrollable evidence surface with a sticky time/header axis. */
.kite-pcr .kp-sheet-heat{width:100%;max-width:100%;min-height:0;max-height:none;overflow-x:auto!important;overflow-y:hidden!important;overscroll-behavior-x:contain;border-radius:0;background:var(--k-surface)}
.kite-pcr table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;table-layout:fixed}
.kite-pcr thead th{position:sticky;top:0;z-index:2;background:var(--k-surface);color:var(--k-dim);font-weight:500;font-size:11px;letter-spacing:.06em;text-transform:uppercase;padding:8px 10px;text-align:center;border-bottom:1px solid var(--k-border);white-space:nowrap}
.kite-pcr thead th:first-child{text-align:left;cursor:default;position:sticky;left:0;z-index:3}
.kite-pcr thead th[data-on="true"]{color:var(--k-orange);font-weight:600}
.kite-pcr tbody th{position:sticky;left:0;z-index:1;padding:8px 10px;font-size:12px;font-weight:400;color:var(--k-dim);text-align:left;background:var(--k-surface);border-bottom:1px solid var(--k-border);white-space:nowrap}
.kite-pcr tbody td{padding:8px 10px;font-size:13px;border-bottom:1px solid var(--k-border);vertical-align:middle;text-align:center}
.kite-pcr tbody tr[data-live="true"] th{color:var(--k-orange);font-weight:600}
.kite-pcr .kp-book col.c-idx{width:72px}
.kite-pcr .kp-book col.c-play{width:92px}
.kite-pcr .kp-book col.c-pcr{width:115px}
.kite-pcr .kp-book col.c-move{width:148px}
.kite-pcr .kp-book col.c-st{width:64px}
.kite-pcr .kp-book col.c-spot{width:148px}
.kite-pcr .kp-book col.c-pc{width:64px}
.kite-pcr .kp-book col.c-exp{width:88px}
.kite-pcr .kp-book col.c-pain{width:88px}
.kite-pcr .kp-book tbody th{font-weight:600;color:var(--k-text);font-size:${ROW_METRICS.instrumentFontSize}px}
.kite-pcr .kp-book thead th{font-size:${HEAD_METRICS.fontSize}px;font-weight:${HEAD_METRICS.fontWeight};letter-spacing:${HEAD_METRICS.letterSpacing};text-transform:${HEAD_METRICS.textTransform};padding:${HEAD_METRICS.padding};color:var(--k-dim)}
.kite-pcr .kp-book thead th,.kite-pcr .kp-book tbody td{white-space:nowrap}
.kite-pcr .kp-book tbody td{font-size:${ROW_METRICS.cellFontSize}px;font-weight:400;padding:0 10px;height:${ROW_METRICS.legHeight}px}
.kite-pcr .kp-book tbody th{padding:0 10px;height:${ROW_METRICS.legHeight}px}
.kite-pcr .kp-book thead th{text-align:left}
.kite-pcr .kp-book tbody td{text-align:left}
.kite-pcr .kp-book thead th.num,.kite-pcr .kp-book tbody td.num{text-align:right}
.kite-pcr .kp-book thead th.mid,.kite-pcr .kp-book tbody td.mid{text-align:center}
.kite-pcr .kp-pcr{font-size:${ROW_METRICS.cellFontSize}px;font-weight:400;letter-spacing:0}
.kite-pcr .kp-pcr-wrap{display:inline-flex;align-items:center;justify-content:flex-end;gap:6px}
.kite-pcr .kp-pcr-val{font-variant-numeric:tabular-nums;font-weight:500}
.kite-pcr .kp-flow-pill{display:inline-flex;align-items:center;padding:0;font-size:10.5px;font-weight:500;letter-spacing:0;border-radius:0;line-height:1.2;white-space:nowrap;border:0;background:transparent}
.kite-pcr .kp-flow-pill.wait{color:var(--k-dim)}
.kite-pcr .kp-flow-pill.ce{color:var(--k-green)}
.kite-pcr .kp-flow-pill.pe{color:var(--k-red)}
.kite-pcr .kp-play{font-weight:400;letter-spacing:0;white-space:nowrap;font-size:${ROW_METRICS.cellFontSize}px}
.kite-pcr .kp-play-cell{position:relative}
.kite-pcr .kp-tip{display:none;position:absolute;left:8px;top:calc(100% - 2px);z-index:6;background:var(--k-surface);border:1px solid var(--k-border);color:var(--k-text);padding:5px 8px;font-size:${ROW_METRICS.cellFontSize}px;font-weight:400;white-space:nowrap;border-radius:3px;box-shadow:0 6px 16px rgba(0,0,0,.18);pointer-events:none}
.kite-pcr .kp-play-cell:hover .kp-tip{display:block}
.kite-pcr .kp-book tbody tr:last-child .kp-tip{top:auto;bottom:calc(100% - 2px)}
.kite-pcr .kp-move{font-size:${ROW_METRICS.cellFontSize}px;color:var(--k-text)}
.kite-pcr .kp-spot{display:flex;justify-content:flex-end;align-items:baseline;gap:8px;font-size:${ROW_METRICS.cellFontSize}px}
.kite-pcr .kp-spot .ltp{min-width:8.5ch;text-align:right}
.kite-pcr .kp-chg{min-width:5.2ch;text-align:right;font-size:${ROW_METRICS.cellFontSize}px}
.kite-pcr .kp-sheet-heat col.c-time{width:88px}
.kite-pcr .kp-sheet-heat.one{width:100%;max-width:100%}
.kite-pcr .kp-sheet-heat.one table{width:100%}
.kite-pcr .kp-sheet-heat.one col:not(.c-time){width:108px}
.kite-pcr .kp-sheet-tape col.c-time{width:78px}
.kite-pcr .kp-sheet-tape.one{width:100%;max-width:100%}
.kite-pcr .kp-sheet-tape.one table{width:100%}
.kite-pcr .kp-sheet-tape.one col:not(.c-time){width:auto}
.kite-pcr .kp-sheet-head{display:flex;align-items:center;justify-content:space-between;padding:8px 12px;border-bottom:1px solid var(--k-border);background:var(--k-surface)}
.kite-pcr .kp-sheet-title{font-size:12px;font-weight:700;letter-spacing:-.01em;margin:0}
.kite-pcr .kp-sort-toggle{border:0;background:transparent;color:var(--k-dim);padding:4px 2px;font-size:11px;font-weight:600;cursor:pointer;font-family:inherit;border-radius:0;transition:color .15s ease}
.kite-pcr .kp-sort-toggle:hover{color:var(--k-brand)}
.kite-pcr .kp-tape-table{width:100%;border-collapse:collapse;table-layout:fixed;background:var(--k-surface)}
.kite-pcr .kp-tape-table thead th{position:sticky;top:0;z-index:2;background:var(--k-surface);height:36px;padding:8px 10px;font-size:11px;font-weight:600;color:var(--k-dim);border-bottom:1px solid var(--k-border);text-align:left;white-space:nowrap}
.kite-pcr .kp-tape-table tbody tr{background:var(--k-surface)}
.kite-pcr .kp-tape-table tbody th{position:sticky;left:0;z-index:1;background:var(--k-surface);height:42px;font-variant-numeric:tabular-nums;font-size:11px;color:var(--k-dim);font-weight:500;padding:6px 10px;border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent);white-space:nowrap}
.kite-pcr .kp-tape-th{display:flex;align-items:center;gap:6px;font-weight:700}
/* Five recent 15-minute observations are visible by default. All older
   rows remain in the DOM and can be scrolled with wheel, touch or keyboard. */
.kite-pcr .kp-tape-viewport{width:100%;max-width:100%;max-height:none;overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain}
/* Combined PCR/Flow Tape: exactly one time axis, shared per-index cells,
   full panel width at all sizes, and a five-row viewport with accessible scroll. */
.kite-pcr .kp-sheet-combined{width:100%;max-width:100%;min-width:0;overflow:hidden;background:var(--k-surface);border:0}
.kite-pcr .kp-combined-viewport{width:100%;max-width:100%;max-height:none;overflow-x:auto;overflow-y:hidden;overscroll-behavior-x:contain}
.kite-pcr .kp-combined-viewport:focus-visible{outline:2px solid var(--k-brand);outline-offset:-2px}
.kite-pcr .kp-combined-table{width:100%;table-layout:fixed;border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums}
.kite-pcr .kp-combined-table col.c-time{width:96px}
.kite-pcr .kp-combined-table thead th{height:36px;position:sticky;top:0;z-index:2;padding:7px 10px;text-align:left;font-size:11px;letter-spacing:0;text-transform:none;color:var(--k-dim);background:var(--k-surface);border-bottom:1px solid var(--k-border)}
.kite-pcr .kp-combined-table thead th:first-child{position:sticky;left:0;z-index:3}
.kite-pcr .kp-combined-row th{position:sticky;left:0;z-index:1;padding:9px 10px;text-align:left;font-size:11px;font-weight:500;white-space:nowrap;color:var(--k-dim);background:var(--k-surface);border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent)}
.kite-pcr .kp-combined-row td{padding:8px 10px;vertical-align:middle;background:var(--kp-flow-bg,var(--k-surface));border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent)}
.kite-pcr .kp-combined-cell{display:grid;grid-template-columns:5ch 4.6ch 6ch auto;align-items:center;column-gap:12px;min-height:35px;width:100%;min-width:0}
.kite-pcr .kp-combined-value{font-size:12px;font-weight:600;width:5ch;text-align:right;font-variant-numeric:tabular-nums;padding:4px 1px;border:0;border-radius:0}
.kite-pcr .kp-combined-action{width:4.6ch;font-size:10px;font-weight:600;white-space:nowrap;text-align:left}
.kite-pcr .kp-combined-action.ce{color:var(--k-green)}
.kite-pcr .kp-combined-action.pe{color:var(--k-red)}
.kite-pcr .kp-combined-action.wait{color:var(--k-dim)}
.kite-pcr .kp-combined-delta{font-size:11px;text-align:right;white-space:nowrap;color:var(--k-dim);font-variant-numeric:tabular-nums}
.kite-pcr .kp-combined-reason{min-width:0}
.kite-pcr .kp-combined-reason[open]{grid-column:1 / -1}
.kite-pcr .kp-prefs .kp-merge-limit-label{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin-top:9px;padding:0;font-size:11px}
.kite-pcr .kp-merge-limit-label select{font:inherit;font-size:11px;min-width:54px;padding:4px 6px;border:1px solid var(--k-border);background:var(--k-bg);color:var(--k-text)}
.kite-pcr .kp-merge-help{margin:6px 0 2px;font-size:10px;line-height:1.4}
@media(max-width:700px){
 .kite-pcr .kp-sheet-combined,.kite-pcr .kp-combined-viewport{width:100%;max-width:100%}
 .kite-pcr .kp-combined-viewport{max-height:none}
 .kite-pcr .kp-combined-cell{column-gap:9px}
 .kite-pcr .kp-combined-row td{padding:8px 6px}
}
.kite-pcr .kp-tape-viewport:focus-visible{outline:2px solid var(--k-brand);outline-offset:-2px}
.kite-pcr .kp-sheet-tape{width:100%;min-width:0}
.kite-pcr .kp-tape-table col.c-time{width:84px}
.kite-pcr .kp-tape-action{display:inline-block;min-width:4.6ch;white-space:nowrap;font-weight:600;font-size:10px}
.kite-pcr .kp-tape-cell-head--quiet{grid-template-columns:4.6ch minmax(0,1fr)}
.kite-pcr .kp-tape-reason{position:relative;align-self:center;min-width:0}
.kite-pcr .kp-tape-reason summary{list-style:none;cursor:pointer;color:var(--k-dim);font-size:10px;white-space:nowrap}
.kite-pcr .kp-tape-reason summary::-webkit-details-marker{display:none}
.kite-pcr .kp-tape-reason summary:hover,.kite-pcr .kp-tape-reason summary:focus-visible{color:var(--k-brand)}
.kite-pcr .kp-tape-reason[open]{grid-column:1 / -1}
.kite-pcr .kp-tape-reason[open] > span{display:block;max-width:100%;padding:4px 0 2px;font-size:11px;font-weight:400;white-space:normal;overflow-wrap:anywhere;color:var(--k-dim)}
.kite-pcr .kp-tape-scroll-hint{margin:0;padding:6px 12px;color:var(--k-dim);font-size:10px;line-height:1.35}
.kite-pcr .kp-tape-row td{height:42px;padding:7px 10px;border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent);vertical-align:middle;font-size:11.5px;line-height:1.3;text-align:left;background:var(--kp-flow-bg,var(--k-surface))}
/* Subtle CE/PE flow tint in both separate and merged tables; flat/WAIT remain neutral. */
.kite-pcr .kp-flow-ce{--kp-flow-bg:color-mix(in srgb,var(--k-green) 12%,var(--k-surface))}
.kite-pcr .kp-flow-pe{--kp-flow-bg:color-mix(in srgb,var(--k-red) 12%,var(--k-surface))}
.kite-pcr .kp-tape-cell{display:block;min-width:0}
.kite-pcr .kp-tape-cell-head{display:grid;grid-template-columns:4.6ch minmax(0,1fr) auto;align-items:center;column-gap:12px;min-width:0}
.kite-pcr .kp-tape-move{font-variant-numeric:tabular-nums;font-size:11px;color:var(--k-text);min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kite-pcr .kp-tape-why{font-size:11px;color:var(--k-dim);line-height:1.3}
.kite-pcr .kp-tape-cell-quiet{display:flex;align-items:center;gap:6px;color:var(--k-dim);font-size:11px}
.kite-pcr .kp-tape-td-empty{text-align:center;color:var(--k-dim)}
.kite-pcr .kp-heat-row td{padding:3px 8px;text-align:center;border-bottom:1px solid var(--k-border);background:var(--k-surface)}
.kite-pcr .kp-heat-row th{padding:7px 12px;font-variant-numeric:tabular-nums;border-bottom:1px solid var(--k-border);background:var(--k-surface)}
.kite-pcr .kp-heat{display:grid;grid-template-columns:4.8ch minmax(4.6ch,max-content);align-items:center;justify-content:center;column-gap:12px;width:max-content;max-width:100%;min-width:0;margin-inline:auto;font-size:12px;font-weight:500;padding:4px 0;border:0;border-radius:0;min-height:32px;box-sizing:border-box}
.kite-pcr .kp-heat-flow-tag{display:block;padding:0;width:auto;min-width:4.6ch;font-size:10px;font-weight:600;letter-spacing:0;border:0;border-radius:0;background:transparent;line-height:1.35;white-space:nowrap;text-align:left}
.kite-pcr .kp-delta{display:block;text-align:right;padding:5px 6px;font-size:12px;color:var(--k-dim)}
.kite-pcr .kp-band-extreme-positive{background:#1b5e4a;color:#f4f4f5}
.kite-pcr .kp-band-highly-positive{background:#2e7a64;color:#f4f4f5}
.kite-pcr .kp-band-positive{background:#b7d9cf;color:#12332c}
.kite-pcr .kp-band-negative{background:#e4c4c4;color:#3a1818}
.kite-pcr .kp-band-highly-negative{background:#c97a7a;color:#1a0c0c}
.kite-pcr .kp-band-extreme-negative{background:#a33a3a;color:#f4f4f5}
.kite-pcr .kp-band-empty{background:transparent;color:var(--k-text)}
/* Preserve fixed ratio/action lanes and borderless cards without suppressing
   the original semantic green/red backgrounds in PCR evidence cells. */
.kite-pcr .kp-sheet-heat .kp-heat-table{border-collapse:separate;border-spacing:0}
.kite-pcr .kp-sheet-heat .kp-heat-table thead th{height:36px;background:var(--k-surface);color:var(--k-dim);font-size:11px;letter-spacing:0;font-weight:600;border-bottom:1px solid var(--k-border)}
.kite-pcr .kp-sheet-heat .kp-heat-table thead th[data-on="true"]{color:var(--k-brand)}
.kite-pcr .kp-sheet-heat .kp-heat-row th,.kite-pcr .kp-sheet-heat .kp-heat-row td{background:var(--k-surface);border-bottom:1px solid color-mix(in srgb,var(--k-border) 45%,transparent)}
.kite-pcr .kp-sheet-heat .kp-heat-row:last-child td,.kite-pcr .kp-sheet-heat .kp-heat-row:last-child th{border-bottom:0}
.kite-pcr .kp-sheet-heat .kp-heat-row td{padding:2px 8px;vertical-align:middle}
.kite-pcr .kp-sheet-heat .kp-heat-row th{padding:4px 10px;vertical-align:middle}
.kite-pcr .kp-sheet-heat .kp-heat{border:0}
.kite-pcr .kp-sheet-heat .kp-heat-val{font-size:12px;font-weight:550;letter-spacing:0;font-variant-numeric:tabular-nums;min-width:4.8ch;width:4.8ch;text-align:right;color:inherit}
.kite-pcr .kp-sheet-heat .kp-heat-flow-tag.ce{color:inherit;background:transparent}
.kite-pcr .kp-sheet-heat .kp-heat-flow-tag.pe{color:inherit;background:transparent}
.kite-pcr .kp-sheet-heat .kp-heat-flow-tag.wait{color:inherit;background:transparent}
.kite-pcr .kp-sheet-heat .kp-heat-flow-tag--empty{visibility:hidden}
.kite-pcr .kp-sheet-heat .kp-observation{font-size:10px;text-align:center;padding:0 6px 4px}

/* Responsive width and keyboard-focus semantics from the latest main
   remain intact while visual emphasis is reduced. */
.kite-pcr .kp-sheet-heat{width:100%;max-width:100%;overflow-x:auto!important;overflow-y:hidden!important}
.kite-pcr .kp-sheet-heat .kp-heat-table{width:100%;table-layout:fixed}
.kite-pcr .kp-sheet-heat:focus-visible{outline:2px solid var(--k-brand);outline-offset:2px}
/* Columns come from the user's chosen index subset (1–5), never a fixed pair. */
.kite-pcr .kp-sheet-heat col.c-time{width:96px}
.kite-pcr .kp-sheet-heat .kp-heat-table thead th:first-child{width:96px}
.kite-pcr .kp-sheet-heat .kp-heat-table thead th:not(:first-child){overflow:hidden;text-overflow:ellipsis}
.kite-pcr .kp-sheet-heat .kp-heat-row th{white-space:nowrap}
.kite-pcr .kp-sheet-heat .kp-heat-live{display:inline-flex;align-items:center;margin-left:5px;padding:0;border-radius:0;background:transparent;color:var(--k-brand);font-size:9px;font-weight:600;vertical-align:middle}
.kite-pcr .kp-sheet-heat .kp-heat-empty{padding:24px 16px;color:var(--k-dim);font-size:12px;text-align:center}
.kite-pcr .kp-sheet-heat:focus-within{outline-offset:2px}

.kite-pcr .kp-notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px;margin-top:16px;clear:both}
.kite-pcr .kp-read h2{margin:6px 0 4px;font-size:15px;font-weight:600;letter-spacing:-.02em;line-height:1.3}
.kite-pcr .kp-read .kp-sub{margin:0}
.kite-pcr .kp-read-play{margin-top:10px;padding:8px 10px;background:var(--k-surface-hover);border:0;border-radius:0;box-shadow:none}
.kite-pcr .kp-read-play .kp-play-tag{display:block;font-size:11px;font-weight:600;margin-bottom:2px}
.kite-pcr .kp-conv{display:flex;align-items:flex-end;justify-content:space-between;gap:12px;margin-top:12px}
.kite-pcr .kp-conv .lab{font-size:11px;color:var(--k-dim)}
.kite-pcr .kp-conv .val{font-size:13px;font-weight:500;margin:2px 0 0}
.kite-pcr .kp-bar{height:4px;background:var(--k-surface-hover);overflow:hidden;margin-top:6px}
.kite-pcr .kp-bar>span{display:block;height:100%;background:var(--k-blue)}
.kite-pcr .kp-tape ul,.kite-pcr .kp-legend ul{list-style:none;margin:8px 0 0;padding:0}
.kite-pcr .kp-tape li{font-size:12px;margin:0 0 8px;padding:0 0 8px;border-bottom:1px solid var(--k-border);line-height:1.4}
.kite-pcr .kp-tape li:last-child{margin:0;padding:0;border:0}
.kite-pcr .kp-tape b{font-weight:600}
.kite-pcr .kp-tape-head{display:flex;flex-direction:column;gap:8px;margin-bottom:10px}
.kite-pcr .kp-tape-chips{display:flex;flex-wrap:wrap;gap:4px}
.kite-pcr .kp-tape-chip{border:1px solid var(--k-border);background:var(--k-bg);color:var(--k-dim);padding:3px 8px;font-size:11px;font-weight:600;cursor:pointer;font-family:inherit;border-radius:2px;transition:all .15s ease}
.kite-pcr .kp-tape-chip:hover{color:var(--k-text);border-color:var(--k-dim)}
.kite-pcr .kp-tape-chip[data-on="true"]{border-color:var(--k-orange);background:var(--k-orange);color:#fff}
.kite-pcr .kp-tape-all{display:flex;flex-direction:column;gap:12px;margin-top:6px}
.kite-pcr .kp-tape-idx-group{padding-bottom:10px;border-bottom:1px solid var(--k-border)}
.kite-pcr .kp-tape-idx-group:last-child{padding-bottom:0;border-bottom:0}
.kite-pcr .kp-tape-idx-title{display:flex;align-items:center;justify-content:space-between;font-size:12px;font-weight:700;color:var(--k-text)}
.kite-pcr .kp-tile-tape{margin-top:6px;padding:8px 10px;background:var(--k-surface-hover);border:1px solid var(--k-border);display:flex;flex-direction:column;gap:6px}
.kite-pcr .kp-tile-tape-title{display:flex;flex-wrap:wrap;gap:4px;align-items:center;justify-content:space-between;font-size:10px;text-transform:uppercase;letter-spacing:.08em;font-weight:700;color:var(--k-dim)}
.kite-pcr .kp-tile-tape-list{display:flex;flex-direction:column;gap:6px}
.kite-pcr .kp-tile-tape-item{font-size:11.5px;line-height:1.35;border-top:1px solid var(--k-border);padding-top:5px}
.kite-pcr .kp-tile-tape-item:first-child{border-top:0;padding-top:0}
.kite-pcr .kp-tile-tape-top{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.kite-pcr .kp-tile-tape-path{font-variant-numeric:tabular-nums;color:var(--k-dim);font-size:11px}
.kite-pcr .kp-tile-tape-why{margin-top:2px;font-size:11px}
.kite-pcr .kp-legend li{display:flex;gap:8px;align-items:flex-start;font-size:12px;line-height:1.4;margin:0 0 7px;color:var(--k-text)}
.kite-pcr .kp-swatch{flex:0 0 12px;width:12px;height:12px;margin-top:3px}
.kite-pcr .kp-foot{margin:10px 0 0;font-size:11px;color:var(--k-dim)}
.kite-pcr .kp-path-svg{width:100%;height:220px}
.kite-pcr .kp-path-pcr{fill:none;stroke:var(--k-blue);stroke-width:2}
.kite-pcr .kp-path-spot{fill:none;stroke:var(--k-green);stroke-width:1.5}
.kite-pcr .kp-path-key{display:flex;gap:16px;font-size:12px;color:var(--k-dim);margin-top:8px}
.kite-pcr .kp-path-key i{display:inline-block;width:12px;height:2px;margin-right:6px;vertical-align:middle}
.kite-pcr .kp-key-pcr{background:var(--k-blue)}
.kite-pcr .kp-key-spot{background:var(--k-green)}
.kite-pcr .kp-muted{color:var(--k-dim)}
.kite-pcr .kp-empty{padding:28px 8px;text-align:center;color:var(--k-dim);font-size:13px}
.kite-pcr .kp-prefs.kp-data-info{width:min(320px,calc(100vw - 32px));border-radius:8px}
.kite-pcr .kp-data-info-body{padding:12px;display:flex;flex-direction:column;gap:10px}
.kite-pcr .kp-info-button{color:var(--k-dim)}
.kite-pcr .kp-info-button[aria-expanded="true"]{color: var(--k-brand-fill)}
.kite-pcr .kp-tools{position:relative;display:flex;align-items:center;gap:6px}
.kite-pcr .kp-gear{border:0;background:var(--k-surface);color:var(--k-dim);width:32px;height:32px;padding:0;display:inline-flex;align-items:center;justify-content:center;cursor:pointer;border-radius:0}
.kite-pcr .kp-gear:hover{color:var(--k-text);border-color:var(--k-text)}
.kite-pcr .kp-gear[data-on="true"]{color:#fff;background:var(--k-orange);border-color:var(--k-orange)}
.kite-pcr .kp-prefs{position:absolute;right:0;top:40px;z-index:40;width:300px;background:var(--k-surface);border:1px solid var(--k-border);padding:0;box-shadow:0 12px 28px rgba(0,0,0,.28);border-radius:0}
.kite-pcr .kp-prefs-head{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-bottom:1px solid var(--k-border)}
.kite-pcr .kp-prefs-head strong{font-size:13px;font-weight:600;letter-spacing:-.01em}
.kite-pcr .kp-prefs-x{border:0;background:none;color:var(--k-dim);cursor:pointer;font-size:16px;line-height:1;padding:0 2px}
.kite-pcr .kp-prefs-x:hover{color:var(--k-text)}
.kite-pcr .kp-prefs-body{padding:10px 12px 12px;max-height:min(70vh,520px);overflow:auto}
.kite-pcr .kp-prefs h3{margin:12px 0 6px;font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--k-dim);font-weight:600}
.kite-pcr .kp-prefs h3:first-child{margin-top:0}
.kite-pcr .kp-prefs label{display:flex;align-items:center;gap:8px;font-size:12px;padding:4px 0;cursor:pointer;color:var(--k-text)}
.kite-pcr .kp-prefs input{margin:0;accent-color:var(--k-orange)}
.kite-pcr .kp-pref-chips{display:flex;flex-wrap:wrap;gap:4px}
.kite-pcr .kp-pref-chips button{border:1px solid var(--k-border);background:var(--k-bg);color:var(--k-text);padding:5px 9px;font-size:12px;cursor:pointer;font-family:inherit;border-radius:0}
.kite-pcr .kp-pref-chips button[data-on="true"]{border-color:var(--k-orange);background:var(--k-orange);color:#fff;font-weight:500}
.kite-pcr .kp-pref-grid{display:grid;grid-template-columns:1fr 1fr;gap:0 10px}
.kite-pcr .kp-prefs .kp-pref-row{display:flex;gap:6px;margin-bottom:4px}
.kite-pcr .kp-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:10px}
.kite-pcr .kp-tiles.one{grid-template-columns:minmax(280px,420px)}
.kite-pcr .kp-tile{border:0;background:var(--k-surface);padding:14px;display:flex;flex-direction:column;gap:8px}
.kite-pcr .kp-tile-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.kite-pcr .kp-tile-name{font-size:13px;font-weight:600;color:var(--k-text)}
.kite-pcr .kp-tile-tag{font-size:11px;font-weight:600;letter-spacing:.04em}
.kite-pcr .kp-tile-hero{display:flex;align-items:stretch;justify-content:space-between;gap:12px;margin:2px 0 4px}
.kite-pcr .kp-tile-pcr{font-size:32px;font-weight:600;font-variant-numeric:tabular-nums;letter-spacing:-.03em;line-height:1.1;padding:0;border:0;border-radius:0;background:transparent!important;color:var(--k-text)!important;flex-shrink:0;display:inline-flex;align-items:center;justify-content:flex-start}
.kite-pcr .kp-tile-side{display:flex;flex-direction:column;justify-content:space-between;align-items:flex-start;text-align:left;gap:4px;min-width:0;margin-left:auto;padding:1px 0}
.kite-pcr .kp-tile-action{font-size:14px;font-weight:600;letter-spacing:0;line-height:1.2;white-space:nowrap;text-align:left}
.kite-pcr .kp-tile-action.ce{color:var(--k-green)}
.kite-pcr .kp-tile-action.pe{color:var(--k-red)}
.kite-pcr .kp-tile-action.wait{color:var(--k-text);opacity:.88}
.kite-pcr .kp-tile-stamp{font-size:14px;line-height:1.2;white-space:normal;overflow-wrap:anywhere;font-variant-numeric:tabular-nums;display:flex;flex-wrap:wrap;align-items:baseline;justify-content:flex-start;gap:2px;text-align:left}
.kite-pcr .kp-observation{display:block;white-space:normal;overflow-wrap:anywhere;font-size:10px;line-height:1.3;color:var(--k-dim)}
.kite-pcr .kp-tile-time{font-weight:650;color:var(--k-text);opacity:.9}
.kite-pcr .kp-tile-band{font-weight:500;color:var(--k-dim)}
.kite-pcr .kp-tile h2{margin:4px 0 0;font-size:15px;font-weight:600;letter-spacing:-.02em;line-height:1.3}
.kite-pcr .kp-split-wrap{margin:2px 0 4px}
.kite-pcr .kp-split-lab{display:flex;justify-content:space-between;font-size:11px;font-variant-numeric:tabular-nums;color:var(--k-dim);margin-bottom:4px}
.kite-pcr .kp-split{display:flex;height:4px;overflow:hidden;background:var(--k-surface-hover)}
.kite-pcr .kp-split-put{background:var(--k-green)}
.kite-pcr .kp-split-call{background:var(--k-red)}
.kite-pcr .kp-stats{display:grid;grid-template-columns:1fr 1fr;gap:10px 16px;margin-top:6px}
.kite-pcr .kp-stats .lab{font-size:11px;color:var(--k-dim)}
.kite-pcr .kp-stats .val{font-size:13px;font-variant-numeric:tabular-nums;margin-top:2px}
@media (max-width:980px){
  .kite-pcr .kp-head,.kite-pcr .kp-body{padding-left:10px;padding-right:10px}
  .kite-pcr .kp-notes{grid-template-columns:1fr}
}

.kite-pcr .kp-sheet-head{align-items:center;gap:12px}
.kite-pcr .kp-tape-table thead th:first-child,.kite-pcr .kp-heat-table thead th:first-child{width:76px}
.kite-pcr .kp-tape-cell-head{align-items:center;column-gap:12px}
.kite-pcr .kp-tape-row:nth-child(even) td{background:var(--kp-flow-bg,var(--k-surface))}
.kite-pcr .kp-tape-why{white-space:normal;overflow-wrap:anywhere;line-height:1.5;margin-top:3px}
@media(max-width:600px){
 .kite-pcr .kp-body{padding:8px!important}
 .kite-pcr .kp-sheet-head{padding:10px;flex-wrap:wrap}
 .kite-pcr .kp-tape-table thead th:first-child,.kite-pcr .kp-heat-table thead th:first-child{width:58px}
 .kite-pcr thead th{font-size:10px;letter-spacing:0;padding:8px 4px;white-space:normal}
 .kite-pcr tbody th{font-size:10px;padding:8px 4px;white-space:normal}
 .kite-pcr .kp-tape-row td{padding:7px 8px;font-size:11px;vertical-align:middle}
 .kite-pcr .kp-tape-cell-head{display:grid;grid-template-columns:4.6ch minmax(0,1fr) auto;align-items:center;column-gap:8px}
 .kite-pcr .kp-tape-cell-quiet{flex-wrap:wrap;gap:3px}
 .kite-pcr .kp-sheet-heat{width:100%;max-height:none}
 .kite-pcr .kp-sheet-heat .kp-heat{column-gap:10px;grid-template-columns:4.8ch minmax(4.6ch,max-content);min-width:0;font-size:11px;min-height:32px;padding:4px 0}
 .kite-pcr .kp-sheet-heat .kp-heat-flow-tag{font-size:9px;padding:0;white-space:nowrap}
 .kite-pcr .kp-sheet-heat .kp-heat-table thead th:first-child{width:96px}
}

/* One vertical scroll: the desk body. Time tables show every row and scroll only
   sideways when wider than the dock; nested vertical scroll boxes trapped the wheel. */
/* PCR desk responsive layout: width follows the resizable dock, not the browser viewport.
   The paired index cards share section baselines when subgrid is supported. */
.kite-pcr .kp-desk { container-type:inline-size; min-width:0; }
.kite-pcr .kp-head,.kite-pcr .kp-body { min-width:0; }
.kite-pcr .kp-head-row { min-width:0; align-items:center; row-gap:8px; }
.kite-pcr .kp-head-row > * { min-width:0; }
.kite-pcr .kp-head-row .kp-title { line-height:1.3; }
.kite-pcr .kp-tabs { flex-wrap:wrap; height:auto; min-height:32px; }
.kite-pcr .kp-tabs button { min-height:32px; }
.kite-pcr .kp-body { overflow-x:hidden; overflow-y:auto; }
.kite-pcr .kp-stack,.kite-pcr .kp-notes { min-width:0; }
/* Dense table mode must scroll inside its own dock instead of squeezing every
   column into a few pixels or overflowing across the adjacent workspace. */
.kite-pcr .kp-sheet:not(.kp-sheet-heat):not(.kp-sheet-tape):not(.kp-sheet-combined) {
  max-width:100%; min-width:0; overflow-x:auto; overflow-y:auto;
  overscroll-behavior-x:contain;
}
.kite-pcr .kp-book { min-width:840px; width:100%; }
.kite-pcr .kp-book td,.kite-pcr .kp-book th { overflow-wrap:anywhere; }
.kite-pcr .kp-sheet-heat,.kite-pcr .kp-sheet-tape,.kite-pcr .kp-sheet-combined,
.kite-pcr .kp-tape-viewport,.kite-pcr .kp-combined-viewport {
  min-width:0; max-width:100%;
}

.kite-pcr .kp-tiles {
  width:100%; min-width:0; display:grid;
  grid-template-columns:repeat(2,minmax(0,1fr));
  column-gap:clamp(12px,1.5vw,22px); row-gap:0;
  align-items:stretch;
}
.kite-pcr .kp-tiles.one { grid-template-columns:minmax(0,1fr); }
.kite-pcr .kp-tile {
  min-width:0; width:100%; padding:14px 12px 16px;
  gap:10px; overflow:visible; align-items:stretch;
}
.kite-pcr .kp-tile-top,.kite-pcr .kp-tile-narrative,.kite-pcr .kp-split-wrap,
.kite-pcr .kp-tile-hero,.kite-pcr .kp-read-play,.kite-pcr .kp-conv,.kite-pcr .kp-stats { min-width:0; }
.kite-pcr .kp-tile-top { min-height:22px; align-items:start; }
.kite-pcr .kp-tile-name { font-size:14px; font-weight:650; line-height:1.4; overflow-wrap:anywhere; }
.kite-pcr .kp-tile-hero {
  display:grid; grid-template-columns:minmax(0,1fr) max-content;
  align-items:center; justify-content:start; column-gap:clamp(14px,1.7vw,24px);
  margin:0; min-height:64px;
}
.kite-pcr .kp-tile-pcr {
  grid-column:2; justify-self:end; white-space:nowrap; align-self:center; min-width:0; max-width:100%; font-size:clamp(30px,3vw,38px);
  font-weight:650; line-height:1.1; letter-spacing:-.025em;
}
.kite-pcr .kp-tile-side {
  min-width:0; margin:0; padding:0;
  display:flex; flex-direction:column; align-items:flex-start; justify-content:center;
  gap:4px; text-align:left;
}
.kite-pcr .kp-tile-action {
  max-width:100%; line-height:1.3; white-space:normal;
  overflow-wrap:anywhere; font-size:14px;
}
.kite-pcr .kp-tile-stamp {
  display:flex; flex-direction:column; align-items:flex-start; gap:3px;
  font-size:12px; line-height:1.35; text-align:left;
  overflow-wrap:anywhere; white-space:normal;
}
.kite-pcr .kp-tile-time,.kite-pcr .kp-tile-band { display:block; min-width:0; max-width:100%; white-space:normal; }
.kite-pcr .kp-tile-band { font-weight:450; }
.kite-pcr .kp-split-wrap { margin:0; }
.kite-pcr .kp-split-lab { display:flex; flex-wrap:wrap; gap:4px 12px; align-items:baseline; line-height:1.35; }
.kite-pcr .kp-split-lab span:last-child { margin-left:auto; text-align:right; }
.kite-pcr .kp-split { height:5px; border-radius:2px; }
.kite-pcr .kp-tile-narrative {
  display:flex; flex-direction:column; gap:6px; align-self:start;
}
.kite-pcr .kp-tile-narrative h2 {
  margin:0; max-width:100%; font-size:15px; line-height:1.4;
  overflow-wrap:anywhere;
}
.kite-pcr .kp-tile-narrative .kp-sub { line-height:1.5; overflow-wrap:anywhere; }
.kite-pcr .kp-tile .kp-read-play,.kite-pcr .kp-read .kp-read-play {
  display:flex; flex-direction:column; align-items:flex-start;
  gap:5px; margin:0; padding:10px 12px;
  border:0; border-radius:0;
  background:var(--k-surface-hover);
  min-width:0; overflow-wrap:anywhere;
}
.kite-pcr .kp-read-play .kp-play-tag { margin:0; line-height:1.35; }
.kite-pcr .kp-read-play .kp-sub { min-width:0; max-width:100%; overflow-wrap:anywhere; }
.kite-pcr .kp-conv {
  display:grid; grid-template-columns:minmax(0,.85fr) minmax(90px,1.4fr) minmax(0,.95fr);
  align-items:end; gap:12px; margin:0; min-width:0;
}
.kite-pcr .kp-conv-cell,.kite-pcr .kp-conv > div { min-width:0; }
.kite-pcr .kp-conv .lab,.kite-pcr .kp-stats .lab {
  font-size:11px; font-weight:450; line-height:1.35; color:var(--k-dim);
  overflow-wrap:anywhere;
}
.kite-pcr .kp-conv .val,.kite-pcr .kp-stats .val {
  margin-top:4px; font-size:13px; font-weight:550; line-height:1.4;
  min-width:0; overflow-wrap:anywhere; font-variant-numeric:tabular-nums;
}
.kite-pcr .kp-bar { margin-top:7px; width:100%; }
.kite-pcr .kp-stats {
  display:grid; grid-template-columns:repeat(2,minmax(0,1fr));
  gap:14px 18px; align-items:start; margin:0;
}
.kite-pcr .kp-stat { min-width:0; overflow-wrap:anywhere; }
.kite-pcr .kp-stats .val > span { display:inline; overflow-wrap:anywhere; }
.kite-pcr .kp-tile-tape { min-width:0; border:0; margin:0; }
.kite-pcr .kp-notes { grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr)); }
.kite-pcr .kp-prefs { width:min(320px,calc(100cqw - 24px)); max-width:calc(100cqw - 24px); }

/* With two or more cards, align header, print, split, explanation, play,
   conviction and metric rows across peers. No fixed heights clip longer text. */
@supports (grid-template-rows:subgrid) {
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-tile {
    display:grid; grid-row:span 7; grid-template-rows:subgrid;
    align-content:stretch; row-gap:10px;
  }
  .kite-pcr .kp-tiles.with-tape.aligned:not(.one) .kp-tile { grid-row:span 8; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-tile-top { grid-row:1; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-tile-hero { grid-row:2; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-split-wrap { grid-row:3; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-tile-narrative { grid-row:4; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-read-play { grid-row:5; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-conv { grid-row:6; }
  .kite-pcr .kp-tiles.with-tape.aligned:not(.one) .kp-tile-tape { grid-row:7; }
  .kite-pcr .kp-tiles.aligned:not(.one) .kp-stats { grid-row:7; }
  .kite-pcr .kp-tiles.with-tape.aligned:not(.one) .kp-stats { grid-row:8; }
}
/* Responsive to PCR dock width even when its viewport occupies half a large screen. */
@container (max-width:790px) {
  .kite-pcr .kp-tiles,.kite-pcr .kp-tiles.one { grid-template-columns:minmax(0,1fr); row-gap:12px; }
  .kite-pcr .kp-tiles:not(.one) .kp-tile,
  .kite-pcr .kp-tiles.with-tape:not(.one) .kp-tile {
    display:flex; flex-direction:column; gap:10px; grid-row:auto;
  }
  .kite-pcr .kp-tile { padding:12px 8px; }
  .kite-pcr .kp-tile-hero { justify-content:start; }
  .kite-pcr .kp-notes { grid-template-columns:minmax(0,1fr); }
}
@container (max-width:430px) {
  .kite-pcr .kp-head,.kite-pcr .kp-body { padding-left:8px; padding-right:8px; }
  .kite-pcr .kp-head-row { align-items:flex-start; }
  .kite-pcr .kp-tile-hero { column-gap:14px; }
  .kite-pcr .kp-tile-pcr { font-size:32px; }
  .kite-pcr .kp-conv {
    grid-template-columns:repeat(2,minmax(0,1fr));
    grid-template-areas:"bias regime" "confidence confidence";
    align-items:start; gap:10px 12px;
  }
  .kite-pcr .kp-conv-bias { grid-area:bias; }
  .kite-pcr .kp-conv-regime { grid-area:regime; }
  .kite-pcr .kp-conv-confidence { grid-area:confidence; }
  .kite-pcr .kp-stats { gap:12px; }
  .kite-pcr .kp-read-play { padding:10px; }
}
@container (max-width:300px) {
  .kite-pcr .kp-tile-hero { column-gap:7px; }
  .kite-pcr .kp-tile-pcr { font-size:26px; }
  .kite-pcr .kp-tile-side { gap:2px; }
  .kite-pcr .kp-stats { grid-template-columns:minmax(0,1fr); }
  .kite-pcr .kp-tabs { width:100%; }
}

/* Keep the PCR heading on the same compact mobile text scale as the shared
   Home / Dashboard route row, without shrinking PCR metric controls or cards. */
@media (max-width:900px) {
  .kite-pcr h1.kp-title {
    font-size:12px;font-weight:600;line-height:18px;letter-spacing:0;
  }
}
@media (max-width:700px) {
  .kite-pcr h1.kp-title {font-size:11px;}
}

`;
