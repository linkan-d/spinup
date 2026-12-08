"""`spinup` command line.

    spinup                      open the web UI (same as `spinup ui`)
    spinup apps                 list the catalog
    spinup show <app>           options for one app
    spinup install <app> ...    validate, pull, start, wait until healthy
    spinup status [project]     installed projects
    spinup info <project>       connection details
    spinup start|stop|restart <project>
    spinup logs <project>
    spinup remove <project> [--delete-data]
    spinup export <project>
    spinup doctor               check Docker
    spinup validate [files]     check template YAML files

Every install goes through the same validation and safety rules as the UI.
Exit codes: 0 success, 1 failure, 2 invalid input.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__

OK, FAILED, INVALID = 0, 1, 2


def _print_json(data) -> None:
    print(json.dumps(data, indent=2, default=str))


def _fail(msg: str, code: int = FAILED) -> int:
    print(f"✖ {msg}", file=sys.stderr)
    return code


def _parse_pairs(items: list[str] | None, what: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in items or []:
        if "=" not in item:
            raise ValueError(f"{what} must look like KEY=VALUE (got {item!r})")
        key, value = item.split("=", 1)
        result[key.strip()] = value
    return result


def _catalog():
    from .catalog import load_catalog

    return load_catalog()


def _template(app_id: str):
    cat = _catalog()
    tpl = cat.get(app_id)
    if not tpl:
        close = [t.id for t in cat.all() if app_id.lower() in (t.id + t.name.lower())]
        hint = f" Did you mean: {', '.join(close)}?" if close else " Run `spinup apps` to list apps."
        raise LookupError(f"Unknown app '{app_id}'.{hint}")
    return tpl


def _require_project(name: str) -> None:
    from . import projects, render

    if not render.PROJECT_RE.match(name) or not projects.exists(name):
        raise LookupError(f"No project named '{name}'. Run `spinup status` to list projects.")


# ---- commands --------------------------------------------------------------------------------

def cmd_ui(args) -> int:
    import uvicorn

    from .app import LOCAL_HOSTS, create_app

    extra: set[str] = set()
    if args.host not in LOCAL_HOSTS:
        print(f"⚠  Listening on {args.host}: anyone who can reach this machine can control "
              "Docker through spinup. Only do this on a trusted network.", file=sys.stderr)
        extra.add(args.host)
    extra.update(args.allow_host or [])
    url = f"http://{'127.0.0.1' if args.host in ('0.0.0.0', '::') else args.host}:{args.port}"
    print(f"spinup {__version__} → {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(extra_hosts=extra), host=args.host, port=args.port, log_level="warning")
    return OK


def cmd_apps(args) -> int:
    cat = _catalog()
    items = [{"id": t.id, "name": t.name, "category": t.category, "description": t.description,
              "services": t.services, "advanced": t.advanced} for t in cat.all()]
    if args.json:
        _print_json(items)
        return OK
    width = max(len(t["id"]) for t in items)
    for t in items:
        flag = "  [advanced]" if t["advanced"] else ""
        print(f"{t['id']:<{width}}  {t['category']:<16} {t['name']}{flag}")
    for path, err in cat.errors.items():
        print(f"⚠ skipped {path}: {err}", file=sys.stderr)
    return OK


def cmd_show(args) -> int:
    from . import projects

    tpl = _template(args.app)
    data = {
        "id": tpl.id, "name": tpl.name, "category": tpl.category, "description": tpl.description,
        "docs": tpl.docs, "versions": tpl.versions, "services": tpl.services,
        "suggested_name": projects.suggest_name(tpl),
        "ports": [{"key": p.key, "label": p.label, "default": p.default,
                   "suggested": projects.suggest_ports(tpl)[p.key]} for p in tpl.ports],
        "fields": [{"key": f.key, "label": f.label, "default": f.default, "secret": f.secret,
                    "generated_if_empty": f.generate, "optional": f.optional,
                    "choices": f.choices, "type": f.type, "help": f.help} for f in tpl.fields],
        "permissions": [{"key": k, "meaning": v} for k, v in tpl.permission_details()],
        "notes": tpl.notes, "min_memory_gb": tpl.min_memory_gb,
    }
    if args.json:
        _print_json(data)
        return OK
    print(f"{tpl.name}  ({tpl.id}, {tpl.category})\n{tpl.description}")
    if tpl.docs:
        print(f"Docs: {tpl.docs}")
    print(f"\nVersions (--version): {', '.join(tpl.versions)}  (any tag works)")
    print(f"Suggested project name (--name): {data['suggested_name']}")
    if tpl.ports:
        print("\nPorts (--port KEY=N):")
        for p in data["ports"]:
            print(f"  {p['key']:<20} {p['label']} (default {p['default']}, free: {p['suggested']})")
    if tpl.fields:
        print("\nSettings (--set KEY=VALUE):")
        for f in tpl.fields:
            extra = []
            if f.default:
                extra.append(f"default {f.default}")
            if f.choices:
                extra.append(f"one of {', '.join(f.choices)}")
            if f.secret:
                extra.append("secret" + (", generated if empty" if f.generate else ""))
            if f.type == "folder":
                extra.append("folder inside your home directory")
            print(f"  {f.key:<20} {f.label}" + (f" ({'; '.join(extra)})" if extra else ""))
    if tpl.permissions:
        print("\n⚠ Advanced permissions (install needs --accept-permissions):")
        for key, text in tpl.permission_details():
            print(f"  {key}: {text}")
    if tpl.notes:
        print(f"\nNotes: {tpl.notes}")
    return OK


def cmd_install(args) -> int:
    from . import docker, jobs, paths, projects, render

    tpl = _template(args.app)
    try:
        ports = {k: int(v) for k, v in _parse_pairs(args.port, "--port").items()}
        fields = _parse_pairs(args.set, "--set")
    except ValueError as exc:
        return _fail(str(exc), INVALID)
    unknown = (set(ports) - {p.key for p in tpl.ports}) | (set(fields) - {f.key for f in tpl.fields})
    if unknown:
        return _fail(f"Unknown option(s) for {tpl.id}: {', '.join(sorted(unknown))}. "
                     f"See `spinup show {tpl.id}`.", INVALID)

    name = args.name or projects.suggest_name(tpl)
    ports = {**projects.suggest_ports(tpl), **ports}
    req = render.InstallRequest(template=tpl.id, project=name,
                                version=args.version or tpl.versions[0], expose=args.expose,
                                ports=ports, fields=fields,
                                accept_permissions=args.accept_permissions)
    v = render.validate_request(tpl, req, taken_projects=projects.names(),
                                reserved_ports=projects.reserved_ports(),
                                generate_secrets=not args.dry_run, require_accept=not args.dry_run)
    if not v.ok:
        if args.json:
            _print_json({"ok": False, "errors": v.errors})
        else:
            print("✖ Invalid input:", file=sys.stderr)
            for key, msg in v.errors.items():
                print(f"  {key}: {msg}", file=sys.stderr)
        return INVALID

    if args.dry_run:
        shown = render.masked(tpl, v.values)
        print(f"# Project folder: {paths.projects_dir() / name}\n")
        print("# docker-compose.yml\n" + render.compose_yaml(tpl, name))
        print("# .env (secrets masked)\n" + render.env_text(shown))
        for fname, content in render.rendered_files(tpl, shown).items():
            print(f"# {fname}\n{content}")
        print("# Commands\n" + "\n".join(render.commands()))
        return OK

    if not docker.info(use_cache=False)["running"]:
        return _fail("Docker engine is not running. Start Docker Desktop (or run `spinup doctor`).")
    job = jobs.run_sync("install", f"Install {tpl.name}", name,
                        jobs.install(tpl, name, v.values, args.expose), echo=print)
    if job.status != "success":
        print(f"\nThe project folder was kept for inspection. Clean up with: "
              f"spinup remove {name} --delete-data", file=sys.stderr)
        return FAILED
    print()
    return _print_info(name, reveal=False, as_json=args.json)


def _print_info(name: str, reveal: bool, as_json: bool) -> int:
    from . import paths, projects

    outs = projects.outputs(name, reveal=reveal)
    if as_json:
        _print_json({"project": name, "folder": str(paths.projects_dir() / name), "outputs": outs})
        return OK
    print(f"✔ {name}: connection details")
    width = max((len(o["label"]) for o in outs), default=0)
    for o in outs:
        print(f"  {o['label']:<{width}}  {o['value']}")
    if not reveal and any(o["secret"] for o in outs):
        print(f"\n  Secrets are masked. Show them with: spinup info {name} --reveal")
    print(f"  Files: {paths.projects_dir() / name}")
    return OK


def cmd_info(args) -> int:
    _require_project(args.project)
    return _print_info(args.project, args.reveal, args.json)


def cmd_status(args) -> int:
    from . import projects

    if args.project:
        _require_project(args.project)
        items = [projects.summary(args.project)]
    else:
        items = projects.list_all()
    if args.json:
        _print_json([{k: v for k, v in i.items() if k != "outputs"} for i in items])
        return OK
    if not items:
        print("No projects yet. Install one with: spinup install <app>   (see `spinup apps`)")
        return OK
    for i in items:
        ports = ", ".join(f"{k}={v}" for k, v in i["ports"].items())
        print(f"{i['name']:<24} {i['status']:<12} {i['template_name']:<28} {i['version']:<14} {ports}")
        if args.project:
            for c in i["containers"]:
                print(f"    {c['service']:<16} {c['health'] or c['state']:<10} {c['image']}  {c['ports']}")
    return OK


def _action(args, act: str, delete_data: bool = False) -> int:
    from . import jobs

    _require_project(args.project)
    job = jobs.run_sync(act, f"{act} {args.project}", args.project,
                        jobs.action(args.project, act, delete_data), echo=print)
    return OK if job.status == "success" else FAILED


def cmd_start(args) -> int:
    return _action(args, "start")


def cmd_stop(args) -> int:
    return _action(args, "stop")


def cmd_restart(args) -> int:
    return _action(args, "restart")


def cmd_remove(args) -> int:
    return _action(args, "remove", args.delete_data)


def cmd_logs(args) -> int:
    from . import docker, projects

    _require_project(args.project)
    res = docker.run(["compose", "logs", "--tail", str(max(1, min(args.tail, 5000))), "--no-color"],
                     cwd=projects.project_dir(args.project), timeout=60)
    print(docker.ANSI_RE.sub("", res.stdout + res.stderr).rstrip() or "(no logs)")
    return OK if res.returncode == 0 else FAILED


def cmd_export(args) -> int:
    from . import projects

    _require_project(args.project)
    out = Path(args.output or f"{args.project}.zip").expanduser()
    out.write_bytes(projects.export_zip(args.project))
    print(f"✔ Exported to {out.resolve()} (secrets replaced by 'change-me' in .env.example)")
    return OK


def cmd_doctor(args) -> int:
    import shutil

    from . import docker, paths

    info = docker.info(use_cache=False)
    data = {"spinup": __version__, "python": sys.version.split()[0],
            "docker_cli": shutil.which("docker"), "data_dir": str(paths.home()), **info}
    if args.json:
        _print_json(data)
        return OK if info["running"] else FAILED
    print(f"spinup   {__version__}  (Python {data['python']})")
    print(f"data dir {data['data_dir']}")
    if info["running"]:
        print(f"docker   ✔ running · {info['version']} · {info['arch']} · {info['cpus']} CPUs · "
              f"{info['mem_gb']} GB · {info['os']}")
        return OK
    print(f"docker   ✖ not reachable: {info.get('error')}")
    print("         Start Docker Desktop, then run `spinup doctor` again.")
    return FAILED


def cmd_validate(args) -> int:
    from . import paths
    from .catalog import load_template_file

    files = [Path(p) for p in args.files] or sorted(paths.BUILTIN_APPS_DIR.glob("*.y*ml"))
    failed = 0
    for f in files:
        try:
            tpl = load_template_file(f, "check")
            print(f"✔ {f.name}: {tpl.name} ({len(tpl.services)} service(s))")
        except Exception as exc:  # noqa: BLE001
            failed += 1
            print(f"✖ {f.name}: {exc}")
    return FAILED if failed else OK


# ---- parser ----------------------------------------------------------------------------------

def _ui_options(p: argparse.ArgumentParser, defaults: bool) -> None:
    sup = argparse.SUPPRESS
    p.add_argument("--port", type=int, default=7878 if defaults else sup, help="UI port (default 7878)")
    p.add_argument("--host", default="127.0.0.1" if defaults else sup,
                   help="Bind address (default 127.0.0.1)")
    p.add_argument("--allow-host", action="append", default=None if defaults else sup,
                   help="Extra Host header to accept")
    p.add_argument("--no-browser", action="store_true", default=False if defaults else sup,
                   help="Don't open the browser")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spinup", description="Pick an app, get a ready-to-use Docker container.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Run `spinup <command> -h` for details. With no command, the web UI opens.")
    parser.add_argument("--version", action="version", version=f"spinup {__version__}")
    _ui_options(parser, defaults=True)
    sub = parser.add_subparsers(dest="cmd", metavar="<command>")

    def add(name, func, help_, project=False, json_=False):
        p = sub.add_parser(name, help=help_, description=help_)
        p.set_defaults(func=func)
        if project:
            p.add_argument("project", help="Project name (see `spinup status`)")
        if json_:
            p.add_argument("--json", action="store_true", help="Machine-readable output")
        return p

    _ui_options(add("ui", cmd_ui, "Open the web UI"), defaults=False)
    add("apps", cmd_apps, "List the app catalog", json_=True)
    add("show", cmd_show, "Show an app's options", json_=True).add_argument("app")

    p = add("install", cmd_install, "Install an app: validate, pull, start, wait until healthy",
            json_=True)
    p.add_argument("app", help="App id from `spinup apps`")
    p.add_argument("--name", help="Project name (default: app id, made unique)")
    p.add_argument("--version", help="Image tag (default: first suggested version)")
    p.add_argument("--port", action="append", metavar="KEY=N", help="Host port, e.g. PORT=5433")
    p.add_argument("--set", action="append", metavar="KEY=VALUE",
                   help="Setting, e.g. POSTGRES_DB=shop (secrets left out are generated)")
    p.add_argument("--expose", action="store_true",
                   help="Bind ports to 0.0.0.0 (reachable from your network)")
    p.add_argument("--accept-permissions", action="store_true",
                   help="Confirm an advanced app's extra permissions")
    p.add_argument("--dry-run", action="store_true",
                   help="Validate and print the compose file without installing")

    add("status", cmd_status, "List installed projects", json_=True).add_argument(
        "project", nargs="?", help="Show one project in detail")
    add("info", cmd_info, "Show a project's connection details", project=True,
        json_=True).add_argument("--reveal", action="store_true", help="Show secrets in clear text")
    add("start", cmd_start, "Start a project and wait until healthy", project=True)
    add("stop", cmd_stop, "Stop a project", project=True)
    add("restart", cmd_restart, "Restart a project", project=True)
    add("logs", cmd_logs, "Show a project's logs", project=True).add_argument(
        "--tail", type=int, default=200, help="Number of lines (default 200)")
    add("remove", cmd_remove, "Remove a project's containers", project=True).add_argument(
        "--delete-data", action="store_true",
        help="Also delete its Docker volumes and project folder (folders you chose are kept)")
    add("export", cmd_export, "Export a project as a plain compose folder (.zip)",
        project=True).add_argument("-o", "--output", help="Output .zip path")
    add("doctor", cmd_doctor, "Check that Docker is installed and running", json_=True)
    add("validate", cmd_validate, "Validate template YAML files").add_argument("files", nargs="*")
    return parser


def _safe_console() -> None:
    """Never crash on consoles that can't show symbols like ✔ (e.g. legacy Windows code pages)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (ValueError, OSError):
                pass


def main(argv: list[str] | None = None) -> int:
    _safe_console()
    args = build_parser().parse_args(argv)
    func = getattr(args, "func", cmd_ui)
    try:
        return func(args)
    except (LookupError, ValueError) as exc:
        return _fail(str(exc).strip("'\""), INVALID)
    except KeyboardInterrupt:
        return _fail("Interrupted.")


if __name__ == "__main__":
    raise SystemExit(main())
