# Top-Down Nifty 30-Min Relative Strength Sector-to-Stock Intraday Strategy

> [!NOTE]
> **Strategy Classification:** Systematic Multi-Stage Intraday Trend & Relative-Strength Continuation Strategy (NSE Equity / F&O Cash & Derivatives).  
> **Primary Edge:** Aligns broader market direction (`NIFTY 50` 30-min close) $\rightarrow$ strongest/weakest sector rotation (`Top 3 of 6 Sector Indices`) $\rightarrow$ leading/lagging sector stocks $\rightarrow$ multi-timeframe structural levels (`30m` & `15m`) $\rightarrow$ **LTP-proximity signal consolidation** to take only the cleanest, best-timed entry and eliminate overtrading.

---

## 1. Executive Summary & Core Thesis

Most intraday traders lose money from three avoidable structural mistakes:
1. **Trading against the market tide** (buying weak stocks on a bearish Nifty day, or shorting strong sectors on a bullish Nifty day).
2. **Overtrading & signal dilution** (entering 5–8 correlated stocks simultaneously, multiplying brokerage/slippage and correlated drawdown).
3. **Bad entry timing** — either **entering early** before structure confirms (getting stopped out in opening chop) or **chasing late** after a stock has already run most of the distance toward resistance/support (poor remaining Risk:Reward).

This strategy eliminates all three failure modes through a strict **6-stage top-down funnel**:

1. **Market Anchor (09:15–09:45 IST):** Wait for the first **30-minute Nifty 50 candle** to close to establish genuine institutional bias (Bullish, Bearish, or Indecisive/Stand-Aside).
2. **Sector Relative Strength Sort:** Compare **6 core NSE sectoral indices** (`BankNifty`, `IT`, `Pharma`, `Auto`, `Finance`, `Realty`) against `Nifty 50` and rank them by Relative Strength (`RS`).
3. **Top 3 Sector Selection:** Isolate only the **Top 3 outperforming** indices (if Nifty is strong) or **Top 3 underperforming** indices (if Nifty is weak).
4. **Constituent Leader/Laggard Extraction:** Pick the **Top Gainers** (Bullish) or **Top Losers** (Bearish) from each of the 3 chosen indices.
5. **Dual-Timeframe Chart Mapping (`30m` + `15m`):** Extract structural **Support & Resistance (S/R)** zones on both 30-minute and 15-minute charts to define objective **Entry (`E`)**, **Stop Loss (`SL`)**, and **Exits (`T1`, `T2`)**.
6. **Signal Consolidation & LTP Proximity Selection:** Consolidate all shortlisted stock setups into one ranked execution table, filter out **Early (unconfirmed)** and **Late (extended)** entries, and select the **single best stock whose LTP is nearest to its optimal Entry trigger** (subject to minimum Risk:Reward).

---

## 2. System Pipeline & Session Timeline

### 2.1 End-to-End Decision Funnel

```mermaid
flowchart TD
    A["09:15 IST Market Open<br/>Wait for 09:45 IST 30-Min Close"] --> B{"Nifty 50 30m Close<br/>Directional Check"}
    B -- "Indecisive / Doji / Inside Chop" --> B1["HOLD / WAIT<br/>Re-evaluate at next 30m bar<br/>(10:15 / 10:45) or Stand Aside"]
    B -- "Strong Bullish Close<br/>(CLV >= 0.60, Close > Open & PrevClose)" --> C1["BULLISH REGIME<br/>Look for Longs"]
    B -- "Strong Bearish Close<br/>(CLV <= 0.40, Close < Open & PrevClose)" --> C2["BEARISH REGIME<br/>Look for Shorts"]

    C1 --> D["Rank 6 Sector Indices vs Nifty 50<br/>(BankNifty, IT, Pharma, Auto, Finance, Realty)"]
    C2 --> D

    D --> E["Pick Top 3 Qualifying Sectors<br/>(Strongest RS > 0 for Longs | Weakest RS < 0 for Shorts)"]
    E --> F["Pick Top 2–3 Gainers (Longs) or Losers (Shorts)<br/>from each of the Top 3 Sectors (Max 6–9 Stocks)"]
    F --> G["Analyze 30m (Macro S/R) & 15m (Execution S/R)<br/>Define Entry (E), Stop Loss (SL), Target 1 (T1), Target 2 (T2)"]
    G --> H["Consolidate All Stock Signals into Unified Board<br/>Evaluate Signed LTP Proximity & Remaining R:R"]

    H --> I{"Entry Timing Gate"}
    I -- "LTP Not Yet at Trigger" --> J1["WAIT / ARMED<br/>Avoid Early Entry"]
    I -- "LTP Chased Past Band or R:R < 1.5" --> J2["REJECT / SKIP<br/>Avoid Late Entry"]
    I -- "LTP Inside Optimal Trigger Band & R:R >= 1.5" --> K["RANK CANDIDATES<br/>Select Stock with LTP Nearest Entry (Rank #1)"]
    K --> L["Execute Single Best Trade (or Max 2 Uncorrelated)<br/>Book 50% @ T1, Trail 50% @ T2, EOD Exit 15:15"]
```

