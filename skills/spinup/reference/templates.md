# Writing a spinup template

A template is one YAML file. Put personal ones in `~/.spinup/apps/<id>.yaml`. They appear in
`spinup apps` (and the UI) immediately. Validate with `spinup validate <file>`.

## Skeleton

```yaml
id: memcached                 # lowercase, digits, dashes; unique
name: Memcached
category: Cache               # Database, Cache, Messaging, Web, Observability, Stack, ...
description: Simple in-memory key-value cache.
icon: MC                      # 1-3 characters
color: "#3d8bfd"
docs: https://hub.docker.com/_/memcached
versions: ["1.6-alpine"]      # suggestions; first is the default (any tag is allowed)

ports:                        # host ports the user can change
  - { key: PORT, label: Port, default: 11211 }

fields:                       # settings; every key becomes ${KEY}
  - { key: APP_USER, label: Username, default: app, pattern: "[a-z_]{1,32}", help: "a-z and _" }
  - { key: APP_PASSWORD, label: Password, secret: true, generate: true }
  - { key: MODE, label: Mode, default: fast, choices: [fast, safe] }

compose:                      # a docker-compose block using ${VARIABLES}
  services:
    memcached:
      image: memcached:${VERSION}
      restart: unless-stopped
      ports: ["${BIND}:${PORT}:11211"]
      volumes: ["data:/data"]
      healthcheck:
        test: ["CMD-SHELL", "nc -z 127.0.0.1 11211"]
        interval: 3s
        timeout: 3s
        retries: 20
  volumes:
    data: {}

outputs:                      # shown after install
  - { label: Address, value: "localhost:${PORT}" }
  - { label: Password, value: "${APP_PASSWORD}", secret: true }
  # link: true makes it a clickable URL, e.g. value: "http://localhost:${PORT}"
```

## Variables

- `${VERSION}`: chosen tag. `${BIND}`: `127.0.0.1` (or `0.0.0.0` with `--expose`).
- Every `ports[].key` and `fields[].key`.
- `$$` gives a literal `$` for the container's shell: `"pg_isready -U $${POSTGRES_USER}"`.
- Config files: `files: {name.conf: "port=${PORT}"}` are written next to the compose file
  (variables substituted) and can be mounted read-only: `"./name.conf:/etc/app/name.conf:ro"`.

## Rules (validation rejects violations)

- Port mappings must be strings starting with `${BIND}:`, e.g. `"${BIND}:${PORT}:80"`.
- Give every service a `healthcheck` using a tool that exists in the image (check with
  `docker run --rm --entrypoint sh <image> -c 'command -v curl wget nc'`).
- Not allowed: `privileged`, `cap_add`, `devices`, `network_mode`, `pid`, `ipc`, `uts`,
  `security_opt`, `userns_mode`, `sysctls`, `runtime`, `cgroup`, `build`, `env_file`, `extends`,
  `volumes_from`, `container_name`, Docker socket mounts.
- Bind mounts only for files declared in `files:`; use named volumes for data.
- Top-level `volumes:` / `networks:` entries must be `{}` (no drivers or driver_opts).
- Exceptions require declared `permissions:` that the user must confirm:
  - `net_admin`: allows exactly `cap_add: [NET_ADMIN]`
  - `host_folder`: a field with `type: folder` used as `"${KEY}:/path"` (folder must be inside the
    user's home and not a protected folder)
- Optional: `notes:` (shown before install), `min_memory_gb:`, `wait_timeout:` (seconds, default 180).

Prefer official or verified-publisher images with both arm64 and amd64 builds.
