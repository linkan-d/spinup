"""Advanced templates: permissions, folder fields, choices."""

import copy
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from spinup import render
from spinup.catalog import Template

from .test_catalog import make


def vm(**overrides):
    data = make()
    data["permissions"] = ["net_admin", "host_folder"]
    data["fields"] = [
        {"key": "STORAGE", "label": "Storage", "type": "folder", "default": "~/spinup-test/{project}"},
        {"key": "EDITION", "label": "Edition", "default": "11", "choices": ["11", "10"]},
    ]
    web = data["compose"]["services"]["web"]
    web["cap_add"] = ["NET_ADMIN"]
    web["volumes"] = ["${STORAGE}:/storage"]
    web["environment"] = {"E": "${EDITION}"}
    data.update(overrides)
    return data


def test_vm_template_valid():
    t = Template.model_validate(vm())
    assert t.advanced and t.folder_keys == {"STORAGE"}


def test_cap_add_needs_permission():
    data = vm(permissions=["host_folder"])
    with pytest.raises(ValidationError, match="cap_add"):
        Template.model_validate(data)


def test_only_net_admin_cap_allowed():
    data = vm()
    data["compose"]["services"]["web"]["cap_add"] = ["NET_ADMIN", "SYS_ADMIN"]
    with pytest.raises(ValidationError, match="cap_add"):
        Template.model_validate(data)


def test_folder_field_needs_permission():
    with pytest.raises(ValidationError, match="host_folder"):
        Template.model_validate(vm(permissions=["net_admin"]))


def test_unknown_permission():
    with pytest.raises(ValidationError, match="unknown permissions"):
        Template.model_validate(vm(permissions=["net_admin", "host_folder", "root"]))


@pytest.mark.parametrize("src", ["${EDITION}", "${STORAGE}/sub", "x${STORAGE}"])
def test_variable_volume_sources_rejected(src):
    data = vm()
    data["compose"]["services"]["web"]["volumes"] = [f"{src}:/x"]
    with pytest.raises(ValidationError, match="volume source"):
        Template.model_validate(data)


def test_volume_driver_opts_rejected():
    data = make()
    data["compose"]["volumes"] = {"data": {"driver_opts": {"type": "none", "o": "bind", "device": "/"}}}
    with pytest.raises(ValidationError, match="options are not allowed"):
        Template.model_validate(data)


def req(fields, accept=True):
    return render.InstallRequest(template="demo", project="win", version="1",
                                 ports={"PORT": 18081}, fields=fields, accept_permissions=accept)


def test_folder_default_expands_project_and_home():
    v = render.validate_request(Template.model_validate(vm()), req({}), check_ports=False)
    assert v.ok, v.errors
    assert v.values["STORAGE"] == str(Path.home().resolve() / "spinup-test" / "win")


@pytest.mark.parametrize("folder", ["/etc", "/", "~", "~/.ssh", "~/.docker/run", "~/Library/x",
                                    "relative/path", "~/../.."])
def test_bad_folders(folder):
    v = render.validate_request(Template.model_validate(vm()), req({"STORAGE": folder}),
                                check_ports=False)
    assert "STORAGE" in v.errors, folder


@pytest.mark.skipif(os.name == "nt", reason="symlinks need admin rights on Windows")
def test_folder_symlink_escape(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / "link").symlink_to("/etc")
    monkeypatch.setenv("HOME", str(home))
    v = render.validate_request(Template.model_validate(vm()), req({"STORAGE": "~/link"}),
                                check_ports=False)
    assert "home folder" in v.errors["STORAGE"]


def test_choices_enforced():
    v = render.validate_request(Template.model_validate(vm()), req({"EDITION": "xp"}),
                                check_ports=False)
    assert "EDITION" in v.errors


def test_permissions_must_be_accepted():
    t = Template.model_validate(vm())
    assert "permissions" in render.validate_request(t, req({}, accept=False), check_ports=False).errors
    assert "permissions" not in render.validate_request(
        t, req({}, accept=False), check_ports=False, require_accept=False).errors


def test_normal_template_needs_no_accept():
    t = Template.model_validate(copy.deepcopy(make()))
    assert "permissions" not in render.validate_request(t, req({}, accept=False),
                                                        check_ports=False).errors
