import copy

import pytest
from pydantic import ValidationError

from spinup import paths
from spinup.catalog import Template, compose_safety_problems, load_catalog, load_template_file

BASE = {
    "id": "demo",
    "name": "Demo",
    "versions": ["1"],
    "ports": [{"key": "PORT", "label": "Port", "default": 8080}],
    "fields": [{"key": "PASSWORD", "label": "Password", "secret": True, "generate": True}],
    "compose": {
        "services": {
            "web": {
                "image": "nginx:${VERSION}",
                "ports": ["${BIND}:${PORT}:80"],
                "environment": {"PW": "${PASSWORD}"},
                "volumes": ["data:/data"],
            }
        },
        "volumes": {"data": {}},
    },
}


def make(**overrides):
    data = copy.deepcopy(BASE)
    data.update(overrides)
    return data


def svc(**extra):
    data = make()
    data["compose"]["services"]["web"].update(extra)
    return data


@pytest.mark.parametrize("path", sorted(paths.BUILTIN_APPS_DIR.glob("*.yaml")), ids=lambda p: p.name)
def test_builtin_templates_are_valid(path):
    tpl = load_template_file(path, "builtin")
    assert tpl.id
    assert tpl.services
    for name, service in tpl.compose["services"].items():
        assert "healthcheck" in service, f"{name} needs a healthcheck so 'Ready' means ready"


def test_builtin_ids_unique():
    cat = load_catalog()
    assert not cat.errors
    assert len(cat.templates) == len(list(paths.BUILTIN_APPS_DIR.glob("*.yaml")))


def test_valid_template():
    tpl = Template.model_validate(make())
    assert tpl.secret_keys == {"PASSWORD"}
    assert not tpl.is_stack


@pytest.mark.parametrize("extra", [
    {"privileged": True},
    {"network_mode": "host"},
    {"pid": "host"},
    {"cap_add": ["SYS_ADMIN"]},
    {"devices": ["/dev/sda"]},
    {"security_opt": ["seccomp:unconfined"]},
    {"build": "."},
    {"container_name": "x"},
])
def test_forbidden_service_keys(extra):
    with pytest.raises(ValidationError, match="unsafe compose"):
        Template.model_validate(svc(**extra))


@pytest.mark.parametrize("volume", [
    "/var/run/docker.sock:/var/run/docker.sock",
    "/:/host",
    "~/secrets:/s",
    "../escape:/x",
    "./not-declared.yml:/x",
    {"type": "bind", "source": "/etc", "target": "/etc"},
])
def test_bind_mounts_rejected(volume):
    with pytest.raises(ValidationError, match="unsafe compose"):
        Template.model_validate(svc(volumes=[volume]))


def test_bind_mount_of_template_file_allowed():
    data = svc(volumes=["./app.conf:/etc/app.conf:ro"])
    data["files"] = {"app.conf": "port=${PORT}"}
    Template.model_validate(data)


def test_ports_must_use_bind():
    with pytest.raises(ValidationError, match="ports must be strings"):
        Template.model_validate(svc(ports=["${PORT}:80"]))


def test_unknown_variable_rejected():
    with pytest.raises(ValidationError, match="unknown variables"):
        Template.model_validate(svc(environment={"X": "${NOPE}"}))


def test_escaped_dollar_is_not_a_variable():
    Template.model_validate(svc(healthcheck={"test": ["CMD-SHELL", "echo $${HOME}"]}))


def test_reserved_and_duplicate_keys():
    with pytest.raises(ValidationError, match="reserved"):
        Template.model_validate(make(fields=[{"key": "VERSION", "label": "x"}]))
    with pytest.raises(ValidationError, match="duplicate"):
        Template.model_validate(make(fields=[{"key": "PORT", "label": "x"}]))


def test_top_level_keys_limited():
    data = make()
    data["compose"]["include"] = ["other.yml"]
    with pytest.raises(ValidationError, match="top-level"):
        Template.model_validate(data)


def test_safety_function_directly():
    assert compose_safety_problems({"services": {}}, set())
    assert compose_safety_problems(BASE["compose"], set()) == []


def test_user_templates_override(tmp_path, monkeypatch):
    monkeypatch.setenv("SPINUP_HOME", str(tmp_path))
    (tmp_path / "apps").mkdir()
    (tmp_path / "apps" / "broken.yaml").write_text("id: BAD\n")
    import yaml
    (tmp_path / "apps" / "demo.yaml").write_text(yaml.safe_dump(make()))
    cat = load_catalog()
    assert cat.get("demo").source == "user"
    assert any("broken.yaml" in k for k in cat.errors)
