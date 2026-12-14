"""Explicit host operator action; no broker requests and no production restart."""
import argparse
from datetime import date, datetime, time
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import stat
import subprocess as sp
import tempfile
from zoneinfo import ZoneInfo

IST=ZoneInfo("Asia/Kolkata")
OVERLAYS=("premium_entry_filter","premium_trailing","target_extension")
TIMER="sterling-unified-research.timer"
SERVICE="sterling-unified-research.service"


def out(*args):
    return sp.check_output(args,text=True).strip()


def run(*args,**kw):
    sp.run(args,check=True,**kw)


def active(unit):
    result=sp.run(["systemctl","--user","show",unit,"-p","LoadState","-p","ActiveState"],
                  capture_output=True,text=True)
    fields=dict(line.split("=",1) for line in result.stdout.splitlines() if "=" in line)
    if fields.get("LoadState")=="not-found":
        return "inactive"
    if result.returncode or "ActiveState" not in fields:
        raise ValueError("unable to inspect research unit")
    return fields["ActiveState"]


def card_path(path,card,exists=True):
    p=Path(path)
    if not p.is_absolute() or p.resolve()!=p or not p.is_relative_to(card):
        raise ValueError("canonical card path required")
    if exists and not p.exists():
        raise ValueError("required card path missing")
    a=p
    while not a.exists():
        a=a.parent
    if not card.is_mount() or out("findmnt","-rn","-o","TARGET","-T",str(a))!=str(card):
        raise ValueError("card mount mismatch")
    return p


def private_file(path):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("private owner configuration required")
    return path.read_bytes()


def private_dir(path):
    path.mkdir(mode=0o700,exist_ok=True)
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("private owner directory required")
    return path


