"""Provider-bar to research signal pipeline for structural playbooks.

Connects incrementally known bars, frozen pattern geometry, existing source
gates and the existing scanner. Does not automatically certify discretionary
facts or publish user-facing entries. All context must be produced by a
trusted server-side adapter for the same symbol and decision timestamp.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json

from . import Play,Regime,Fact,_aware
from .evidence import measured,stock_candidate
from .provider_history import HistoryBuffer
from .structure import GeometryPolicy,breakout
from .scanner import Scanner,Spot,Result
from .option_reference import ContractQuote,Policy


@dataclass(frozen=True)
class Context:
    underlying:str
    as_of:datetime
    regime:Regime
    facts:dict[str,Fact]
    numeric:dict
    revision:str


def consider_stock_structure(buffer:HistoryBuffer,scanner:Scanner,context:Context,
                             play:Play,geometry:GeometryPolicy,base_bars:int,
                             spot:Spot,quotes:tuple[ContractQuote,...],
                             option_policy:Policy,now:datetime)->Result:
    """Run source-qualified VCP/burst/swing research admission end to end.

    Only these structural paths are connected here. ORB, flag, earnings and
    index playbooks have distinct evidence adapters, not automatic aliases.
    Geometry remains experimental; source gate evidence must be supplied.
    """
    def reject(reason):
        return Result(None,False,(reason,))
    if (buffer.binding.asset!="STOCK" or play not in (Play.MID_VCP,Play.BURST,Play.SWING)
            or context.underlying!=buffer.binding.symbol
            or spot.token!=buffer.binding.token or spot.underlying!=context.underlying
            or not _aware(now) or not _aware(context.as_of) or context.as_of>now
            or not isinstance(context.revision,str) or not context.revision.strip()):
        return reject("STRUCTURE_CONTEXT_MISMATCH")
    window=buffer.latest_trigger_window(base_bars)
    if window is None:
        return reject("PREVIOUSLY_KNOWN_BASE_UNAVAILABLE")
    pre,trigger=window
    if trigger.known_at>context.as_of:
        return reject("CONTEXT_PRECEDES_TRIGGER")
    pattern=breakout(pre,trigger,geometry,"UP")
    if pattern is None:
        return reject("NO_CONFIRMED_RESEARCH_BREAKOUT")
    # Identity uses immutable market-bar times, not receipt clock. Same
    # trigger evaluated under multiple playbooks or after restart cannot
    # create a new episode solely because a policy or arrival changed.
    anchor=sha256(json.dumps([
        "vector-structure-market-v1",buffer.binding.token,
        int(trigger.bar.start.timestamp()),"UP"
    ],separators=(",",":")).encode()).hexdigest()
    ev=measured(context.underlying,"STOCK",play,pattern,anchor)
    if ev is None:
        return reject("PATTERN_MEASUREMENT_UNAVAILABLE")
    c=stock_candidate(ev,context.regime,context.as_of,context.facts,**context.numeric)
    if c is None:
        return reject("SOURCE_EVIDENCE_UNAVAILABLE")
    return scanner.consider(c,spot,quotes,option_policy,episode=anchor,
                            trigger_at=pattern.known_at,now=now)
