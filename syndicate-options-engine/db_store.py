import sqlite3
from typing import Dict
from syndicate_kite_engine import ActivePosition, TradeState, InstrumentCategory

class PositionStateStore:
    def __init__(self, db_path: str = "syndicate_state.db"):
        self.db_path = db_path
        self._init_schema()

    def _init_schema(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS active_positions (
                    trade_id TEXT PRIMARY KEY, underlying TEXT NOT NULL, category TEXT NOT NULL,
                    sector TEXT NOT NULL, direction TEXT NOT NULL, state TEXT NOT NULL,
                    spot_token INTEGER NOT NULL, fut_token INTEGER NOT NULL, long_opt_token INTEGER NOT NULL,
                    long_opt_symbol TEXT NOT NULL, exchange TEXT NOT NULL, dte INTEGER NOT NULL,
                    lot_size INTEGER NOT NULL, lots INTEGER NOT NULL, quantity INTEGER NOT NULL,
                    entry_spot REAL NOT NULL, entry_opt_price REAL NOT NULL, atr_15m REAL NOT NULL,
                    daily_atr REAL NOT NULL, delta REAL NOT NULL, synthetic_spot_sl REAL NOT NULL,
                    exchange_sl_order_id TEXT, bars_in_probation INTEGER DEFAULT 0,
                    short_opt_token INTEGER, short_opt_symbol TEXT, short_opt_entry_price REAL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()

    def upsert_position(self, pos: ActivePosition):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT INTO active_positions (
                    trade_id, underlying, category, sector, direction, state, spot_token, fut_token,
                    long_opt_token, long_opt_symbol, exchange, dte, lot_size, lots, quantity,
                    entry_spot, entry_opt_price, atr_15m, daily_atr, delta, synthetic_spot_sl,
                    exchange_sl_order_id, bars_in_probation, short_opt_token, short_opt_symbol, short_opt_entry_price
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(trade_id) DO UPDATE SET
                    state=excluded.state, synthetic_spot_sl=excluded.synthetic_spot_sl,
                    bars_in_probation=excluded.bars_in_probation, short_opt_token=excluded.short_opt_token,
                    short_opt_symbol=excluded.short_opt_symbol, short_opt_entry_price=excluded.short_opt_entry_price,
                    updated_at=CURRENT_TIMESTAMP
            """, (
                pos.trade_id, pos.underlying, pos.category.value, pos.sector, pos.direction, pos.state.value,
                pos.spot_token, pos.fut_token, pos.long_opt_token, pos.long_opt_symbol, pos.exchange, pos.dte,
                pos.lot_size, pos.lots, pos.quantity, pos.entry_spot, pos.entry_opt_price, pos.atr_15m,
                pos.daily_atr, pos.delta, pos.synthetic_spot_sl, pos.exchange_sl_order_id, pos.bars_in_probation,
                pos.short_opt_token, pos.short_opt_symbol, pos.short_opt_entry_price
            ))
            conn.commit()

    def load_open_positions(self) -> Dict[str, ActivePosition]:
        restored: Dict[str, ActivePosition] = {}
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            for r in conn.execute("SELECT * FROM active_positions WHERE state != 'CLOSED'").fetchall():
                restored[r["trade_id"]] = ActivePosition(
                    trade_id=r["trade_id"], underlying=r["underlying"], category=InstrumentCategory(r["category"]),
                    sector=r["sector"], direction=r["direction"], state=TradeState(r["state"]),
                    spot_token=r["spot_token"], fut_token=r["fut_token"], long_opt_token=r["long_opt_token"],
                    long_opt_symbol=r["long_opt_symbol"], exchange=r["exchange"], dte=max(0, r["dte"] - 1),
                    lot_size=r["lot_size"], lots=r["lots"], quantity=r["quantity"], entry_spot=r["entry_spot"],
                    entry_opt_price=r["entry_opt_price"], atr_15m=r["atr_15m"], daily_atr=r["daily_atr"],
                    delta=r["delta"], synthetic_spot_sl=r["synthetic_spot_sl"],
                    exchange_sl_order_id=r["exchange_sl_order_id"], bars_in_probation=r["bars_in_probation"],
                    short_opt_token=r["short_opt_token"], short_opt_symbol=r["short_opt_symbol"],
                    short_opt_entry_price=r["short_opt_entry_price"]
                )
        return restored