def atomic(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.chmod(temp,0o600)
        os.replace(temp,path)
        fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temp.unlink(missing_ok=True)


def parse_env(raw):
    result={}
    for key in ("STERLING_UNIFIED_SOURCE_ROOT","STERLING_UNIFIED_PYTHON"):
        lines=re.findall(r"(?m)^[ \t]*"+key+r"=(.*)$",raw)
        if len(lines)!=1:
            raise ValueError("ambiguous research environment")
        values=shlex.split(lines[0],comments=True)
        if len(values)!=1:
            raise ValueError("invalid research environment")
        result[key]=values[0]
    return result


def source(path):
    if out("git","-C",str(path),"status","--porcelain","--untracked-files=no"):
        raise ValueError("tracked research source dirty")
    return out("git","-C",str(path),"rev-parse","HEAD")


def duplicate_capture_timers():
    names=set()
    for args in (("list-unit-files","--type=timer"),("list-timers","--all")):
        for token in out("systemctl","--user",*args,"--no-legend","--no-pager").split():
            if token.endswith(".timer"):
                names.add(token)
    duplicates=[]
    for timer in sorted(names-{TIMER}):
        if "unified" not in timer:
            continue
        service=timer.removesuffix(".timer")+".service"
        command=out("systemctl","--user","show",service,"-p","ExecStart","--value")
        if "run-stepup-unified-on-card.sh" not in command and "scripts.run_stepup_unified_daily" not in command:
            continue
        if active(service) not in ("inactive","failed"):
            raise ValueError("duplicate research service is not inactive")
        duplicates.append(timer)
    return duplicates


def rearm_adopted(day,c,pin,interpreter,work,card):
    d=date.fromisoformat(day)
    now=datetime.now(IST)
    if not now<datetime.combine(d,time(9,9),tzinfo=IST) or (d-now.date()).days not in (0,1):
        raise ValueError("observer requires the next pre-open session")
    if d.weekday()>=5:
        raise ValueError("observer requires weekday")
    state=card_path(c["publish_state_root"],card)
    scope=c["account_scope"]
    if not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid account scope")
    manual=card_path(state/"data"/"stepup-unified-manual"/(scope+".json"),card)
    doc=json.loads(private_file(manual))
    if doc.get("schema")!="stepup-unified-manual-signals-v1" or doc.get("account_scope")!=scope or doc.get("live_execution") is not False:
        raise ValueError("manual adopted settings identity mismatch")
    baseline_path=card_path(c["settings"],card)
    baseline=json.loads(baseline_path.read_bytes())
    settings=doc["settings"]
    overlays={k:settings["friction"].get(k) for k in OVERLAYS}
    if any(not isinstance(v,dict) or not v for v in overlays.values()):
        raise ValueError("all existing adopted overlays required")
    # Refuse to silently change capital, cost, ranking, or other assumptions.
    canonical=lambda x:json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)
    without=lambda s:{**s,"friction":{k:v for k,v in s["friction"].items() if k not in OVERLAYS}}
    if any(baseline["friction"].get(k) is not None for k in OVERLAYS) or canonical(without(baseline))!=canonical(without(settings)):
        raise ValueError("baseline/adopted non-overlay settings differ")
    tag=d.strftime("%Y%m%d")+"-"+c["source_commit"][:12]+"-"+sha256(canonical(settings).encode()).hexdigest()[:8]
    unit="sterling-unified-adopted-"+tag
    if active(unit+".timer")=="active":
        print("ADOPTED_OBSERVER=ALREADY_ARMED")
        return
    old=[]
    listing=out("systemctl","--user","list-timers","--all","--no-legend","--no-pager")
    for line in listing.splitlines():
        for token in line.split():
            if token.startswith("sterling-unified-adopted-"+d.strftime("%Y%m%d")+"-") and token.endswith(".timer") and token!=unit+".timer" and active(token)=="active":
                if active(token.removesuffix(".timer")+".service") not in ("inactive","failed"):
                    raise ValueError("existing adopted observer not inactive")
                old.append(token)
    plans=private_dir(work/"adopted-plans")
    plan_dir=Path(tempfile.mkdtemp(prefix=tag+"-",dir=plans))
    overlays_path=plan_dir/"overlays.json"
    atomic(overlays_path,(json.dumps(overlays,indent=2)+"\n").encode())
    plan=plan_dir/"plan.json"
    output=plan_dir/"observations"
    env={**os.environ,"STERLING_LIVE_EXECUTION":"0",
         "PYTHONPATH":str(pin/"backend")+os.pathsep+str(pin)}
    run(interpreter,"-B","-m","scripts.stepup_unified_batch","--source-root",str(pin),
        "--python",interpreter,"freeze","--day",day,"--baseline",str(baseline_path),
        "--overlays",str(overlays_path),"--output",str(plan),env=env,cwd=pin)
    digest=sha256(plan.read_bytes()).hexdigest()
    run("systemd-run","--user","--unit="+unit,"--on-calendar="+day+" 09:09:00 Asia/Kolkata",
        "--timer-property=AccuracySec=1s","--timer-property=Persistent=false",
        "--property=Type=oneshot","--property=TimeoutStartSec=8h","--property=UMask=0077",
        "--property=Requires=sterling-storage-card.service","--property=After=sterling-storage-card.service",
        "--setenv=STERLING_UNIFIED_SOURCE_ROOT="+str(pin),
        "--setenv=STERLING_UNIFIED_PYTHON="+interpreter,"--setenv=STERLING_LIVE_EXECUTION=0",
        "/usr/bin/bash",str(pin/"scripts/run-stepup-unified-adopted-on-card.sh"),
        "--config",str(work/"config/unified-research.json"),"--plan",str(plan),
        "--plan-sha256",digest,"--output",str(output))
    if active(unit+".timer")!="active":
        raise ValueError("replacement observer timer not active")
    try:
        for timer in old:
            run("systemctl","--user","stop",timer)
    except BaseException:
        run("systemctl","--user","stop",unit+".timer")
        raise
    print("ADOPTED_OBSERVER=ARMED",unit,"LIVE_EXECUTION=FALSE")


