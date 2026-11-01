"""Read-only product-surface inventory for an incremental OpenAlgo-style upgrade.

This is documentation/data, not a route dispatcher, broker adapter, feature
flag, risk authority, or claim that planned routes exist.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal


SurfaceState = Literal["existing_partial", "planned"]
SurfaceKind = Literal["api", "ui"]


@dataclass(frozen=True)
class PlatformSurface:
    key: str
    path: str
    label: str
    kind: SurfaceKind
    state: SurfaceState
    detail: str


SURFACES: tuple[PlatformSurface, ...] = (
    PlatformSurface(
        "broker_api", "/api/v1/", "Broker and market API", "api",
        "existing_partial",
        "Sterling exposes versioned APIs; a unified broker contract is not yet certified.",
    ),
    PlatformSurface(
        "python", "/python", "Python strategy host", "ui", "planned",
        "No hosted script execution is enabled by this catalog.",
    ),
    PlatformSurface(
        "flow", "/flow", "Flow builder", "ui", "planned",
        "No graph execution or order action is enabled by this catalog.",
    ),
    PlatformSurface(
        "strategy", "/strategy", "Strategy and RMS", "ui", "planned",
        "Existing strategy/risk services are not exposed through this new route.",
    ),
    PlatformSurface(
        "tools", "/tools", "Options and portfolio tools", "ui", "planned",
        "Existing Kite tools remain in their current workspace; a shared registry is pending.",
    ),
    PlatformSurface(
        "trading", "/trading", "Charting terminal", "ui", "planned",
        "Existing Kite charting remains in its current workspace.",
    ),
    PlatformSurface(
        "scalping", "/scalping", "Scalping terminal", "ui", "planned",
        "No new order-entry surface or keyboard execution has been enabled.",
    ),
)


def surface_snapshot() -> list[dict]:
    """Return detached plain data; no dynamic capability evaluation or writes."""
    return [asdict(surface) for surface in SURFACES]
