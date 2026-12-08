---
name: spinup
description: >-
  Sets up ready-to-use Docker apps on this machine and manages them: PostgreSQL, MySQL, MariaDB,
  MongoDB, Redis, RabbitMQ, Nginx, Grafana, stacks (PostgreSQL + pgAdmin, Prometheus + Grafana)
  and a Windows virtual machine. Every install is validated (free ports, safe values,
  localhost-only by default), pulled, started and health-checked, then the connection details are
  shown. Also starts, stops, restarts, shows logs, exports and removes those projects, opens a web
  dashboard, and can add new apps as templates. Use when the user says "set up postgres", "spin up
  redis", "I need a local database", "run rabbitmq", "give me a mysql for my app", "start a
  windows vm", "what containers do I have", "stop my postgres", "show the logs", "remove the
  database", "connection string", "open the spinup dashboard", or asks for any local
  Docker-based service.
argument-hint: "[app or request, e.g. postgres 17 on port 5433]"
---

# spinup

spinup turns a request like "Postgres 17 on port 5433" into a running, health-checked container
with a generated password and a connection URL. It writes a normal Docker Compose project per app
under `~/.spinup/projects/<name>/`.

**Always go through the spinup CLI.** Do not run `docker run` / `docker compose up` yourself to
create containers: the CLI enforces the validation and safety rules (localhost-only ports, no
privileged containers, protected folders, port and disk conflict checks) and labels everything so
it can be managed later. Read-only `docker` commands for diagnosis are fine.

`${CLAUDE_SKILL_DIR}` is this skill's folder. The CLI is:

```bash
SPINUP="${CLAUDE_SKILL_DIR}/scripts/spinup"
```

Use this CLI for everything, including read-only questions ("what can you install?",
"is Docker running?"). Don't read the template files or improvise Docker commands instead.
The very first call sets spinup up in its own folder (`~/.spinup/venv`, needs Python 3.10+,
~30s). That is the expected, self-contained setup this plugin ships with, so just run it; no
need to ask.

## Commands

```bash
"$SPINUP" doctor                       # is Docker running? (run this first if unsure)
"$SPINUP" apps                         # list the catalog
"$SPINUP" show <app> --json            # versions, ports, settings, permissions, notes for one app
"$SPINUP" install <app> [--name N] [--version TAG] [--port KEY=N ...] [--set KEY=VALUE ...] \
                        [--expose] [--accept-permissions] [--dry-run] [--json]
"$SPINUP" status [project] [--json]    # installed projects and their health
"$SPINUP" info <project> [--reveal]    # connection details (secrets masked unless --reveal)
"$SPINUP" start|stop|restart <project>
"$SPINUP" logs <project> [--tail 200]
"$SPINUP" remove <project> [--delete-data]
"$SPINUP" export <project> [-o file.zip]
"$SPINUP" ui --no-browser [--port 7878] # web dashboard (long-running; see below)
"$SPINUP" validate [file.yaml]         # check a template
```

Exit codes: `0` ok, `1` failed (the output explains why), `2` invalid input (fix the flags and retry).

## How to handle a request

1. **Pick the app.** Map the request to an id from `apps` (e.g. "postgres", "stack-postgres-pgadmin").
   If several fit (Postgres alone vs. with pgAdmin), choose the closest and mention the other.
2. **Read its options** with `show <app> --json`. Use the keys it lists for `--port` and `--set`.
   Only set what the user asked for. Defaults and suggested free ports are already sensible.
3. **Preview when useful.** For anything non-trivial, or if the user wants to see it first, run
   `install ... --dry-run` and summarize (image, ports, folder).
4. **Install.** Run `install` with a Bash timeout of 600000 ms, since image pulls can be large.
   The command streams progress and ends with the connection details.
5. **Report back** in a short summary: project name, status, ports, connection URL (masked), and
   how to manage it (`stop`, `logs`, `remove`). Mention it's bound to localhost.

## Ask the user first, and wait for a clear yes, before:

- `--accept-permissions`: advanced apps (marked `[advanced]`, e.g. the Windows VM). Quote the
  permissions and notes from `show` and ask. Never add this flag on your own.
- `--expose`: makes the app reachable from the user's network.
- `remove`, and especially `remove --delete-data`, which permanently deletes the app's data volumes.
- Installing several apps at once, or anything needing more memory than Docker has (`doctor`
  shows Docker's memory).

## Secrets

- Leave passwords out of `--set` so spinup generates strong ones. Only pass a password the user
  explicitly gave you.
- Output masks secrets. Run `info <project> --reveal` only when the user asks to see a password
  or the full connection string. Don't repeat secrets elsewhere.

## When something fails

Read the error first; it usually says exactly what to do.

| Symptom | What to do |
|---|---|
| `Docker engine is not running` | Ask the user to start Docker Desktop (macOS: `open -a Docker`, then wait), then `doctor`. |
| `Port N is already in use` / reserved | Re-run with another port, e.g. `--port PORT=5433`. `show` lists free suggestions. |
| `already exists` | Use `--name <other>`, or manage the existing one (`status`, `start`). |
| Pull failed | Wrong tag or network. Check the versions from `show`; suggest `docker login` for rate limits. |
| Not healthy in time | Read the log lines printed, then `logs <project>`. Common causes: low Docker memory, or an old data volume with different credentials (offer `remove --delete-data` and reinstall, after asking). |
| `in use by the running container` | Another VM uses that storage folder. Stop it first, or choose another folder. |
| Python missing | spinup needs Python 3.10+ (`brew install python` on macOS). |

After a failed install the project folder is kept; clean up with `remove <project> --delete-data`
(ask first).

## Long-running and special cases

- **Web dashboard:** `"$SPINUP" ui --no-browser` runs until stopped. Start it with the Bash tool's
  `run_in_background`, then give the user http://127.0.0.1:7878.
- **Windows VM (`vm-windows`):** advanced; ask about permissions first. The install returns once
  the browser viewer is up (http://localhost:8006). Windows itself then downloads and installs
  for 30-90 minutes on macOS (emulated, slow). To reuse an existing Windows disk, pass
  `--set STORAGE=<that folder>`.
- **An app that isn't in the catalog:** don't improvise `docker run`. Offer to add a template:
  follow [reference/templates.md](reference/templates.md), write it to `~/.spinup/apps/<id>.yaml`,
  run `validate` on it, fix any errors, then install it like any other app.
