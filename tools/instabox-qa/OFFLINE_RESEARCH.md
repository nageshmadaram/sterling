# Offline Snapback research on InstaBox

This is an explicit, research-only first lane. It reuses the existing scalp replay, not a reconstructed strategy. It compares the existing baseline and cost-feasible challenger on exactly the same observed contract tapes. No API credentials, user records, or production database are required for replay.

On the Ubuntu host, optionally export using the existing authenticated historical backtest:
```sh
cd ~/Sterling/backend
.venv/bin/python scripts/backtest_snapback_timeframes.py --export-offline "$HOME/snapback-offline.json"
```
Use a new filename. This still executes the original research script, including its historical data acquisition and other configured modes. Only accepted synchronized scalp contract tapes are exported; omissions are explicit. Verify your market-data license permits transferring historical data to the remote environment before doing so.

On a clean InstaBox checkout of the same commit, provision the existing backend Python dependencies (no production .env). Transfer only the exported JSON with the configured SSH alias, if authorized. Then:
```sh
cd ~/sterling
python backend/scripts/offline_snapback_replay.py ~/snapback-offline.json ~/sterling-results
```
The script validates exact one-minute full sessions, finite OHLCV, ordering, contract metadata, and matching timestamps; it rejects gaps rather than filling them. Results are written atomically by contract/policy. Repeat the identical command after interruption to reuse completed checkpoints. Job identity binds the input bytes, commit, config, Python and NumPy versions. Copy the output directory back to Ubuntu before losing the remote instance; remote persistence is not guaranteed.

This is an offline entry point, not a remote job orchestrator. It has no independent market-data provenance certification, full portfolio capital accounting, held-out evaluation or promotion authority. Synthetic fixtures never establish profitability. Retrospective contract selection and estimated execution costs remain limitations. No broker connection or trading authorization is added.
