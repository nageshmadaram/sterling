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
