"""Fail-closed regression tests for the static frontend-only release gate.

Run: python -m pytest -q scripts/tests/test_frontend_only_promotion.py
No services, broker API or remote network are used.
"""
import importlib.util
import io
import json
import urllib.error
import subprocess
from pathlib import Path

import pytest

SOURCE=Path(__file__).resolve().parents[1]/"sterling_stack.py"
spec=importlib.util.spec_from_file_location("ui_only_publisher_test",SOURCE)
stack=importlib.util.module_from_spec(spec)
spec.loader.exec_module(stack)


@pytest.mark.parametrize('setting,force,expected',[(None,False,True),('0',False,False),('0',True,False)])
def test_deployment_notification_optout_prevents_dispatch(monkeypatch,setting,force,expected):
    if setting is None:monkeypatch.delenv('STERLING_DEPLOY_NOTIFY',raising=False)
    else:monkeypatch.setenv('STERLING_DEPLOY_NOTIFY',setting)
    manager=object.__new__(stack.Stack);manager.python=Path('/runtime/python')
    calls=[]
    monkeypatch.setattr(stack.subprocess,'Popen',lambda command,**kwargs:calls.append(command))
    manager.notify_deployment('a'*40,force=force)
    assert bool(calls) is expected
    if expected:assert calls[0]==[str(manager.python),str(stack.ROOT/'scripts/notify_deployment.py'),'a'*40]


@pytest.mark.parametrize('variant',['entrypoint','module','wrong-cwd','wrong-uid','wrong-app','other-command','missing','ambiguous'])
def test_backend_process_observation_requires_this_checkout_and_uid(tmp_path,monkeypatch,variant):
    repo=tmp_path/'repo';(repo/'backend').mkdir(parents=True)
    proc_root=tmp_path/'proc';proc=proc_root/'123';proc.mkdir(parents=True)
    (proc/'cwd').symlink_to(repo/'backend' if variant!='wrong-cwd' else tmp_path)
    argv=['/runtime/bin/python3.12','/runtime/bin/uvicorn','main:app','--port','8000']
    if variant=='module':argv=['/runtime/bin/python','-m','uvicorn','main:app']
    if variant=='wrong-app':argv[2]='other:app'
    if variant=='other-command':argv=['node','main:app']
    (proc/'cmdline').write_bytes(b'\x00'.join(part.encode() for part in argv)+b'\x00')
    monkeypatch.setattr(stack,'ROOT',repo)
    if variant=='wrong-uid':monkeypatch.setattr(stack.os,'getuid',lambda:proc.stat().st_uid+1)
    if variant=='missing':(proc/'cmdline').unlink()
    monkeypatch.setattr(stack,'_gateway_listener_pids',lambda port:[123,124] if variant=='ambiguous' else [123])
    original=stack._is_own_backend_process
    monkeypatch.setattr(stack,'_is_own_backend_process',lambda pid:original(pid,proc_root=proc_root))
    assert stack._verified_backend_listener_pids()==([123] if variant in {'entrypoint','module'} else [])


@pytest.mark.parametrize('verified,healthy,error',[
    (True,True,'BACKEND_OWNERSHIP_UNVERIFIED'),
    (True,True,'EXTERNAL_SUPERVISOR_RECOVERY_PENDING'),
    (True,True,'OTHER_BACKEND_WARNING'),
    (False,True,'BACKEND_OWNERSHIP_UNVERIFIED'),
    (True,False,'BACKEND_OWNERSHIP_UNVERIFIED'),
])
def test_backend_observation_refreshes_pid_without_supervisor_authority(monkeypatch,verified,healthy,error):
    manager=object.__new__(stack.Stack)
    manager.status={'backend_error':error};manager.backend_owned=False;manager.adopted_backend_pids=[122]
    manager.publisher=type('Publisher',(),{'current':lambda self:'ui-sha'})()
    monkeypatch.setattr(stack,'backend_runtime_sha',lambda:'backend-sha')
    monkeypatch.setattr(stack,'backend_ui_skew',lambda *args:False)
    monkeypatch.setattr(stack,'_verified_backend_listener_pids',lambda:[123] if verified else [])
    monkeypatch.setattr(stack,'_backend_http_ready',lambda:healthy)
    manager.observe_backend()
    assert manager.backend_owned is False
    assert manager.status['backend_process_verified'] is (verified and healthy)
    assert manager.adopted_backend_pids==([123] if verified and healthy else [122])
    assert manager.status.get('backend_error')==(None if verified and healthy and error in stack._TRANSIENT_BACKEND_ERRORS else error)


