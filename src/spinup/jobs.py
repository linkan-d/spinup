"""Background jobs (install, start, stop, ...) with a live log the UI can stream."""

from __future__ import annotations

import os
import threading
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from . import docker, projects
from .catalog import Template

MAX_LINES = 5000
STEPS = ["validate", "pull", "start", "ready"]


class JobFailed(Exception):
    pass


@dataclass
class Job:
    id: str
    title: str
    project: str
    kind: str
    status: str = "running"  # running | success | failed
    step: str = ""
    lines: list[str] = field(default_factory=list)
    created: float = field(default_factory=time.time)
    error: str = ""
    echo: Callable[[str], None] | None = field(default=None, repr=False)

    def log(self, line: str) -> None:
        if self.echo:
            self.echo(line)
        self.lines.append(line)
        if len(self.lines) > MAX_LINES:
            del self.lines[: len(self.lines) - MAX_LINES]

    def set_step(self, step: str, message: str) -> None:
        self.step = step
        self.log(f"▸ {message}")

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "project": self.project, "kind": self.kind,
                "status": self.status, "step": self.step, "error": self.error}


class JobManager:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def busy(self, project: str) -> bool:
        return any(j.project == project and j.status == "running" for j in self.jobs.values())

    def start(self, kind: str, title: str, project: str, fn: Callable[[Job], None]) -> Job:
        with self._lock:
            if self.busy(project):
                raise JobFailed(f"'{project}' is busy with another action. Try again shortly.")
            job = Job(id=uuid.uuid4().hex[:12], title=title, project=project, kind=kind)
            self.jobs[job.id] = job
            self._prune()

        def runner() -> None:
            try:
                fn(job)
                job.status = "success"
            except JobFailed as exc:
                job.error = str(exc)
                job.log(f"✖ {exc}")
                job.status = "failed"
            except Exception as exc:  # noqa: BLE001 - surface anything to the UI
                job.error = str(exc)
                job.log(f"✖ Unexpected error: {exc}")
                job.log(traceback.format_exc())
                job.status = "failed"

        threading.Thread(target=runner, daemon=True, name=f"job-{job.id}").start()
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def _prune(self) -> None:
        if len(self.jobs) > 100:
            done = sorted((j for j in self.jobs.values() if j.status != "running"),
                          key=lambda j: j.created)
            for j in done[: len(self.jobs) - 100]:
                self.jobs.pop(j.id, None)


def run_sync(kind: str, title: str, project: str, fn: Callable[[Job], None],
             echo: Callable[[str], None]) -> Job:
    """Run a job body in the foreground (used by the CLI), echoing each log line."""
    job = Job(id=uuid.uuid4().hex[:12], title=title, project=project, kind=kind, echo=echo)
    try:
        fn(job)
        job.status = "success"
    except JobFailed as exc:
        job.error = str(exc)
        job.log(f"✖ {exc}")
        job.status = "failed"
    return job


# ---- job bodies -----------------------------------------------------------------------------

def _require_docker(job: Job) -> dict:
    info = docker.info(use_cache=False)
    if not info["running"]:
        raise JobFailed(f"Docker engine is not running ({info.get('error')}). Start Docker Desktop.")
    job.log(f"  Docker {info['version']} · {info['arch']} · {info['cpus']} CPUs · "
            f"{info['mem_gb']} GB")
    return info


def _compose(job: Job, name: str, args: list[str], fail_msg: str) -> None:
    code = docker.compose(projects.project_dir(name), args, lambda line: job.log("  " + line))
    if code != 0:
        raise JobFailed(f"{fail_msg} (exit code {code})")


def _prepare_folders(job: Job, name: str) -> None:
    """Create host data folders and make sure no other running container is using them."""
    meta, env = projects.read_meta(name), projects.read_env(name)
    folders = [env[k] for k in meta.get("folder_keys", []) if env.get(k)]
    if not folders:
        return
    mine = {c["name"] for c in docker.managed_containers() if c["project"] == name}
    in_use = docker.mounted_sources()
    for folder in folders:
        os.makedirs(folder, exist_ok=True)
        owner = in_use.get(os.path.realpath(folder))
        if owner and owner not in mine:
            raise JobFailed(f"The folder {folder} is in use by the running container '{owner}'. "
                            "Stop it first: two machines writing the same disk would corrupt it.")
        job.log(f"  Data folder: {folder}")


def _up(job: Job, name: str) -> None:
    _prepare_folders(job, name)
    timeout = str(projects.read_meta(name).get("wait_timeout", 180))
    job.set_step("start", "Starting containers and waiting until healthy…")
    try:
        _compose(job, name, ["--progress", "plain", "up", "-d", "--wait", "--wait-timeout", timeout],
                 "Containers did not become healthy")
    except JobFailed:
        job.log("▸ Last log lines:")
        docker.compose(projects.project_dir(name), ["logs", "--tail", "40", "--no-color"],
                       lambda line: job.log("  " + line))
        raise


def install(tpl: Template, name: str, values: dict[str, str], expose: bool) -> Callable[[Job], None]:
    def body(job: Job) -> None:
        job.set_step("validate", "Checking Docker engine…")
        info = _require_docker(job)
        if tpl.min_memory_gb and info["mem_gb"] < tpl.min_memory_gb:
            job.log(f"  ⚠ {tpl.name} needs at least {tpl.min_memory_gb:g} GB but Docker has "
                    f"{info['mem_gb']} GB. Raise it in Docker Desktop → Settings → Resources.")
        path = projects.write(tpl, name, values, expose)
        job.log(f"  Project files written to {path}")

        job.set_step("pull", "Pulling images…")
        _compose(job, name, ["--progress", "plain", "pull"],
                 "Could not pull images. Check the version tag and your network")

        res = docker.run(["compose", "config", "--images"], cwd=path, timeout=30)
        for image in res.stdout.split():
            arch = docker.image_arch(image)
            if arch and info["arch"] and arch != info["arch"]:
                job.log(f"  ⚠ {image} is built for {arch}, your engine is {info['arch']}. "
                        "It will run under emulation and may be slow.")

        _up(job, name)
        job.set_step("ready", "Ready ✔")
    return body


def action(name: str, act: str, delete_data: bool = False) -> Callable[[Job], None]:
    def body(job: Job) -> None:
        _require_docker(job)
        if act == "start":
            _up(job, name)
        elif act == "stop":
            job.set_step("start", "Stopping…")
            _compose(job, name, ["stop"], "Stop failed")
        elif act == "restart":
            job.set_step("start", "Restarting…")
            _compose(job, name, ["restart"], "Restart failed")
        elif act == "remove":
            job.set_step("start", "Removing containers" + (" and data…" if delete_data else "…"))
            args = ["down", "--remove-orphans"] + (["-v"] if delete_data else [])
            _compose(job, name, args, "Remove failed")
            if delete_data:
                projects.delete_files(name)
                job.log("  Project folder deleted.")
        else:
            raise JobFailed(f"Unknown action {act}")
        job.set_step("ready", "Done ✔")
    return body
