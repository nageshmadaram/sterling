import { expect, it } from "vitest";
import terminalCss from "../terminal.css?raw";
import globalCss from "../globals.css?raw";
import { THEME_TOKENS } from "../theme";

const kite = terminalCss.match(
  /\.term-root:not\(\.sterling-tv-mode\):not\(\.sterling-radio-mode\)\s*\{([^}]+)\}/,
)?.[1] ?? "";

it("uses canonical orange, Kite blue and trading green for trading workspace only", () => {
  expect(kite).not.toBe("");
  expect(kite).toContain("--t-orange: var(--k-kite-orange);");
  expect(kite).toContain("--t-blue: var(--k-blue-kite);");
  expect(kite).toContain("--t-green: var(--k-green);");
  expect(kite).toContain("--brand: var(--k-brand);");
  expect(kite).toContain("--brand-1: var(--k-kite-orange);");
  expect(kite).toContain("--brand-2: var(--k-blue-kite);");
  expect(kite).toContain("--brand-3: var(--k-green);");
  // The generic blue/purple/pink tokens are no longer used by Kite branding.
  expect(kite).not.toContain("--brand-2: #9168C0");
  expect(kite).not.toContain("--brand-3: #D96570");
});

it("retains exact original token colors across Light and Dark", () => {
  const token = (name: string) => THEME_TOKENS.find(entry => entry[0] === name);
  expect(token("kite-orange")).toEqual(["kite-orange", "#ff5722", "#ff5722"]);
  expect(token("blue-kite")).toEqual(["blue-kite", "#387ed1", "#5b9ee8"]);
  expect(token("green")).toEqual(["green", "#277d38", "#4ec96a"]);
});

it("keeps clean solid backgrounds without changing TV or Radio palettes", () => {
  for (const rule of ["--t-bg: var(--k-bg);", "--t-bg2: var(--k-surface);",
    "--t-bg3: var(--k-surface-hover);", "--t-text: var(--k-text);"]) {
    expect(kite).toContain(rule);
  }
  expect(terminalCss).toContain(".term-root::before { content: none; }");
  expect(globalCss).toContain("body::before { content: none; }");
  expect(kite).not.toContain("blur(");
  expect(kite).not.toContain("opacity:");
  // A mode-specific selector prevents accidental recoloring of Spectrum media.
  expect(terminalCss).toContain(":not(.sterling-tv-mode):not(.sterling-radio-mode)");
});
