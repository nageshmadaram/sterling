from pydantic import BaseModel, Field


class Sterling2Settings(BaseModel):
    app_name: str = "Sterling 2.0"
    version: str = "2.0.0"
    environment: str = "development"
    broker_mode: str = "paper"
    risk_gate_enabled: bool = True
    approval_required: bool = True
    analytics_window_hours: int = 24
    max_orders_per_minute: int = 25


settings = Sterling2Settings()
