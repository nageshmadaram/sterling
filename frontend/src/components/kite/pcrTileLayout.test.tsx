import React from "react";
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import { IndexTile, type DeskRow } from "./pcrWidgets";
import { PCR_CSS } from "./pcrCss";

afterEach(cleanup);

const row: DeskRow = {
  id: "NIFTY", name: "Nifty", pcr: 1.52, action: "Buy CE",
  why: "Put writers are supporting the bounce", path: "0.87 → 1.52",
  move: 0.02, vol: "quiet", doi: "quiet", spot: 23053.1, spotChg: 0.51,
  delta: 0.02, putPct: 0.60, expiry: "2026-11-03",
  expiryLong: "Weekly · Tue, 3 Nov", maxPain: 23000, hhmm: "15:30",
  band: "extreme-positive", observationLabel: "Slot 15:30 · observed 15:30",
  putOi: 1_250_000, callOi: 820_000,
  insight: {
    headline: "Put writing on the bounce", bias: "Bullish",
    reason: "PCR climbed to 1.52 with spot higher. Dips get supported.",
    conviction: 93, regime: "Constructive", action: "Buy CE",
    play: "Writers are selling PE into the bounce. Buy CE on dips while PCR holds up.",
  },
};

describe("PCR index tile responsive structure", () => {
  it("keeps separate aligned sections for print, narrative, recommendation, conviction and metrics", () => {
    const { container } = render(<IndexTile row={row} show={() => true} />);
    const card = container.querySelector(".kp-tile");
    expect(card).toBeInTheDocument();
    const hero = card!.querySelector(".kp-tile-hero")!;
    expect(hero.firstElementChild).toHaveClass("kp-tile-side");
    expect(hero.lastElementChild).toHaveClass("kp-tile-pcr");
    expect(PCR_CSS).toContain("grid-column:2; justify-self:end");
    expect(within(hero as HTMLElement).getByText("1.52")).toBeInTheDocument();
    expect(within(hero as HTMLElement).getByText("Slot 15:30 · observed 15:30")).toBeInTheDocument();
    expect(within(hero as HTMLElement).getByText("extreme positive")).toBeInTheDocument();
    expect(card!.querySelector(".kp-tile-narrative h2")).toHaveTextContent("Put writing on the bounce");
    expect(card!.querySelector(".kp-read-play")).toHaveTextContent("Writers are selling PE");
    expect(card!.querySelector(".kp-conv-confidence")).toHaveTextContent("Conviction 93");
    expect(card!.querySelector(".kp-conv-bias")).toHaveTextContent("Bullish");
    expect(card!.querySelector(".kp-conv-regime")).toHaveTextContent("Constructive");
    expect(card!.querySelectorAll(".kp-stats .kp-stat")).toHaveLength(6);
    expect(card!.querySelector(".kp-stats")).toHaveTextContent("Weekly · Tue, 3 Nov");
    expect(card!.querySelector(".kp-stats")).toHaveTextContent("23,053.1");
  });

  it("preserves per-field preferences without rendering disabled narrative and metrics", () => {
    const { container } = render(<IndexTile row={row} show={field => field === "print" || field === "stamp"} />);
    expect(container.querySelector(".kp-tile-hero")).toBeInTheDocument();
    expect(container.querySelector(".kp-tile-narrative")).not.toBeInTheDocument();
    expect(container.querySelector(".kp-read-play")).not.toBeInTheDocument();
    expect(container.querySelector(".kp-conv")).not.toBeInTheDocument();
    expect(container.querySelectorAll(".kp-stat")).toHaveLength(0);
    expect(screen.getByText("Nifty")).toBeInTheDocument();
  });

  it("uses dock container widths, two-column subgrid and narrow-dock stacking without clipping", () => {
    expect(PCR_CSS).toContain(".kp-desk { container-type:inline-size;");
    expect(PCR_CSS).toContain("grid-template-columns:repeat(2,minmax(0,1fr))");
    expect(PCR_CSS).toContain("@supports (grid-template-rows:subgrid)");
    expect(PCR_CSS).toContain(".kp-tiles.aligned:not(.one) .kp-tile");
    expect(PCR_CSS).toContain("@container (max-width:790px)");
    expect(PCR_CSS).toContain("@container (max-width:430px)");
    expect(PCR_CSS).toContain("@container (max-width:300px)");
    expect(PCR_CSS).toContain(".kp-conv-confidence { grid-area:confidence; }");
    expect(PCR_CSS).toContain("background:var(--k-surface-hover)");
    expect(PCR_CSS).toContain("overflow-x:auto");
  });
});
