import { beforeEach, describe, expect, it } from "vitest";
import { DEFAULT_PREFS, PREF_KEY, loadPrefs, normalizeIndices, savePrefs } from "./pcrWidgets";

describe("PCR desk prefs", () => {
  beforeEach(() => localStorage.clear());

  it("round-trips a subset of indices", () => {
    savePrefs({ ...DEFAULT_PREFS, indices: ["NIFTY", "SENSEX"] });
    expect(loadPrefs().indices).toEqual(["NIFTY", "SENSEX"]);
  });

  it("defaults the entire time-table area to visible for older saved settings", () => {
    expect(DEFAULT_PREFS.showTimeTables).toBe(true);
    const { showTimeTables: _drop, ...oldSettings } = DEFAULT_PREFS;
    localStorage.setItem(PREF_KEY, JSON.stringify(oldSettings));
    expect(loadPrefs().showTimeTables).toBe(true);
  });

  it("round-trips a hidden table area without changing layout or selected indices", () => {
    const chosen = {
      ...DEFAULT_PREFS,
      showTimeTables: false,
      timeTableMode: "mixed" as const,
      mergeLimit: 4,
      indices: ["NIFTY", "SENSEX"] as const,
    };
    savePrefs({ ...chosen, indices: [...chosen.indices] });
    const loaded = loadPrefs();
    expect(loaded.showTimeTables).toBe(false);
    expect(loaded.timeTableMode).toBe("mixed");
    expect(loaded.mergeLimit).toBe(4);
    expect(loaded.indices).toEqual(["NIFTY", "SENSEX"]);
    expect(loaded.sections.heat).toBe(true);
    expect(loaded.sections.tape).toBe(true);
  });

  it("keeps an empty index list instead of resetting to all", () => {
    savePrefs({ ...DEFAULT_PREFS, indices: [] });
    expect(loadPrefs().indices).toEqual([]);
  });

  it("defaults to every index when the field was never saved", () => {
    const { indices: _drop, ...legacy } = DEFAULT_PREFS;
    localStorage.setItem(PREF_KEY, JSON.stringify(legacy));
    expect(loadPrefs().indices).toEqual(DEFAULT_PREFS.indices);
  });

  it("drops unknown ids and keeps order of the desk", () => {
    expect(normalizeIndices(["SENSEX", "NOPE", "NIFTY"])).toEqual(["NIFTY", "SENSEX"]);
  });

  it("defaults tile.tape to false so there is only one flow tape on the desk", () => {
    expect(DEFAULT_PREFS.tile.tape).toBe(false);
    expect(loadPrefs().tile.tape).toBe(false);
  });

  it("migrates v1 prefs with tile.tape set to false", () => {
    localStorage.setItem("sterling.pcr.desk.v1", JSON.stringify({
      layout: "tiles",
      tile: { tape: true, print: true },
    }));
    const loaded = loadPrefs();
    expect(loaded.tile.tape).toBe(false);
    expect(loaded.tile.print).toBe(true);
  });
});
