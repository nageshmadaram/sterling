# Source from a web-only operator script after ROOT is resolved.
# Use the same inode as sterling_release.py; nested reviewed scripts inherit
# the open descriptor. Never wait indefinitely or remove a held lock file.
sterling_web_release_lock() {
  local state="$ROOT/.runtime/stack" lock fd inode actual
  lock="$state/release-v2.lock"
  if [[ ! -d "$state" || -L "$state" || -L "$lock" ]]; then
    echo 'BLOCKED: unsafe web release lock location' >&2
    return 2
  fi
  fd="${STERLING_WEB_LOCK_FD:-}"
  if [[ "$fd" =~ ^[0-9]+$ && -e "/proc/$$/fd/$fd" ]]; then
    # Only reuse a descriptor whose inode matches the expected lock.
    inode="$(stat -Lc '%d:%i' "$lock")" || return 2
    actual="$(stat -Lc '%d:%i' "/proc/$$/fd/$fd")" || return 2
    if [[ "$inode" != "$actual" ]]; then
      echo 'BLOCKED: inherited release lock inode mismatch' >&2
      return 2
    fi
  else
    unset STERLING_WEB_LOCK_FD
    if [[ -e "$lock" && ! -f "$lock" ]]; then
      echo 'BLOCKED: web release lock is not a regular file' >&2
      return 2
    fi
    exec {fd}>>"$lock" || return 2
    if [[ -L "$lock" || ! -f "$lock" ]]; then
      echo 'BLOCKED: unsafe web release lock file' >&2
      return 2
    fi
    inode="$(stat -Lc '%d:%i' "$lock")" || return 2
    actual="$(stat -Lc '%d:%i' "/proc/$$/fd/$fd")" || return 2
    [[ "$inode" == "$actual" ]] || return 2
  fi
  [[ "$(stat -Lc '%u:%h' "/proc/$$/fd/$fd")" == "$(id -u):1" ]] || {
    echo 'BLOCKED: unsafe web release lock ownership' >&2
    return 2
  }
  if ! flock -nx "$fd"; then
    echo 'BLOCKED: another web release holds the maintenance lock' >&2
    return 2
  fi
  STERLING_WEB_LOCK_FD="$fd"
  export STERLING_WEB_LOCK_FD
}
