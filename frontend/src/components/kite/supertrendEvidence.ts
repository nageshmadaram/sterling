/**
 * What the retained SuperTrend research says, in one place (audit ST-02).
 *
 * The defaults and the Production Preset buy OTM/ATM options. The permutation study
 * (docs/kite_st_permutation_backtest.md) found that wrapper losing out of sample:
 * 0 of 60 configs were net-positive after costs. The trend signal traded delta-1
 * (futures-equivalent) was modestly positive (OOS profit factor 1.05-1.15).
 * Show this wherever a trader turns on or loads SuperTrend settings for trading.
 */
export const SUPERTREND_EVIDENCE_SHORT =
  'Research: buying options on this signal lost money out of sample (0 of 60 tested settings were profitable after costs).';

export const SUPERTREND_EVIDENCE_DETAIL =
  'The preset tightens stops and limits; it does not make the strategy profitable. It keeps buying options, '
  + 'and the retained study found 0 of 60 option-buying settings net-positive out of sample. The signal traded '
  + 'like a future did slightly better (profit factor 1.05-1.15). These are modelled results, not a promise.';
