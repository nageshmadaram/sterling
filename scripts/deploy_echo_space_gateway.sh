#!/usr/bin/env bash
# P0 Echo/Space emergency gateway rollout. Operates ONLY on the actual Sterling
# host and changes ONLY two gateway JS modules. No checkout merge, backend
# restart, published-pointer swap or trading API writes are permitted.
set -Eeuo pipefail
umask 077
export GIT_PAGER=cat SYSTEMD_PAGER=cat PAGER=cat
abort(){
  printf 'BLOCKED: %s\n' "$*" >&2
  if [[ "${changed:-0}" == 1 ]] && declare -F rollback >/dev/null;then rollback;fi
  exit 2
}
ROOT="$(git rev-parse --show-toplevel)"
cd "$ROOT"
HOTFIX=937f1e6dc6f0f27decfc7bceeb0da44cdc00d762
[[ "$ROOT" == "$HOME/Sterling" ]] || abort 'Not the expected Sterling host checkout'
command -v node >/dev/null && command -v systemctl >/dev/null || abort 'Required host tools missing'
[[ "$(systemctl --user show sterling-backend.service -p ActiveState --value)" == active ]] || abort 'Backend service not active'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] || abort 'Web service not active'
backend_pid="$(systemctl --user show sterling-backend.service -p MainPID --value)"
[[ "$backend_pid" =~ ^[1-9][0-9]*$ ]] || abort 'Backend PID unavailable'
entry="$(systemctl --user show sterling-web.service -p ExecStart --value)"
[[ "$entry" == *"$ROOT/scripts/"* ]] || abort 'Unrecognized web manager service entrypoint'
[[ "$(df -Pk "$ROOT" | awk 'NR==2{print $4}')" =~ ^[0-9]+$ ]] || abort 'Cannot measure free disk space'
(( $(df -Pk "$ROOT" | awk 'NR==2{print $4}') >= 2097152 )) || abort 'Need at least 2 GiB free'

git fetch --no-tags origin refs/heads/main:refs/remotes/origin/main
git cat-file -e "$HOTFIX^{commit}" || abort 'Fix commit not fetched'
git merge-base --is-ancestor "$HOTFIX" refs/remotes/origin/main || abort 'Fix absent from current main'
for path in scripts/serve_frontend.mjs scripts/public_static_asset.mjs; do
  [[ -f "$path" && ! -L "$path" ]] || abort "Unsafe host file $path"
done
[[ ! -L scripts/media_document_assets.mjs ]] || abort 'Media asset helper is a symlink'
baseline="$(git rev-parse "$HOTFIX^:scripts/serve_frontend.mjs")"
updated="$(git rev-parse "$HOTFIX:scripts/serve_frontend.mjs")"
installed="$(git hash-object scripts/serve_frontend.mjs)"
[[ "$installed" == "$baseline" || "$installed" == "$updated" ]] ||
  abort "Installed gateway is not reviewed predecessor or fix; do not overwrite"
[[ "$(git hash-object scripts/public_static_asset.mjs)" == "$(git rev-parse "$HOTFIX:scripts/public_static_asset.mjs")" ]] ||
  abort 'Static-file security dependency differs from reviewed source'
if [[ -f scripts/media_document_assets.mjs ]]; then
  [[ "$(git hash-object scripts/media_document_assets.mjs)" == "$(git rev-parse "$HOTFIX:scripts/media_document_assets.mjs")" ]] ||
    abort 'Existing media helper has unknown changes'
fi

pointer="$ROOT/.runtime/stack/published"
[[ -L "$pointer" ]] || abort 'Immutable published UI symlink missing'
before_ui="$(curl -fsS --max-time 8 http://127.0.0.1:5180/__sterling_web_health |
  python3 -c 'import json,sys; print(json.load(sys.stdin).get("release_commit",""))')" ||
  abort 'Cannot prove current gateway release identity'
