# Sterling InstaBox QA runner

InstaBox is the isolated SSH compute environment for Sterling development and QA.
The Ubuntu production host remains authoritative for the application, data, broker sessions and deployment. No remote execution of live trades is authorized.

## Configure on the Ubuntu operator host

Create a private OpenSSH configuration entry in ~/.ssh/config (mode 0600):

    Host sterling-instabox
        HostName ssh.instabox.sh
        Port 2222
        User YOUR_INSTABOX_SSH_TOKEN
        BatchMode yes
        StrictHostKeyChecking yes
        ConnectTimeout 20
        ServerAliveInterval 15
        ServerAliveCountMax 3
        ForwardAgent no
        ForwardX11 no
        ClearAllForwardings yes

Replace the placeholder locally; never commit the token or copy it into logs or frontend settings. Independently verify the SSH host-key fingerprint with the provider before accepting it in known_hosts. A token that does not expire is still an access credential; rotate it if exposed.

From a committed Sterling checkout:

    bash tools/instabox-qa/scripts/run-remote.sh probe
    bash tools/instabox-qa/scripts/run-remote.sh test

The probe reports remote OS, Node, CPU, memory and free disk. The test action sends only the committed QA toolkit (git archive of HEAD), executes its dependency-free tests in a private temporary directory, and removes that directory when the command exits. No production environment, credentials, broker data, untracked files or Git history are sent. An SSH failure, missing Node 20.11+ or test failure returns a nonzero exit status. A successful test is not a production approval. Do not use a live trading process on an auto-pausing host.

## Optional independent private-source work

Use a separate read-only repository credential on InstaBox if source access is required. Do not forward the Ubuntu SSH agent or transfer production secrets. In an explicitly authorized source checkout, use:

    cd tools/instabox-qa
    npm test
    npm run preflight
    npm run collect:main
    # historical-only inspection, if needed:
    npm run collect
    npm run audit

The new collect:main command reads the current main SHA, enumerates bounded pages of matching runs and jobs, checks that main did not move during collection, and writes separate evidence and audit JSON. A successful CI snapshot still does not confer production or live-trading approval. The legacy collector and evaluator retain the historical Phase 1/2 PR #567/#568 contract, not a current release certification. Evidence older than 15 minutes fails closed; zero-step CI jobs never count as tests passed. Reports are generated under reports/ and evidence/; retain required evidence outside the remote workspace before pausing or deleting it. The optional private-source-preflight --clone uses a read-only GitHub credential and verifies the exact main SHA. No merge, deployment, Cloudflare restart or broker operations are permitted by this toolkit.

## Operational limits

The configured instance is reported as 4 vCPU, 8 GiB memory and 20 GiB disk, auto-pause after 30 minutes idle, and a bounded run duration. Treat SSH availability, persistence and runtime as unverified until tested. Checkpoint long research jobs externally; never assume an unexpiring SSH token implies continuous compute availability.

Remote test execution has a 10-minute remote and 12-minute local timeout, with logs saved on the operator host under ${XDG_STATE_HOME:-$HOME/.local/state}/sterling/instabox. Missing dependencies and nonzero archive, SSH or log status fail closed. The probe has a 60-second deadline. These are QA limits, not long-running research execution. No broker-backed research script is allowed through this runner.
