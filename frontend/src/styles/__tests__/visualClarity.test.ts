import { expect, it } from "vitest";
import globalCss from "../globals.css?raw";
import terminalCss from "../terminal.css?raw";
import { PCR_CSS } from "../../components/kite/pcrCss";

it("avoids the old full-screen haze while retaining focused modal backdrops", () => {
  expect(globalCss).toContain("body::before { content: none; }");
  expect(globalCss).not.toContain("animation: aurora-drift");
  expect(globalCss).not.toContain("filter: blur(10px)");
  // Modal blur is intentional and scoped to actual open dialogs, not the app canvas.
  expect(globalCss).toContain(".kite-session-overlay");
  expect(globalCss).toContain(".cdlg-overlay");
});

it("keeps terminal surfaces opaque and never draws a second blurred layer", () => {
  expect(terminalCss).toContain(".term-root::before { content: none; }");
  expect(terminalCss).not.toContain("filter: blur(8px)");
  expect(terminalCss).not.toContain("animation: aurora-drift");
  for (const surface of [
    "#131314", "#1e1f20", "#28292c",
    "#1b1c1d", "#28292b", "#303134",
    "#ffffff", "#f0f4f9", "#e8eaed",
  ]) {
    expect(terminalCss).toContain(surface);
  }
  expect(terminalCss).not.toMatch(/--t-bg\d?:\s*rgba\(/);
});

it("renders native clear text with the device's own fonts (nothing fetched)", () => {
  expect(globalCss).not.toMatch(/fonts\.googleapis|@fontsource/);
  expect(globalCss).toContain("-webkit-font-smoothing: auto");
  expect(globalCss).toContain("-moz-osx-font-smoothing: auto");
  expect(globalCss).not.toContain("-webkit-font-smoothing: antialiased");
  expect(globalCss).not.toContain("-moz-osx-font-smoothing: grayscale");
});

it("preserves PCR Buy CE / explanatory readout shading and spacing without a border", () => {
  expect(PCR_CSS).toContain(
    ".kp-read-play{margin-top:10px;padding:8px 10px;background:var(--k-surface-hover);border:0;border-radius:0;box-shadow:none}",
  );
  expect(PCR_CSS).not.toContain(".kp-read-play{margin-top:10px;padding:8px 10px;background:var(--k-surface-hover);border:1px");
  expect(PCR_CSS).not.toContain(".kp-read-play{margin-top:10px;padding:2px 0;background:transparent");
});
