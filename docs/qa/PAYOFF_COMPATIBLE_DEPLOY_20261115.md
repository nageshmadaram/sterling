# Backend-compatible manual payoff UI — 15 November 2026

Todo ID:419f106ec867. Presentation cut based on running backend5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4. Feature source is 3b7838acda79ccaaf50e34bd15c0386f909efd7d. Only five frontend files are copied; backend source, client transport/build contracts, gateway, supervisor and credentials are unchanged.

This release adds an explicit lazy Expiry payoff entry inside existing Extended Options Intelligence. Manual drafts remain mounted across research-tab changes, clear through the existing account-keyed shell and do not start broker universe queries. Existing verified-account, workspace, book and licence gates remain; Extended OFF does not expose it. Calculations remain original, manual-unverified research and do not authorize orders.

Main includes later backend access/security changes that are not suitable for a frontend-only publisher. This compatible cut deliberately keeps the existing backend byte-identical. The standard live-source compatibility function must pass; the backend must not be restarted to release this frontend. Broker inventory and historical frozen-identity issues continue to block the separate broader backend upgrade.

Parent integration e5716d2fb passed production build,3617 frontend tests and20 research browser cases. Those counts are not certificates for this cut. Exact immutable-cut build/full frontend/browser results, source tree proof and public/local verification belong in the PR, live tracker and SHA-bound evidence after this commit. No deployment is claimed by this document.

Verification:1 Log in normally, open authorized Extended Options Intelligence and select Expiry payoff.2 Enter assumptions, switch research tabs and return; inputs persist.3 Switch accounts; previous assumptions clear.4 Disable Extended; entry hides.5 Verify unchanged backend process/SHA and matching local/Cloudflare UI SHA after guarded presentation activation.