### 2.2 Intraday Clock & Execution Sequence

```mermaid
sequenceDiagram
    participant M as Market (NSE Spot/Futures)
    participant N as Nifty 30m Anchor
    participant S as 6-Sector RS Scanner
    participant C as 30m / 15m Chart Engine
    participant G as Consolidation & LTP Gate

    Note over M,G: 09:00–09:15 IST — Pre-Open Settlement & Watchlist Prep (NO TRADES)
    M->>N: 09:15–09:45 IST First 30-Min Bar Forms
    Note over N: Strict Wait Until 09:45:00 Close
    N->>S: 09:45 Close Confirmed (Bullish or Bearish Bias)
    S->>S: Compute RS vs Nifty for BankNifty, IT, Pharma, Auto, Finance, Realty
    S->>C: Pass Top 3 Sectors -> Top Gainers/Losers (6–9 Stocks)
    C->>C: Map 30m Major S/R + 15m Swing S/R -> Define E, SL, T1, T2
    loop Every 15m Candle Close / Live Tick (09:45–14:30 IST)
        C->>G: Stream Stock Levels + Live LTP
        G->>G: Filter Early (< E) & Late (> Chase Band / Low R:R)
        G-->>M: Trigger Only #1 Candidate Nearest to Entry
    end
    Note over M,G: 14:30 IST New Entry Cutoff | 15:10–15:15 IST Mandatory Intraday Square-Off
```

---

## 3. Stage 1 — Nifty 50 30-Minute Trend Analysis (09:15–09:45 IST)

### 3.1 Why Wait for the 30-Minute Close?
The opening 15–30 minutes absorb overnight SGX/GIFT Nifty adjustments, institutional basket orders, and retail stop-hunting. Acting before `09:45 IST` exposes trades to sharp mean-reversion reversals. Waiting for the `09:45 IST` candle close establishes an **Opening Range (`ORH_30` / `ORL_30`)** and reveals who won the opening auction.

### 3.2 Objective Bias Rules at `09:45 IST`
Let the first 30-minute bar of `NIFTY 50` have `(O_30, H_30, L_30, C_30)` and previous session close `PrevClose`. Define:

$$\text{Range}_{30} = H_{30} - L_{30}$$

$$\text{BodyRatio}_{30} = \frac{|C_{30} - O_{30}|}{H_{30} - L_{30}}$$

$$\text{CLV}_{30} = \frac{C_{30} - L_{30}}{H_{30} - L_{30}} \quad (\text{Close Location Value} \in [0, 1])$$

