"""Validate form input and turn a template into project files."""

from __future__ import annotations

import copy
import re
import secrets
import socket
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel

from . import __version__
from .catalog import VAR_RE, Template

PROJECT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
# Values are written as KEY='value' in .env, so quotes, newlines and control chars are banned.
SAFE_VALUE_RE = re.compile(r"^[^'\x00-\x1f\x7f]{0,256}$")
MASK = "••••••••"
MANAGED_LABEL = "io.spinup.managed"
TEMPLATE_LABEL = "io.spinup.template"
# Folders under your home that must never be mounted into a container.
PROTECTED_HOME_DIRS = {
    ".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".config", ".spinup", ".local",
    "Library", "AppData",
}


class InstallRequest(BaseModel):
    template: str
    project: str
    version: str
    expose: bool = False
    ports: dict[str, int] = {}
    fields: dict[str, str] = {}
    accept_permissions: bool = False


def validate_folder(value: str) -> tuple[str, str | None]:
    """Resolve a user-chosen data folder. Returns (absolute_path, error_or_None)."""
    if not value:
        return value, "Required."
    path = Path(value).expanduser()
    if not path.is_absolute():
        return value, "Use a full path, e.g. ~/spinup-storage/windows"
    home = Path.home().resolve()
    resolved = path.resolve()
    try:
        rel = resolved.relative_to(home)
    except ValueError:
        return value, f"The folder must be inside your home folder ({home})."
    if not rel.parts:
        return value, "Choose a sub-folder, not your whole home folder."
    if rel.parts[0] in PROTECTED_HOME_DIRS:
        return value, f"~/{rel.parts[0]} is protected. Choose another folder."
    if resolved.exists() and not resolved.is_dir():
        return value, "That path exists and is not a folder."
    return str(resolved), None


@dataclass
class Validated:
    values: dict[str, str]
    errors: dict[str, str] = field(default_factory=dict)
    generated: set[str] = field(default_factory=set)

    @property
    def ok(self) -> bool:
        return not self.errors


def port_in_use(port: int) -> bool:
    """True if something on this machine is already listening on the port."""
    for host in ("127.0.0.1", "0.0.0.0"):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
            except OSError:
                return True
    return False


def validate_request(
    tpl: Template,
    req: InstallRequest,
    *,
    taken_projects: set[str] = frozenset(),
    reserved_ports: dict[int, str] | None = None,
    check_ports: bool = True,
    generate_secrets: bool = True,
    require_accept: bool = True,
) -> Validated:
    """Check every input. Returns the full variable map for the .env file plus per-field errors."""
    errors: dict[str, str] = {}
    values: dict[str, str] = {}
    generated: set[str] = set()
    reserved_ports = reserved_ports or {}

    if not PROJECT_RE.match(req.project):
        errors["project"] = "Use 1-40 lowercase letters, digits, - or _ (start with a letter/digit)."
    elif req.project in taken_projects:
        errors["project"] = f"A project named '{req.project}' already exists."

    if not VERSION_RE.match(req.version):
        errors["version"] = "Invalid image tag."
    values["VERSION"] = req.version
    values["BIND"] = "0.0.0.0" if req.expose else "127.0.0.1"

    seen_ports: dict[int, str] = {}
    for p in tpl.ports:
        port = req.ports.get(p.key, p.default)
        if not isinstance(port, int) or not 1 <= port <= 65535:
            errors[p.key] = "Port must be between 1 and 65535."
            continue
        if port in seen_ports:
            errors[p.key] = f"Same port as {seen_ports[port]}."
        elif port in reserved_ports:
            errors[p.key] = f"Port {port} is reserved by spinup project '{reserved_ports[port]}'."
        elif check_ports and port_in_use(port):
            errors[p.key] = f"Port {port} is already in use on this machine."
        seen_ports[port] = p.label
        values[p.key] = str(port)

    if tpl.permissions and require_accept and not req.accept_permissions:
        errors["permissions"] = "Please confirm the advanced permissions to continue."

    for f in tpl.fields:
        val = req.fields.get(f.key, f.default)
        val = "" if val is None else str(val)
        if f.type == "folder":
            val = (val or f.default).replace("{project}", req.project)
            val, err = validate_folder(val)
            if err:
                errors[f.key] = err
            elif not SAFE_VALUE_RE.match(val):
                errors[f.key] = "Folder path can't contain quotes (') or control characters."
            values[f.key] = val
            continue
        if not val and f.generate:
            val = secrets.token_urlsafe(18) if generate_secrets else MASK
            generated.add(f.key)
        if not val and not f.optional:
            errors[f.key] = "Required."
        elif not SAFE_VALUE_RE.match(val):
            errors[f.key] = "Max 256 characters; no quotes ('), newlines or control characters."
        elif f.choices and val not in f.choices:
            errors[f.key] = f"Choose one of: {', '.join(f.choices)}"
        elif f.pattern and val and f.key not in generated and not re.fullmatch(f.pattern, val):
            errors[f.key] = f.help or f"Must match {f.pattern}"
        values[f.key] = val

    return Validated(values=values, errors=errors, generated=generated)


def substitute(text: str, values: dict[str, str]) -> str:
    return VAR_RE.sub(lambda m: values.get(m.group(1), m.group(0)), text)


def masked(tpl: Template, values: dict[str, str]) -> dict[str, str]:
    return {k: (MASK if k in tpl.secret_keys and v else v) for k, v in values.items()}


def build_compose(tpl: Template, project: str) -> dict:
    doc: dict = {"name": project}
    services = copy.deepcopy(tpl.compose["services"])
    for svc in services.values():
        labels = svc.get("labels") or {}
        if isinstance(labels, list):
            labels = dict(item.split("=", 1) if "=" in item else (item, "") for item in labels)
        labels[MANAGED_LABEL] = "true"
        labels[TEMPLATE_LABEL] = tpl.id
        svc["labels"] = labels
    doc["services"] = services
    for key in ("volumes", "networks"):
        if tpl.compose.get(key):
            doc[key] = copy.deepcopy(tpl.compose[key])
    return doc


def compose_yaml(tpl: Template, project: str) -> str:
    header = (
        f"# Generated by spinup {__version__} from template '{tpl.id}'.\n"
        "# Variables like ${PORT} are read from the .env file in this folder.\n"
        "# Run it yourself with: docker compose up -d --wait\n"
    )
    body = yaml.safe_dump(build_compose(tpl, project), sort_keys=False, allow_unicode=True)
    return header + body


def env_text(values: dict[str, str]) -> str:
    return "".join(f"{k}='{v}'\n" for k, v in values.items())


def rendered_files(tpl: Template, values: dict[str, str]) -> dict[str, str]:
    return {name: substitute(content, values) for name, content in tpl.files.items()}


def outputs(tpl_outputs: list[dict], values: dict[str, str], secret_keys: set[str], reveal: bool):
    shown = values if reveal else {k: (MASK if k in secret_keys else v) for k, v in values.items()}
    result = []
    for i, out in enumerate(tpl_outputs):
        result.append({
            "index": i,
            "label": out["label"],
            "value": substitute(out["value"], shown),
            "secret": bool(out.get("secret")),
            "link": bool(out.get("link")),
        })
    return result


def commands() -> list[str]:
    return [
        "docker compose --progress plain pull",
        "docker compose --progress plain up -d --wait --wait-timeout 180",
    ]
