"""Explicit, account-bound APEX automation policy; disabled by default.

The preview policy is not an execution authorization. No implicit account,
risk budget, cost estimate or management parameters are inherited from it.
"""
from dataclasses import dataclass, asdict
from decimal import Decimal
import os

from app.engines.apex.execution_admission import EntryLimits
from app.services.apex_execution_coordinator import ManagementPolicy


@dataclass(frozen=True)
class DispatchPolicy:
    uid: str
    account_id: str
    limits: EntryLimits
    management: ManagementPolicy
    exit_buffer_seconds: int
    max_hold_seconds: int

    def __post_init__(self):
        if not all(isinstance(v,str) and v.strip() and v==v.strip()
                   for v in (self.uid,self.account_id)):
            raise ValueError("explicit APEX owner and broker account required")
        if not isinstance(self.limits,EntryLimits) or not isinstance(self.management,ManagementPolicy):
            raise ValueError("explicit APEX risk and management policies required")
        if (type(self.exit_buffer_seconds) is not int or not 60<=self.exit_buffer_seconds<=1800
                or type(self.max_hold_seconds) is not int or not 10<=self.max_hold_seconds<=900):
            raise ValueError("bounded APEX hold and close buffer required")

    def release_config(self):
        values=asdict(self)
        values["limits"]={k:str(v) for k,v in values["limits"].items()}
        from app.engines.apex.live_adaptive import configured_policy as preview_policy
        preview=preview_policy()
        if preview is None:
            raise ValueError("APEX adaptive scanner policy unavailable")
        preview_values={k:str(v) if isinstance(v,Decimal) else v for k,v in asdict(preview).items()}
        return {"execution_contract":"apex-c5-owned-mis-v1","preview":preview_values,**values}


def configured_policy():
    if os.environ.get("STERLING_APEX_AUTOMATIC_ENTRY")!="1":
        return None
    from app.services.apex_execution_worker import configured_management
    management=configured_management()
    if management is None:
        raise ValueError("APEX entry requires explicitly configured management")
    env=os.environ
    return DispatchPolicy(
        env["STERLING_APEX_EXECUTION_OWNER"],env["STERLING_APEX_EXECUTION_ACCOUNT"],
        EntryLimits(*(Decimal(env["STERLING_APEX_"+name]) for name in (
            "STOP_RISK_RUPEES","PREMIUM_LOSS_RUPEES","EXECUTION_COST_POINTS","MAX_BOOK_SPREAD_POINTS"))),
        management,int(env["STERLING_APEX_EXIT_BUFFER_SECONDS"]),
        int(env["STERLING_APEX_MAX_HOLD_SECONDS"]))


def permitted_owner(uid):
    try:
        p=configured_policy()
        return bool(p is not None and p.uid==uid)
    except (KeyError,ValueError,ArithmeticError,TypeError):
        return False