| Market Regime | Required Conditions at 09:45 IST Close | Action Permitted |
| :--- | :--- | :--- |
| **Bullish Strength** | 1. `C_30 > O_30` (green 30m body) **AND** `C_30 > PrevClose` *(or strong gap-down absorption closing > `O_30` with `CLV_30 >= 0.70`)*<br/>2. `CLV_30 >= 0.60` (closed in top 40% of 30m range)<br/>3. `BodyRatio_30 >= 0.45` (decisive body, not a doji)<br/>4. `C_30 >= EMA(20)` on 15m/30m chart | **Long-Only Bias** (rank strongest sectors & top gainers) |
| **Bearish Weakness** | 1. `C_30 < O_30` (red 30m body) **AND** `C_30 < PrevClose` *(or gap-up failure closing < `O_30` with `CLV_30 <= 0.30`)*<br/>2. `CLV_30 <= 0.40` (closed in bottom 40% of 30m range)<br/>3. `BodyRatio_30 >= 0.45`<br/>4. `C_30 <= EMA(20)` on 15m/30m chart | **Short-Only Bias** (rank weakest sectors & top losers) |
| **Neutral / Choppy** | `BodyRatio_30 < 0.35` **OR** `0.40 < CLV_30 < 0.60` **OR** huge opposing wicks trapping price inside prior day's middle 50% range | **Stand Aside / Wait** until a subsequent 30m candle closes decisively outside `[L_30, H_30]` |

> [!WARNING]
> **Index Spot Volume Caveat:** NSE index spot feeds (including `NIFTY 50` and sectoral indices) report **zero volume** in standard broker APIs like Kite. Never use spot-index VWAP on `NIFTY 50` (zero-weight VWAP collapses onto typical price). If VWAP confirmation is desired for Nifty itself, read it from **Nifty Current-Month Futures**; otherwise rely strictly on price action, `CLV_30`, and EMAs on Spot.

---

## 4. Stage 2 — Sectoral Index Relative Strength Ranking & Top 3 Selection

### 4.1 Core Sectoral Benchmark Universe
Compare the following **6 NSE Sectoral Indices** against `NSE:NIFTY 50`:

| Strategy Label | Canonical NSE / Kite Symbol | Sector Theme | Key Heavyweights (Examples) |
| :--- | :--- | :--- | :--- |
| **BankNifty** | `NSE:NIFTY BANK` | Banking (Private + PSU) | HDFCBANK, ICICIBANK, SBIN, KOTAKBANK, AXISBANK |
| **IT Index** | `NSE:NIFTY IT` | Information Technology | TCS, INFY, HCLTECH, WIPRO, TECHM, LTIM |
| **Pharma** | `NSE:NIFTY PHARMA` | Pharmaceuticals & Healthcare | SUNPHARMA, CIPLA, DRREDDY, DIVISLAB, LUPIN |
| **Auto** | `NSE:NIFTY AUTO` | Automobiles & Ancillaries | M&M, MARUTI, TATAMOTORS, BAJAJ-AUTO, EICHERMOT |
| **Finance** | `NSE:NIFTY FIN SERVICE` | Financials & NBFCs | HDFCBANK, ICICIBANK, BAJFINANCE, BAJAJFINSV, SBILIFE |
| **Realty** | `NSE:NIFTY REALTY` | Real Estate Developers | DLF, LODHA, GODREJPROP, OBEROIRLTY, PRESTIGE |

*(Architectural Note: In automated implementations such as Sterling, index memberships and constituent stock masters should be resolved dynamically from the broker instrument catalog rather than hardcoded permanently, while preserving these 6 core sector indices as the default basket.)*

### 4.2 Measuring Relative Strength (RS) Compared to Nifty
A naive `% change from Previous Close` alone can be fooled by overnight gaps that are already fading after 09:15. To capture **true intraday institutional sponsorship**, compute three complementary metrics at `09:45 IST` (and refresh on every 15m/30m bar close):

1. **Full-Session Relative Return Spread (`RS_Prev`):**
   $$\Delta\%_{\text{prev}}(X) = \frac{P_X(t) - \text{PrevClose}_X}{\text{PrevClose}_X} \times 100$$
   $$\text{RS}_{\text{prev}}(\text{Sector}) = \Delta\%_{\text{prev}}(\text{Sector}) - \Delta\%_{\text{prev}}(\text{Nifty})$$

2. **Intraday Open-Anchored RS Spread (`RS_Open`) — catches gap-fades:**
   $$\Delta\%_{\text{open}}(X) = \frac{P_X(t) - \text{Open}_X(09:15)}{\text{Open}_X(09:15)} \times 100$$
   $$\text{RS}_{\text{open}}(\text{Sector}) = \Delta\%_{\text{open}}(\text{Sector}) - \Delta\%_{\text{open}}(\text{Nifty})$$

