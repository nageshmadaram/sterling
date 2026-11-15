#!/usr/bin/env bash
# Read-only Sterling login-only deployment compatibility diagnostic.
# Never prints .env contents, auth headers, session cookies, broker data, or tokens.
set -u
export SYSTEMD_PAGER=cat GIT_PAGER=cat
cd "$(git rev-parse --show-toplevel)" || exit 2
ROOT="$PWD"
BASE_SHA='5cdf049880c823cb8eab7d6405edf3c3b5e7a8e4'
TARGET_SHA='bba3888d64068909de12a5fdb5c8f0af6fcf73ed'
printf '=== STERLING READ-ONLY LOGIN-ONLY RELEASE DIAGNOSTIC ===\n'
printf 'checkout_branch=%s\n' "$(git branch --show-current 2>/dev/null || echo unknown)"
printf 'checkout_sha=%s\n' "$(git rev-parse HEAD 2>/dev/null || echo unknown)"
printf 'tracked_dirty_count=%s\n' "$(git status --porcelain --untracked-files=no 2>/dev/null | wc -l)"
printf 'disk_available_kib=%s\n' "$(df -Pk . | awk 'NR==2 {print $4}')"

for unit in sterling-backend.service sterling-web.service; do
  printf '%s.active=%s\n' "$unit" "$(systemctl --user show "$unit" -p ActiveState --value 2>/dev/null || echo unknown)"
  printf '%s.main_pid=%s\n' "$unit" "$(systemctl --user show "$unit" -p MainPID --value 2>/dev/null || echo unknown)"
done

python3 - "$ROOT" <<'PY_MANAGER'
import os,pathlib,subprocess,sys
root=pathlib.Path(sys.argv[1])
def output(args):
 try:return subprocess.check_output(args,stderr=subprocess.DEVNULL,text=True,timeout=4).strip()
 except (OSError,subprocess.SubprocessError):return ''
pid=output(['systemctl','--user','show','sterling-web.service','-p','MainPID','--value'])
print('web_pid_is_numeric='+str(pid.isdecimal()))
if pid.isdecimal() and int(pid)>1:
 try:
  args=pathlib.Path('/proc')/pid/'cmdline'
  values=[v.decode('utf-8','replace') for v in args.read_bytes().split(b'\\x00') if v]
  scripts=[]
  for token in values:
   candidate=pathlib.Path(token)
   if candidate.suffix=='.py' and (str(candidate).startswith(str(root/'scripts')+'/')):
    scripts.append(str(candidate.relative_to(root)))
  print('web_manager_scripts='+(','.join(scripts) if scripts else 'UNKNOWN_OR_OUTSIDE_REPO'))
  print('web_manager_cmdline_has_run_skip_build='+str('run' in values and '--skip-build' in values))
 except (OSError,ValueError):
  print('web_manager_scripts=UNAVAILABLE')
print('systemd_entrypoint_matches_repo_scripts='+str(
 str(root/'scripts') in output(['systemctl','--user','show','sterling-web.service','-p','ExecStart','--value'])))
PY_MANAGER

python3 - <<'PY_STATUS'
import json,os,pathlib,urllib.request
from urllib.parse import urlsplit
try:
 with urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health/live',timeout=5) as r:
  obj=json.load(r)
 sha=obj.get('backend_sha')
 print('backend_runtime_sha='+sha if isinstance(sha,str) else 'backend_runtime_sha=UNKNOWN')
except (OSError,ValueError,TypeError):
 print('backend_runtime_sha=UNKNOWN')
try:
 lines=pathlib.Path('backend/.env').read_text().splitlines()
 config={}
 for line in lines:
  key,sep,value=line.partition('=')
  if sep and key.strip() in {'STERLING_PUBLISH_REF','STERLING_PUBLISH_FETCH','STERLING_CLOUDFLARE_HOSTNAME'}:
   config[key.strip()]=value.strip().strip('"\\\'')
 print('publish_ref='+config.get('STERLING_PUBLISH_REF','UNKNOWN'))
 print('publish_fetch='+config.get('STERLING_PUBLISH_FETCH','UNKNOWN'))
 raw=config.get('STERLING_CLOUDFLARE_HOSTNAME','')
 parsed=urlsplit(raw if '://' in raw else 'https://'+raw)
 print('hostname_matches_www_sterlinghq_me='+str(parsed.hostname=='www.sterlinghq.me'))
except (OSError,ValueError,TypeError):
 print('presentation_enrollment=UNKNOWN')
try:
 link=pathlib.Path('.runtime/stack/published')
 print('published_release_name='+link.resolve(strict=True).name if link.is_symlink() else 'published_release_name=NOT_SYMLINK')
except (OSError,ValueError):
 print('published_release_name=UNKNOWN')
try:
 status=json.loads(os.popen('./sterling.sh status 2>/dev/null').read())
 for key in ('mode','manager_running','gateway_running','manager_script_kind','release_ref','release_commit','release_stale'):
  val=status.get(key,'UNKNOWN')
  print('stack_'+key+'='+str(val)[:120])
 url=status.get('cloudflare_url','')
 print('status_public_hostname='+str(urlsplit(url).hostname))
except (OSError,ValueError,TypeError):
 print('stack_status=UNKNOWN')
PY_STATUS

for file in scripts/serve_frontend.mjs scripts/public_static_asset.mjs scripts/serve_release_alias.mjs; do
  if [[ -f "$file" && ! -L "$file" ]]; then
    printf '%s.local_blob=%s\n' "$file" "$(git hash-object "$file" 2>/dev/null || echo unknown)"
    printf '%s.certified_baseline_blob=%s\n' "$file" "$(git rev-parse --verify "$BASE_SHA:$file" 2>/dev/null || echo unknown)"
  else
    printf '%s.local_blob=UNAVAILABLE\n' "$file"
  fi
done

for host in 'http://127.0.0.1:5180' 'https://www.sterlinghq.me'; do
  if [[ "$host" == http:* ]]; then label=local;else label=public;fi
  for path in /login /administration /sterling-build.json /health; do
    code="$(curl --silent --show-error --max-time 6 --output /dev/null --write-out '%{http_code}' "$host$path" 2>/dev/null || true)"
    printf '%s.%s.http=%s\n' "$label" "${path#/}" "${code:-UNKNOWN}"
  done
done
printf 'NOTE: This was read-only. It did not stage, deploy, restart, trade, or change state.\n'
