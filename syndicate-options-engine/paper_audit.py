import asyncio
import time
import json
import logging
from dataclasses import dataclass, asdict
from typing import Optional, Callable

logger = logging.getLogger("SyndicateAudit")

@dataclass
class TradeTelemetry:
    trade_id: str
    timestamp_ist: str
    underlying: str
    category: str
    sector: str
    direction: str
    contract: str
    dte: int
    entry_spot: float
    entry_option_px: float
    atr_15m: float
    delta: float
    spread_pct_at_entry: float
    probation_outcome: str = "PENDING"
    exit_spot: Optional[float] = None
    exit_option_px: Optional[float] = None
    shadow_max_favorable_spot_60m: Optional[float] = None
    shadow_verdict: Optional[str] = None

class PaperAuditEngine:
    def __init__(self, log_file: str = "syndicate_paper_audit.jsonl"):
        self.log_file = log_file

    def write_record(self, record: dict):
        try:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception as e:
            logger.error(f"Failed writing audit log: {e}")

    async def run_shadow_auditor(
        self,
        telemetry: TradeTelemetry,
        get_live_spot_fn: Callable[[str], float],
        window_seconds: int = 3600
    ):
        best_spot = telemetry.entry_spot
        start_t = time.time()
        sign = 1.0 if telemetry.direction == "BULL" else -1.0

        while time.time() - start_t < window_seconds:
            curr_spot = get_live_spot_fn(telemetry.underlying)
            if curr_spot > 0:
                if sign > 0 and curr_spot > best_spot:
                    best_spot = curr_spot
                elif sign < 0 and curr_spot < best_spot:
                    best_spot = curr_spot
            await asyncio.sleep(30)

        telemetry.shadow_max_favorable_spot_60m = best_spot
        missed_atr = ((best_spot - telemetry.entry_spot) * sign) / max(0.01, telemetry.atr_15m)

        if missed_atr >= 2.0:
            telemetry.shadow_verdict = f"FALSE_KILL (+{missed_atr:.2f} ATR after scratch)"
        else:
            telemetry.shadow_verdict = f"GOOD_SAVE (Max move +{missed_atr:.2f} ATR)"

        logger.info(f"[SHADOW AUDIT {telemetry.trade_id}] {telemetry.shadow_verdict}")
        self.write_record(asdict(telemetry))