3. **Volatility-Normalized RS Score (`RS_Norm`, optional refinement):**
   Since `NIFTY REALTY` (~1.8% average daily range) moves more sharply than `NIFTY PHARMA` (~0.9% ADR), dividing return by each index's 14-day `ATR%` prevents high-beta sectors from automatically topping the list during mild moves:
   $$\text{RS}_{\text{composite}}(\text{Sector}) = 0.60 \times \frac{\text{RS}_{\text{prev}}}{\text{ATR\%}_{\text{Sector}}} + 0.40 \times \frac{\text{RS}_{\text{open}}}{\text{ATR\%}_{\text{Sector}}}$$

```mermaid
xychart-beta
    title "Sample Bullish Session @ 09:45 IST — Sector % Change vs Nifty (+0.52%)"
    x-axis ["AUTO", "REALTY", "IT", "BANK", "FINANCE", "PHARMA"]
    y-axis "Return vs Prev Close (%)" -0.5 --> 1.8
    bar [1.48, 1.32, 0.96, 0.65, 0.44, -0.18]
    line [0.52, 0.52, 0.52, 0.52, 0.52, 0.52]
```

### 4.3 Top 3 Sector Selection Rules
- **Bullish Regime:** Sort all 6 indices in **descending** order of $\text{RS}_{\text{prev}}$ (and verify $\text{RS}_{\text{open}} > 0$ so the sector is actively advancing post-open). Select the **Top 3 Indices** (`RS > 0` and intraday return $> \text{Nifty}$).
- **Bearish Regime:** Sort all 6 indices in **ascending** order of $\text{RS}_{\text{prev}}$ (most negative spread vs Nifty) with $\text{RS}_{\text{open}} < 0$. Select the **Top 3 Weakest Indices**.
- **Strict Qualification Floor:** Never force 3 sectors if fewer than 3 genuinely outperform/underperform Nifty in the regime direction. If only 2 sectors clear `RS > 0` (Bullish) or `RS < 0` (Bearish), use only those 2.

> [!IMPORTANT]
> **BankNifty & Finance Correlation Rule:** `NIFTY BANK` and `NIFTY FIN SERVICE` share ~60%+ weight overlap (`HDFCBANK`, `ICICIBANK`, `KOTAKBANK`, `SBIN`, `AXISBANK`). If both rank in the Top 3, **deduplicate shared stocks** in Stage 3 and never take two separate banking trades concurrently (cap financials to 1 active trade).

---

## 5. Stage 3 — Stock Selection (Top Gainers / Losers from Top 3 Sectors)

From each of the picked Top 3 sectors, filter constituent stocks using the following criteria:

1. **Direction Alignment:**
   - Bullish day: **Top 2–3 Gainers** per picked index ($\Delta\%_{\text{stock}} > \Delta\%_{\text{sector}} > \Delta\%_{\text{Nifty}}$).
   - Bearish day: **Top 2–3 Losers** per picked index ($\Delta\%_{\text{stock}} < \Delta\%_{\text{sector}} < \Delta\%_{\text{Nifty}}$).
2. **Liquidity & Tradability Guard:**
   - Prioritize F&O-enabled / high-turnover NSE constituents with tight bid-ask spreads.
   - First 30-min traded volume $\ge 1.2 \times$ 20-day average `09:15–09:45` volume (confirms real participation).
3. **Anti-Exhaustion Filter:**
   - Reject stocks that have already consumed $> 80\%$ of their 14-day Daily ATR (or $> 4.5\%$ intraday move) by `09:45 IST` unless a clean consolidation base forms; exhausted movers have poor remaining Reward-to-Risk.
4. **Deduplication:**
   - Maximum candidate pool = **3 sectors × 2–3 stocks = 6 to 9 unique stocks** before chart mapping.

---

## 6. Stage 4 — 30-Min & 15-Min Chart Analysis (S/R, Entry, SL, Exits)

### 6.1 Dual-Timeframe Responsibility Matrix

