#!/bin/sh
# One-command Sterling launcher.
# Resolves the project venv Python first; falls back to system python3.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)

# Keep the familiar command on managed hosts without launching a competing
# presentation manager. Service start is idempotent; it never restarts a live
# backend and retains the service's storage, release and security checks.
if [ "${1:-}" = up ]; then
    managed=0
    backend_state=
    web_state=
    if command -v systemctl >/dev/null 2>&1; then
        backend_state=$(systemctl --user show sterling-backend.service --property=LoadState --value 2>/dev/null || true)
        web_state=$(systemctl --user show sterling-web.service --property=LoadState --value 2>/dev/null || true)
        case "$backend_state:$web_state" in
            not-found:not-found|:) ;;
            *) managed=1 ;;
        esac
    fi
    config_home=${XDG_CONFIG_HOME:-${HOME:?}/.config}
    if [ -e "$config_home/systemd/user/sterling-backend.service" ] ||
       [ -e "$config_home/systemd/user/sterling-web.service" ]; then
        managed=1
    fi
    if [ "$managed" = 1 ]; then
        if [ "$backend_state" != loaded ] || [ "$web_state" != loaded ]; then
            echo 'Cannot read both configured Sterling services; refusing a separate launcher.' >&2
            exit 1
        fi
        backend_dir=$(systemctl --user show sterling-backend.service --property=WorkingDirectory --value)
        web_dir=$(systemctl --user show sterling-web.service --property=WorkingDirectory --value)
        if [ "$backend_dir" != "$ROOT/backend" ] || [ "$web_dir" != "$ROOT" ]; then
            echo 'This folder is not the active Sterling installation. Use the configured card folder.' >&2
            exit 1
        fi
        if [ "$#" -ne 1 ]; then
            echo 'Use ./sterling.sh up without extra options on this managed installation.' >&2
            exit 64
        fi
        systemctl --user start sterling-backend.service sterling-web.service
        echo 'Sterling services started.'
        exit 0
    fi
fi

PYTHON="$ROOT/backend/.venv/bin/python"
[ -x "$PYTHON" ] || PYTHON=$(command -v python3)
# One release entrypoint; existing start/up/status/urls commands stay intact.
if [ "${1:-}" = "release" ]; then
  shift
  exec "$PYTHON" "$ROOT/scripts/sterling_release.py" "$@"
fi
exec "$PYTHON" "$ROOT/scripts/sterling_stack.py" "$@"
