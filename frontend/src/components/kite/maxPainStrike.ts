type StrikeRow = { strike: number; ce: { oi: number }; pe: { oi: number } };

export function maxPainStrike(rows: readonly StrikeRow[]): string {
  if (!rows.length) return '–';
  let min = Infinity, max = -Infinity, calls = 0, puts = 0;
  let integers = true, sorted = true, previous = -Infinity;
  for (const {strike, ce, pe} of rows) {
    min = Math.min(min, strike);
    max = Math.max(max, strike);
    calls += ce.oi;
    puts += pe.oi;
    integers &&= Number.isSafeInteger(strike) && Number.isSafeInteger(ce.oi) &&
      Number.isSafeInteger(pe.oi) && ce.oi >= 0 && pe.oi >= 0;
    sorted &&= strike >= previous;
    previous = strike;
  }

  // Between strikes, payout slope is the cumulative call + put weight
  // crossed so far, minus total puts. A zero slope spans a tied interval.
  const weight = calls + puts;
  if (integers && Number.isSafeInteger(weight) && Number.isSafeInteger((max - min) * weight)) {
    const ordered = sorted ? rows : [...rows].sort((a, b) => a.strike - b.strike);
    let cumulative = 0, lower = min, upper = max;
    for (const row of ordered) {
      if (cumulative < puts) lower = row.strike;
      cumulative += row.ce.oi + row.pe.oi;
      if (cumulative > puts) {
        upper = row.strike;
        break;
      }
    }
    // Original input order decides ties, including an entirely empty book.
    return String(rows.find(row => row.strike >= lower && row.strike <= upper)!.strike);
  }

  // Fractional quotes and out-of-range inputs retain the original arithmetic
  // and comparison order, including floating-point ties.
  let best = Infinity, result = '–';
  for (const candidate of rows) {
    let loss = 0;
    for (const row of rows) {
      loss += row.ce.oi * Math.max(0, candidate.strike - row.strike);
      loss += row.pe.oi * Math.max(0, row.strike - candidate.strike);
    }
    if (loss < best) {
      best = loss;
      result = String(candidate.strike);
    }
  }
  return result;
}