| Timeframe | Role in Strategy | Key Levels Extracted | Rules Enforced |
| :--- | :--- | :--- | :--- |
| **30-Minute Chart** | **Structural Map** (Context & Major Walls) | • `PDH` / `PDL` / `PDC` (Prior Day High/Low/Close)<br/>• `ORH_30` / `ORL_30` (09:15–09:45 High/Low)<br/>• Multi-day 30m Supply & Demand Zones (`30m R1/R2`, `30m S1/S2`) | Never buy directly into an overhead 30m Resistance (`< 1.5R` headroom); never short directly onto major 30m Support. |
| **15-Minute Chart** | **Execution Map** (Precision Trigger & SL) | • `15m Swing Highs / Lows`<br/>• Intraday pullback pivot bases<br/>• `VWAP` & `15m EMA(20)` confluence | Defines exact Entry price (`E`), structural Stop Loss (`SL`), and requires a **closed 15m confirmation candle** (or exact price break of its trigger level). |

### 6.2 Exact Entry, Stop Loss & Exit Rules

#### A. Bullish Playbook (Long Setups)
- **Setup L1 — Breakout & Hold Above 30m/15m Resistance:**
  - Identify nearest 15m/30m resistance (`R_trigger`, often `ORH_30` or pre-breakout swing high).
  - Wait for a strong 15m candle close above `R_trigger` (`BodyRatio >= 0.50`, close in top 35% of bar, volume above average) — *or* break above that breakout candle's high / successful low-volume retest of `R_trigger` as new support.
  - **Defined Entry (`E`):** `R_trigger + buffer` (or confirmation candle High + tick buffer; retest entry = upper edge of `R_trigger` support flip).
- **Setup L2 — Pullback Bounce off 15m Support / VWAP:**
  - When a leading stock opens strong at `09:45` and pulls back gently onto `15m Support / VWAP / 15m EMA(20)` above `30m S1`, wait for a bullish 15m rejection/engulfing candle.
  - **Defined Entry (`E`):** High of the 15m bullish rejection candle (`+ 0.05%` tick buffer).
- **Stop Loss (`SL`):**
  - Placed just below the nearest structural **15m Swing Low** or **15m Support Base** (`S_local - buffer`), where `buffer = max(0.10% * E, 0.20 * ATR_15m)`.
  - **Max Risk Cap:** If `(E - SL) / E > 1.5%`, reject setup or halve size—do not accept oversized candle stops.
- **Targets (`T1` & `T2`):**
  - **Target 1 (`T1`, exit 50%):** Nearest opposing 15m/30m resistance (`R_next`, e.g., `PDH` or 30m `R1`), provided `(T1 - E) / (E - SL) >= 1.5`. Once `T1` fills, trail SL on remaining 50% to **Entry (Breakeven)**.
  - **Target 2 (`T2`, exit remaining 50%):** Major 30m target (`R2` or `2.5R–3.0R` extension), or trailing stop under consecutive 15m higher-lows / `15m EMA(9)`, with mandatory intraday exit by `15:10–15:15 IST`.

#### B. Bearish Playbook (Short Setups)
- **Setup S1 — Breakdown Below 30m/15m Support:**
  - Identify nearest 15m/30m support (`S_trigger`, often `ORL_30` or intraday swing low).
  - Wait for decisive 15m candle close below `S_trigger` with expanding volume, or weak bounce retesting broken `S_trigger` from underneath.
  - **Defined Entry (`E`):** `S_trigger - buffer` (or confirmation candle Low - tick buffer).
- **Setup S2 — Rally Rejection at 15m Resistance / VWAP:**
  - Weak dead-cat bounce into `15m Resistance / VWAP / 15m EMA(20)` beneath `30m R1` printing a bearish pin bar / engulfing 15m candle.
  - **Defined Entry (`E`):** Low of the 15m bearish rejection candle (`- 0.05%` tick buffer).
- **Stop Loss (`SL`):**
  - Placed cleanly above the nearest **15m Swing High / Resistance Base** (`R_local + buffer`).
- **Targets (`T1` & `T2`):**
  - **Target 1 (`T1`, exit 50%):** Nearest 15m/30m support (`PDL` / `30m S1`), requiring `R:R >= 1.5`. Move SL to Breakeven at `T1`.
  - **Target 2 (`T2`, exit 50%):** Major 30m demand (`S2` / `2.5R–3.0R`), trailed via 15m lower-highs, hard square-off at `15:10–15:15 IST`.

---

