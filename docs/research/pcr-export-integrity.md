# PCR archive transfer integrity

Existing archive downloads were parsed as JavaScript numbers and reserialized before saving. This can change Python canonical numeric representations (for example 1.0 becomes 1), causing an otherwise valid export checksum to fail. The owned archive endpoint now has a dedicated authenticated text response path in the existing API client. The component validates page metadata but saves the original response text, not a reconstructed JSON object. Other API reads still use the original JSON path and exchange filtering.

Run the offline verifier with pages for a single account and kind, in download order:

    python3 scripts/verify_pcr_export.py --account ACCOUNT --kind opportunities FIRST.json SECOND.json

It checks per-page and per-record SHA-256, expected scope, duplicate pages/keys, ordering and whether a terminal page is supplied. It does not establish a complete archive, independent authenticity, atomic snapshot, provider rights or recoverability; even a terminal page is not proof that earlier pages were supplied. Never delete existing evidence based on this result. No database access, broker calls, acquisition permission or automatic deletion is introduced.

Offline fixture tests: python3 -m pytest scripts/test_verify_pcr_export.py. The five isolated cases passed against local source; exact Git blob comparison and integrated frontend verification are separate checks.
