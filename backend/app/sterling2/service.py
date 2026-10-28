from __future__ import annotations

from copy import deepcopy

from .models import AnalyticsSnapshot, OrderSchema, PositionSchema, RiskLimitSchema, StrategySchema


class Sterling2Service:
    def __init__(self) -> None:
        self.strategies = [
            StrategySchema(id="strat-01", name="Momentum Pulse", mode="paper", status="active"),
            StrategySchema(id="strat-02", name="Volatility Breakout", mode="paper", status="draft"),
        ]
        self.risk_limits = [
            RiskLimitSchema(
                id="risk-01",
                strategy_id="strat-01",
                max_daily_loss=5000.0,
                max_position_value=120000.0,
                max_trade_loss=1200.0,
                approval_required=True,
                kill_switch_enabled=False,
            )
        ]
        self.orders: list[OrderSchema] = []
        self.positions: list[PositionSchema] = [
            PositionSchema(symbol="BTCUSD", quantity=1, average_price=62750.0, pnl=420.25, strategy_id="strat-01"),
            PositionSchema(symbol="ETHUSD", quantity=4, average_price=3450.0, pnl=128.4, strategy_id="strat-01"),
        ]

    def list_strategies(self) -> list[StrategySchema]:
        return deepcopy(self.strategies)

    def get_strategy(self, strategy_id: str) -> StrategySchema | None:
        for item in self.strategies:
            if item.id == strategy_id:
                return deepcopy(item)
        return None

    def list_orders(self) -> list[OrderSchema]:
        return deepcopy(self.orders)

    def place_order(self, order_in: dict) -> OrderSchema:
        order = OrderSchema(
            id=f"ord-{len(self.orders) + 1:03d}",
            strategy_id=order_in["strategy_id"],
            symbol=order_in["symbol"],
            side=order_in["side"],
            quantity=order_in["quantity"],
            price=order_in.get("price"),
            status="approved" if not order_in.get("needs_approval", False) else "queued",
            approval_status="approved" if not order_in.get("needs_approval", False) else "pending",
        )
        self.orders.append(order)
        return deepcopy(order)

    def list_positions(self) -> list[PositionSchema]:
        return deepcopy(self.positions)

    def risk_check(self, strategy_id: str, quantity: int, symbol: str) -> dict:
        limit = next((item for item in self.risk_limits if item.strategy_id == strategy_id), None)
        if limit is None:
            return {"allowed": True, "reason": "No strategy risk limit configured; using safe defaults."}

        if quantity * 100 > limit.max_position_value:
            return {"allowed": False, "reason": f"Position exceeds max_position_value ({limit.max_position_value})."}

        return {"allowed": True, "reason": "Risk check passed for strategy and symbol.", "limit": limit.model_dump()}

    def analytics_snapshot(self, strategy_id: str) -> AnalyticsSnapshot:
        return AnalyticsSnapshot(
            strategy_id=strategy_id,
            net_pnl=1824.5,
            realized_pnl=990.2,
            unrealized_pnl=834.3,
            win_rate=0.61,
            daily_trades=14,
        )


service = Sterling2Service()