@pytest.mark.parametrize('verified,healthy,running',[(True,True,True),(False,True,True),(True,False,True),(True,True,False)])
def test_live_status_rechecks_backend_ownership_warning(monkeypatch,verified,healthy,running):
    monkeypatch.setattr(stack,'_managed_web_owns_port',lambda state:False)
    monkeypatch.setattr(stack,'_backend_listener_present',lambda:True)
    monkeypatch.setattr(stack,'_backend_http_ready',lambda:healthy)
    monkeypatch.setattr(stack,'_verified_backend_listener_pids',lambda:[123] if verified else [])
    state={'manager_pid':1234,'backend_error':'BACKEND_OWNERSHIP_UNVERIFIED','phase':'ready'}
    result=stack.live_presentation_status(state,running)
    assert result.get('backend_error')==(None if verified and healthy and running else 'BACKEND_OWNERSHIP_UNVERIFIED')
    assert state['backend_error']=='BACKEND_OWNERSHIP_UNVERIFIED'

CONTRACT_FILES=[
 "frontend/vite.config.ts",
 "frontend/buildBackendFingerprint.ts",
 "frontend/src/utils/api.ts",
 "frontend/src/appearance/preferences.ts",
]


def git(repo,*args):
    p=subprocess.run(["git","-C",str(repo),*args],
                     check=True,capture_output=True,text=True,timeout=15)
    return p.stdout.strip()


def commit(repo,message):
    git(repo,"add","-A")
    git(repo,"commit","-qm",message)
    return git(repo,"rev-parse","HEAD")


def write(repo,path,body):
    file=repo/path
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(body,encoding="utf-8")


@pytest.fixture
def history(tmp_path,monkeypatch):
    repo=tmp_path/"repo"
    repo.mkdir()
    git(repo,"init","-q")
    git(repo,"config","user.name","Test")
    git(repo,"config","user.email","test@example.com")
    write(repo,"backend/main.py","API='sterling-api-v1'\n")
    write(repo,"backend/app/core/config.py","SAFE=True\n")
    write(repo,"backend/app/media_templates/tv.html","<html>original TV</html>\n")
    write(repo,"backend/app/media_templates/radio.html","<html>original Radio</html>\n")
    # The running backend's Git commit had an OLD publisher while the
    # one-shot recovery script runs the newly reviewed publisher. Cover the
    # exact situation that failed on the operator's Zenbook.
    write(repo,"scripts/sterling_stack.py","# old installed presenter\n")
    write(repo,"scripts/snapback_secret_scan.sh","#!/bin/sh\nexit 0\n")
    write(repo,"frontend/src/styles/workspace.css",".before{}\n")
    for item in CONTRACT_FILES:
        write(repo,item,"original-"+item+"\n")
    old=commit(repo,"baseline backend and UI")
    write(repo,"scripts/sterling_stack.py",SOURCE.read_text())
    write(repo,".gitignore","**/.env.runtime\n")
    write(repo,"frontend/src/styles/workspace.css",".after{}\n")
    write(repo,"docs/release.md","Frontend-only source update.\n")
    write(repo,"scripts/snapback_secret_scan.sh","#!/bin/sh\nexit 1\n")
    write(repo,"scripts/promote_prebuilt_ui.sh","#!/bin/bash\nexit 0\n")
    new=commit(repo,"UI and nonruntime changes")
    monkeypatch.setattr(stack,"ROOT",repo)
    monkeypatch.setattr(stack,'_verified_backend_listener_pids',lambda:[123])
    monkeypatch.setattr(stack,'_backend_http_ready',lambda:True)
    yield repo,old,new


@pytest.mark.parametrize('path', sorted(stack._BACKEND_PRESENTATION_TEMPLATES))
def test_allows_live_installed_media_html_without_backend_restart(history,path):
    repo, old, _ = history
    write(repo,path,'<html><body>Reviewed media release</body></html>\n')
    target=commit(repo,'reviewed protected media presentation template')
    assert stack.frontend_only_release_compatible(target,old) is True


