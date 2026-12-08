"""Installed projects: one folder per project under ~/.spinup/projects/<name>/."""

from __future__ import annotations

import io
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from . import docker, paths, render
from .catalog import Template

META_FILE = "spinup.json"


def project_dir(name: str) -> Path:
    if not render.PROJECT_RE.match(name):
        raise ValueError("invalid project name")
    return paths.projects_dir() / name


def exists(name: str) -> bool:
    return (project_dir(name) / META_FILE).exists()


def names() -> set[str]:
    root = paths.projects_dir()
    if not root.is_dir():
        return set()
    return {p.name for p in root.iterdir() if (p / META_FILE).exists()}


def suggest_name(tpl: Template) -> str:
    taken = names()
    name, i = tpl.id, 2
    while name in taken:
        name, i = f"{tpl.id}-{i}", i + 1
    return name


def suggest_ports(tpl: Template) -> dict[str, int]:
    """The template's default ports, or the next free ones, so a new install starts out valid."""
    reserved = reserved_ports()
    chosen: set[int] = set()
    ports: dict[str, int] = {}
    for p in tpl.ports:
        port = p.default
        for candidate in range(p.default, min(p.default + 100, 65536)):
            if candidate not in reserved and candidate not in chosen and not render.port_in_use(candidate):
                port = candidate
                break
        ports[p.key] = port
        chosen.add(port)
    return ports


def write(tpl: Template, name: str, values: dict[str, str], expose: bool) -> Path:
    d = project_dir(name)
    d.mkdir(parents=True, exist_ok=False)
    (d / "docker-compose.yml").write_text(render.compose_yaml(tpl, name), encoding="utf-8")
    env_path = d / ".env"
    fd = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(render.env_text(values))
    for fname, content in render.rendered_files(tpl, values).items():
        (d / fname).write_text(content, encoding="utf-8")
    meta = {
        "name": name,
        "template": tpl.id,
        "template_name": tpl.name,
        "icon": tpl.icon,
        "color": tpl.color,
        "category": tpl.category,
        "expose": expose,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "port_keys": [p.key for p in tpl.ports],
        "secret_keys": sorted(tpl.secret_keys),
        "outputs": [o.model_dump() for o in tpl.outputs],
        "services": tpl.services,
        "folder_keys": sorted(tpl.folder_keys),
        "wait_timeout": tpl.wait_timeout,
        "permissions": tpl.permissions,
    }
    (d / META_FILE).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return d


def read_meta(name: str) -> dict:
    return json.loads((project_dir(name) / META_FILE).read_text(encoding="utf-8"))


def read_env(name: str) -> dict[str, str]:
    values: dict[str, str] = {}
    env_path = project_dir(name) / ".env"
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.lstrip().startswith("#"):
            continue
        key, val = line.split("=", 1)
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        values[key.strip()] = val
    return values


def reserved_ports(exclude: str | None = None) -> dict[int, str]:
    """Ports claimed by other spinup projects (even stopped ones, so a later start won't clash)."""
    result: dict[int, str] = {}
    for name in names():
        if name == exclude:
            continue
        try:
            meta, env = read_meta(name), read_env(name)
        except (OSError, json.JSONDecodeError):
            continue
        for key in meta.get("port_keys", []):
            if env.get(key, "").isdigit():
                result[int(env[key])] = name
    return result


def _status(containers: list[dict], expected: int) -> str:
    if not containers:
        return "not created"
    running = [c for c in containers if c["state"] == "running"]
    if any(c["health"] == "unhealthy" for c in containers):
        return "unhealthy"
    if any(c["health"] == "starting" for c in containers):
        return "starting"
    if len(running) == expected:
        return "running"
    if not running:
        return "stopped"
    return "partial"


def outputs(name: str, reveal: bool = False) -> list[dict]:
    meta = read_meta(name)
    return render.outputs(meta.get("outputs", []), read_env(name),
                          set(meta.get("secret_keys", [])), reveal)


def summary(name: str, containers: list[dict] | None = None) -> dict:
    meta = read_meta(name)
    env = read_env(name)
    if containers is None:
        containers = docker.managed_containers()
    mine = [c for c in containers if c["project"] == name]
    links = [o for o in outputs(name) if o["link"]]
    return {
        **meta,
        "version": env.get("VERSION", ""),
        "ports": {k: env.get(k, "") for k in meta.get("port_keys", [])},
        "containers": mine,
        "status": _status(mine, len(meta.get("services", [])) or 1),
        "links": links,
    }


def list_all() -> list[dict]:
    containers = docker.managed_containers()
    items = []
    for name in sorted(names()):
        try:
            items.append(summary(name, containers))
        except (OSError, json.JSONDecodeError):
            continue
    return items


def compose_file(name: str) -> str:
    return (project_dir(name) / "docker-compose.yml").read_text(encoding="utf-8")


def delete_files(name: str) -> None:
    d = project_dir(name)
    if d.is_dir() and d.parent == paths.projects_dir():
        shutil.rmtree(d)


def export_zip(name: str) -> bytes:
    """Compose file + .env.example (secrets replaced) + extra files, ready to use without spinup."""
    d = project_dir(name)
    meta = read_meta(name)
    env = read_env(name)
    secret_keys = set(meta.get("secret_keys", []))
    example = {k: ("change-me" if k in secret_keys else v) for k, v in env.items()}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(d.iterdir()):
            if f.is_file() and f.name not in (".env", META_FILE):
                zf.write(f, f"{name}/{f.name}")
        zf.writestr(f"{name}/.env.example", render.env_text(example))
        zf.writestr(
            f"{name}/README.txt",
            f"Exported from spinup ({meta['template_name']}).\n\n"
            "1. cp .env.example .env   (and set real passwords)\n"
            "2. docker compose up -d --wait\n"
            "3. docker compose down     (add -v to delete data)\n",
        )
    return buf.getvalue()
