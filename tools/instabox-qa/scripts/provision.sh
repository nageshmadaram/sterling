#!/usr/bin/env bash
# Provision only the dedicated InstaBox source checkout, never production.
set -Eeuo pipefail
umask 077
REPO=https://github.com/nageshmadaram/sterling.git
REL=tools/instabox-qa/scripts/provision.sh
fail() { printf 'BLOCKED: %s\n' "$*" >&2; exit 2; }

if [[ ${1:-} != --remote ]]; then
    [[ $# == 0 ]] || fail 'Usage: provision.sh'
    root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
    sha=$(git -C "$root" rev-parse HEAD)
    [[ $sha =~ ^[0-9a-f]{40}$ ]] || fail 'Invalid source revision'
    [[ -z $(git -C "$root" status --porcelain -- "$REL") ]] || fail 'Provisioning script has local modifications'
    command -v ssh >/dev/null || fail 'OpenSSH client required'
    command -v timeout >/dev/null || fail 'GNU timeout required'
    git -C "$root" show "$sha:$REL" | timeout --kill-after=15s 40m ssh -T \
        -o BatchMode=yes -o LogLevel=QUIET -o StrictHostKeyChecking=yes \
        -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
        -o ForwardAgent=no -o ForwardX11=no -o ClearAllForwardings=yes \
        sterling-instabox "bash -s -- --remote $sha"
    exit
fi

[[ $# == 2 && $2 =~ ^[0-9a-f]{40}$ ]] || fail 'Invalid remote revision'
sha=$2
for cmd in git flock timeout sha256sum mktemp mv; do
    command -v "$cmd" >/dev/null || fail "Missing remote command: $cmd"
done
py=$(command -v python3.12 || command -v python3) || fail 'Python 3.12 required'
"$py" -I -c 'import sys; sys.exit(sys.version_info[:2] != (3,12))' || fail 'Pinned dependencies require CPython 3.12'
root="$HOME/sterling"
state="${XDG_STATE_HOME:-$HOME/.local/state}/sterling/instabox/research"
mkdir -p "$state"
exec 9>"$state/.compute.lock"
flock -n 9 || fail 'Remote computation or provisioning already active'

stage=''
trap 'if [[ -n $stage ]]; then rm -rf -- "$stage"; fi' EXIT
if [[ ! -e $root && ! -L $root ]]; then
    stage=$(mktemp -d "$HOME/.sterling-source.XXXXXXXX")
    git -C "$stage" init -q
    git -C "$stage" remote add origin "$REPO"
    GIT_TERMINAL_PROMPT=0 timeout --kill-after=10s 5m git -C "$stage" fetch --quiet --depth=1 origin "$sha" || fail 'Private source fetch failed; provision separate read-only GitHub access on InstaBox'
    git -C "$stage" checkout --quiet --detach FETCH_HEAD
    [[ $(git -C "$stage" rev-parse HEAD) == "$sha" ]] || fail 'Fetched revision mismatch'
    mv -T -- "$stage" "$root"
    stage=''
fi
[[ ! -L $root && -d $root/.git ]] || fail 'Existing checkout is not a dedicated Git directory'
[[ $(git -C "$root" remote get-url origin) == "$REPO" ]] || fail 'Existing checkout origin mismatch'
[[ $(git -C "$root" rev-parse HEAD) == "$sha" ]] || fail 'Existing checkout revision differs; review and update manually, no overwrite performed'
[[ -z $(git -C "$root" status --porcelain --untracked-files=all) ]] || fail 'Existing checkout is dirty'
for p in .env .env.runtime .env.runtime.enc sterling.env .runtime backend/.env backend/.env.runtime backend/.env.runtime.enc backend/sterling.env backend/.runtime; do
    [[ ! -e $root/$p && ! -L $root/$p ]] || fail 'Production environment or runtime detected in remote checkout'
done
lock="$root/backend/requirements.lock.txt"
[[ -f $lock ]] || fail 'Pinned requirements missing'
lock_sha=$(sha256sum "$lock" | cut -d ' ' -f 1)
venv="$root/backend/.venv"
marker="$state/venv-requirements.sha256"
[[ ! -L $venv && ! -L $marker ]] || fail 'Unexpected symlink in provisioning state'
if [[ -e $venv ]]; then
    [[ -f $marker && $(cat "$marker") == "$lock_sha" ]] || fail 'Existing venv has no matching managed lock; review manually'
else
    printf '%s\n' "$lock_sha" > "$marker"
fi
mkdir -p "$state/provision-home"
clean=(env -i PATH=/usr/bin:/bin HOME="$state/provision-home" LANG=C.UTF-8 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 STERLING_LIVE_EXECUTION=0)
"${clean[@]}" "$py" -I -m venv "$venv"
"${clean[@]}" timeout --kill-after=15s 25m "$venv/bin/python" -I -m pip --isolated --disable-pip-version-check install --no-cache-dir -r "$lock"
"${clean[@]}" "$venv/bin/python" -I -m pip --isolated check
"${clean[@]}" timeout --kill-after=10s 5m "$venv/bin/python" -I "$root/tools/instabox-qa/scripts/smoke-offline.py"
printf 'PROVISION_VERIFIED=%s\nDEPENDENCY_LOCK_SHA256=%s\nLIVE_TRADING_AUTHORIZED=false\n' "$sha" "$lock_sha"
