import { describe, expect, it } from "vitest";
import { buildGrid, describeFlow, formatPcr } from "./slots";

// QA M15: tape said "10:15 1.39 -> 1.37" while the table's 10:00 row read 1.40.
describe("flow tape baseline matches the table", () => {
  it("uses the prior slot's print, rounded once, as `from`", () => {
    const prev = 1.396;
    const cur = 1.374;
    const line = describeFlow("Nifty", "10:15", cur, cur - prev);
    expect(line.from).toBe(1.4);
    expect(line.to).toBe(1.37);
    expect(line.move).toBe(-0.03);
  });

  it("agrees with the grid's own prior slot", () => {
    const marks = [
      { hhmm: "10:00", pcr: 1.396, volumePcr: 1, changeOiPcr: 1, indexClose: 1 },
      { hhmm: "10:15", pcr: 1.374, volumePcr: 1, changeOiPcr: 1, indexClose: 1 },
    ];
    const grid = buildGrid(marks, null, null, "oi");
    const s0 = grid.find((s) => s.hhmm === "10:00")!;
    const s1 = grid.find((s) => s.hhmm === "10:15")!;
    const line = describeFlow("Nifty", s1.hhmm, s1.pcr, s1.delta!);
    expect(line.from!.toFixed(2)).toBe(formatPcr(s0.pcr!));
  });
});
