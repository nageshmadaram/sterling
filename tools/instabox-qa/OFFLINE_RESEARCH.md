# Offline Snapback research on InstaBox

This is an explicit, research-only first lane. It reuses the existing scalp replay, not a reconstructed strategy. It compares the existing baseline and cost-feasible challenger on exactly the same observed contract tapes. No API credentials, user records, or production database are required for replay.

On the Ubuntu host, optionally export using the existing authenticated historical backtest:
```sh
cd ~/Sterling/backend
.venv/bin/python scripts/backtest_snapback_timeframes.py --export-only --export-offline "$HOME/snapback-offline.json"
```
Use a new filename. Export-only mode requests the historical scalp data without running local swing or intraday replays. Only accepted synchronized scalp contract tapes are exported; omissions are explicit. Verify your market-data license permits transferring historical data to the remote environment before doing so.

On a clean InstaBox checkout of the same commit, provision the existing backend Python dependencies (no production .env). Transfer only the exported JSON with the configured SSH alias, if authorized. Then:
```sh
cd ~/sterling
python backend/scripts/offline_snapback_replay.py ~/snapback-offline.json ~/sterling-results
```
The script validates exact one-minute full sessions, finite OHLCV, ordering, contract metadata, and matching timestamps; it rejects gaps rather than filling them. Results are written atomically by contract/policy. Repeat the identical command after interruption to reuse completed checkpoints. Job identity binds the input bytes, commit, config, Python and NumPy versions. Copy the output directory back to Ubuntu before losing the remote instance; remote persistence is not guaranteed.

The direct replay entry point can also be invoked by the SSH transport below. It has no independent market-data provenance certification, full portfolio capital accounting, held-out evaluation or promotion authority. Synthetic fixtures never establish profitability. Retrospective contract selection and estimated execution costs remain limitations. No broker connection or trading authorization is added.


## Bounded SSH submission and checkpoint recovery

Prepare an isolated checkout at ~/sterling on InstaBox, at the **same committed revision** as Ubuntu, with backend/.venv installed from the repository's requirements. Use read-only source access; do not copy .env, broker credentials or production databases. Verify the SSH host key independently and configure the sterling-instabox alias as described in README.md.

From Ubuntu, after confirming the data license permits remote processing:

    python3 tools/instabox-qa/scripts/run-snapback.py --allow-market-data-transfer "$HOME/snapback-offline.json" "$HOME/sterling-research-results"

The transport uploads a SHA-256-checked dataset, restores any previously downloaded immutable checkpoints, executes the fixed offline worker in batches of up to four new contract-policy checkpoints, with a ten-minute remote and twelve-minute local deadline per batch. Every batch downloads and validates the checkpoint archive, even after a nonzero worker exit. A failed download preserves the prior local archive; repeat the same command to resume. The local archive is the durable recovery copy. Checkpoint sync happens after each batch of up to four new checkpoints (or timeout), not after every candle. Sudden provider loss can still lose unsynchronized work. Exit 75 means a resumable yield, not a completed backtest. The local runner continues successful batches automatically up to 100 per invocation; repeat the command if the batch budget is reached. A successful exit requires one final summary with exactly the expected baseline/challenger checkpoints and matching result fields. The remote repository and dependency environment are provisioned separately; this transport does not clone or install packages automatically. One job at a time holds the instance-wide lock. Up to four independent checkpoint processes per job are admitted based on CPU affinity and estimated available memory (including visible cgroup v2 limits), with a 128 MiB input limit and one BLAS thread per library. This is a conservative admission heuristic, not a hard memory guarantee. Checkpoint identity and strategy logic are unchanged within the same source revision.

Inspect the local job directory for execution.log and checkpoints.tar. The archive is validated as a fixed set of regular JSON files; no arbitrary archive extraction is performed. The output is diagnostic and cannot authorize live trades.


## Provision the dedicated research environment

InstaBox must have CPython 3.12 with venv support, Git, and separately configured read-only GitHub repository access. The operator's Ubuntu SSH configuration must contain the verified `sterling-instabox` alias (see README). No credential is committed or forwarded.

From the exact committed research checkout on Ubuntu:

    bash tools/instabox-qa/scripts/provision.sh

This submits only the committed provisioning script and its source SHA. It creates a shallow detached checkout at ~/sterling when absent, refuses a different revision, dirty checkout, production runtime, or unrecognized existing virtual environment, installs the pinned backend dependency lock, runs pip check, then executes the offline dataset and transport tests plus a synthetic-only replay/recovery smoke test. The output must include PROVISION_VERIFIED=<exact SHA> and OFFLINE_SYNTHETIC_SMOKE=PASS before attempting real market-data research. This validates a synthetic computation path, not profitability or production readiness.

A different existing checkout must be reviewed and updated manually; no automatic source overwrite or production deployment is performed. Provisioning shares the research compute lock and has a 40-minute operator timeout.
