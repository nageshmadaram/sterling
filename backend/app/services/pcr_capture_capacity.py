"""Necessary capacity checks for a bounded durable Scalp plan.

No capacity reservation, eviction, database mutation, or trading action.
Publication and physical-storage fences remain authoritative.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Capacity:
    opportunity_slots: int
    recording_slots: int
    stream_batch_slots: int
    opportunity_account_bytes: int
    opportunity_total_bytes: int
    stream_account_bytes: int
    stream_total_bytes: int


def blocker(capacity, contracts, cycles):
    """Return a stable reason for a plan that cannot fit even its row budget."""
    if (not isinstance(capacity, Capacity) or type(contracts) is not int
            or not 1 <= contracts <= 32 or type(cycles) is not int
            or not 1 <= cycles <= 32):
        raise ValueError("Invalid bounded capture capacity plan")
    if capacity.opportunity_slots < contracts * cycles:
        return "Opportunity archive has insufficient result slots for approved plan"
    if capacity.recording_slots < cycles:
        return "Recording manifest has insufficient slots for approved plan"
    if min(capacity.opportunity_account_bytes, capacity.opportunity_total_bytes) <= 0:
        return "Opportunity archive byte quota exhausted"
    if min(capacity.stream_batch_slots, capacity.stream_account_bytes,
           capacity.stream_total_bytes) <= 0:
        return "Stream archive quota exhausted"
    return None