@pytest.mark.parametrize('mutation',['missing','modified','symlink'])
def test_media_template_requires_exact_non_symlink_installed_blob(history,mutation,capsys):
    repo, old, _ = history
    path='backend/app/media_templates/tv.html'
    write(repo,path,'<html>version one</html>\n')
    target=commit(repo,'reviewed media document')
    installed=repo/path
    if mutation=='missing': installed.unlink()
    elif mutation=='modified': installed.write_text('<html>different</html>\n')
    else:
        installed.unlink()
        installed.symlink_to(repo/'backend/main.py')
    assert stack.frontend_only_release_compatible(target,old) is False
    assert 'MEDIA_TEMPLATE_' in capsys.readouterr().out


def test_media_template_requires_verified_running_backend(history,monkeypatch,capsys):
    repo,old,_=history
    write(repo,'backend/app/media_templates/tv.html','<html>reviewed new TV</html>\n')
    target=commit(repo,'media only')
    monkeypatch.setattr(stack,'_verified_backend_listener_pids',lambda:[])
    assert stack.frontend_only_release_compatible(target,old) is False
    assert 'MEDIA_BACKEND_OWNERSHIP_UNVERIFIED' in capsys.readouterr().out


def test_media_template_exemption_never_hides_backend_python_change(history):
    repo,old,_=history
    write(repo,'backend/app/media_templates/radio.html','<html>radio</html>\n')
    write(repo,'backend/app/api/v1/endpoints/media.py','AUTH_DISABLED=True\n')
    target=commit(repo,'media plus unauthorized route code')
    assert stack.frontend_only_release_compatible(target,old) is False


def test_media_template_exemption_does_not_allow_git_symlink(history):
    repo,old,_=history
    path=repo/'backend/app/media_templates/tv.html'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.unlink()
    path.symlink_to(repo/'backend/main.py')
    target=commit(repo,'media template symlink')
    assert stack.frontend_only_release_compatible(target,old) is False


def test_allows_only_proven_unchanged_backend_and_contract(history,capsys):
    _,old,new=history
    assert stack.backend_ui_skew(new,old)=="backend_older"
    assert stack.frontend_only_release_compatible(new,old) is True
    assert "VERIFIED" in capsys.readouterr().out
    assert stack.frontend_only_release_compatible(old,new) is False


@pytest.mark.parametrize("changed_path",[
    "backend/main.py",
    "backend/app/core/config.py",
    "backend/requirements.lock.txt",
    "backend/config/runtime.json",
    "backend/tests/conftest.py",
    "backend/tests/unreviewed.py",
    "frontend/vite.config.ts",
    "frontend/buildBackendFingerprint.ts",
    "frontend/src/utils/api.ts",
    "frontend/src/appearance/preferences.ts",
    "scripts/serve_frontend.mjs",
    "deploy/systemd/sterling-backend.service",
    "mobile/src/services/preferences.ts",
])
def test_refuses_backend_contract_or_nonpresentation_delta(history,changed_path):
    repo,old,_=history
    write(repo,changed_path,"changed runtime or contract\n")
    target=commit(repo,"unsafe change "+changed_path)
    assert stack.frontend_only_release_compatible(target,old) is False


@pytest.mark.parametrize('path',sorted(stack._BACKEND_NONRUNTIME_TEST_FILES)+[
    '.travis.yml', 'scripts/travis_pr_gate.py', 'scripts/tests/test_travis_pr_gate.py',
    'scripts/deploy_presentation.sh', 'DEPLOYMENT.md',
    'scripts/tests/mfa_gateway.test.mjs',
])
def test_reviewed_test_and_ci_only_changes_preserve_runtime_proof(history,path):
    repo,old,_=history
    write(repo,path,'# reviewed offline test or CI change\n')
    target=commit(repo,'test-only change alongside frontend')
    assert stack.frontend_only_release_compatible(target,old) is True


