"""Shared local StepUp Next quote admission, never broker order admission.

Scanner and isolated recorder run under the same Unix user. The kernel lock
survives neither process exit nor a reboot; only a small timing record remains
in the user's runtime directory. No market observations are written here.
"""
from app.services import scanner_reads
import asyncio
import fcntl
import os
import re
import stat
import time
from pathlib import Path

MIN_INTERVAL=1.1
COOLDOWN=60
LOCK_TIMEOUT=5


def _open(scope):
    if not isinstance(scope,str) or not re.fullmatch(r"[0-9a-f]{24}",scope):
        raise ValueError("invalid StepUp quote scope")
    base=Path("/run/user")/str(os.getuid())
    info=base.stat()
    if info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise RuntimeError("STEPUP_SHARED_RUNTIME_DIRECTORY_UNSAFE")
    directory=base/"sterling-stepup-quotes"
    directory.mkdir(mode=0o700,exist_ok=True)
    dfd=os.open(directory,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        info=os.fstat(dfd)
        if info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise RuntimeError("STEPUP_SHARED_QUOTE_DIRECTORY_UNSAFE")
        fd=os.open(scope+".lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600,dir_fd=dfd)
        info=os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            os.close(fd)
            raise RuntimeError("STEPUP_SHARED_QUOTE_LOCK_UNSAFE")
        return fd
    finally:
        os.close(dfd)


def _read(fd):
    raw=os.pread(fd,128,0)
    if not raw:
        return 0
    try:
        value=float(raw)
    except ValueError as exc:
        raise RuntimeError("STEPUP_SHARED_QUOTE_CLOCK_INVALID") from exc
    if not 0<=value<=time.monotonic()+COOLDOWN+2:
        raise RuntimeError("STEPUP_SHARED_QUOTE_CLOCK_INVALID")
    return value


def _write(fd,value):
    data=("%.9f"%value).encode("ascii")
    if os.pwrite(fd,data,0)!=len(data):
        raise OSError("incomplete StepUp quote clock write")
    os.ftruncate(fd,len(data))


async def quote(client,scope,keys,*,timeout=10):
    """Serialize participating processes and pace request starts by account.

    The lock remains held through the response. Other strategies and other
    hosts are outside this contract; reported 429s enforce a shared cooldown.
    """
    if not keys or len(keys)>500 or len(set(keys))!=len(keys):
        raise ValueError("invalid StepUp quote batch")
    fd=_open(scope)
    try:
        deadline=time.monotonic()+LOCK_TIMEOUT
        while True:
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic()>=deadline:
                    raise RuntimeError("STEPUP_SHARED_QUOTE_BUSY")
                await asyncio.sleep(.1)
        wait=_read(fd)-time.monotonic()
        if wait>MIN_INTERVAL+0.1:
            raise RuntimeError("STEPUP_QUOTE_COOLDOWN")
        if wait>0:
            await asyncio.sleep(wait)
        _write(fd,time.monotonic()+MIN_INTERVAL)
        try:
            return await asyncio.wait_for(scanner_reads.quotes(client, keys),timeout=timeout)
        except Exception as exc:
            if (getattr(exc,"status_code",None)==429 or "429" in str(exc)
                    or "rate limit" in str(exc).lower()):
                _write(fd,time.monotonic()+COOLDOWN)
            raise
    finally:
        os.close(fd)
