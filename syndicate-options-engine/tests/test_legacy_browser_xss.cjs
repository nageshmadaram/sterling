"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const html = fs.readFileSync(path.join(__dirname, "..", "syndicate_signal_terminal.html"), "utf8");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert.ok(match, "standalone legacy JS must be present");
const inlineScript = match[1];
const attack = "<img src=x onerror=alert('INJECTED')>";
const breakOut = "');alert('INJECTED');//";

function createSandbox() {
  const elements = new Map();
  const actions = { copied: [], orders: [], exits: [], searches: [] };
  const fixture = { results: [] };
  function el(name) {
    if (!elements.has(name)) {
      elements.set(name, {
        value: "",
        innerHTML: "",
        textContent: "",
        dataset: {},
        classList: { add() {}, remove() {}, toggle() {} },
        addEventListener(type, callback) { this[type] = callback; },
        contains() { return true; },
      });
    }
    return elements.get(name);
  }
  const sandbox = {
    window: {
      location: { protocol: "https:", hostname: "www.sterlinghq.me", origin: "https://www.sterlinghq.me" },
      addEventListener() {},
    },
    document: {
      getElementById: el,
      addEventListener(type, callback) {
        actions["document_" + type] = callback;
      },
    },
    navigator: { clipboard: { writeText(text) { actions.copied.push(text); } } },
    console: { log() {}, warn() {}, error() {} },
    fetch: async (url) => {
      actions.searches.push(String(url));
      return { ok: true, json: async () => fixture };
    },
    setTimeout() {},
    clearTimeout() {},
    setInterval() {},
    clearInterval() {},
    URLSearchParams,
    __orders: actions.orders,
    __exits: actions.exits,
  };
  const context = vm.createContext(sandbox);
  vm.runInContext(inlineScript, context, { timeout: 1000 });
  return { context, elements, el, actions, fixture, sandbox };
}

function safeMarkup(htmlOutput) {
  assert.ok(!htmlOutput.includes(attack), "raw attacker HTML must not enter innerHTML");
  assert.ok(!htmlOutput.includes("<img"), "no attacker-controlled image nodes");
  assert.ok(!htmlOutput.includes("onclick="), "generated actions must not execute inline JS");
  assert.ok(htmlOutput.includes("&lt;img"), "attacker text must be escaped");
}

test("signal cards escape backend fields and never generate broker onclick JS", () => {
  const a = createSandbox();
  a.el("segmentFilter").value = "ALL";
  a.context.sample = {
    mode: "Scalping", segment: "NFO", symbol: attack, tradingsymbol: breakOut,
    exchange: "NFO", instrument_token: 20, strike: attack, optType: "CE",
    entryLow: 10, entryHigh: 12, sl: 8, targetLow: 17, targetHigh: 20,
    lotSize: 1, ltp: 11, spotLevel: attack, note: attack, probationLeftSec: 30,
  };
  vm.runInContext("signals = [sample]; currentMode = 'ALL'; renderSignals();", a.context);
  const rendered = a.el("signalsGrid").innerHTML;
  safeMarkup(rendered);
  assert.ok(rendered.includes("data-signal-action=\"order\""));
  assert.ok(rendered.includes("data-signal-action=\"copy\""));
  a.context.executeLiveOrder = (...args) => a.actions.orders.push(args);
  a.context.copySignal = (...args) => a.actions.copied.push(args);
  function click(action) {
    const button = { dataset: { signalAction: action, signalIndex: "0" } };
    a.el("signalsGrid").click({
      target: { closest() { return button; } },
      currentTarget: a.el("signalsGrid"),
    });
  }
  click("copy");
  assert.equal(a.actions.copied.length, 1);
  assert.ok(a.actions.copied[0][0].includes(attack), "copy action retains text as text");
  click("order");
  assert.equal(a.actions.orders.length, 1);
  assert.equal(a.actions.orders[0][1], breakOut, "order payload stays in JS memory, not DOM");
});

test("position cards escape broker symbols and do not create onclick injections", () => {
  const a = createSandbox();
  a.context.position = {
    trade_id: breakOut, long_opt_symbol: attack, exchange: attack, state: attack,
    lots: 1, quantity: 1, pnl: 1, roi_pct: attack,
    entry_opt_price: 10, live_opt_ltp: 11, live_spot: 120, synthetic_spot_sl: 112,
  };
  vm.runInContext("activePositions = [position]; renderPositions();", a.context);
  const rendered = a.el("positionsGrid").innerHTML;
  safeMarkup(rendered);
  assert.ok(rendered.includes("data-position-index=\"0\""));
  a.context.squareOffPosition = (...args) => a.actions.exits.push(args);
  const button = { dataset: { positionIndex: "0" } };
  a.el("positionsGrid").click({
    target: { closest() { return button; } },
    currentTarget: a.el("positionsGrid"),
  });
  assert.equal(a.actions.exits.length, 1);
  assert.deepEqual(a.actions.exits[0], [breakOut, attack]);
});

test("search text and API result fields are escaped, with index-only actions", async () => {
  const a = createSandbox();
  a.el("symbolSearchInput").value = attack;
  a.el("searchExchange").value = "NFO";
  a.fixture.results = [{
    exchange: attack, tradingsymbol: attack, instrument_token: attack,
    instrument_type: "CE", strike: attack, expiry: attack, lot_size: attack,
    last_price: 10, bid: attack, ask: attack,
  }];
  await vm.runInContext("searchLiveSymbols()", a.context);
  const rendered = a.el("searchResultsBody").innerHTML;
  safeMarkup(rendered);
  assert.ok(rendered.includes("data-build-index=\"0\""));
  assert.ok(a.actions.searches.length === 1);
  assert.ok(a.actions.searches[0].startsWith("https://www.sterlinghq.me/api/kite/search?"));
});

test("API base URL ignores editable values and refuses untrusted HTTP origins", () => {
  const a = createSandbox();
  a.el("cfgBackendUrl").value = "https://attacker.example";
  assert.equal(vm.runInContext("getBaseUrl()", a.context), "https://www.sterlinghq.me");
  a.sandbox.window.location = {
    protocol: "http:", hostname: "attacker.example", origin: "http://attacker.example"
  };
  assert.throws(() => vm.runInContext("getBaseUrl()", a.context), /requires HTTPS/);
  a.sandbox.window.location = {
    protocol: "http:", hostname: "127.0.0.1", origin: "http://127.0.0.1:9000"
  };
  assert.equal(vm.runInContext("getBaseUrl()", a.context), "http://127.0.0.1:9000");
});

test("static controls bind through document listeners, not inline HTML handlers", () => {
  const a = createSandbox();
  assert.equal(typeof a.actions.document_click, "function");
  assert.equal(typeof a.actions.document_input, "function");
  assert.equal(typeof a.actions.document_change, "function");
  assert.equal(typeof a.actions.document_keydown, "function");
  a.context.setMode = mode => { a.actions.mode = mode; };
  const button = { dataset: { legacyAction: "set-mode", legacyMode: "Scalping" } };
  a.actions.document_click({ target: { closest() { return button; } } });
  assert.equal(a.actions.mode, "Scalping");
  button.dataset.legacyMode = "UNTRUSTED";
  a.actions.document_click({ target: { closest() { return button; } } });
  assert.equal(a.actions.mode, "Scalping", "invalid mode must be ignored");
});
