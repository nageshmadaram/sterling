import { describe, expect, it } from "vitest";
import { PCR_CSS } from "./pcrCss";

describe("PCR Read card signal styling", () => {
  it("preserves the background and spacing while removing the border", () => {
    const rule = PCR_CSS.match(/\.kite-pcr \.kp-read-play\{([^}]*)\}/)?.[1];
    expect(rule).toBeDefined();

    const declarations = Object.fromEntries(
      (rule ?? "")
        .split(";")
        .map((declaration) => declaration.trim())
        .filter(Boolean)
        .map((declaration) => {
          const delimiter = declaration.indexOf(":");
          return [
            declaration.slice(0, delimiter).trim(),
            declaration.slice(delimiter + 1).trim(),
          ];
        }),
    );

    expect(declarations.background).toBe("var(--k-surface-hover)");
    expect(declarations.padding).toBe("8px 10px");
    expect(declarations.border).toBe("0");
    expect(declarations["box-shadow"]).toBe("none");
  });
});