def arm_php(day,c,pin,interpreter,card):
    """Source-only service, independent of broker preparation or capture exit."""
    d=date.fromisoformat(day)
    now=datetime.now(IST)
    if (d-now.date()).days not in (0,1) or now>=datetime.combine(d,time(8,59),tzinfo=IST) or d.weekday()>=5:
        raise ValueError("reference requires next pre-open weekday")
    root=card_path(c["php_reference_external_root"],card)
    output=card_path(root/day,card,False)
    if output.exists():
        raise ValueError("reference observations already exist; preserve instead of replacing")
    unit="sterling-unified-php-"+d.strftime("%Y%m%d")+"-"+c["source_commit"][:12]
    old=[]
    for line in out("systemctl","--user","list-timers","--all","--no-legend","--no-pager").splitlines():
        for token in line.split():
            if token.startswith("sterling-unified-php-"+d.strftime("%Y%m%d")+"-") and token.endswith(".timer") and token!=unit+".timer" and active(token)=="active":
                if active(token.removesuffix(".timer")+".service") not in ("inactive","failed"):
                    raise ValueError("existing PHP reference service is not inactive")
                old.append(token)
    if active(unit+".timer")!="active":
        run("systemd-run","--user","--unit="+unit,"--on-calendar="+day+" 08:59:00 Asia/Kolkata",
            "--timer-property=AccuracySec=1s","--timer-property=Persistent=false",
            "--property=Type=oneshot","--property=TimeoutStartSec=8h","--property=UMask=0077",
            "--property=Requires=sterling-storage-card.service","--property=After=sterling-storage-card.service",
            "--setenv=STERLING_UNIFIED_PYTHON="+interpreter,"--setenv=STERLING_LIVE_EXECUTION=0",
            "/usr/bin/bash",str(pin/"scripts/run-stepup-unified-php-on-card.sh"),
            "--output",str(output),"--end",datetime.combine(d,time(15,30),tzinfo=IST).isoformat(),
            "--minimum-free-bytes",str(c["minimum_free_bytes"]),"--authorized")
    if active(unit+".timer")!="active":
        raise ValueError("reference timer not armed")
    for timer in old:
        run("systemctl","--user","stop",timer)
    print("PHP_REFERENCE=ARMED_INDEPENDENT",unit,"LIVE_EXECUTION=FALSE")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--php-reference-authorized",action="store_true",
                   help="operator confirms permitted automated access to the external PHP source")
    p.add_argument("--adopted-day",help="re-freeze existing adopted settings before this session")
    a=p.parse_args()
    os.umask(0o077)
    root=Path.cwd().resolve()
    card=Path(os.environ["STERLING_CARD"])
    work=card_path(os.environ["STERLING_WORK"],card)
    card_path(root,card)
    cfg=card_path(work/"config/unified-research.json",card)
    envfile=card_path(work/"config/unified-research.env",card)
    old_cfg,old_env=private_file(cfg),private_file(envfile)
    c=json.loads(old_cfg)
    e=parse_env(old_env.decode())
    old_pin=card_path(e["STERLING_UNIFIED_SOURCE_ROOT"],card)
    interpreter=e["STERLING_UNIFIED_PYTHON"]
    card_path(Path(interpreter).parent,card)
    if not os.access(interpreter,os.X_OK):
        raise ValueError("research interpreter unavailable")
    target=source(root)
    if target!=out("git","rev-parse","origin/main") or source(old_pin)!=c["source_commit"]:
        raise ValueError("canonical source identity mismatch")
    if c.get("authorized") is not True or c.get("signal_source","original")!="original":
        raise ValueError("authorized original research required")
    if active(SERVICE)!="inactive":
        raise ValueError("research service is not inactive")
    duplicates=duplicate_capture_timers()
    pins=private_dir(work/"source-pins")
    pin=card_path(pins/target,card,False)
    if not pin.exists():
        listing=out("git","ls-tree","-rl",target)
        estimated=sum(int(parts[3]) for line in listing.splitlines()
                      if len(parts:=line.split("\t",1)[0].split())==4 and parts[3].isdigit())
        if shutil.disk_usage(work).free<max(c["minimum_free_bytes"],2**31)+estimated+512*2**20:
            raise ValueError("insufficient card reserve for source pin")
        run("git","worktree","add","--detach",str(pin),target)
    if source(pin)!=target:
        raise ValueError("new pin identity mismatch")
    backup=Path(tempfile.mkdtemp(prefix="research-sync-",dir=cfg.parent))
    atomic(backup/cfg.name,old_cfg)
    atomic(backup/envfile.name,old_env)
    c["source_commit"]=target
    if a.php_reference_authorized:
        c["php_reference_authorized"]=True
    if c.get("php_reference_authorized"):
        c["php_reference_external_root"]=str(private_dir(work/"php-reference"))
    new_env=re.sub(r"(?m)^[ \t]*STERLING_UNIFIED_SOURCE_ROOT=.*$",
                   lambda _: 'STERLING_UNIFIED_SOURCE_ROOT="'+str(pin)+'"',old_env.decode())
    was_active=active(TIMER)=="active"
    new_cfg=(json.dumps(c,indent=2)+"\n").encode()
    new_env=new_env.encode()
    changed=[]
    run("systemctl","--user","stop",TIMER)
    try:
        if active(SERVICE)!="inactive" or cfg.read_bytes()!=old_cfg or envfile.read_bytes()!=old_env:
            raise ValueError("research service or configuration changed")
        for path,before,after in ((cfg,old_cfg,new_cfg),(envfile,old_env,new_env)):
            atomic(path,after)
            changed.append((path,before,after))
        run("bash",str(pin/"scripts/run-stepup-unified-on-card.sh"),"--check",
            env={**os.environ,**e,"STERLING_UNIFIED_SOURCE_ROOT":str(pin),"STERLING_LIVE_EXECUTION":"0"})
    except BaseException:
        for path,before,after in reversed(changed):
            if path.read_bytes()==after:
                atomic(path,before)
            else:
                print("RESEARCH_SYNC_CONCURRENT_CHANGE_PRESERVED",path.name)
        print("RESEARCH_SYNC=FAILED; original configuration backed up")
        raise
    finally:
        if was_active:
            run("systemctl","--user","start",TIMER)
    # Replace stale launcher overrides as well as the environment pin. Keep
    # their prior content for rollback/inspection; no running capture is stopped.
    units=Path.home()/".config/systemd/user"
    for unit,name,data in (
        (SERVICE,"90-pinned-research-launcher.conf",'[Service]\nExecStart=\nExecStart=/usr/bin/bash "'+str(pin/'scripts/run-stepup-unified-on-card.sh')+'"\n'),
        (TIMER,"90-preopen-preparation.conf",'[Timer]\nOnCalendar=\nOnCalendar=Mon..Fri *-*-* 09:00:00 Asia/Kolkata\n')):
        directory=units/(unit+".d")
        directory.mkdir(mode=0o700,exist_ok=True)
        if directory.is_symlink() or directory.stat().st_uid!=os.getuid():
            raise ValueError("unsafe research unit directory")
        path=directory/name
        if path.exists():
            atomic(backup/(unit+"-"+name),path.read_bytes())
        atomic(path,data.encode())
    run("systemctl","--user","daemon-reload")
    if was_active:
        run("systemctl","--user","restart",TIMER)
    for timer in duplicates:
        run("systemctl","--user","stop",timer)
        if out("systemctl","--user","show",timer,"-p","UnitFileState","--value") not in ("transient","generated",""):
            run("systemctl","--user","disable",timer)
    print("CAPTURE_TIMER=CANONICAL",TIMER,"DUPLICATES_DISABLED="+str(len(duplicates)))
    if a.adopted_day:
        rearm_adopted(a.adopted_day,c,pin,interpreter,work,card)
        if c.get("php_reference_authorized"):
            arm_php(a.adopted_day,c,pin,interpreter,card)
    print("RESEARCH_SYNC=COMPLETE",target,"PHP_REFERENCE_AUTHORIZED="+str(c.get("php_reference_authorized",False)),
          "PUBLICATION_ENABLED="+str(bool(c.get("publish_state_root"))),"LIVE_EXECUTION=FALSE")


if __name__=="__main__":
    main()
