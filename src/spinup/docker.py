"""Thin wrapper around the docker CLI. Commands are always argument lists, never shell strings."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_FALLBACK_PATHS = [
    "/usr/local/bin/docker",
    "/opt/homebrew/bin/docker",
    str(Path.home() / ".docker/bin/docker"),
    "/Applications/Docker.app/Contents/Resources/bin/docker",
    r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
]
_info_cache: tuple[float, dict] | None = None


class DockerError(RuntimeError):
    pass


def docker_bin() -> str:
    found = shutil.which("docker")
    if found:
        return found
    for candidate in _FALLBACK_PATHS:
        if os.path.exists(candidate):
            return candidate
    raise DockerError("The docker CLI was not found. Install Docker Desktop: https://docs.docker.com/get-docker/")


def run(args: list[str], cwd: Path | None = None, timeout: float = 60) -> subprocess.CompletedProcess:
    return subprocess.run(
        [docker_bin(), *args], cwd=cwd, capture_output=True, text=True, timeout=timeout,
        encoding="utf-8", errors="replace",
        env={**os.environ, "NO_COLOR": "1"},
    )


def stream(args: list[str], on_line: Callable[[str], None], cwd: Path | None = None,
           timeout: float = 1800) -> int:
    """Run a docker command, sending each output line to on_line. Returns the exit code."""
    proc = subprocess.Popen(
        [docker_bin(), *args], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, bufsize=1, encoding="utf-8", errors="replace", env={**os.environ, "NO_COLOR": "1"},
    )
    start = time.monotonic()
    assert proc.stdout is not None
    for line in proc.stdout:
        line = ANSI_RE.sub("", line.rstrip("\r\n"))
        if line.strip():
            on_line(line)
        if time.monotonic() - start > timeout:
            proc.kill()
            on_line(f"Timed out after {int(timeout)}s")
            return 124
    return proc.wait()


def compose(project_dir: Path, args: list[str], on_line: Callable[[str], None]) -> int:
    return stream(["compose", *args], on_line, cwd=project_dir)


def info(use_cache: bool = True) -> dict:
    """Docker engine status. Never raises; returns {'running': False, 'error': ...} on failure."""
    global _info_cache
    now = time.monotonic()
    if use_cache and _info_cache and now - _info_cache[0] < 5:
        return _info_cache[1]
    try:
        res = run(["info", "--format", "{{json .}}"], timeout=10)
        if res.returncode != 0:
            raise DockerError((res.stderr or res.stdout).strip() or "docker info failed")
        data = json.loads(res.stdout)
        if data.get("ServerErrors"):
            raise DockerError("; ".join(data["ServerErrors"]))
        result = {
            "running": True,
            "version": data.get("ServerVersion", "?"),
            "arch": normalize_arch(data.get("Architecture", "")),
            "os": data.get("OperatingSystem", ""),
            "cpus": data.get("NCPU", 0),
            "mem_gb": round((data.get("MemTotal") or 0) / 1024**3, 1),
            "containers_running": data.get("ContainersRunning", 0),
        }
    except (DockerError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        result = {"running": False, "error": str(exc).splitlines()[0] if str(exc) else "unknown"}
    _info_cache = (now, result)
    return result


def normalize_arch(arch: str) -> str:
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(arch, arch)


def image_arch(image: str) -> str | None:
    res = run(["image", "inspect", "--format", "{{.Architecture}}", image], timeout=15)
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def start_desktop() -> str:
    """Try to launch Docker Desktop. Returns a human-readable message."""
    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.Popen(["open", "-a", "Docker"])
        elif system == "Windows":
            exe = r"C:\Program Files\Docker\Docker\Docker Desktop.exe"
            subprocess.Popen([exe])
        elif system == "Linux":
            subprocess.Popen(["systemctl", "--user", "start", "docker-desktop"])
        else:
            return f"Don't know how to start Docker on {system}. Start it manually."
    except OSError as exc:
        return f"Could not start Docker Desktop: {exc}"
    return "Starting Docker Desktop… this can take up to a minute."


def mounted_sources() -> dict[str, str]:
    """Host paths bind-mounted by running containers -> container name."""
    ids = run(["ps", "-q"], timeout=15).stdout.split()
    if not ids:
        return {}
    res = run(["inspect", "--format",
               "{{.Name}}|{{range .Mounts}}{{if eq .Type \"bind\"}}{{.Source}}|{{end}}{{end}}", *ids],
              timeout=20)
    result: dict[str, str] = {}
    for line in res.stdout.splitlines():
        name, *sources = line.split("|")
        for src in filter(None, sources):
            result[os.path.realpath(src)] = name.lstrip("/")
    return result


def managed_containers() -> list[dict]:
    """All containers created by spinup, with their compose project and service."""
    res = run(["ps", "-a", "--filter", "label=io.spinup.managed=true", "--format", "{{json .}}"],
              timeout=20)
    if res.returncode != 0:
        return []
    out = []
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        c = json.loads(line)
        labels = dict(
            part.split("=", 1) for part in (c.get("Labels") or "").split(",") if "=" in part
        )
        status = c.get("Status", "")
        health = None
        for h in ("healthy", "unhealthy", "health: starting"):
            if f"({h})" in status:
                health = h.replace("health: ", "")
        out.append({
            "name": c.get("Names", ""),
            "project": labels.get("com.docker.compose.project", ""),
            "service": labels.get("com.docker.compose.service", ""),
            "image": c.get("Image", ""),
            "state": c.get("State", ""),
            "status": status,
            "health": health,
            "ports": c.get("Ports", ""),
        })
    return out