## 7. Stage 5 — Signal Consolidation & LTP Proximity Engine (Anti-Early / Anti-Late Filter)

This stage turns a noisy list of 6–9 setups into **one disciplined trade**.

### 7.1 Why Naive `|LTP - Entry|` Fails (The Critical Signed-Distance Distinction)
Consider a Long setup where `Entry (E) = ₹1,000`, `SL = ₹985` (`Risk = ₹15`), and `T1 = ₹1,030` (`Reward = ₹30`, Nominal `R:R = 2.0`).
- If `LTP = ₹998`: `|LTP - E| = ₹2` (very close!), **but LTP is BELOW Entry** — resistance at `₹1,000` has NOT broken yet. Entering at `₹998` is an **EARLY ENTRY**.
- If `LTP = ₹1,016`: LTP broke `₹1,000` and rallied `+1.6%`. Remaining upside to `T1` is only `₹14`, while risk back to `SL (₹985)` is `₹31` (`Effective R:R = 0.45`). Entering at `₹1,016` is a **LATE / CHASE ENTRY**.
- If `LTP = ₹1,001.5`: Trigger confirmed, slippage is only `₹1.5` (`10%` of Risk), remaining `R:R = 28.5 / 16.5 = 1.73`. This is the **OPTIMAL ENTRY ZONE**.

### 7.2 Exact State Machine & Mathematical Formulas

Let direction multiplier $d = +1$ for **LONG** and $d = -1$ for **SHORT**.

1. **Nominal Risk & Reward:**
   $$\text{Risk} = d \cdot (E - \text{SL}) > 0, \qquad \text{Reward}_{T1} = d \cdot (T_1 - E) > 0$$

2. **Signed Progress Past Entry (in Price %, Risk-Multiple, and Target-Run %):**
   $$\text{Signed\_Dist\_Pct} = \frac{d \cdot (\text{LTP} - E)}{E} \times 100$$
   $$\text{Chase\_Risk\_Ratio} = \frac{d \cdot (\text{LTP} - E)}{\text{Risk}}$$
   $$\text{Target\_Consumed\_Pct} = \frac{d \cdot (\text{LTP} - E)}{\text{Reward}_{T1}} \times 100$$

3. **Live Effective Risk:Reward at Current LTP:**
   $$\text{Effective\_RR} = \frac{d \cdot (T_1 - \text{LTP})}{d \cdot (\text{LTP} - \text{SL})}$$

4. **Maximum Acceptable Chase Band (`ChaseBand`):**
   $$\text{ChaseBand} = \min\Big(0.0035 \times E,\; 0.30 \times \text{Risk},\; 0.25 \times \text{Reward}_{T1}\Big)$$

```mermaid
stateDiagram-v2
    [*] --> MAPPED: 30m + 15m S/R mapped (E, SL, T1)

    MAPPED --> INVALIDATED: d * (LTP - SL) <= 0 OR Sector/Stock RS Lost
    MAPPED --> TOO_EARLY: d * (LTP - E) < 0 & |LTP - E| > 0.35%
    MAPPED --> ARMED_WATCH: d * (LTP - E) < 0 & |LTP - E| <= 0.35%
    MAPPED --> OPTIMAL_ENTRY: Confirmed AND 0 <= d * (LTP - E) <= ChaseBand AND Eff_RR >= 1.5
    MAPPED --> TOO_LATE: d * (LTP - E) > ChaseBand OR Eff_RR < 1.5

    ARMED_WATCH --> OPTIMAL_ENTRY: Price crosses E with 15m confirmation
    ARMED_WATCH --> INVALIDATED: Fails at level & breaks SL

    TOO_LATE --> OPTIMAL_ENTRY: Pullback retests E within ChaseBand & holds SL
    TOO_LATE --> SKIPPED_EOD: Never pulls back before 14:30 cutoff

    OPTIMAL_ENTRY --> EXECUTED: Rank #1 Closest LTP to E Selected
    OPTIMAL_ENTRY --> STANDBY: Lower rank than #1 (portfolio slot cap reached)
```

### 7.3 Consolidation Ranking Rule (Choosing the Winner)
Filter the consolidated board down to rows whose state is **`OPTIMAL_ENTRY`**, then rank by composite priority:

