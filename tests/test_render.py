import os
import socket

import yaml

from spinup import projects, render
from spinup.catalog import Template

from .test_catalog import make


def tpl():
    return Template.model_validate(make())


def req(**kw):
    base = {"template": "demo", "project": "demo", "version": "1", "ports": {"PORT": 18080},
            "fields": {}}
    base.update(kw)
    return render.InstallRequest(**base)


def test_generates_secret_and_binds_localhost():
    v = render.validate_request(tpl(), req(), check_ports=False)
    assert v.ok, v.errors
    assert v.values["BIND"] == "127.0.0.1"
    assert len(v.values["PASSWORD"]) >= 20
    assert "PASSWORD" in v.generated


def test_expose_binds_all_interfaces():
    v = render.validate_request(tpl(), req(expose=True), check_ports=False)
    assert v.values["BIND"] == "0.0.0.0"


def test_invalid_inputs():
    v = render.validate_request(
        tpl(),
        req(project="Bad Name", version="1;rm -rf", ports={"PORT": 70000},
            fields={"PASSWORD": "it's"}),
        check_ports=False,
    )
    assert set(v.errors) == {"project", "version", "PORT", "PASSWORD"}


def test_newline_injection_blocked():
    v = render.validate_request(tpl(), req(fields={"PASSWORD": "a\nEVIL=1"}), check_ports=False)
    assert "PASSWORD" in v.errors


def test_taken_project_and_reserved_port():
    v = render.validate_request(tpl(), req(), taken_projects={"demo"},
                                reserved_ports={18080: "other"}, check_ports=False)
    assert "already exists" in v.errors["project"]
    assert "other" in v.errors["PORT"]


def test_port_in_use_detected():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        v = render.validate_request(tpl(), req(ports={"PORT": port}))
        assert "in use" in v.errors["PORT"]


def test_compose_has_labels_and_keeps_variables():
    doc = yaml.safe_load(render.compose_yaml(tpl(), "demo"))
    assert doc["name"] == "demo"
    web = doc["services"]["web"]
    assert web["labels"][render.MANAGED_LABEL] == "true"
    assert web["image"] == "nginx:${VERSION}"  # compose substitutes from .env, not spinup


def test_env_text_and_mask():
    t = tpl()
    vals = {"VERSION": "1", "PASSWORD": "s3cret"}
    assert render.env_text(vals) == "VERSION='1'\nPASSWORD='s3cret'\n"
    assert render.masked(t, vals)["PASSWORD"] == render.MASK


def test_outputs_masking():
    outs = [{"label": "URL", "value": "x://u:${PASSWORD}@h", "secret": True}]
    assert render.MASK in render.outputs(outs, {"PASSWORD": "p"}, {"PASSWORD"}, False)[0]["value"]
    assert render.outputs(outs, {"PASSWORD": "p"}, {"PASSWORD"}, True)[0]["value"] == "x://u:p@h"


def test_project_files_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setenv("SPINUP_HOME", str(tmp_path))
    t = tpl()
    v = render.validate_request(t, req(), check_ports=False)
    d = projects.write(t, "demo", v.values, expose=False)
    if os.name != "nt":  # POSIX permissions only
        assert (d / ".env").stat().st_mode & 0o777 == 0o600
    assert projects.read_env("demo") == v.values
    assert projects.reserved_ports() == {18080: "demo"}
    assert projects.names() == {"demo"}
    z = projects.export_zip("demo")
    import io
    import zipfile
    names = zipfile.ZipFile(io.BytesIO(z)).namelist()
    assert "demo/.env" not in names and "demo/.env.example" in names
    example = zipfile.ZipFile(io.BytesIO(z)).read("demo/.env.example").decode()
    assert v.values["PASSWORD"] not in example
