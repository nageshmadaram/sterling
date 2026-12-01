#!/usr/bin/env python3
"""Read-only broker session inventory; outputs no IDs, tokens or credentials."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
import os
import sqlite3
from zoneinfo import ZoneInfo

from app.core.runtime_env import load_sterling_env
load_sterling_env()
from app.core.state_paths import state_path
from app.services.exchanges.kite.session import token_expiry_ms
from app.services import db
from app.engines.apex.research_view import scope_key

IST = ZoneInfo("Asia/Kolkata")
now = datetime.now(IST)
path = Path(db._DB_PATH).resolve(strict=True)
with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as c:
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    columns = {row[1] for row in c.execute("PRAGMA table_info(kite_accounts)")}
    expiry = "a.token_expires_at_ms" if "token_expires_at_ms" in columns else "NULL"
    refresh = "length(coalesce(a.refresh_token_enc,''))>0" if "refresh_token_enc" in columns else "0"
    rows = c.execute(f"""SELECT a.id,a.user_id,a.is_active,a.is_paper,
            length(coalesce(a.api_key,''))>0 AS has_key,
            length(coalesce(a.api_secret_enc,''))>0 AS has_secret,
            length(coalesce(a.access_token_enc,''))>0 AS has_token,
            {refresh} AS renewable,a.last_login_at_ms,{expiry} AS expires,
            u.is_active AS owner_active
        FROM kite_accounts a LEFT JOIN users u ON a.user_id=u.id
        ORDER BY a.id""").fetchall()
    # Exclude virtual accounts using the canonical identity helpers.
    from app.services.exchanges.kite.accounts import is_sim_account
    from types import SimpleNamespace
    real=[row for row in rows if not is_sim_account(SimpleNamespace(id=row["id"],user_id=row["user_id"]))]
    print("Real broker accounts:",len(real))
    for i,row in enumerate(real,1):
        expires=row["expires"] or (token_expiry_ms(row["last_login_at_ms"]) if row["last_login_at_ms"] else None)
        state=("NO_TOKEN" if not row["has_token"] else
               "UNKNOWN_EXPIRY" if expires is None else
               "EXPIRED" if expires<=int(now.timestamp()*1000) else "WITHIN_VALIDITY_WINDOW")
        print(f"Account {i}: active={bool(row['is_active'])} owner_active={bool(row['owner_active'])} "
              f"legacy_paper={bool(row['is_paper'])} credentials={bool(row['has_key'] and row['has_secret'])} "
              f"renewable={bool(row['renewable'])} token_state={state}")
        if expires:
            print("  Window ends:",datetime.fromtimestamp(expires/1000,IST).isoformat())
        if row["is_active"] and row["owner_active"]:
            from app.services import apex_signal_history as history
            scope=scope_key(row["user_id"],row["id"])
            records,total=history.read(scope,now.date(),limit=1)
            evidence=history.coverage(scope,now.date()) if hasattr(history,"coverage") else None
            print("  Today's persisted signals:",total)
            print("  Coverage:",evidence["state"] if evidence else "UNKNOWN")
            if evidence:
                print("  Observed frames:",evidence["frames"])
                print("  Last reason:",evidence["last_reason"])
print("Local token validity does not prove broker acceptance.")
print("No login, token refresh, order, or database write performed.")