def test_snapback_scheduler_offline_test_never_masks_runtime_change(history):
    repo, old, _ = history
    test_path = 'backend/tests/unit/test_snapback_ops_scheduler.py'
    write(repo, test_path, '# offline unit test update; not imported by backend\\n')
    safe = commit(repo, 'frontend and offline scheduler test only')
    assert stack.frontend_only_release_compatible(safe, old) is True

    # A mixed change must still be blocked. The exemption is exact-path,
    # never the whole backend/tests directory or the running backend.
    write(repo, 'backend/app/services/snapback_ops_scheduler.py', 'UNREVIEWED=True\\n')
    unsafe = commit(repo, 'runtime scheduler also changed')
    assert stack.frontend_only_release_compatible(unsafe, old) is False


def test_test_change_never_masks_runtime_change(history):
    repo,old,_=history
    write(repo,'backend/tests/test_pull_request_report.py','# test update\n')
    write(repo,'backend/app/core/config.py','SAFE=False\n')
    target=commit(repo,'mixed test and runtime delta')
    assert stack.frontend_only_release_compatible(target,old) is False


def test_reviewed_test_path_cannot_be_a_symlink(history):
    repo,old,_=history
    path=repo/'backend/tests/test_pull_request_report.py'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.symlink_to('../app/core/config.py')
    target=commit(repo,'test path replaced by link')
    assert stack.frontend_only_release_compatible(target,old) is False


@pytest.mark.parametrize("path",[
    "mobile/app/(tabs)/_layout.tsx",
    "mobile/package.json",
    "mobile/package-lock.json",
])
def test_native_only_artifacts_do_not_block_web_publication(history,path):
    repo,old,_=history
    write(repo,path,"native-only artifact\n")
    target=commit(repo,"native artifact alongside web changes")
    assert stack.frontend_only_release_compatible(target,old) is True


def test_refuses_unreviewed_publisher_code_change(history,capsys):
    repo,old,_=history
    write(repo,"scripts/sterling_stack.py","print('unreviewed supervisor')\n")
    target=commit(repo,"unreviewed manager change")
    assert stack.frontend_only_release_compatible(target,old) is False
    assert "LOADED_MANAGER_SOURCE_MISMATCH" in capsys.readouterr().out


def test_refuses_unknown_commits_and_unrelated_history(history):
    repo,old,new=history
    assert stack.frontend_only_release_compatible(new,"f"*40) is False
    assert stack.frontend_only_release_compatible(new,"") is False
    assert stack.frontend_only_release_compatible("missing",old) is False
    git(repo,"checkout","--orphan","unrelated")
    git(repo,"rm","-rfq",".")
    write(repo,"backend/main.py","API='sterling-api-v1'\n")
    write(repo,"backend/app/core/config.py","SAFE=True\n")
    for item in CONTRACT_FILES:
        write(repo,item,"original-"+item+"\n")
    write(repo,"frontend/src/styles/workspace.css",".unrelated{}\n")
    separate=commit(repo,"unrelated history")
    assert stack.frontend_only_release_compatible(separate,old) is False


@pytest.mark.parametrize("prior_release", [True, False])
def test_publisher_promotes_frontend_only_without_restart(history,monkeypatch,tmp_path,prior_release):
    repo,old,new=history
    monkeypatch.setattr(stack,"STATE",tmp_path/"state")
    monkeypatch.delenv("STERLING_PUBLISH_ALLOW_BACKEND_SKEW",raising=False)
    publisher=stack.CommittedFrontend("main")
    publisher.releases.mkdir(parents=True)
    for sha in (old,new):
        (publisher.releases/sha).mkdir()
        (publisher.releases/sha/"index.html").write_text("<div id='root'></div>")
        (publisher.releases/sha/"sterling-build.json").write_text('{"sha":"'+sha+'"}')
        (publisher.releases/sha/"sterling-changelog.json").write_text('{"buildSha":"'+sha+'"}')
    if prior_release:
        publisher.pointer.symlink_to(publisher.releases/old,target_is_directory=True)
    monkeypatch.setattr(publisher,"resolve_commit",lambda:new)
    monkeypatch.setattr(stack,"backend_runtime_sha",lambda:old)
    called=[]
    monkeypatch.setattr(stack,"backend_safe_to_restart",lambda:called.append("restart"),raising=False)
    assert publisher.publish()==(new,True)
    assert publisher.current()==new
    assert called==[]
    import json
    proof=json.loads(publisher.manifest.read_text())['compatibility_proof']
    assert proof['status']==('verified' if prior_release else 'not_checked')
    assert proof['method']==('immutable_source' if prior_release else 'first_release')
    assert (proof['frontend_sha'],proof['backend_sha'])==(new,old if prior_release else None)
    assert proof['publisher_source_sha256']==stack._LOADED_MANAGER_SHA256


