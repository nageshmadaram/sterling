"""Research-only evidence composition with explicit source-rule provenance.

Measurements are distinct from policy approval. This adapter intentionally
does not set discretionary/context facts automatically. Missing gates remain
unknown and the existing qualification engine must reject them.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from . import Fact,Play,Regime,Candidate,_aware,_positive
from .structure import Break
from .playbook_patterns import Flag,Fade


@dataclass(frozen=True)
class Evidence:
    underlying:str
    asset:str
    setup:Play
    observed_at:datetime
    trigger:float
    invalidation:float
    direction:str
    pattern_revision:str
    measurements:tuple[str,...]
    episode:str
    research_only:bool=True


def episode_key(underlying:str,direction:str,trigger_at:datetime,anchor:str) -> str:
    """Stable across playbook aliases and retries, not generated from wall clock.

    anchor identifies the same frozen price structure (server-side provenance).
    A re-entry needs a new causal structure anchor, never a random identifier.
    """
    if (not isinstance(underlying,str) or not underlying.strip()
            or direction not in ("UP","DOWN") or not _aware(trigger_at)
            or not isinstance(anchor,str) or not anchor.strip()):
        raise ValueError("invalid episode identity")
    body=["vector-episode-v1",underlying,direction,
          int(trigger_at.timestamp()*1000),anchor]
    return sha256(json.dumps(body,separators=(",",":")).encode()).hexdigest()


def measured(underlying:str,asset:str,setup:Play,pattern:Break|Flag|Fade,anchor:str):
    if asset not in ("STOCK","INDEX") or not isinstance(setup,Play):
        return None
    if isinstance(pattern,Break):
        if setup not in (Play.MID_VCP,Play.BURST,Play.SWING):
            return None
        direction=pattern.direction
        trigger=pattern.trigger
        stop=pattern.invalidation
        revision=pattern.base.revision
        features=("base_geometry","fresh_expansion","structural_invalidation")
    elif isinstance(pattern,Flag):
        if setup is not Play.FOLLOW_FLAG or asset!="STOCK":
            return None
        direction="UP"
        trigger=pattern.pivot
        stop=pattern.invalidation
        revision=pattern.revision
        features=("prompt_flag","ema_proximity","flag_break")
    elif isinstance(pattern,Fade):
        if setup is not Play.FADE or asset!="STOCK":
            return None
        direction="DOWN"
        trigger=pattern.trigger
        stop=pattern.invalidation
        revision=pattern.revision
        features=("earnings_reaction_sequence","resistance_proximity","bearish_structure")
    else:
        return None
    if (not _aware(pattern.known_at) or not _positive(trigger) or not _positive(stop)
            or direction not in ("UP","DOWN")
            or (direction=="UP" and stop>=trigger) or (direction=="DOWN" and stop<=trigger)
            or not isinstance(revision,str) or not revision.strip()):
        return None
    return Evidence(underlying,asset,setup,pattern.known_at,trigger,stop,direction,
                    revision,features,episode_key(underlying,direction,pattern.known_at,anchor))


def stock_candidate(e:Evidence,regime:Regime,as_of:datetime,
                    reviewed_facts:dict[str,Fact],**numeric):
    """Trusted adapter only; not an external or user-editable facts endpoint.

    The detector measurement names are deliberately NOT copied into facts.
    Policy review must explicitly certify facts against source semantics.
    """
    if (e.asset!="STOCK" or not _aware(as_of) or not _aware(e.observed_at)
            or e.observed_at>as_of or (e.setup is Play.FADE)!=(e.direction=="DOWN")):
        return None
    allowed={"gain_pct","rvol20","rvol30","base_minutes","opening_range_minutes",
             "flag_minutes","weekly_bases_reviewed"}
    if set(numeric)-allowed:
        raise ValueError("unsupported numeric evidence")
    return Candidate(e.underlying,e.asset,e.setup,as_of,regime,
                     dict(reviewed_facts),e.trigger,e.invalidation,**numeric)
