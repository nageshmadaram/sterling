"""Storage admission must fail before mounting/decrypting an unrelated volume."""
import importlib.util
import json
import os
from pathlib import Path
import uuid

import pytest

spec = importlib.util.spec_from_file_location('sterling_storage_card', Path(__file__).parents[1] / 'sterling_storage_card.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)


def config(tmp_path):
    return {'schema_version':1, 'outer_uuid':'3331-6535',
        'image_relative':'SterlingStorage/image.luks', 'image_bytes':128,
        'crypto_uuid':str(uuid.uuid4()), 'filesystem_uuid':str(uuid.uuid4()),
        'mountpoint':str(tmp_path/'mounted'), 'application_dir':str(tmp_path/'mounted'/'Sterling'),
        'original_backup':str(tmp_path/'original'), 'key_file':str(tmp_path/'key')}


def saved(tmp_path, value):
    p = tmp_path / 'storage.json'
    p.write_text(json.dumps(value));p.chmod(0o600)
    return p


def test_config_and_key_cannot_follow_a_symlink(tmp_path):
    original = saved(tmp_path, config(tmp_path))
    link = tmp_path / 'link';link.symlink_to(original)
    with pytest.raises(OSError):storage.private_file(link)


def test_world_readable_secret_is_refused(tmp_path):
    p = saved(tmp_path, config(tmp_path));p.chmod(0o644)
    with pytest.raises(storage.StorageError):storage.private_file(p)


@pytest.mark.parametrize('mutation', ['escape','application_outside','boolean_schema'])
def test_invalid_configuration_never_reaches_dbus(tmp_path, mutation):
    value = config(tmp_path)
    if mutation == 'escape':value['image_relative']='../other-volume'
    elif mutation == 'application_outside':value['application_dir']=str(tmp_path/'original')
    else:value['schema_version']=True
    with pytest.raises(storage.StorageError):storage.load_config(saved(tmp_path,value))


def test_missing_card_never_uses_the_original_installation(tmp_path):
    client = object.__new__(storage.Storage)
    client.objects=lambda:{}
    with pytest.raises(storage.StorageError,match='missing'):
        client.verify(config(tmp_path),ensure=True)


def test_wrong_encrypted_identity_is_refused_before_unlock(tmp_path):
    value=config(tmp_path);outer=tmp_path/'outer';image=outer/value['image_relative'];image.parent.mkdir(parents=True);image.write_bytes(bytes(128))
    client=object.__new__(storage.Storage)
    client.objects=lambda:{'/outer':{storage.SERVICE+'.Block':{'IdUUID':value['outer_uuid']}},
        '/loop':{storage.SERVICE+'.Loop':{'BackingFile':str(image).encode()+b'\0'}}}
    client.mounted=lambda obj,ensure:outer
    client.props=lambda obj,interface:{'IdType':'crypto_LUKS','IdUUID':str(uuid.uuid4())}
    with pytest.raises(storage.StorageError,match='identity mismatch'):
        client.verify(value,ensure=True)


def test_untrusted_dbus_error_cannot_leak_a_key(tmp_path,monkeypatch,capsys):
    p=saved(tmp_path,config(tmp_path))
    class Fake:
        def verify(self,*args):raise ValueError('sensitive-token-that-must-not-be-logged')
    monkeypatch.setattr(storage,'Storage',Fake)
    monkeypatch.setenv('XDG_RUNTIME_DIR',str(tmp_path))
    monkeypatch.setattr('sys.argv',['storage','--config',str(p)])
    assert storage.main()==2
    assert 'sensitive-token' not in capsys.readouterr().out
