"""To-do list: store rules, append-only history, API ownership and the AI CLI."""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth import UserContext, get_current_user
from app.services import todo_store as store


@pytest.fixture
def user():
    import uuid
    return 'todo-' + uuid.uuid4().hex[:8]


def test_create_update_and_history_record_who_did_what(user):
    item = store.create(user, title='  Draw   icons ', topic='Licence-free art', actor='ai')
    assert item.title == 'Draw icons' and item.status == 'next' and item.source == 'ai'
    done = store.update(user, item.id, {'status': 'done'}, actor='user')
    assert done.status == 'done' and done.done_ms
    store.update(user, item.id, {'title': 'Draw 175 icons', 'details': 'All sets'}, actor='user')
    events = store.history(user)
    assert [e['kind'] for e in events] == ['edited', 'status', 'created']
    assert events[1]['changes'] == {'status': {'from': 'next', 'to': 'done'}}
    assert events[2]['actor'] == 'ai' and events[1]['actor'] == 'user'


def test_reopening_clears_done_time_and_reorder_is_not_history(user):
    item = store.create(user, title='A', status='done')
    assert item.done_ms
    item = store.update(user, item.id, {'status': 'in_progress'})
    assert item.done_ms is None
    before = len(store.history(user))
    store.update(user, item.id, {'position': 0.5})
    assert len(store.history(user)) == before


def test_archive_hides_but_keeps_item_and_history(user):
    item = store.create(user, title='Old idea')
    store.set_archived(user, item.id, True)
    assert store.list_items(user) == []
    assert store.list_items(user, include_archived=True)[0].archived
    store.set_archived(user, item.id, False)
    assert [e['kind'] for e in store.history(user)][:2] == ['restored', 'archived']


@pytest.mark.parametrize('bad', [{'title': ''}, {'title': 'x' * 201}, {'status': 'maybe'}, {'owner': 'x'}])
def test_rejects_bad_input(user, bad):
    item = store.create(user, title='Valid')
    with pytest.raises(store.TodoError):
        store.update(user, item.id, bad)


def test_users_cannot_see_or_change_each_others_items(user):
    item = store.create(user, title='Mine')
    assert store.list_items(user + '-other') == []
    with pytest.raises(store.TodoError):
        store.update(user + '-other', item.id, {'status': 'done'})


def _client(user_id):
    from app.api.v1.endpoints.todo import router
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id=user_id, username='u', role='trader')
    return TestClient(app)


def test_api_round_trip_and_simulation_shares_the_persons_list(user):
    live = _client(user)
    created = live.post('/api/v1/todo', json={'title': 'Ship it', 'topic': 'Release'})
    assert created.status_code == 201
    item = created.json()
    assert item['source'] == 'user'
    sim = _client('sim:' + user)
    assert [i['id'] for i in sim.get('/api/v1/todo').json()['items']] == [item['id']]
    patched = sim.patch(f"/api/v1/todo/{item['id']}", json={'status': 'in_progress'})
    assert patched.json()['status'] == 'in_progress'
    assert live.patch(f"/api/v1/todo/{item['id']}", json={'archived': True}).json()['archived'] is True
    assert live.get('/api/v1/todo').json() == {'items': [], 'topics': []}
    kinds = [e['kind'] for e in live.get('/api/v1/todo/history').json()['events']]
    assert kinds == ['archived', 'status', 'created']
    assert live.patch('/api/v1/todo/nope', json={'status': 'done'}).status_code == 404
    assert live.post('/api/v1/todo', json={'title': 'x', 'evil': 1}).status_code == 422


def test_cli_writes_as_ai(user, capsys):
    import importlib.util, pathlib
    path = pathlib.Path(__file__).resolve().parents[3] / 'scripts' / 'sterling_todo.py'
    spec = importlib.util.spec_from_file_location('sterling_todo', path)
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    assert cli.main(['--user', user, 'add', 'Plan from AI', '--topic', 'Art', '--status', 'in_progress']) == 0
    item_id = capsys.readouterr().out.split()[0]
    assert cli.main(['--user', user, 'set', item_id, '--status', 'done']) == 0
    assert cli.main(['--user', user, 'list', '--json']) == 0
    listed = json.loads(capsys.readouterr().out.split('\n', 1)[1])
    assert listed[0]['source'] == 'ai' and listed[0]['status'] == 'done'
