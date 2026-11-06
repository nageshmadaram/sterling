#!/usr/bin/env python3
"""Install the work-record commit hook without replacing existing hooks."""
from pathlib import Path
import subprocess

root = Path(subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], text=True).strip())
hooks = Path(subprocess.check_output(['git', 'rev-parse', '--git-path', 'hooks'], text=True).strip())
if not hooks.is_absolute():
    hooks = root / hooks
hooks.mkdir(parents=True, exist_ok=True)
hook = hooks / 'commit-msg'
content = '''#!/bin/sh
# sterling-work-record
root=$(git rev-parse --show-toplevel) || exit 1
# The validator defaults --file to the index; retain the older CLI signature
# because this clone's other worktrees may still have the previous validator.
exec python3 "$root/scripts/check_work_record.py" --file "$1"
'''
if hook.exists() and 'sterling-work-record' not in hook.read_text():
    raise SystemExit('Existing commit-msg hook retained; integrate validator manually.')
hook.write_text(content)
hook.chmod(0o755)
print('Installed work-record commit check; existing deployment hooks retained.')
