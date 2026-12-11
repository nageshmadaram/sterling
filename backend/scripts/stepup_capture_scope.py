"""Explicit, credential-free account scoping for research collectors."""
import hashlib
import re


def account_scope(account):
    return hashlib.sha256(
        (str(account.user_id)+chr(0)+str(account.id)).encode("utf-8")
    ).hexdigest()[:24]


def select_account(accounts, expected_scope=None):
    candidates=list(accounts)
    if expected_scope is not None:
        if not re.fullmatch(r"[0-9a-f]{24}",expected_scope):
            raise ValueError("invalid research account scope")
        candidates=[a for a in candidates if account_scope(a)==expected_scope]
        if len(candidates)!=1:
            raise ValueError("exactly one matching account required")
    eligible=[a for a in candidates if a.is_active and not a.is_paper
              and not getattr(a,"is_sim",False) and a.access_token_enc
              and a.connected and a.token_is_live is True]
    if len(eligible)!=1:
        raise ValueError("exactly one scoped eligible real broker account required; reconnect or specify scope")
    return eligible[0]
