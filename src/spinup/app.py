"""FastAPI app: HTML pages + a small JSON API."""

from __future__ import annotations

import asyncio
import json
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import __version__, docker, jobs, paths, projects, render
from .catalog import Catalog, load_catalog

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


class ActionRequest(BaseModel):
    delete_data: bool = False


def create_app(catalog: Catalog | None = None, extra_hosts: set[str] | None = None) -> FastAPI:
    app = FastAPI(title="spinup", version=__version__, docs_url=None, redoc_url=None)
    app.state.catalog = catalog or load_catalog()
    app.state.jobs = jobs.JobManager()
    allowed_hosts = LOCAL_HOSTS | (extra_hosts or set())
    templates = Jinja2Templates(directory=str(paths.WEB_DIR / "templates"))
    templates.env.globals.update(version=__version__)
    app.mount("/static", StaticFiles(directory=str(paths.WEB_DIR / "static")), name="static")

    # ---- security: block DNS-rebinding and cross-site requests ------------------------------
    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in allowed_hosts:
            return JSONResponse({"detail": "Host not allowed"}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and (urlsplit(origin).hostname or "") not in allowed_hosts:
                return JSONResponse({"detail": "Cross-origin request blocked"}, status_code=403)
            ctype = request.headers.get("content-type", "")
            if not ctype.startswith("application/json"):
                return JSONResponse({"detail": "JSON body required"}, status_code=415)
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def cat() -> Catalog:
        return app.state.catalog

    def page(request: Request, name: str, **ctx) -> HTMLResponse:
        ctx.setdefault("docker", docker.info())
        return templates.TemplateResponse(request, name, ctx)

    def get_template(template_id: str):
        tpl = cat().get(template_id)
        if not tpl:
            raise HTTPException(404, "Unknown app")
        return tpl

    def require_project(name: str) -> None:
        if not render.PROJECT_RE.match(name) or not projects.exists(name):
            raise HTTPException(404, "Unknown project")

    # ---- pages -------------------------------------------------------------------------------
    @app.get("/", response_class=HTMLResponse)
    def catalog_page(request: Request):
        return page(request, "catalog.html", nav="catalog", templates=cat().all(),
                    categories=cat().categories, errors=cat().errors)

    @app.get("/apps/{template_id}", response_class=HTMLResponse)
    def configure_page(request: Request, template_id: str):
        tpl = get_template(template_id)
        return page(request, "configure.html", nav="catalog", tpl=tpl,
                    default_project=projects.suggest_name(tpl),
                    suggested_ports=projects.suggest_ports(tpl))

    @app.get("/jobs/{job_id}", response_class=HTMLResponse)
    def job_page(request: Request, job_id: str):
        job = app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Unknown job")
        return page(request, "job.html", nav="installed", job=job, steps=jobs.STEPS)

    @app.get("/installed", response_class=HTMLResponse)
    def installed_page(request: Request):
        return page(request, "installed.html", nav="installed", items=projects.list_all())

    @app.get("/installed/{name}", response_class=HTMLResponse)
    def project_page(request: Request, name: str):
        require_project(name)
        return page(request, "project.html", nav="installed", p=projects.summary(name),
                    outputs=projects.outputs(name), compose=projects.compose_file(name))

    # ---- API ---------------------------------------------------------------------------------
    @app.get("/api/status")
    def api_status():
        return {"version": __version__, "docker": docker.info(use_cache=False),
                "templates": len(cat().templates)}

    @app.post("/api/docker/start")
    def api_docker_start():
        return {"message": docker.start_desktop()}

    @app.post("/api/preview")
    def api_preview(req: render.InstallRequest):
        tpl = get_template(req.template)
        v = render.validate_request(tpl, req, taken_projects=projects.names(),
                                    reserved_ports=projects.reserved_ports(),
                                    generate_secrets=False, require_accept=False)
        shown = render.masked(tpl, v.values)
        project = req.project if render.PROJECT_RE.match(req.project) else "my-project"
        files = render.rendered_files(tpl, shown)
        return {
            "errors": v.errors,
            "compose": render.compose_yaml(tpl, project),
            "env": render.env_text(shown),
            "files": files,
            "commands": render.commands(),
            "folder": str(paths.projects_dir() / project),
        }

    @app.post("/api/install")
    def api_install(req: render.InstallRequest):
        tpl = get_template(req.template)
        v = render.validate_request(tpl, req, taken_projects=projects.names(),
                                    reserved_ports=projects.reserved_ports())
        if not v.ok:
            return JSONResponse({"errors": v.errors}, status_code=422)
        try:
            job = app.state.jobs.start("install", f"Install {tpl.name}", req.project,
                                       jobs.install(tpl, req.project, v.values, req.expose))
        except jobs.JobFailed as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"job": job.id, "url": f"/jobs/{job.id}"}

    @app.get("/api/projects")
    def api_projects():
        return projects.list_all()

    @app.get("/api/projects/{name}")
    def api_project(name: str):
        require_project(name)
        return {**projects.summary(name), "outputs": projects.outputs(name)}

    @app.get("/api/projects/{name}/outputs/{index}")
    def api_reveal(name: str, index: int):
        require_project(name)
        outs = projects.outputs(name, reveal=True)
        if not 0 <= index < len(outs):
            raise HTTPException(404, "Unknown output")
        return {"value": outs[index]["value"]}

    @app.post("/api/projects/{name}/{act}")
    def api_action(name: str, act: str, body: ActionRequest):
        require_project(name)
        if act not in ("start", "stop", "restart", "remove"):
            raise HTTPException(404, "Unknown action")
        try:
            job = app.state.jobs.start(act, f"{act.capitalize()} {name}", name,
                                       jobs.action(name, act, body.delete_data))
        except jobs.JobFailed as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"job": job.id, "url": f"/jobs/{job.id}"}

    @app.get("/api/projects/{name}/logs")
    def api_logs(name: str, tail: int = 300):
        require_project(name)
        tail = max(10, min(tail, 5000))
        res = docker.run(["compose", "logs", "--tail", str(tail), "--no-color"],
                         cwd=projects.project_dir(name), timeout=30)
        return {"logs": docker.ANSI_RE.sub("", res.stdout + res.stderr)}

    @app.get("/api/projects/{name}/export")
    def api_export(name: str):
        require_project(name)
        return Response(projects.export_zip(name), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})

    @app.get("/api/jobs/{job_id}")
    def api_job(job_id: str):
        job = app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Unknown job")
        return {**job.to_dict(), "lines": job.lines}

    @app.get("/api/jobs/{job_id}/events")
    async def api_job_events(job_id: str):
        job = app.state.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "Unknown job")

        async def events():
            sent, step = 0, None
            while True:
                lines = job.lines
                while sent < len(lines):
                    yield f"data: {json.dumps({'type': 'line', 'text': lines[sent]})}\n\n"
                    sent += 1
                if job.step != step:
                    step = job.step
                    yield f"data: {json.dumps({'type': 'step', 'step': step})}\n\n"
                if job.status != "running" and sent >= len(job.lines):
                    yield f"data: {json.dumps({'type': 'done', **job.to_dict()})}\n\n"
                    return
                await asyncio.sleep(0.25)

        return StreamingResponse(events(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    return app
