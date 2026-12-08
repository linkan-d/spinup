import pytest
from fastapi.testclient import TestClient

from spinup import docker
from spinup.app import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SPINUP_HOME", str(tmp_path))
    monkeypatch.setattr(docker, "info", lambda use_cache=True: {"running": False, "error": "test"})
    monkeypatch.setattr(docker, "managed_containers", lambda: [])
    app = create_app(extra_hosts={"testserver"})
    return TestClient(app)


def test_pages_render(client):
    assert client.get("/").status_code == 200
    assert "PostgreSQL" in client.get("/").text
    assert client.get("/apps/postgres").status_code == 200
    assert client.get("/installed").status_code == 200
    assert client.get("/apps/nope").status_code == 404


def test_preview_masks_secrets(client):
    r = client.post("/api/preview", json={
        "template": "redis", "project": "r1", "version": "7.4",
        "ports": {"PORT": 16379}, "fields": {"REDIS_PASSWORD": "topsecret"}})
    assert r.status_code == 200
    body = r.json()
    assert "topsecret" not in body["env"]
    assert "redis:${VERSION}" in body["compose"]


def test_install_validation_errors(client):
    r = client.post("/api/install", json={"template": "redis", "project": "BAD!", "version": "7.4"})
    assert r.status_code == 422
    assert "project" in r.json()["errors"]


def test_host_header_guard(tmp_path, monkeypatch):
    monkeypatch.setenv("SPINUP_HOME", str(tmp_path))
    c = TestClient(create_app(), base_url="http://evil.example.com")
    assert c.get("/api/status").status_code == 403


def test_cross_origin_post_blocked(client):
    r = client.post("/api/preview", json={}, headers={"Origin": "http://evil.example.com"})
    assert r.status_code == 403


def test_non_json_post_blocked(client):
    r = client.post("/api/projects/x/stop", content="a=1",
                    headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r.status_code == 415


def test_unknown_project_404(client):
    assert client.get("/api/projects/nope").status_code == 404
    assert client.get("/api/projects/..%2Fetc").status_code in (404, 405)
    assert client.post("/api/projects/..%2Fetc/stop", json={}).status_code == 404
    assert client.post("/api/projects/nope/stop", json={}).status_code == 404