def test_publisher_blocks_backend_change_and_keeps_previous_ui(history,monkeypatch,tmp_path):
    repo,old,_=history
    write(repo,"backend/app/core/config.py","SAFE=False\n")
    target=commit(repo,"backend changed")
    monkeypatch.setattr(stack,"STATE",tmp_path/"state")
    monkeypatch.delenv("STERLING_PUBLISH_ALLOW_BACKEND_SKEW",raising=False)
    publisher=stack.CommittedFrontend("main")
    publisher.releases.mkdir(parents=True)
    for sha in (old,target):
        (publisher.releases/sha).mkdir()
        (publisher.releases/sha/"index.html").write_text("<div id='root'></div>")
        (publisher.releases/sha/"sterling-build.json").write_text('{"sha":"'+sha+'"}')
        (publisher.releases/sha/"sterling-changelog.json").write_text('{"buildSha":"'+sha+'"}')
    publisher.pointer.symlink_to(publisher.releases/old,target_is_directory=True)
    monkeypatch.setattr(publisher,"resolve_commit",lambda:target)
    monkeypatch.setattr(stack,"backend_runtime_sha",lambda:old)
    with pytest.raises(stack.BackendSkewBlocked):
        publisher.publish()
    assert publisher.current()==old
    assert not publisher.manifest.exists()  # A refusal cannot emit verified evidence.


def test_manager_failure_does_not_trigger_backend_restart(history,monkeypatch,tmp_path):
    from types import SimpleNamespace

    repo,old,new=history
    monkeypatch.setattr(stack,"STATE",tmp_path/"manager-state")
    instance=stack.Stack(SimpleNamespace(provider="local",hostname="",
                                         port=5180,dev=False,dev_port=5174))
    monkeypatch.setattr(instance.publisher,"publish",
                        lambda: (_ for _ in ()).throw(stack.BackendSkewBlocked("backend compatibility backend_older")))
    monkeypatch.setattr(stack,"backend_runtime_sha",lambda:old)
    called=[]
    monkeypatch.setattr(instance,"stop_child",lambda _:called.append("stop"))
    monkeypatch.setattr(instance,"start_backend",lambda:called.append("start"))
    instance.refresh_committed_release(False)
    result=instance.release_results.get_nowait()
    assert result[0]=="failed"
    assert result[1]=="BACKEND_SOURCE_PROOF_REQUIRED_PRESERVE_RUNNING_BACKEND"
    assert called==[]

def test_rejects_cached_target_with_wrong_build_identity(history,monkeypatch,tmp_path):
    repo,old,new=history
    monkeypatch.setattr(stack,"STATE",tmp_path/"state")
    publisher=stack.CommittedFrontend("main")
    publisher.releases.mkdir(parents=True)
    for sha in (old,new):
        release=publisher.releases/sha
        release.mkdir()
        (release/"index.html").write_text("<div id='root'></div>")
        (release/"sterling-build.json").write_text('{"sha":"'+old+'"}')
        (release/"sterling-changelog.json").write_text('{"buildSha":"'+old+'"}')
    publisher.pointer.symlink_to(publisher.releases/old,target_is_directory=True)
    monkeypatch.setattr(publisher,"resolve_commit",lambda:new)
    with pytest.raises(RuntimeError,match="does not match commit"):
        publisher.publish()
    assert publisher.current()==old

def test_remote_rewind_with_common_ancestor_is_not_a_frontend_update(history,monkeypatch,tmp_path):
    repo,old,new=history
    monkeypatch.setattr(stack,"STATE",tmp_path/"state")
    publisher=stack.CommittedFrontend("origin/main")
    publisher.releases.mkdir(parents=True)
    current=publisher.releases/new
    current.mkdir()
    (current/"index.html").write_text("<div id='root'></div>")
    publisher.pointer.symlink_to(current,target_is_directory=True)
    monkeypatch.setattr(publisher,"resolve_commit",lambda:old)
    with pytest.raises(RuntimeError,match="not a descendant"):
        publisher.publish()
    assert publisher.current()==new

