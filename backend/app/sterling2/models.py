from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class StrategySchema(BaseModel):
    id: str
    name: str
    mode: Literal["paper", "live"] = "paper"
    status: Literal["draft", "active", "paused", "archived"] = "draft"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RiskLimitSchema(BaseModel):
    id: str
    strategy_id: str
    max_daily_loss: float
    max_position_value: float
    max_trade_loss: float
    approval_required: bool = True
    kill_switch_enabled: bool = False


class OrderSchema(BaseModel):
    id: str
    strategy_id: str
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int
    status: Literal["created", "approved", "queued", "filled", "rejected"] = "created"
    price: float | None = None
    approval_status: Literal["pending", "approved", "rejected"] = "pending"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PositionSchema(BaseModel):
    symbol: str
    quantity: int
    average_price: float
    pnl: float = 0.0
    strategy_id: str | None = None


class AnalyticsSnapshot(BaseModel):
    strategy_id: str
    net_pnl: float
    realized_pnl: float
    unrealized_pnl: float
    win_rate: float
    daily_trades: int
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
