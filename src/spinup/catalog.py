"""App templates: loading, schema, and safety rules.

A template is a YAML file describing one app (or a stack of apps). It holds a
docker-compose `services:` block with ${VARIABLES}; spinup fills the variables
from the UI form and writes them to a .env file next to the compose file.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from . import paths

log = logging.getLogger(__name__)

KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,63}$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
# ${VAR} but not $${VAR} (compose escape for a literal $ inside the container)
VAR_RE = re.compile(r"(?<!\$)\$\{([A-Za-z_][A-Za-z0-9_]*)\}")

RESERVED_KEYS = {"VERSION", "BIND"}
RESERVED_FILES = {".env", "docker-compose.yml", "spinup.json"}

# Compose service keys that give a container power over the host.
FORBIDDEN_SERVICE_KEYS = {
    "privileged", "cap_add", "devices", "security_opt", "userns_mode", "cgroup_parent",
    "device_cgroup_rules", "network_mode", "pid", "ipc", "uts", "build", "env_file",
    "extends", "volumes_from", "sysctls", "runtime", "cgroup", "isolation",
}
ALLOWED_TOP_LEVEL = {"services", "volumes", "networks"}

# Elevated permissions a template may request. Each one is shown to the user with this
# explanation, and installing requires an explicit confirmation.
PERMISSIONS = {
    "net_admin": "Extra network permission (NET_ADMIN) inside the container, needed to give a "
                 "virtual machine its own network.",
    "host_folder": "Stores data in a folder on your computer that you choose, instead of a "
                   "Docker volume.",
}
ALLOWED_CAPS = {"net_admin": "NET_ADMIN"}
FIELD_TYPES = {"text", "folder"}


class TemplateField(BaseModel):
    key: str
    label: str
    default: str = ""
    secret: bool = False
    generate: bool = False
    optional: bool = False
    pattern: str | None = None
    choices: list[str] = []
    type: str = "text"  # text | folder
    help: str = ""

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        if not KEY_RE.match(v):
            raise ValueError("must be UPPER_SNAKE_CASE")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in FIELD_TYPES:
            raise ValueError(f"type must be one of {sorted(FIELD_TYPES)}")
        return v

    @field_validator("pattern")
    @classmethod
    def _pattern(cls, v: str | None) -> str | None:
        if v is not None:
            re.compile(v)
        return v


class TemplatePort(BaseModel):
    key: str
    label: str
    default: int = Field(ge=1, le=65535)
    help: str = ""

    @field_validator("key")
    @classmethod
    def _key(cls, v: str) -> str:
        if not KEY_RE.match(v):
            raise ValueError("must be UPPER_SNAKE_CASE")
        return v


class TemplateOutput(BaseModel):
    label: str
    value: str
    secret: bool = False
    link: bool = False


class Template(BaseModel):
    id: str
    name: str
    category: str = "Other"
    description: str = ""
    icon: str = ""
    color: str = "#00c48c"
    docs: str = ""
    versions: list[str] = Field(min_length=1)
    fields: list[TemplateField] = []
    ports: list[TemplatePort] = []
    compose: dict[str, Any]
    files: dict[str, str] = {}
    outputs: list[TemplateOutput] = []
    permissions: list[str] = []
    notes: str = ""
    min_memory_gb: float = 0
    wait_timeout: int = Field(default=180, ge=30, le=3600)
    source: str = "builtin"

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not ID_RE.match(v):
            raise ValueError("must be lowercase letters, digits and dashes")
        return v

    @field_validator("icon")
    @classmethod
    def _icon(cls, v: str) -> str:
        if len(v) > 3:
            raise ValueError("icon is a 1-3 character badge, e.g. 'PG'")
        return v

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if not re.match(r"^#[0-9a-fA-F]{6}$", v):
            raise ValueError("color must be a hex value like #00c48c")
        return v

    @model_validator(mode="after")
    def _check(self) -> Template:
        keys = [f.key for f in self.fields] + [p.key for p in self.ports]
        dupes = {k for k in keys if keys.count(k) > 1}
        if dupes:
            raise ValueError(f"duplicate keys: {sorted(dupes)}")
        reserved = RESERVED_KEYS.intersection(keys)
        if reserved:
            raise ValueError(f"reserved keys cannot be used: {sorted(reserved)}")
        for name in self.files:
            if not FILENAME_RE.match(name) or name in RESERVED_FILES:
                raise ValueError(f"invalid file name: {name!r}")

        unknown_perms = set(self.permissions) - set(PERMISSIONS)
        if unknown_perms:
            raise ValueError(f"unknown permissions: {sorted(unknown_perms)}")
        if self.folder_keys and "host_folder" not in self.permissions:
            raise ValueError("folder fields need the 'host_folder' permission")
        for f in self.fields:
            if f.choices and f.default and f.default not in f.choices:
                raise ValueError(f"{f.key}: default must be one of its choices")

        problems = compose_safety_problems(self.compose, set(self.files),
                                           set(self.permissions), self.folder_keys)
        if problems:
            raise ValueError("unsafe compose: " + "; ".join(problems))

        known = set(keys) | RESERVED_KEYS
        used = set(VAR_RE.findall(yaml.safe_dump(self.compose)))
        for content in self.files.values():
            used |= set(VAR_RE.findall(content))
        for out in self.outputs:
            used |= set(VAR_RE.findall(out.value))
        unknown = used - known
        if unknown:
            raise ValueError(f"unknown variables referenced: {sorted(unknown)}")
        return self

    @property
    def secret_keys(self) -> set[str]:
        return {f.key for f in self.fields if f.secret}

    @property
    def folder_keys(self) -> set[str]:
        return {f.key for f in self.fields if f.type == "folder"}

    @property
    def advanced(self) -> bool:
        return bool(self.permissions)

    def permission_details(self) -> list[tuple[str, str]]:
        return [(p, PERMISSIONS[p]) for p in self.permissions]

    @property
    def services(self) -> list[str]:
        return list(self.compose.get("services", {}))

    @property
    def is_stack(self) -> bool:
        return len(self.services) > 1


def _is_bind_source(src: str) -> bool:
    return src.startswith(("/", ".", "~")) or (len(src) > 1 and src[1] == ":")


def compose_safety_problems(
    compose: dict[str, Any],
    allowed_files: set[str],
    permissions: set[str] = frozenset(),
    folder_keys: set[str] = frozenset(),
) -> list[str]:
    """Return a list of reasons this compose block is unsafe (empty list = OK).

    `permissions` unlock narrowly scoped exceptions: 'net_admin' allows exactly
    cap_add: [NET_ADMIN]; 'host_folder' allows binding "${KEY}" where KEY is a folder field
    (the folder itself is checked when the user submits the form).
    """
    problems: list[str] = []
    if not isinstance(compose, dict):
        return ["compose must be a mapping"]
    extra = set(compose) - ALLOWED_TOP_LEVEL
    if extra:
        problems.append(f"top-level keys not allowed: {sorted(extra)}")
    if "docker.sock" in yaml.safe_dump(compose):
        problems.append("mounting the Docker socket is not allowed")

    for section in ("volumes", "networks"):
        for vname, spec in (compose.get(section) or {}).items():
            if spec not in (None, {}):
                problems.append(f"{section}.{vname}: options are not allowed; use {{}}")

    services = compose.get("services")
    if not isinstance(services, dict) or not services:
        return problems + ["compose.services must define at least one service"]

    for name, svc in services.items():
        if not isinstance(svc, dict):
            problems.append(f"{name}: service must be a mapping")
            continue
        bad = FORBIDDEN_SERVICE_KEYS.intersection(svc)
        caps = svc.get("cap_add")
        allowed_caps = {ALLOWED_CAPS[p] for p in permissions if p in ALLOWED_CAPS}
        if caps is not None and isinstance(caps, list) and set(caps) <= allowed_caps and caps:
            bad = bad - {"cap_add"}
        if bad:
            problems.append(f"{name}: keys not allowed: {sorted(bad)}")
        if "image" not in svc:
            problems.append(f"{name}: an image is required")
        if "container_name" in svc:
            problems.append(f"{name}: container_name is set by compose; remove it")

        for port in svc.get("ports", []) or []:
            if not isinstance(port, str) or not port.startswith("${BIND}:"):
                problems.append(
                    f"{name}: ports must be strings like \"${{BIND}}:${{PORT}}:80\" (got {port!r})"
                )

        for vol in svc.get("volumes", []) or []:
            if isinstance(vol, dict):
                src = str(vol.get("source", ""))
                is_bind = vol.get("type") == "bind" or _is_bind_source(src)
            elif isinstance(vol, str):
                src = vol.split(":", 1)[0]
                is_bind = _is_bind_source(src)
            else:
                problems.append(f"{name}: invalid volume entry {vol!r}")
                continue
            folder = re.fullmatch(r"\$\{([A-Z][A-Z0-9_]*)\}", src)
            if folder and folder.group(1) in folder_keys and "host_folder" in permissions:
                continue
            if "$" in src:
                problems.append(f"{name}: volume source {src!r} may only be a folder field "
                                "(\"${KEY}\") with the 'host_folder' permission")
                continue
            if is_bind:
                rel = src[2:] if src.startswith("./") else None
                if rel is None or rel not in allowed_files:
                    problems.append(
                        f"{name}: bind mounts may only point at template files (./<file>), "
                        f"got {src!r}"
                    )
    return problems


class Catalog:
    def __init__(self, templates: dict[str, Template], errors: dict[str, str]):
        self.templates = templates
        self.errors = errors

    def get(self, template_id: str) -> Template | None:
        return self.templates.get(template_id)

    def all(self) -> list[Template]:
        return sorted(self.templates.values(), key=lambda t: (t.is_stack, t.category, t.name))

    @property
    def categories(self) -> list[str]:
        return sorted({t.category for t in self.templates.values()})


def load_template_file(path: Path, source: str) -> Template:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("file must contain a YAML mapping")
    data["source"] = source
    return Template.model_validate(data)


def load_catalog(extra_dirs: list[Path] | None = None) -> Catalog:
    """Load built-in templates, then user templates (~/.spinup/apps), which win on id clash."""
    dirs: list[tuple[Path, str]] = [(paths.BUILTIN_APPS_DIR, "builtin"), (paths.user_apps_dir(), "user")]
    dirs += [(d, "user") for d in extra_dirs or []]
    templates: dict[str, Template] = {}
    errors: dict[str, str] = {}
    for directory, source in dirs:
        if not directory.is_dir():
            continue
        for path in sorted(directory.glob("*.y*ml")):
            try:
                tpl = load_template_file(path, source)
            except (ValidationError, ValueError, yaml.YAMLError) as exc:
                errors[str(path)] = str(exc)
                log.warning("Skipping template %s: %s", path, exc)
                continue
            templates[tpl.id] = tpl
    return Catalog(templates, errors)
