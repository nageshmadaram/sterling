import { expect, it } from "vitest";
import globalCss from "../globals.css?raw";
import { PCR_CSS } from "../../components/kite/pcrCss";

it("avoids the old full-screen haze while retaining focused modal backdrops", () => {
  expect(globalCss).toContain("body::before { content: none; }");
  expect(globalCss).not.toContain("animation: aurora-drift");
  expect(globalCss).not.toContain("filter: blur(10px)");
  // Modal blur is intentional and scoped to actual open dialogs, not the app canvas.
  expect(globalCss).toContain(".kite-session-overlay");
  expect(globalCss).toContain(".cdlg-overlay");
});

it("renders native clear text with actual Inter bold weights", () => {
  expect(globalCss).toContain("Inter:wght@300;400;500;600;700;800");
  expect(globalCss).toContain("-webkit-font-smoothing: auto");
  expect(globalCss).toContain("-moz-osx-font-smoothing: auto");
  expect(globalCss).not.toContain("-webkit-font-smoothing: antialiased");
  expect(globalCss).not.toContain("-moz-osx-font-smoothing: grayscale");
});

it("removes borders and shaded treatment from PCR Buy CE / explanatory readout", () => {
  expect(PCR_CSS).toContain(
    ".kp-read-play{margin-top:10px;padding:2px 0;background:transparent;border:0;border-radius:0;box-shadow:none}",
  );
  expect(PCR_CSS).not.toContain(".kp-read-play{margin-top:10px;padding:8px 10px;background:var(--k-surface-hover);border:1px");
});
