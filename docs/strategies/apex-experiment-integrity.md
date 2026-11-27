# Apex experiment integrity

Apex now binds the declared research experiment ID to a versioned SHA-256
fingerprint of the configuration. New runs store the fingerprint at creation.
Reusing the same ID for incompatible rules, risk settings or discovery recipes
is rejected. Dynamic discovery may change its selected contracts and cash
tokens between sessions; manual universes are compared strictly.

Legacy records can be compared by reconstructed fingerprints, but this is
not evidence that the fingerprint was recorded before the experiment. Use a
new experiment ID for changed configurations. Equivalent numeric strings
with different representations can deliberately produce different fingerprints.
The hash does not attest software versions, market data completeness, or
pre-registration of evaluation thresholds and dates. Those remain separate
requirements. The dashboard exposes identity, frame admission and internal
sequence gaps without exposing the raw configuration. Live execution remains
disabled.
