import asyncio
import pytest
from app.services import pcr_stream_job as jobs, research_workspace as store


def test_repeat_runs_exact_budget_and_rejects_cross_account(monkeypatch):
    async def run():
        monkeypatch.setattr(jobs,"_jobs",{})
        g={"repeat":{"cycles":2,"interval_seconds":35},"valid_until_ms":jobs.now_ms()+600000,"contracts":[{}]}
        monkeypatch.setattr(jobs.pipeline,"permission",lambda *_:g)
        async def check():pass
        async def pause(*_):pass
        monkeypatch.setattr(jobs,"_pause",pause)
        calls=[]
        async def cycle():
            calls.append(1)
            return {"account_id":"a","capture_id":str(len(calls))*32,"state":"completed",
                    "enrolled":1,"saved":1,"qualified":False,"live_entry_authorized":False}
        x=await jobs.start("u","a",g,cycle,check,lambda *_:True)
        assert jobs.status("u","b") is None
        with pytest.raises(store.ResearchError):
            await jobs.start("u","a",g,cycle,check,lambda *_:True)
        await asyncio.gather(*list(jobs._tasks))
        result=jobs.status("u","a")
        assert result["state"]=="completed" and result["completed"]==2 and len(calls)==2
        assert result["job_id"]==x["job_id"] and result["live_entry_authorized"] is False
    asyncio.run(run())


def test_stop_before_next_cycle_and_no_retry_on_failure(monkeypatch):
    async def run():
        monkeypatch.setattr(jobs,"_jobs",{})
        g={"repeat":{"cycles":3,"interval_seconds":35},"valid_until_ms":jobs.now_ms()+600000,"contracts":[{}]}
        monkeypatch.setattr(jobs.pipeline,"permission",lambda *_:g)
        async def check():pass
        calls=[]
        async def cycle():
            calls.append(1)
            jobs.stop("u","a",jobs._jobs["u"].identity)
            return {"account_id":"a","capture_id":"1"*32,"state":"completed","enrolled":1,"saved":1,
                    "qualified":False,"live_entry_authorized":False}
        await jobs.start("u","a",g,cycle,check,lambda *_:True)
        await asyncio.gather(*list(jobs._tasks))
        assert jobs.status("u","a")["state"]=="stopped" and len(calls)==1
        async def fail():
            calls.append(2)
            raise RuntimeError("test")
        await jobs.start("v","a",g,fail,check,lambda *_:True)
        await asyncio.gather(*list(jobs._tasks))
        assert jobs.status("v","a")["state"]=="interrupted" and calls==[1,2]
    asyncio.run(run())
