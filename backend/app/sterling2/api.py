from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from .service import service

router = APIRouter(prefix="/v2", tags=["sterling2"])


class OrderRequest(BaseModel):
    strategy_id: str
    symbol: str
    side: str
    quantity: int
    price: float | None = None
    needs_approval: bool = True


class RiskCheckRequest(BaseModel):
    strategy_id: str
    symbol: str
    quantity: int


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "sterling2", "version": "2.0.0"}


@router.get("/strategies")
def list_strategies() -> dict:
    return {"status": "success", "data": [item.model_dump() for item in service.list_strategies()]}


@router.get("/orders")
def list_orders() -> dict:
    return {"status": "success", "data": [item.model_dump() for item in service.list_orders()]}


@router.get("/positions")
def list_positions() -> dict:
    return {"status": "success", "data": [item.model_dump() for item in service.list_positions()]}


@router.post("/orders")
def place_order(payload: OrderRequest) -> dict:
    created = service.place_order(payload.model_dump())
    return {"status": "success", "data": created.model_dump()}


@router.post("/risk/check")
def risk_check(payload: RiskCheckRequest) -> dict:
    result = service.risk_check(payload.strategy_id, payload.quantity, payload.symbol)
    return {"status": "success", "data": result}


@router.get("/analytics/{strategy_id}")
def analytics(strategy_id: str) -> dict:
    snapshot = service.analytics_snapshot(strategy_id)
    return {"status": "success", "data": snapshot.model_dump()}
