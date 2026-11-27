"""Frozen forward PAPER admission; descriptive target probabilities only."""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


@dataclass(frozen=True)
class PaperGate:
    plan_digest: str
    source_fingerprint: str
    last_evidence_day: date
    expires: date
    floor: Decimal
    minimum_known: int
    ce_probability: Decimal
    pe_probability: Decimal
    ce_known: int
    pe_known: int
    source_evidence_digest: str

    def __post_init__(self):
        if not self.plan_digest.startswith("apex-validation-v1:") or not self.source_fingerprint.startswith("apex-experiment-v1:"):
            raise ValueError("invalid model provenance")
        if (not isinstance(self.source_evidence_digest,str)
                or len(self.source_evidence_digest)!=64
                or any(c not in "0123456789abcdef" for c in self.source_evidence_digest)):
            raise ValueError("invalid source evidence digest")
        if (type(self.last_evidence_day) is not date or type(self.expires) is not date
                or not 1 <= (self.expires-self.last_evidence_day).days <= 30):
            raise ValueError("invalid paper model expiry")
        for v in (self.floor,self.ce_probability,self.pe_probability):
            if not isinstance(v,Decimal) or not v.is_finite() or not 0<v<1:
                raise ValueError("invalid descriptive probability")
        if type(self.minimum_known) is not int or self.minimum_known<1:
            raise ValueError("invalid minimum support")
        if any(type(n) is not int or n<0 for n in (self.ce_known,self.pe_known)):
            raise ValueError("invalid side support")

    def valid_on(self,day):
        return type(day) is date and self.last_evidence_day<day<=self.expires

    def decision(self,side,day):
        if not self.valid_on(day):
            return "MODEL_EXPIRED_OR_NOT_FORWARD"
        if side=="CE":
            probability,known = self.ce_probability,self.ce_known
        elif side=="PE":
            probability,known = self.pe_probability,self.pe_known
        else:
            return "MODEL_UNKNOWN_SIDE"
        if known<self.minimum_known:
            return "MODEL_INSUFFICIENT_SIDE_SUPPORT"
        if probability<self.floor:
            return "MODEL_BELOW_THRESHOLD"
        return None

    def report(self):
        return {"plan_digest":self.plan_digest,"source_fingerprint":self.source_fingerprint,
                "source_evidence_digest":self.source_evidence_digest,
                "last_evidence_day":self.last_evidence_day.isoformat(),"expires":self.expires.isoformat(),
                "floor":str(self.floor),"minimum_known":self.minimum_known,
                "side_probability":{"CE":str(self.ce_probability),"PE":str(self.pe_probability)},
                "side_known":{"CE":self.ce_known,"PE":self.pe_known},
                "calibrated":False,"live_eligible":False}
