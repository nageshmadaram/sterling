"""Unit tests for deployment webhook and trigger."""
import hashlib
import hmac
import json
from unittest.mock import patch
from fastapi.testclient import TestClient

from main import app
from app.api.v1.endpoints import deploy_webhook

client = TestClient(app)


def test_github_webhook_ping():
    response = client.post(
        "/api/v1/deployment/webhook",
        headers={"X-GitHub-Event": "ping"},
        json={"zen": "Keep it logically awesome."}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["pong"] is True


def test_github_webhook_push_main(tmp_path, monkeypatch):
    test_trigger = tmp_path / "trigger-fetch"
    monkeypatch.setattr(deploy_webhook, "STATE", tmp_path)
    monkeypatch.setattr(deploy_webhook, "TRIGGER_FILE", test_trigger)

    response = client.post(
        "/api/v1/deployment/webhook",
        headers={"X-GitHub-Event": "push"},
        json={
            "ref": "refs/heads/main",
            "head_commit": {"id": "abcdef1234567890"}
        }
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["triggered"] is True
    assert data["ref"] == "refs/heads/main"
    assert test_trigger.exists()


def test_github_webhook_hmac_verification(tmp_path, monkeypatch):
    test_trigger = tmp_path / "trigger-fetch"
    monkeypatch.setattr(deploy_webhook, "STATE", tmp_path)
    monkeypatch.setattr(deploy_webhook, "TRIGGER_FILE", test_trigger)
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", "supersecret123")

    payload = json.dumps({"ref": "refs/heads/main", "head_commit": {"id": "111222333"}}).encode()

    # Missing signature -> 401
    resp_no_sig = client.post(
        "/api/v1/deployment/webhook",
        headers={"X-GitHub-Event": "push"},
        content=payload
    )
    assert resp_no_sig.status_code == 401

    # Invalid signature -> 403
    resp_bad_sig = client.post(
        "/api/v1/deployment/webhook",
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": "sha256=wrong"},
        content=payload
    )
    assert resp_bad_sig.status_code == 403

    # Valid signature -> 200
    mac = hmac.new(b"supersecret123", payload, hashlib.sha256).hexdigest()
    resp_ok = client.post(
        "/api/v1/deployment/webhook",
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": f"sha256={mac}"},
        content=payload
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["triggered"] is True