[[ "$before_ui" =~ ^[a-f0-9]{40}$ ]] || abort 'Current published UI identity unavailable'
[[ "$(basename "$(realpath "$pointer")")" == "$before_ui" ]] || abort 'Published pointer and gateway disagree'
PUBLISHED="$pointer" python3 - <<'PY' || abort 'Missing Echo/Space assets in currently published UI'
import os,pathlib,re,sys
base=pathlib.Path(os.environ['PUBLISHED'])
templates=pathlib.Path('backend/app/media_templates')
for feature in ('tv','radio'):
    content=(templates/(feature+'.html')).read_text()
    paths=set(re.findall(r'(?:src|href)="(/(?:media/[^"?#]+|(?:tv|radio)/[^"?#]+\.css))',content))
    for asset in paths:
        item=base/asset.lstrip('/')
        if not item.is_file() or not item.resolve().is_relative_to(base.resolve()):
            print('MISSING:',feature,asset,file=sys.stderr);sys.exit(2)
print('Media assets present for TV and Radio')
PY
stage="$(mktemp -d "$ROOT/.runtime/stack/.echo-space-stage-XXXXXXXX")"
backup="$(mktemp -d "$ROOT/.runtime/stack/.echo-space-rollback-XXXXXXXX")"
chmod 700 "$stage" "$backup"
trap 'rm -rf -- "$stage"' EXIT
git show "$HOTFIX:scripts/serve_frontend.mjs" > "$stage/serve_frontend.mjs"
git show "$HOTFIX:scripts/media_document_assets.mjs" > "$stage/media_document_assets.mjs"
[[ "$(git hash-object "$stage/serve_frontend.mjs")" == "$updated" ]] || abort 'Gateway staging hash mismatch'
[[ "$(git hash-object "$stage/media_document_assets.mjs")" == "$(git rev-parse "$HOTFIX:scripts/media_document_assets.mjs")" ]] ||
  abort 'Media-helper staging hash mismatch'
node --check "$stage/serve_frontend.mjs"
node --check "$stage/media_document_assets.mjs"
cp -p scripts/serve_frontend.mjs "$backup/serve_frontend.mjs"
had_helper=0
if [[ -f scripts/media_document_assets.mjs ]]; then
  had_helper=1;cp -p scripts/media_document_assets.mjs "$backup/media_document_assets.mjs"
fi
printf 'before_gateway_blob=%s\nbefore_backend_pid=%s\nbefore_ui_sha=%s\nfix_sha=%s\n' \
  "$installed" "$backend_pid" "$before_ui" "$HOTFIX" > "$backup/identity.txt"
changed=0
rollback(){
  trap - ERR
  if (( changed ));then
    echo 'ROLLING BACK web gateway files; backend and published UI untouched' >&2
    cp -p "$backup/serve_frontend.mjs" scripts/serve_frontend.mjs
    if (( had_helper ));then cp -p "$backup/media_document_assets.mjs" scripts/media_document_assets.mjs
    else rm -f scripts/media_document_assets.mjs;fi
    changed=0
    systemctl --user restart sterling-web.service || true
  fi
}
trap 'rollback' ERR
changed=1
install -m 0644 "$stage/media_document_assets.mjs" scripts/media_document_assets.mjs
install -m 0644 "$stage/serve_frontend.mjs" scripts/serve_frontend.mjs
[[ "$(git hash-object scripts/serve_frontend.mjs)" == "$updated" ]] || abort 'Gateway install hash mismatch'
systemctl --user restart sterling-web.service
for attempt in $(seq 1 20);do
  if curl -fsS --max-time 3 http://127.0.0.1:5180/__sterling_web_health > "$stage/health.json" 2>/dev/null;then break;fi
  sleep 1
done
[[ -s "$stage/health.json" ]] || abort 'Web service did not recover'
after_ui="$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1]));print(d.get("release_commit","") if d.get("ready") else "")' "$stage/health.json")"
[[ "$after_ui" == "$before_ui" ]] || abort "Published UI changed: $before_ui -> $after_ui"
[[ "$(systemctl --user show sterling-backend.service -p MainPID --value)" == "$backend_pid" ]] ||
  abort 'Backend identity changed during web restart'
[[ "$(systemctl --user show sterling-web.service -p ActiveState --value)" == active ]] ||
  abort 'Web service failed to return to active'
[[ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 http://127.0.0.1:5180/media/interface.css)" == 404 ]] ||
  abort 'Unauthenticated media CSS unexpectedly accessible'
trap - ERR
changed=0
echo "PASS: gateway fix $HOTFIX active; backend PID $backend_pid unchanged"
echo "PASS: published UI $after_ui unchanged; media assets private"
echo "PASS: rollback copy retained at $backup"
echo 'NEXT: authenticate and verify Echo/Space on a mobile browser; live broker routing remains unauthorized.'
