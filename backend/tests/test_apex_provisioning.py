import sqlite3
from contextlib import closing

from app.engines.apex.provisioning import audit, journal_state


def test_unconfigured_audit_does_not_create_files(tmp_path):
    assert audit({}) == {
        "config": "NOT_CONFIGURED", "db": "NOT_CONFIGURED", "validation": "NOT_CONFIGURED"}
    path = tmp_path/"new"/"apex.sqlite"
    assert journal_state(path) == "NOT_CREATED"
    assert not path.parent.exists()


def test_unrelated_database_is_not_initialized(tmp_path):
    path = tmp_path/"primary.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE positions (id INTEGER)")
    before = path.read_bytes()
    assert journal_state(path) == "WRONG_JOURNAL_SCHEMA"
    assert path.read_bytes() == before


def test_existing_apex_journal_is_recognized(tmp_path):
    from app.engines.apex.journal import Journal
    path = tmp_path/"apex.sqlite"
    Journal(path)
    assert journal_state(path) == "PRESENT"


def test_declaration_and_legacy_conflict(tmp_path):
    config = tmp_path/"config.json"
    config.write_text('{"owner":"owner","account":"account","settings":{}}')
    env = {"STERLING_APEX_CONFIG": str(config), "STERLING_APEX_DB": str(tmp_path/"new.sqlite")}
    assert audit(env)["config"] == "PRESENT"
    assert audit(env)["db"] == "NOT_CREATED"
    env["STERLING_POINTGUARD_CONFIG"] = "another.json"
    assert audit(env)["config"] == "CONFLICT"


def test_symlink_and_colliding_path_are_refused(tmp_path):
    config = tmp_path/"config.json"
    config.write_text("{}")
    link = tmp_path/"journal.sqlite"
    link.symlink_to(config)
    assert journal_state(link) == "SYMLINK_REFUSED"
    assert audit({"STERLING_APEX_CONFIG":str(config),"STERLING_APEX_DB":str(config)})["db"] == "PATH_COLLISION"


def test_declaration_bounds_and_hard_link_collision(tmp_path):
    import os
    from app.engines.apex.provisioning import MAX_DECLARATION_BYTES
    config = tmp_path/"config.json"
    config.write_text("[]")
    env = {"STERLING_APEX_CONFIG":str(config)}
    assert audit(env)["config"] == "INVALID_DECLARATION"
    config.write_bytes(b" "*(MAX_DECLARATION_BYTES+1))
    assert audit(env)["config"] == "DECLARATION_TOO_LARGE"
    config.write_text('{"owner":"o","account":"a","settings":{}}')
    alias = tmp_path/"alias.sqlite"
    os.link(config,alias)
    env["STERLING_APEX_DB"] = str(alias)
    assert audit(env)["db"] == "PATH_COLLISION"


def test_mixed_main_database_rejected_even_with_journal_tables(tmp_path):
    from app.engines.apex.journal import Journal
    path = tmp_path/"mixed.sqlite"
    Journal(path)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE positions (id INTEGER)")
    assert journal_state(path) == "WRONG_JOURNAL_SCHEMA"


def test_binding_plan_requires_explicit_new_journal_and_preserves_files(tmp_path):
    import json
    import pytest
    from app.engines.apex.provision_plan import prepare
    config = tmp_path / "config.json"
    journal = tmp_path / "new.sqlite"
    cfg = {
        "owner":"fixture", "account":"fixture", "research_experiment_id":"fixture",
        "discovery":{"source":"kite"},
        "settings":{"rules":{"min_velocity":"0.5","min_underlying_return":"0.001",
            "min_volume_delta":1,"max_spread":"0.5","max_chase_points":"2",
            "max_loss_inr":"500","stop_points":"0.5"},
            "max_age_ms":1000,"max_exchange_age_ms":2000,"max_gap_ms":1000,
            "max_friction":"0.5","entry_delay_ms":100,"exit_delay_ms":100,
            "horizon_ms":10000,"trail_distance":"0.5","adverse_points":"0",
            "round_trip_cost_inr":"50"},
        "capital_inr":"50000","daily_loss_limit_inr":"10000","max_trades":2,
    }
    config.write_text(json.dumps(cfg))
    before = config.read_bytes()
    with pytest.raises(ValueError, match="Journal: NOT_CREATED"):
        prepare(config, journal)
    env, states = prepare(config,journal,new_journal=True)
    assert env["STERLING_APEX_CONFIG"] == str(config)
    assert env["STERLING_APEX_DB"] == str(journal)
    assert states["db"] == "NOT_CREATED"
    assert config.read_bytes() == before and not journal.exists()
    cfg["capital_inr"] = "bad"
    config.write_text(json.dumps(cfg))
    with pytest.raises(ValueError):
        prepare(config,journal,new_journal=True)