def test_tracked_runtime_env_is_rejected_without_printing_content(tmp_path):
    repo=tmp_path/"scanned"
    repo.mkdir()
    git(repo,"init","-q")
    write(repo,"syndicate-options-engine/.env.runtime",
          "UNIQUE_PRIVATE_FIXTURE_VALUE=NeverEchoFixture00123\\n")
    git(repo,"add","-f","syndicate-options-engine/.env.runtime")
    scan=SOURCE.parent/"snapback_secret_scan.sh"
    result=subprocess.run(["bash",str(scan)],cwd=repo,
                          capture_output=True,text=True,timeout=20)
    assert result.returncode!=0
    assert "tracked runtime environment file" in result.stderr
    assert "NeverEchoFixture00123" not in (result.stdout+result.stderr)

@pytest.mark.parametrize('path',sorted(stack._MEDIA_CSS_MIRRORS))
@pytest.mark.parametrize('mutation',['css-only','script','html','duplicate','missing','same-css','style-breakout'])
def test_standalone_export_requires_exact_immutable_css_proof(history,path,mutation,capsys):
    repo,_,_=history
    css_path='frontend/public/media/color-scheme.css'
    old_css='/* Material */\n.shell{color:old}\n'
    new_css='/* Material */\n.shell{color:new}\n'
    before='<main>Standalone</main>\n<style>\n'+old_css+'\n</style>\n<script>original()</script>'
    write(repo,css_path,old_css)
    write(repo,path,before)
    old=commit(repo,'baseline standalone export')
    if mutation=='same-css':new_css=old_css
    if mutation=='style-breakout':new_css+='</style><script>injected()</script>'
    after=before.replace(old_css,new_css)
    if mutation=='script':after=after.replace('original()','changed()')
    if mutation=='html':after=after.replace('Standalone','Changed HTML')
    if mutation=='duplicate':after+='\n<style>\n'+new_css+'\n</style>'
    if mutation=='missing':after=after.replace('<style>\n','<style data-changed>\n')
    if mutation=='same-css':after+='<!-- unexpected delta -->'
    write(repo,css_path,new_css)
    write(repo,path,after)
    target=commit(repo,'candidate export delta')
    assert stack.frontend_only_release_compatible(target,old) is (mutation=='css-only')
    if mutation!='css-only':assert 'UNPROVEN_MEDIA_CSS_MIRROR' in capsys.readouterr().out

@pytest.mark.parametrize('path',sorted(stack._MEDIA_CSS_MIRRORS))
@pytest.mark.parametrize('mutation',['exact','unrelated-html','unrelated-script','duplicate','missing','unreviewed-asset','mixed-case-breakout','escaped-script-text'])
def test_standalone_discovery_assets_require_exact_git_proof(history,path,mutation,capsys):
    repo,_,_=history
    assets=['frontend/public/media/color-scheme.css','frontend/media/discovery.css','frontend/media/discovery.js','frontend/media/discovery-data.js']
    assets+=['frontend/media/radio-catalog.js','frontend/media/radio-directory.js','frontend/media/radio-tv-layout.js'] if 'radio/' in path else ['frontend/media/tv-discovery.js']
    def block(asset,body):
        tag='style' if asset.endswith('.css') else 'script'
        if tag=='script':body=body.replace('</script','<\\/script')
        return '<'+tag+'>\n'+body+'\n</'+tag+'>'
    old={asset:('/* '+asset+' */\n.old{}\n' if asset.endswith('.css') else '// '+asset+'\nold();\n') for asset in assets}
    original='<main>Station player</main>\n<script>unrelated()</script>\n'+'\n'.join(block(a,b) for a,b in old.items())
    for asset,body in old.items():write(repo,asset,body)
    write(repo,path,original)
    baseline=commit(repo,'baseline standalone discovery')
    new={asset:body.replace('old','new') for asset,body in old.items()}
    js='frontend/media/discovery.js'
    if mutation=='mixed-case-breakout':new[js]+='</ScRiPt><script>unreviewed()</script>'
    if mutation=='escaped-script-text':new[js]+='const text="</script>";\n'
    after=original
    for asset,body in new.items():
        after=after.replace(block(asset,old[asset]),block(asset,body))
        write(repo,asset,body)
    if mutation=='unrelated-html':after=after.replace('Station player','Unexpected markup')
    if mutation=='unrelated-script':after=after.replace('unrelated()','unexpected()')
    if mutation=='duplicate':after+='\n'+block(js,new[js])
    if mutation=='missing':after=after.replace(block(js,new[js]),'')
    if mutation=='unreviewed-asset':
        write(repo,'frontend/media/other.js','new();')
        after+='\n<script>new();</script>'
    write(repo,path,after)
    target=commit(repo,'candidate embedded discovery')
    assert stack.frontend_only_release_compatible(target,baseline) is (mutation in {'exact','escaped-script-text'})
    if mutation not in {'exact','escaped-script-text'}:assert 'UNPROVEN_MEDIA_CSS_MIRROR' in capsys.readouterr().out


