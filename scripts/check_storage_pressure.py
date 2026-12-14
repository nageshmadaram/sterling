"""Local storage status only. Never purge backups, quotes or user data."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import os
import tempfile


def inspect(root, card, root_reserve=8*1024**3, card_reserve=2*1024**3):
    rows={}
    for name,path,reserve in (("root",root,root_reserve),("card",card,card_reserve)):
        mounted=name=="root" or path.is_mount()
        free=shutil.disk_usage(path).free if mounted else None
        rows[name]={"mounted":mounted,"free_bytes":free,"reserve_bytes":reserve,
                    "ready":mounted and free>=reserve}
    return {"schema":"sterling-storage-pressure-v1","checked_at":datetime.now(timezone.utc).isoformat(),
            "volumes":rows,"ready":all(row["ready"] for row in rows.values()),
            "automatic_deletion":False,"live_execution":False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--card',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if (not a.card.is_mount() or a.card.resolve()!=a.card or
            not a.output.is_relative_to(a.card) or a.output.parent.resolve()!=a.output.parent):
        raise SystemExit('Verified mounted card output required')
    report=inspect(Path('/'),a.card)
    a.output.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    st=a.output.parent.stat()
    if st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise SystemExit('Private status directory required')
    with tempfile.NamedTemporaryFile(dir=a.output.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write((json.dumps(report,sort_keys=True)+'\n').encode())
        f.flush();os.fsync(f.fileno())
    os.replace(tmp,a.output)
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(0 if report['ready'] else 2)


if __name__=='__main__':
    main()
