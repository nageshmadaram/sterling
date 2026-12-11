from types import SimpleNamespace
import hashlib
import pytest
from scripts.stepup_capture_scope import account_scope,select_account


def account(id):
    return SimpleNamespace(id=id,user_id="owner",is_active=True,is_paper=False,
        is_sim=False,access_token_enc="encrypted",connected=True,token_is_live=True)


def test_scope_uses_exact_null_separator_and_resolves_multiple_accounts():
    a,b=account("a"),account("b")
    assert account_scope(a)==hashlib.sha256(b"owner\x00a").hexdigest()[:24]
    with pytest.raises(ValueError):
        select_account([a,b])
    assert select_account([a,b],account_scope(b)) is b


def test_expired_or_wrong_scope_fails_closed():
    a=account("a")
    a.token_is_live=False
    with pytest.raises(ValueError):
        select_account([a],account_scope(a))
    with pytest.raises(ValueError):
        select_account([a],"0"*24)
