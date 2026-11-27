# Detached QA dotenv recovery

The owner ran the pinned 17fc2a5a273ac38e55b9983017755423c8b8d556 candidate harness. Git fetch, ancestry/blob validation and detached checkout succeeded (5756 files). It stopped at the explicit dotenv guard, before tests. No backend/frontend outcome can be inferred.

Helper fix: 13c6d5592f7bfc9b198adfe36e7985dc48268148; script blob f409e195608afdbd31f1dd079a72523169bab26e. It can resume exactly one matching pristine detached worktree with STERLING_QA_REUSE=1. It moves runtime dotenv entries from that checkout only to a private quarantine, preserves ordinary example templates, detects dangling symlinks, and refuses overwrite of prior evidence/dependencies. It verifies backend import location and scrubs the inherited environment. The shipped test conftest deliberately enables synthetic live-shaped orders and disposes of test databases; overriding its live flag would distort the regression result. This helper does not change live settings in the active checkout.

Executed verification: exact script reconstructed in a local disposable Linux environment, verified by git hash-object against the above Git blob, and passed bash -n. A synthetic git repository with the expected remote URL, a real detached worktree, real Python compile/import and stub pytest/npm commands exercised pristine reuse, tracked root/backend/frontend dotenv quarantine, dangling symlink quarantine, template preservation, environment scrubbing, successful evidence and hash generation, refusal to rerun a modified worktree, fresh-worktree simulated build failure propagation, and unchanged original checkout. These are harness tests, not Sterling application regression tests.

Owner resume command:

```bash
ROOT="/run/media/nageshmadaram/STERLING-CARD/Sterling"
BRANCH="fix/arc-fee-evidence-dashboard-20261127"
TARGET="17fc2a5a273ac38e55b9983017755423c8b8d556"
HELPER="13c6d5592f7bfc9b198adfe36e7985dc48268148"
SCRIPT="docs/qa/2026-11-27/verify_arc_candidate.sh"
BLOB="f409e195608afdbd31f1dd079a72523169bab26e"
cd "$ROOT" &&
git fetch --no-tags origin "refs/heads/$BRANCH:refs/remotes/origin/$BRANCH" &&
git merge-base --is-ancestor "$HELPER" "origin/$BRANCH" &&
git merge-base --is-ancestor "$TARGET" "$HELPER" &&
test "$(git rev-parse "$HELPER:$SCRIPT")" = "$BLOB" &&
CODE="$(git show "$HELPER:$SCRIPT")" &&
bash -n <<< "$CODE" &&
STERLING_QA_REUSE=1 bash -c "$CODE" -- "$ROOT" "$TARGET"
```

Only reuse the worktree if the original failed harness was its last operation. If already modified or tested, retain its evidence and do not overwrite it; use a fresh QA worktree only after confirming disk headroom. This is environment and checkout isolation, not an OS-level/network sandbox; the existing backend venv and copied frontend dependencies are reused, not independently rebuilt. No live broker operation, application test pass, deployment or economic certification is claimed.
