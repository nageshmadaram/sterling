#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Fixed destination alias; never accept arbitrary remote commands or credentials.
action="${1:-probe}"
[[ $# -le 1 ]] || { echo 'Usage: run-remote.sh [probe|test]' >&2; exit 64; }
case "$action" in probe|test) ;; *) echo 'Unknown action' >&2; exit 64;; esac
ssh_args=(-T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes sterling-instabox)
if [[ "$action" == probe ]]; then
  ssh "${ssh_args[@]}" 'set -eu; uname -srm; printf "CPUs: "; getconf _NPROCESSORS_ONLN; free -h; df -h "$HOME"; node --version; node -e "if(parseInt(process.versions.node)<20||(parseInt(process.versions.node)===20&&Number(process.versions.node.split(String.fromCharCode(46))[1])<11))process.exit(2)"'
  exit
fi
root="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
sha="$(git -C "$root" rev-parse --verify HEAD)"
printf 'Testing committed Sterling QA toolkit at %s\n' "$sha"
git -C "$root" archive --format=tar "$sha" tools/instabox-qa | ssh "${ssh_args[@]}" 'set -eu; umask 077; d=$(mktemp -d); trap "rm -rf -- \"$d\"" EXIT; tar -xf - -C "$d"; cd "$d/tools/instabox-qa"; node -e "if(parseInt(process.versions.node)<20||(parseInt(process.versions.node)===20&&Number(process.versions.node.split(String.fromCharCode(46))[1])<11))process.exit(2)"; node --test tests/*.test.mjs'