@pytest.mark.parametrize('status,detail,expected', [
    (401, 'Invalid or expired authentication challenge', True),
    (401, 'Sign in to Sterling or open the desk from Telegram.', False),
    (403, 'Invalid or expired authentication challenge', False),
    (200, 'Invalid or expired authentication challenge', False),
    (500, 'Invalid or expired authentication challenge', False),
])
def test_reviewed_mfa_gateway_requires_specific_upstream_rejection(monkeypatch,status,detail,expected):
    """No credentials; only the reviewed POST challenge proves runtime readiness."""
    class ControlledOpener:
        def open(self,request,timeout):
            assert request.full_url == 'http://127.0.0.1:5180/api/v1/auth/mfa/enroll/start'
            assert request.get_method() == 'POST'
            assert timeout <= 5
            assert b'reviewed-release-probe-invalid' in request.data
            assert 'Authorization' not in request.headers
            assert 'Cookie' not in request.headers
            if status==200:
                return io.BytesIO(b'{"ok":true}')
            return_value=io.BytesIO(json.dumps({'detail':detail}).encode())
            raise urllib.error.HTTPError(request.full_url,status,'synthetic response',{},return_value)
    monkeypatch.setattr(stack,'OPENER',ControlledOpener())
    assert stack._verified_running_mfa_gateway() is expected


def test_reviewed_mfa_gateway_requires_verified_runtime(monkeypatch):
    """Unknown/unavailable web process never authorizes backend source skew."""
    class Unreachable:
        def open(self,*args,**kwargs):
            raise urllib.error.URLError('offline')
    monkeypatch.setattr(stack,'OPENER',Unreachable())
    assert stack._verified_running_mfa_gateway() is False


def test_reviewed_mfa_gateway_blob_ids_are_exact():
    """Unknown future gateway edits are not whitelisted as presentation-only."""
    assert stack._REVIEWED_MFA_GATEWAY_OLD_BLOB == '77ba39803a20cbb6843adda7b135cbf283e3e443'
    assert stack._REVIEWED_MFA_GATEWAY_NEW_BLOB == 'ab7fe5143b30c89ecfc7dc6886c0d7c7227dd63e'
    assert stack._REVIEWED_MFA_GATEWAY_OLD_BLOB != stack._REVIEWED_MFA_GATEWAY_NEW_BLOB


@pytest.fixture
def gateway_startup_history(tmp_path, monkeypatch):
    """Two immutable commits with an exact old->reviewed Node gateway patch."""
    repo=tmp_path/'gateway-retry-repo'
    repo.mkdir()
    git(repo,'init','-q')
    git(repo,'config','user.name','Test')
    git(repo,'config','user.email','test@example.com')
    write(repo,'backend/main.py',"API='stable'\n")
    write(repo,'backend/app/core/config.py',"SAFE=True\n")
    write(repo,'frontend/src/styles/workspace.css','.before{}\n')
    for item in CONTRACT_FILES:
        write(repo,item,'original-'+item+'\n')
    write(repo,'scripts/sterling_stack.py','# old manager\n')
    write(repo,'scripts/serve_frontend.mjs','// old gateway did not forward MFA challenge\n')
    old=commit(repo,'running backend and old web gateway')

    write(repo,'frontend/src/styles/workspace.css','.after{}\n')
    write(repo,'scripts/sterling_stack.py',SOURCE.read_text())
    write(repo,'scripts/serve_frontend.mjs','// reviewed MFA gateway forwards bearer-free challenge\n')
    new=commit(repo,'reviewed gateway and frontend')

    monkeypatch.setattr(stack,'ROOT',repo)
    monkeypatch.setattr(stack,'_REVIEWED_MFA_GATEWAY_OLD_BLOB',
                        git(repo,'rev-parse',f'{old}:scripts/serve_frontend.mjs'))
    monkeypatch.setattr(stack,'_REVIEWED_MFA_GATEWAY_NEW_BLOB',
                        git(repo,'rev-parse',f'{new}:scripts/serve_frontend.mjs'))
    yield repo,old,new