1. **Primary Key — Smallest `Chase_Risk_Ratio`** (LTP closest to the exact defined Entry `E` on the confirmed side — minimizes slippage and maximizes remaining `Effective_RR`).
2. **Tie-Breaker 1 — Higher `Effective_RR`** (`>= 1.5` floor).
3. **Tie-Breaker 2 — Higher Composite RS** (`Sector RS + Stock RS vs Nifty`).

**Concurrency Caps:**
- **Standard Rule:** Execute **only Rank #1** (the single highest-conviction stock closest to Entry).
- **Optional Expansion:** At most **2 concurrent positions total**, and **strictly from different non-correlated sectors** (e.g., never `NIFTY BANK` + `NIFTY FIN SERVICE` simultaneously).

---

## 8. Risk Management, Sizing & Operational Safeguards

- **Fixed Fractional Capital Risk (`1R`):** Risk `0.50%–1.00%` of trading capital per trade:
  $$\text{Qty} = \left\lfloor \frac{\text{Capital} \times \text{Risk\%}}{|E - \text{SL}|} \right\rfloor$$
  *(If using Options instead of Cash/Futures, map underlying spot `SL` via contract delta / ATR and size strictly in integer lots so total premium at risk stays within budget — never round up past budget.)*
- **No Averaging Down:** Never add to a losing position or widen `SL`.
- **Daily Max Drawdown Lockout:** Stop taking new trades for the day if realized + open MTM hits `-2.0R` (2 consecutive full losses) or `14:30 IST` passes.
- **No Duplicate Re-Chasing:** If a trade hits `T1` and runs to `T2`, do not re-enter the same already-extended impulse.

---

## 9. Complete Worked Numerical Examples

### Example A — Bullish Trend Day (Long Selection)

**Session Context at `09:45 IST`:**
- `NIFTY 50`: `PrevClose = 24,500`, `O_30 = 24,540`, `H_30 = 24,645`, `L_30 = 24,530`, `C_30 = 24,628`.
  - Change = `+0.52%`, `CLV_30 = (24,628 - 24,530) / (24,645 - 24,530) = 0.85 >= 0.60`, `BodyRatio = 88 / 115 = 0.77 >= 0.45`.
  - **Verdict:** **BULLISH STRENGTH**.

**Sector Ranking vs Nifty (`+0.52%`):**
1. **NIFTY AUTO**: `+1.48%` (`RS = +0.96%`) $\rightarrow$ **Picked #1**
2. **NIFTY REALTY**: `+1.32%` (`RS = +0.80%`) $\rightarrow$ **Picked #2**
3. **NIFTY IT**: `+0.96%` (`RS = +0.44%`) $\rightarrow$ **Picked #3**
4. *NIFTY BANK*: `+0.65%` (`RS = +0.13%`) — Ranked #4 (Excluded)
5. *NIFTY FIN SERVICE*: `+0.44%` (`RS = -0.08%`) — Underperforming Nifty (Excluded)
6. *NIFTY PHARMA*: `-0.18%` (`RS = -0.70%`) — Red (Excluded)

**Consolidated Stock Signal Board (`10:00 IST`):**

| Stock | Sector | 30m/15m Key S/R | Entry (`E`) | `SL` | `T1` | Live `LTP` | Signed Dist | `Eff. R:R` | State & Decision |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **M&M** | AUTO | `30m ORH = 3,020`, `30m R1 = 3,092`, `15m S = 2,995` | `3,022` | `2,994` | `3,092` | `3,025` | **`+0.10%` (`0.11R`)** | **2.16** | **OPTIMAL — PICK #1 (EXECUTE)** |
| **DLF** | REALTY | `15m R = 842`, `30m PDH = 868`, `15m S = 830` | `842` | `829` | `868` | `845.5` | `+0.42%` (`0.27R`) | 1.36 | **TOO LATE** (`> 0.35%` & `Eff R:R < 1.5`) — Skip |
| **INFY** | IT | `30m ORH = 1,890`, `30m R1 = 1,928`, `15m S = 1,874` | `1,890` | `1,874` | `1,928` | `1,886` | `-0.21%` | — | **ARMED / TOO EARLY** — Wait for `1,890` close |
| **BAJAJ-AUTO** | AUTO | `30m PDH = 9,410`, `15m S = 9,280` | `9,340` | `9,275` | `9,465` | `9,415` | `+0.80%` (`1.15R`) | 0.36 | **TOO LATE (Chased)** — Reject |
| **TCS** | IT | `15m R = 4,125`, `30m R1 = 4,190`, `15m S = 4,092` | `4,125` | `4,090` | `4,190` | `4,132` | `+0.17%` (`0.20R`) | 1.38 | **LOW R:R** (`Eff R:R < 1.5`) — Skip |
| **GODREJPROP** | REALTY | `15m S = 2,610`, `15m R = 2,660` | `2,660` | `2,608` | `2,740` | `2,605` | Below SL | — | **INVALIDATED** — Drop |

