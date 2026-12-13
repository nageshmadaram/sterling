#!/usr/bin/env bash
# Source before starting card-backed work. The installed identity verifier is
# the trusted host bootstrap; never create directories before it succeeds.
sterling_card_path() {
  local path resolved
  path="$1"
  resolved="$(realpath -e -- "$path")" || return 2
  case "$resolved" in
    "$STERLING_CARD"|"$STERLING_CARD"/*) ;;
    *) printf 'SD_PATH_OUTSIDE_CARD: %s\n' "$path" >&2; return 2 ;;
  esac
  [[ "$(findmnt -rn -o TARGET -T "$resolved")" == "$STERLING_CARD" ]] || {
    printf 'SD_PATH_WRONG_MOUNT: %s\n' "$path" >&2; return 2;
  }
}

sterling_card_workspace() {
  local receipt path mode
  STERLING_CARD="/run/media/$(id -un)/STERLING-CARD"
  export STERLING_CARD
  receipt="$(/usr/bin/python3 -B "$HOME/.local/libexec/sterling_storage_card.py" \
    --config "$HOME/.config/sterling/storage-card.json")" || {
      echo 'SD_CARD_VERIFICATION_FAILED' >&2; return 2;
    }
  /usr/bin/python3 -B -c 'import json,sys
d=json.load(sys.stdin)
if d.get("verified") is not True or d.get("mountpoint") != sys.argv[1]: sys.exit(2)
' "$STERLING_CARD" <<<"$receipt" || return 2
  mountpoint -q "$STERLING_CARD" || return 2
  [[ "$(realpath -e -- "$STERLING_CARD")" == "$STERLING_CARD" ]] || return 2
  sterling_card_path "$STERLING_CARD" || return 2
  STERLING_WORK="$STERLING_CARD/SterlingWork"
  export STERLING_WORK
  for path in "$STERLING_WORK" "$STERLING_WORK/tmp" "$STERLING_WORK/cache" \
    "$STERLING_WORK/cache/npm" "$STERLING_WORK/cache/pip" "$STERLING_WORK/cache/uv" \
    "$STERLING_WORK/config" "$STERLING_WORK/research" "$STERLING_WORK/state"; do
    [[ ! -L "$path" ]] || return 2
    sterling_card_path "$(dirname -- "$path")" || return 2
    if [[ ! -d "$path" ]]; then mkdir -m 700 -- "$path" || return 2; fi
    [[ "$(realpath -e -- "$path")" == "$path" && -O "$path" ]] || return 2
    sterling_card_path "$path" || return 2
    mode="$(stat -c %a -- "$path")" || return 2
    (( (8#$mode & 077) == 0 )) || {
      echo 'SD_WORKSPACE_NOT_PRIVATE' >&2; return 2;
    }
  done
  export TMPDIR="$STERLING_WORK/tmp" TMP="$STERLING_WORK/tmp" TEMP="$STERLING_WORK/tmp"
  export XDG_CACHE_HOME="$STERLING_WORK/cache" XDG_STATE_HOME="$STERLING_WORK/state"
  export npm_config_cache="$STERLING_WORK/cache/npm"
  export PIP_CACHE_DIR="$STERLING_WORK/cache/pip" UV_CACHE_DIR="$STERLING_WORK/cache/uv"
  export PYTHONDONTWRITEBYTECODE=1 GIT_OPTIONAL_LOCKS=0
  printf 'SD_WORKSPACE=READY\n'
}
