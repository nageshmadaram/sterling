"""Operator entry point. Run with the Sterling backend environment and a single enrolled account."""
import argparse
import asyncio
from datetime import date
import json
import os


async def execute(start, end):
    from app.services import db, pcr_historical_replay, pcr_mode_rotation
    from app.services.exchanges.kite import accounts

    enrollment, = json.loads(os.environ[pcr_mode_rotation.ENV])
    owner, account = enrollment["owner"], enrollment["account"]
    db.begin_maintenance_inspection()
    accounts.bootstrap()
    active = accounts.get_active(owner)
    if not active or active.id != account or active.is_paper or not active.connected or not active.token_is_live:
        raise PermissionError("Connect the enrolled Kite account")
    if set(pcr_mode_rotation.enrollment(owner, account)) != set(pcr_mode_rotation.EXTRA):
        raise PermissionError("Research permission unavailable")
    with db.open_existing_readonly(db._DB_PATH) as con:
        sample = con.execute(
            "SELECT DISTINCT exchange, underlying, expiry FROM pcr_board_signals "
            "WHERE owner=? AND account=? AND day BETWEEN ? AND ? AND expiry>day",
            (owner, account, start.isoformat(), end.isoformat())).fetchall()
    if not sample:
        raise ValueError("No historical later-expiry decisions for this sample")
    client = await accounts.acquire_client(active)
    try:
        return await pcr_historical_replay.run(owner, account, client, start, end,
                                               [tuple(row) for row in sample])
    finally:
        await accounts.release_client(account)


if __name__ == "__main__":
    os.environ["STERLING_LIVE_EXECUTION"] = "0"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(execute(args.start, args.end)), indent=2))
