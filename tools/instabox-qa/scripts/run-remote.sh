#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
action="${1:-probe}"
[[ $# -le 1 ]] || { echo 'Usage: run-remote.sh [probe|test]' >&2; exit 64; }
case "$action" in probe|test) ;; *) echo 'Unknown action' >&2; exit 64;; esac
command -v ssh >/dev/null || { echo 'OpenSSH client required' >&2; exit 69; }
command -v timeout >/dev/null || { echo 'GNU timeout required' >&2; exit 69; }
ssh_args=(-T -o LogLevel=QUIET -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes sterling-instabox)
if [[ "$action" == probe ]]; then
  timeout --kill-after=10s 60s ssh "${ssh_args[@]}" 'set -eu; uname -srm; printf "CPUs: "; getconf _NPROCESSORS_ONLN; free -h; df -h "$HOME"; node --version; python3 --version; command -v timeout; node -e "if(parseInt(process.versions.node)<20||(parseInt(process.versions.node)===20&&Number(process.versions.node.split(String.fromCharCode(46))[1])<11))process.exit(2)"'
  exit
fi
root="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
sha="$(git -C "$root" rev-parse --verify HEAD)"
state="${XDG_STATE_HOME:-$HOME/.local/state}/sterling/instabox"
mkdir -p "$state"
log="$(mktemp "$state/test-${sha:0:12}-XXXXXXXX.log")"
printf 'Evidence log: %s\n' "$log"
printf 'COMMIT=%s\n' "$sha" >> "$log"
set +e
git -C "$root" archive --format=tar "$sha" tools/instabox-qa | timeout --kill-after=10s 12m ssh "${ssh_args[@]}" 'set -eu; umask 077; d=$(mktemp -d); trap "rm -rf -- \"$d\"" EXIT; tar -xf - -C "$d"; cd "$d/tools/instabox-qa"; node -e "if(parseInt(process.versions.node)<20||(parseInt(process.versions.node)===20&&Number(process.versions.node.split(String.fromCharCode(46))[1])<11))process.exit(2)"; timeout --kill-after=10s 10m sh -c "node --test tests/*.test.mjs && python3 -I -m unittest discover -s tests -p test_transport.py"' 2>&1 | tee -a "$log"
statuses=("${PIPESTATUS[@]}")
set -e
rc=0
for status in "${statuses[@]}"; do if ((status != 0)); then rc=$status; fi; done
printf 'ARCHIVE_EXIT=%s SSH_EXIT=%s LOG_EXIT=%s\nRESULT=%s\n' "${statuses[@]}" "$rc" >> "$log"
exit "$rc"