**Outcome:** Only **M&M** enters at `₹3,025` (`SL ₹2,994`, `T1 ₹3,092`, `T2 ₹3,130`), avoiding chasing `DLF`/`BAJAJ-AUTO` and avoiding premature entry in `INFY`.

---

### Example B — Bearish Breakdown Day (Short Selection)

**Session Context at `09:45 IST`:**
- `NIFTY 50`: `PrevClose = 24,600`, `O_30 = 24,570`, `H_30 = 24,585`, `L_30 = 24,440`, `C_30 = 24,458`.
  - Change = `-0.58%`, `CLV_30 = (24,458 - 24,440) / (24,585 - 24,440) = 0.12 <= 0.40`.
  - **Verdict:** **BEARISH WEAKNESS**.
- **Top 3 Weakest Sectors:** `NIFTY BANK` (`-1.42%`), `NIFTY REALTY` (`-1.25%`), `NIFTY FIN SERVICE` (`-1.15%`, overlapping Financials noted; `NIFTY AUTO` at `-0.85%` kept as uncorrelated backup).
- **Consolidated Winner:** `ICICIBANK` breaks `15m/30m Support ₹1,260` (`SL ₹1,274`, `T1 ₹1,226`, `LTP ₹1,258.5`) — signed distance `-0.12%` (`0.11R` chase), `Eff R:R = 2.10` $\rightarrow$ **PICK #1 SHORT**.

---

## 10. Failure Modes, Edge Cases & Operator Pre-Trade Checklist

### Edge Cases & Protections
1. **Gap-and-Crap / Gap-and-Go Traps:** Always compare `RS_prev` with `RS_open`. A sector up `+1.0%` vs yesterday solely due to a gap, while printing a red `09:15–09:45` candle (`RS_open < 0`), is weak intraday and must NOT be bought.
2. **Expiry / RBI / Budget Days:** Spike volatility widens 15m/30m bars past `1.5%`. Enforce the **Max Stop Cap** (`<= 1.5%`) and skip setups with wide unmanageable stops.
3. **Choppy Range Days:** When `Nifty 09:45` candle fails `BodyRatio >= 0.45` or stays inside a narrow prior-day range, cash is a position. Wait for a clean `30m` range breakout or skip the day.
4. **Sterling Platform Integration Note:** When adapting this design into Sterling, derive sector/constituent mappings from the **broker's dynamic instrument master**, apply exchange-qualified symbols (`NSE:...`), enforce quote freshness and option depth checks if trading CE/PE surrogates, and keep `auto_execute` gated behind walk-forward validation.

### Pre-Trade Execution Checklist (10-Second Verification)
- [ ] Is the `09:45 IST` Nifty 30-min candle closed and clearly directional (`Bullish` or `Bearish`)?
- [ ] Are the Top 3 selected sectors genuinely outperforming/underperforming Nifty (`RS` aligned both vs PrevClose and Open)?
- [ ] Did I check `30m` S/R so my target `T1` has clean runway (`>= 1.5R`) before hitting a major 30m wall?
- [ ] Has the `15m` trigger candle closed/broken cleanly (not an **Early** guess)?
- [ ] Is Live `LTP` inside the `ChaseBand` with `Effective R:R >= 1.5` (not a **Late** chase)?
- [ ] Am I entering **only the #1 consolidated stock closest to Entry** with a pre-defined hard `SL`?
