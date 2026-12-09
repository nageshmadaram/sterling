"""Synthetic tests of evidence preservation, not author-trade replay."""
import gzip
import json
from datetime import date

import pytest

from app.engines.ort_reference import Bar, Contract, parse_bars
from app.services.ort_evidence import capture_payload, load_capture, save_capture

DAY=date(2026,9,11)


def fixture():
    bars={555:Bar(555,10,12,9,11)}
    contracts=[Contract("BFO:TEST100CE",1,100,"2026-09-17","CE")]
    return capture_payload(market="SENSEX",day=DAY,cutoff=560,
                           spot_token=99,contracts=contracts,spot=bars,
                           histories={1:bars},coverage=["OPTION_HISTORY_UNAVAILABLE"])


def test_round_trip_and_idempotence(tmp_path):
    payload=fixture()
    root=tmp_path/"private"
    digest=save_capture(payload,root)
    assert save_capture(payload,root)==digest
    path=root/(digest+".json.gz")
    assert load_capture(path)==payload
    assert len(list(root.iterdir()))==1
    assert path.stat().st_mode & 0o077 == 0
    assert parse_bars(payload["histories"]["1"],DAY,560)[555].close==11
    assert payload["capture_coverage"]==["OPTION_HISTORY_UNAVAILABLE"]


def test_changed_evidence_creates_new_capture(tmp_path):
    payload=fixture()
    first=save_capture(payload,tmp_path)
    payload["capture_coverage"]=[]
    second=save_capture(payload,tmp_path)
    assert first!=second
    assert load_capture(tmp_path/(first+".json.gz"))["capture_coverage"]
    assert len(list(tmp_path.iterdir()))==2


def test_corrupt_capture_rejected(tmp_path):
    payload=fixture()
    digest=save_capture(payload,tmp_path)
    path=tmp_path/(digest+".json.gz")
    path.write_bytes(gzip.compress(json.dumps({"schema":"ORT_CAPTURE_1"}).encode()))
    with pytest.raises(ValueError):
        load_capture(path)
    with pytest.raises(ValueError):
        save_capture(payload,tmp_path)


def test_non_private_directory_rejected(tmp_path):
    tmp_path.chmod(0o755)
    with pytest.raises(PermissionError):
        save_capture(fixture(),tmp_path)


def test_no_credentials_or_account_fields():
    payload=fixture()
    assert not {"account","account_id","owner","access_token","api_key","orders"} & payload.keys()
    assert payload["contracts"][0]["expiry"]=="2026-09-17"
    assert payload["contracts"][0]["token"]==1