def test_gateway_first_check_before_listener_does_not_cache_failure(gateway_startup_history,
                                                                        monkeypatch,capsys):
    """Real startup order: publish fails, then web comes up, then succeeds."""
    _,old,new=gateway_startup_history
    gateway={'ready':False,'probes':0}

    def attest():
        gateway['probes']+=1
        return gateway['ready']

    monkeypatch.setattr(stack,'_verified_running_mfa_gateway',attest)
    assert stack.frontend_only_release_compatible(new,old) is False
    assert 'MFA_GATEWAY_RUNTIME_UNVERIFIED' in capsys.readouterr().out
    assert gateway['probes']==1

    gateway['ready']=True
    assert stack.frontend_only_release_compatible(new,old) is True
    assert 'VERIFIED' in capsys.readouterr().out
    assert gateway['probes']==2

    # A previously successful proof must not authorize publication if the
    # verified gateway subsequently disappears or its behavior changes.
    gateway['ready']=False
    assert stack.frontend_only_release_compatible(new,old) is False
    assert 'MFA_GATEWAY_RUNTIME_UNVERIFIED' in capsys.readouterr().out
    assert gateway['probes']==3


def test_failed_startup_publication_can_recover_without_backend_restart(
        gateway_startup_history,monkeypatch,tmp_path):
    """A rejected first publication keeps the old symlink; a retry promotes."""
    _,old,new=gateway_startup_history
    monkeypatch.setattr(stack,'STATE',tmp_path/'manager-runtime')
    publisher=stack.CommittedFrontend('origin/main')
    publisher.releases.mkdir(parents=True)
    for sha in (old,new):
        location=publisher.releases/sha
        location.mkdir()
        (location/'index.html').write_text('<div id="root"></div>')
        (location/'sterling-build.json').write_text(json.dumps({'sha':sha}))
        (location/'sterling-changelog.json').write_text(json.dumps({'buildSha':sha}))
    publisher.pointer.symlink_to(publisher.releases/old,target_is_directory=True)
    monkeypatch.setattr(publisher,'resolve_commit',lambda:new)
    monkeypatch.setattr(stack,'backend_runtime_sha',lambda:old)
    gateway={'ready':False}
    monkeypatch.setattr(stack,'_verified_running_mfa_gateway',lambda:gateway['ready'])

    with pytest.raises(stack.BackendSkewBlocked):
        publisher.publish()
    assert publisher.current()==old
    assert not publisher.manifest.exists()

    gateway['ready']=True
    assert publisher.publish()==(new,True)
    assert publisher.current()==new
    proof=json.loads(publisher.manifest.read_text())['compatibility_proof']
    assert proof['status']=='verified'
    assert proof['method']=='immutable_source'
    assert proof['backend_sha']==old


def test_presentation_wrapper_preserves_broker_service_and_local_state():
    wrapper=(SOURCE.parent/'deploy_presentation.sh').read_text()
    assert 'git merge --ff-only' in wrapper
    assert 'scripts/promote_prebuilt_ui.sh' in wrapper
    assert 'backend/app/media_templates/tv.html|backend/app/media_templates/radio.html' in wrapper
    for forbidden in ('git reset --hard', 'git clean -fd', 'systemctl --user restart',
                      'systemctl --user stop', 'kill -9', 'STERLING_LIVE_EXECUTION=1'):
        assert forbidden not in wrapper


def test_deploy_pins_immutable_publisher_to_checked_main():
    wrapper=(SOURCE.parent/'deploy_presentation.sh').read_text()
    publisher=(SOURCE.parent/'promote_prebuilt_ui.sh').read_text()
    assert 'STERLING_DEPLOY_EXPECTED_SHA="$target"' in wrapper
    assert 'origin/main moved during the pinned presentation deploy' in publisher
