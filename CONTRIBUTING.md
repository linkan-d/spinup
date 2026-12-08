# Contributing to spinup

Thanks for helping! The easiest and most valuable contribution is **a new app template**.

## Dev setup

```bash
git clone https://github.com/linkan-d/spinup && cd spinup
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
spinup --port 7979            # run the UI
pytest -q && ruff check .     # tests + lint
spinup validate               # check all built-in templates
python scripts/compose_check.py   # let docker compose validate every template
```

To keep test installs away from your real projects, use a throwaway data dir:
`SPINUP_HOME=/tmp/spinup-dev spinup`.

## Adding a template

Add `src/spinup/apps/<id>.yaml`. Stacks (more than one service) use the `stack-` prefix.

| Key | Required | Notes |
|---|---|---|
| `id` | ✔ | lowercase, digits, dashes; unique |
| `name` | ✔ | display name |
| `category` | | e.g. Database, Cache, Messaging, Web, Observability, Stack |
| `description` | | one sentence |
| `icon` | | 1-3 character badge, e.g. `PG` |
| `color` | | hex accent, e.g. `"#4f8fdc"` |
| `docs` | | link to the image docs |
| `versions` | ✔ | suggested tags, first is the default; users may type any tag |
| `ports` | | `{key, label, default}`; referenced as `${KEY}` |
| `fields` | | `{key, label, default, secret, generate, optional, pattern, help}` |
| `compose` | ✔ | a compose block with `services` (and optional `volumes`, `networks`) |
| `files` | | `{filename: content}` written next to the compose file; `${VARS}` are substituted |
| `outputs` | | `{label, value, secret, link}` shown after install |

### Variables

- `${VERSION}`: the chosen tag. `${BIND}`: `127.0.0.1`, or `0.0.0.0` if the user opts in.
- Every port and field `key` is available as `${KEY}`.
- spinup writes the values to `.env`; Docker Compose does the substitution.
- Use `$$` for a literal `$` that the container's shell should expand (e.g. in health checks).

### Rules (enforced by `spinup validate` and CI)

- Every port mapping must look like `"${BIND}:${PORT}:<container-port>"`.
- **Every service needs a `healthcheck`**, so "Ready" means the app really is ready.
- Not allowed: `privileged`, `cap_add`, `devices`, `network_mode`, `pid`, `ipc`, `uts`,
  `security_opt`, `userns_mode`, `sysctls`, `runtime`, `build`, `env_file`, `extends`,
  `volumes_from`, `container_name`, Docker socket mounts.
- Bind mounts may only point at files declared under `files:` (`./<file>`). Use named volumes for data.
- Exceptions need a declared permission (users confirm them in the UI):
  - `net_admin`: allows exactly `cap_add: [NET_ADMIN]`
  - `host_folder`: allows `"${KEY}:/path"` where `KEY` is a `type: folder` field
- Top-level `volumes:` / `networks:` entries must be empty (`{}`). No `driver` or `driver_opts`.
- Optional keys: `notes`, `min_memory_gb`, `wait_timeout`; field options `choices`, `type: folder`.
- Prefer official or verified-publisher images, and images with arm64 + amd64 builds.
- Mark passwords `secret: true` and usually `generate: true`.

### Checklist for a template PR

- [ ] `spinup validate` passes
- [ ] Installed it through the UI and it reached **Ready**
- [ ] The connection details work (connected with a client or opened the link)
- [ ] Tested on Apple Silicon or noted which architectures you tested

## Code changes

- Keep Docker calls in `docker.py`, and always as argument lists (never `shell=True`).
- New user input must be validated in `render.validate_request`.
- Add tests for behaviour changes. UI is plain HTML/CSS/JS in `src/spinup/web/`, with no build step.
