import json

import pytest

from spinup import cli, docker


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("SPINUP_HOME", str(tmp_path))
    monkeypatch.setattr(docker, "managed_containers", lambda: [])


def run(capsys, *argv):
    code = cli.main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_apps_json(capsys):
    code, out, _ = run(capsys, "apps", "--json")
    assert code == 0
    ids = {a["id"] for a in json.loads(out)}
    assert {"postgres", "redis", "vm-windows"} <= ids


def test_show_json(capsys):
    code, out, _ = run(capsys, "show", "vm-windows", "--json")
    data = json.loads(out)
    assert code == 0 and {p["key"] for p in data["permissions"]} == {"net_admin", "host_folder"}


def test_unknown_app(capsys):
    code, _, err = run(capsys, "show", "postgress")
    assert code == 2 and "Unknown app" in err


def test_install_unknown_option(capsys):
    code, _, err = run(capsys, "install", "redis", "--set", "NOPE=1")
    assert code == 2 and "NOPE" in err


def test_install_bad_pair(capsys):
    code, _, err = run(capsys, "install", "redis", "--port", "PORT")
    assert code == 2 and "KEY=VALUE" in err


def test_install_needs_permission_confirmation(capsys):
    code, _, err = run(capsys, "install", "vm-windows")
    assert code == 2 and "permissions" in err


def test_install_validation_json(capsys):
    code, out, _ = run(capsys, "install", "redis", "--name", "Bad Name", "--json")
    assert code == 2 and "project" in json.loads(out)["errors"]


def test_dry_run_masks_and_writes_nothing(capsys, tmp_path):
    code, out, _ = run(capsys, "install", "redis", "--name", "r1", "--port", "PORT=16390",
                       "--set", "REDIS_PASSWORD=supersecret", "--dry-run")
    assert code == 0
    assert "redis:${VERSION}" in out and "supersecret" not in out
    assert not (tmp_path / "projects").exists()


def test_status_empty(capsys):
    code, out, _ = run(capsys, "status")
    assert code == 0 and "No projects" in out


def test_unknown_project(capsys):
    for cmd in ("info", "stop", "logs", "remove"):
        code, _, err = run(capsys, cmd, "ghost")
        assert code == 2 and "No project" in err
