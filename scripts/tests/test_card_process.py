"""Process environment and pre-allocation checks without a real mounted card."""
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import sterling_card_exec as launcher


def test_process_environment_replaces_root_defaults(tmp_path):
    inherited={"HOME":"/operator","TMPDIR":"/tmp","PYTHONHOME":"/usr",
               "XDG_CACHE_HOME":"/root/cache","STERLING_LIVE_EXECUTION":"0"}
    env=launcher.process_environment(tmp_path,inherited)
    for key in ("TMPDIR","TMP","TEMP","SQLITE_TMPDIR","JOBLIB_TEMP_FOLDER",
                "XDG_CACHE_HOME","PIP_CACHE_DIR","npm_config_cache","MPLCONFIGDIR",
                "XDG_DATA_HOME","XDG_STATE_HOME","PYTHONUSERBASE","PYTHONPYCACHEPREFIX"):
        assert Path(env[key]).is_relative_to(tmp_path)
    assert env["HOME"]=="/operator"
    assert env["STERLING_LIVE_EXECUTION"]=="0"
    assert env["PYTHONNOUSERSITE"]=="1" and "PYTHONHOME" not in env
    assert inherited["TMPDIR"]=="/tmp"


@pytest.mark.parametrize("exit_code",[0,1])
def test_launch_uses_private_card_scratch_and_propagates_status(tmp_path,monkeypatch,exit_code):
    root=tmp_path/"workspace"
    root.mkdir()
    venv=root/"backend/.venv"
    exe=venv/"bin/python"
    exe.parent.mkdir(parents=True)
    exe.write_text("synthetic")
    exe.chmod(0o700)
    (venv/"pyvenv.cfg").write_text("test")
    checked=[]
    scratch=[]
    def verify(config,paths):
        checked.extend(paths)
        assert all(p.is_relative_to(root) for p in paths)
    monkeypatch.setattr(launcher,"require_workspace_paths",verify)
    def run(cmd,**kwargs):
        assert cmd==[str(exe),"-m","test"]
        assert kwargs["cwd"]==root
        env=kwargs["env"]
        parent=Path(env["TMPDIR"]).parent
        assert parent.parent==root/".runtime/card-process"
        assert all((parent/name).is_dir() for name in ("tmp","cache","data","state","userbase"))
        scratch.append(parent)
        return SimpleNamespace(returncode=exit_code)
    monkeypatch.setattr(launcher.subprocess,"run",run)
    assert launcher.launch({},root,exe,["-m","test"],inherited={})==exit_code
    assert checked and len(scratch)==1 and not scratch[0].exists()


def test_guard_refusal_precedes_workspace_creation(tmp_path,monkeypatch):
    root=tmp_path/"workspace"
    root.mkdir()
    venv=root/"backend/.venv"
    exe=venv/"bin/python"
    exe.parent.mkdir(parents=True)
    exe.write_text("synthetic")
    exe.chmod(0o700)
    (venv/"pyvenv.cfg").write_text("test")
    def reject(*args):
        raise launcher.StorageError("root or unavailable card")
    monkeypatch.setattr(launcher,"require_workspace_paths",reject)
    with pytest.raises(launcher.StorageError,match="root or unavailable"):
        launcher.launch({},root,exe,["-m","test"],inherited={})
    assert not (root/".runtime").exists()
