#!/usr/bin/env bash
# Git hook installer — sets up post-commit, post-merge, post-rewrite hooks
# that trigger auto_deploy.sh in the background after any commit/pull/rebase,
# and a pre-commit hook that keeps the TV/Radio standalone exports current.
#
# Usage: bash scripts/install_hooks.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOKS_DIR="$ROOT/.git/hooks"
DEPLOY_SCRIPT="$ROOT/scripts/auto_deploy.sh"

chmod +x "$DEPLOY_SCRIPT"

HOOK_BODY='#!/usr/bin/env bash
# Auto-installed by scripts/install_hooks.sh
ROOT="$(git rev-parse --show-toplevel)"
nohup bash "$ROOT/scripts/auto_deploy.sh" >> "$ROOT/.runtime/stack/auto_deploy.log" 2>&1 &
disown
'

install_hook() {
  local name="$1"
  local file="$HOOKS_DIR/$name"

  if [[ -f "$file" ]] && ! grep -q "auto_deploy" "$file"; then
    # Append to existing hook instead of overwriting
    echo "" >> "$file"
    echo "# Sterling auto-deploy" >> "$file"
    echo 'ROOT="$(git rev-parse --show-toplevel)"' >> "$file"
    echo 'nohup bash "$ROOT/scripts/auto_deploy.sh" >> "$ROOT/.runtime/stack/auto_deploy.log" 2>&1 &' >> "$file"
    echo 'disown' >> "$file"
    echo "  → Appended to existing $name"
  else
    printf '%s' "$HOOK_BODY" > "$file"
    chmod +x "$file"
    echo "  → Installed $name"
  fi
}

install_pre_commit() {
  local file="$HOOKS_DIR/pre-commit"
  # Hooks are shared by every worktree; branches older than the script skip it.
  local line='sync="$(git rev-parse --show-toplevel)/scripts/pre_commit_media_exports.sh"; [ ! -f "$sync" ] || bash "$sync"'
  if [[ -f "$file" ]] && grep -q "pre_commit_media_exports" "$file"; then
    echo "  → pre-commit already keeps media exports in sync"
  elif [[ -f "$file" ]]; then
    printf '\n# Sterling: keep TV/Radio exports in sync\n%s\n' "$line" >> "$file"
    echo "  → Appended media export sync to existing pre-commit"
  else
    printf '#!/usr/bin/env bash\n# Auto-installed by scripts/install_hooks.sh\nset -e\n%s\n' "$line" > "$file"
    chmod +x "$file"
    echo "  → Installed pre-commit"
  fi
}

echo "Installing Sterling git hooks…"
install_pre_commit                # keep TV/Radio standalone exports current
install_hook "post-commit"    # local: git commit
install_hook "post-merge"     # local: git pull (merge)
install_hook "post-rewrite"   # local: git rebase / git commit --amend
echo ""
echo "Done. Auto-deploy will trigger on: commit · pull · merge · rebase"
echo "Logs: .runtime/stack/auto_deploy.log"
