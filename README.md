<div align="center">

# spinup

**Pick an app. Click Install. Get a ready-to-use container.**

A local web UI that downloads, configures, and starts Docker apps and stacks for you,
then hands you the connection details.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Docker](https://img.shields.io/badge/docker-compose%20v2-2496ED)
![Platforms](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## Table of contents

- [What is spinup?](#what-is-spinup)
- [Features](#features)
- [Screenshots](#screenshots)
- [Claude Code plugin](#claude-code-plugin)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running spinup](#running-spinup)
- [Using the UI](#using-the-ui)
- [App catalog](#app-catalog)
- [How it works](#how-it-works)
- [Where files are stored](#where-files-are-stored)
- [Managing projects from the terminal](#managing-projects-from-the-terminal)
- [Command-line options](#command-line-options)
- [Adding your own apps](#adding-your-own-apps)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)
- [Development](#development)
- [Project structure](#project-structure)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

---

## What is spinup?

Setting up a local database or message broker usually means finding the right image, looking up
environment variables, picking ports, writing a `docker-compose.yml`, and then guessing when the
container is actually ready.

**spinup does all of that from a form in your browser.**

1. Choose an app from the catalog (e.g. PostgreSQL).
2. Adjust a few options: version, port, username, password.
3. Click **Install**.
4. Watch it pull, start, and pass its health check, then copy your connection URL.

It always shows you the exact compose file and commands it runs, so nothing is hidden. You can
also export everything and keep using it without spinup.

---

## Features

| | Feature | Description |
|---|---|---|
| 📦 | **One-click catalog** | Popular databases, caches, brokers, web servers and observability tools, plus pre-wired multi-container stacks. |
| 👀 | **Live preview** | See the generated `docker-compose.yml`, `.env` and commands *before* you install. |
| 📡 | **Live install log** | Step tracker (Validate → Pull → Start → Ready) with streaming output. |
| ✅ | **Really ready** | Every template has a health check. "Ready" means the app accepts connections. |
| 🔑 | **Connection details** | Connection URLs, CLI commands and web links with **Copy** and **Reveal** buttons. |
| 🔐 | **Generated secrets** | Leave a password empty and a strong one is generated. Secrets are masked in the UI. |
| 🧭 | **Smart ports** | Suggests a free port automatically and warns about conflicts. |
| 🎛️ | **Dashboard** | Start, stop, restart, view logs, and remove projects, optionally with their data. |
| 📤 | **Export** | Download any project as a plain compose folder that runs without spinup. |
| 🧩 | **Extensible** | Add apps with a single YAML file; no code changes needed. |
| 🛡️ | **Safe by default** | Binds to `127.0.0.1`, blocks privileged containers, host networking and Docker socket mounts. |
| 🌙 | **Console-style dark UI** | Clean dark theme inspired by security-operations consoles. |

---

## Screenshots

<!-- Screenshots coming soon: add images to docs/ and reference them here, e.g.
![Catalog](docs/catalog.png) -->

_Screenshots and a demo GIF are coming soon. Run `spinup` to see the UI._

---|---|
| ![Catalog](docs/catalog.png) | ![Configure](docs/configure.png) |

| Live install | Installed dashboard |
|---|---|
| ![Install](docs/install.png) | ![Dashboard](docs/installed.png) |

---

## Claude Code plugin

spinup is also a **Claude Code plugin**. Install it once, then just ask Claude:

> *"Set up Postgres 17 with a database called shop on port 5433"*
> *"Spin up Redis and RabbitMQ for my app"*
> *"What containers do I have running?"* · *"Show me the Postgres logs"* · *"Stop everything"*
> *"Start a Windows VM"* · *"Open the spinup dashboard"*

Claude picks the right template, runs spinup's command-line tool, and reports the connection
details. It never improvises `docker run` commands, so every install still goes through the same
validation and safety rules as the UI.

### Install the plugin

**From GitHub** (after you push this repo), inside Claude Code:

```text
/plugin marketplace add linkan-d/spinup
/plugin install spinup@spinup
```

Or in one step on Claude Code 2.1.275+:

```text
/plugin install spinup --marketplace linkan-d/spinup
```

**From a local folder or a private/team repo:**

```text
/plugin marketplace add /path/to/spinup                  # local folder
/plugin marketplace add https://github.com/your-org/spinup.git   # any git URL your team can access
/plugin install spinup@spinup
```

**Try it for one session without installing:**

```bash
claude --plugin-dir /path/to/spinup
```

Restart Claude Code after installing. Requirements are the same as for spinup itself: Docker and
Python 3.10+. On first use the plugin sets up its own copy of spinup in `~/.spinup/venv`
(about 30 seconds, once). It updates itself automatically when the plugin is updated.

### Using it

- Ask in plain language, or run the skill directly: `/spinup:spinup postgres 17 on port 5433`.
- Claude **asks before** anything risky: granting an advanced app's extra permissions (Windows
  VM), exposing ports to your network, or removing a project and its data.
- Passwords are generated and stay masked unless you ask Claude to reveal them.
- Projects created through Claude show up in the web UI too, and the other way round.

### Updating and removing

```text
/plugin marketplace update spinup     # fetch the latest version
/plugin update spinup@spinup
/plugin uninstall spinup@spinup
```

### Sharing with your team

- **Everyone adds the marketplace** with the `/plugin marketplace add …` line above, or
- **Pre-configure it for a repo** so teammates are prompted to install it automatically. Add this
  to that repo's `.claude/settings.json`:

  ```json
  {
    "extraKnownMarketplaces": {
      "spinup": { "source": { "source": "github", "repo": "linkan-d/spinup" } }
    },
    "enabledPlugins": { "spinup@spinup": true }
  }
  ```

---

## Requirements

| Requirement | Notes |
|---|---|
| **Docker** | [Docker Desktop](https://www.docker.com/products/docker-desktop/) on macOS / Windows, or Docker Engine + the Compose v2 plugin on Linux. |
| **Python 3.10+** | Check with `python3 --version`. On macOS: `brew install python`. |
| **A modern browser** | Chrome, Edge, Firefox or Safari. |

Make sure Docker is running before you install apps:

```bash
docker info
```

---

## Installation

spinup runs anywhere Python and Docker run. Pick your operating system:

| OS | Architectures | Docker | Status |
|---|---|---|---|
| macOS 12+ | Apple Silicon (arm64), Intel (x64) | Docker Desktop | ✅ Tested |
| Windows 10 / 11 (64-bit) | x64, ARM64 | Docker Desktop (WSL 2 backend) | ✅ Supported |
| Linux (Ubuntu, Debian, Fedora, Arch, …) | x64, arm64 | Docker Engine + Compose plugin, or Docker Desktop | ✅ Supported |

> **About containers and OS:** the apps spinup installs are **Linux containers** on every OS.
> Docker Desktop on macOS and Windows runs them in a lightweight Linux VM, so you get the same
> image everywhere. Docker automatically pulls the build that matches your CPU (amd64 or arm64).

### 🍎 macOS

```bash
# 1. Install Docker Desktop: https://www.docker.com/products/docker-desktop/
#    (choose "Apple Silicon" or "Intel chip"), then start it.

# 2. Install Python and pipx
brew install python pipx
pipx ensurepath          # then open a new terminal

# 3. Install and run spinup
pipx install git+https://github.com/linkan-d/spinup
spinup
```

> The built-in macOS `python3` may be 3.9, which is too old. Homebrew's Python is used above.

### 🪟 Windows 10 / 11 (64-bit)

1. Install **Docker Desktop for Windows** from
   <https://www.docker.com/products/docker-desktop/> and keep the default **WSL 2** backend.
   Make sure it is set to **Linux containers** (the default).
2. Install **Python 3.10+** from <https://www.python.org/downloads/windows/>. In the installer,
   tick **"Add python.exe to PATH"**.
3. In **PowerShell**:

```powershell
# Install pipx
py -m pip install --user pipx
py -m pipx ensurepath        # then open a new PowerShell window

# Install and run spinup
pipx install git+https://github.com/linkan-d/spinup
spinup
```

> **Tip:** `git+https://…` needs [Git for Windows](https://git-scm.com/download/win). Without Git,
> download the repo as a ZIP and run `pipx install .\spinup-main` instead.

### 🐧 Linux

```bash
# 1. Install Docker Engine + Compose plugin (Ubuntu/Debian example)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER      # run docker without sudo; log out and back in

# Fedora: sudo dnf install docker-ce docker-ce-cli containerd.io docker-compose-plugin
# Arch:   sudo pacman -S docker docker-compose && sudo systemctl enable --now docker

docker compose version             # must print v2.x or newer

# 2. Install pipx
sudo apt install pipx              # Fedora: sudo dnf install pipx | Arch: sudo pacman -S python-pipx
pipx ensurepath

# 3. Install and run spinup
pipx install git+https://github.com/linkan-d/spinup
spinup
```

> Docker Desktop for Linux also works. Its **Start Docker Desktop** button in spinup uses
> `systemctl --user start docker-desktop`.

### Upgrading and uninstalling (all OS)

```bash
pipx upgrade spinup-docker
pipx uninstall spinup-docker
```

### Run from source (all OS)

```bash
git clone https://github.com/linkan-d/spinup.git
cd spinup
python3 -m venv .venv            # Windows: py -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
spinup
```

---

## Running spinup

```bash
spinup
```

Your browser opens at **http://127.0.0.1:7878**. Press **Ctrl + C** in the terminal to stop.

If you installed from source and didn't activate the venv:

```bash
cd spinup
.venv/bin/spinup
```

Common variations:

```bash
spinup --port 9000        # use a different port
spinup --no-browser       # don't open the browser automatically
```

> If the top-right status pill shows **Engine offline**, Docker isn't running. Click
> **Start Docker Desktop** in the banner or start it yourself.

---

## Using the UI

### 1. Pick an app

Open **Catalog**, search or filter by category, and click a card.

### 2. Configure

| Section | What you set |
|---|---|
| **General** | Project name (used for folders and containers) and version / image tag. |
| **Network** | Host ports (a free one is pre-selected). Optional *Expose on my network* toggle. |
| **Settings** | App-specific options such as username, database name and passwords. Leave passwords empty to auto-generate. |

The **Preview** panel on the right updates as you type. Switch tabs to see
`docker-compose.yml`, `.env` (secrets masked), any config files, and the commands spinup will run.
Invalid fields are highlighted in red.

### 3. Install

Click **Install**. The install page shows:

- A **step tracker**: Validate → Pull images → Start & health check → Ready
- A **live log** of everything Docker is doing
- **Connection details** once the app is ready

### 4. Manage

Open **Installed** to see all your projects, their status and ports. Click a project to:

- **Start / Stop / Restart**
- View **logs**
- **Reveal** or **Copy** connection strings and passwords
- **Export** a ready-to-use compose folder (`.zip`)
- **Remove**: containers only (data kept), or everything including data

---

## App catalog

### Single apps

| App | Category | Default port(s) | Versions offered |
|---|---|---|---|
| PostgreSQL | Database | 5432 | 18, 17, 16 |
| MySQL | Database | 3306 | 8.4, 9, 8.0 |
| MariaDB | Database | 3307 | 11.4, 11, 10.11 |
| MongoDB | Database | 27017 | 8.0, 7.0 |
| Redis | Cache | 6379 | 8, 7.4, 7.2 |
| RabbitMQ | Messaging | 5672, 15672 (UI) | 4-management, 3.13-management |
| Nginx | Web | 8080 | stable-alpine, alpine, mainline-alpine |
| Grafana | Observability | 3000 | latest |

### Stacks

| Stack | Services | Default ports | Extras |
|---|---|---|---|
| PostgreSQL + pgAdmin | postgres, pgadmin | 5432, 5050 | pgAdmin comes pre-registered with your database |
| Prometheus + Grafana | prometheus, grafana | 9090, 3000 | Grafana comes with Prometheus as its default data source |

### Virtual machines <sup>advanced</sup>

| App | Default ports | What you get |
|---|---|---|
| Windows (virtual machine) | 8006 (browser viewer), 3389 (Remote Desktop) | Windows 11/10 (or Server on x64) running in QEMU inside a container, via [dockur/windows](https://github.com/dockur/windows). |

> **Advanced apps** need extra permissions (see [Advanced permissions](#advanced-permissions)).
> The UI lists them and asks you to confirm before installing.

**Windows VM notes:**

- Windows is downloaded from Microsoft on first start (several GB) and installs itself. Watch it in the browser viewer.
- On **macOS** there is no hardware acceleration (KVM) for containers, so the VM is emulated and
  **runs much slower** than native. The first install can take 30–90 minutes. For daily use,
  Parallels / VMware Fusion / UTM are faster.
- On **Apple Silicon / ARM**, only Windows **11** and **10** (ARM editions) are available.
- Give Docker enough memory: at least 6 GB in Docker Desktop → Settings → Resources.
- **Reuse an existing install** by pointing *Storage folder* at its folder. Stop the old container
  first. spinup refuses to start if another running container uses the same folder.
- You are responsible for having a valid Windows license.

> You can type **any** image tag in the version field. The list only holds suggestions.

---

## How it works

```
┌──────────────┐   HTTP / SSE   ┌──────────────────────┐   docker compose   ┌──────────────────┐
│  Browser UI  │ ─────────────► │ spinup (FastAPI on   │ ─────────────────► │  Docker engine   │
│  (catalog,   │ ◄───────────── │ 127.0.0.1:7878)      │ ◄───────────────── │  (Docker Desktop)│
│  forms, logs)│   live logs    │ templates + jobs     │      output        │                  │
└──────────────┘                └──────────────────────┘                    └──────────────────┘
```

When you click **Install**, spinup:

1. **Validates** every input: project name, image tag, ports free on your machine and not used by
   other spinup projects, safe characters in values.
2. **Generates** any empty passwords.
3. **Writes** a project folder containing `docker-compose.yml`, `.env` (permissions `600`) and any
   config files the template needs.
4. **Pulls** images:
   ```bash
   docker compose --progress plain pull
   ```
5. **Checks the architecture** and warns if an image will run under emulation (e.g. amd64-only
   images on Apple Silicon).
6. **Starts and waits** until every health check passes:
   ```bash
   docker compose --progress plain up -d --wait --wait-timeout 180
   ```
7. **Shows** the connection details. On failure, it shows the last container log lines.

Every container is labelled `io.spinup.managed=true`, so spinup only ever touches what it created.

---

## Where files are stored

```
~/.spinup/
├── apps/                    # your own custom templates (optional)
└── projects/
    └── <project-name>/
        ├── docker-compose.yml   # generated compose file
        ├── .env                 # variables & secrets (chmod 600)
        ├── spinup.json          # metadata used by the UI
        └── <extra files>        # e.g. prometheus.yml, servers.json
```

Change the location with the `SPINUP_HOME` environment variable:

```bash
SPINUP_HOME=/path/to/folder spinup
```

Container data lives in **named Docker volumes** (e.g. `postgres_data`), not in the project folder.

---

## Managing projects from the terminal

Each project is a normal Docker Compose project, so you can manage it with the CLI or Docker
Desktop too:

```bash
cd ~/.spinup/projects/postgres

docker compose ps          # status
docker compose logs -f     # follow logs
docker compose stop        # stop
docker compose up -d       # start
docker compose down        # remove containers (keep data)
docker compose down -v     # remove containers AND data
```

---

## Command-line options

Run `spinup` with no command to open the web UI, or use a command:

| Command | What it does |
|---|---|
| `spinup apps` | List the catalog. |
| `spinup show <app>` | Versions, ports, settings, permissions and notes for one app. |
| `spinup install <app> [options]` | Validate, pull, start, wait until healthy, print connection details. |
| `spinup status [project]` | Installed projects and their health. |
| `spinup info <project> [--reveal]` | Connection details (secrets masked unless `--reveal`). |
| `spinup start \| stop \| restart <project>` | Control a project. |
| `spinup logs <project> [--tail N]` | Container logs. |
| `spinup remove <project> [--delete-data]` | Remove containers (and optionally volumes + project folder). |
| `spinup export <project> [-o file.zip]` | Plain compose folder you can run without spinup. |
| `spinup doctor` | Check that Docker is installed and running. |
| `spinup ui` | Open the web UI (same as plain `spinup`). |
| `spinup validate [FILE ...]` | Check template YAML files. |

Most read commands accept `--json`. Exit codes: `0` success, `1` failed, `2` invalid input.

**Install options:**

| Option | Example | Description |
|---|---|---|
| `--name` | `--name shop-db` | Project name (default: the app id, made unique). |
| `--version` | `--version 16` | Image tag (default: first suggested version). |
| `--port KEY=N` | `--port PORT=5433` | Host port. Keys are listed by `spinup show`. Repeatable. |
| `--set KEY=VALUE` | `--set POSTGRES_DB=shop` | A setting. Leave passwords out to generate them. Repeatable. |
| `--expose` | | Bind ports to `0.0.0.0` (reachable from your network). |
| `--accept-permissions` | | Confirm an advanced app's extra permissions. |
| `--dry-run` | | Validate and print the compose file and `.env` without installing. |

Example:

```bash
spinup install postgres --version 17 --port PORT=5433 --set POSTGRES_DB=shop
spinup info postgres --reveal
```

**UI options** (for `spinup` / `spinup ui`):

| Option | Default | Description |
|---|---|---|
| `--port` | `7878` | Port for the web UI. |
| `--host` | `127.0.0.1` | Address to bind. ⚠️ Anything other than localhost exposes Docker control to your network. |
| `--allow-host` | | Extra `Host` header to accept (when using a custom hostname). Repeatable. |
| `--no-browser` | | Don't open the browser on start. |
| `--version` | | Print the version. |
| `validate [FILE ...]` | built-in templates | Check template YAML files for errors and safety rules. |

| Environment variable | Description |
|---|---|
| `SPINUP_HOME` | Data directory (default `~/.spinup`). |

---

## Adding your own apps

Each app is a single YAML file.

- **Just for you:** put it in `~/.spinup/apps/`. It shows in the catalog with a *custom* tag.
- **For everyone:** add it to `src/spinup/apps/` and open a pull request.

### Example

```yaml
id: memcached
name: Memcached
category: Cache
description: Simple in-memory key-value cache.
icon: MC
color: "#3d8bfd"
docs: https://hub.docker.com/_/memcached
versions: ["1.6-alpine"]

ports:
  - { key: PORT, label: Port, default: 11211 }

compose:
  services:
    memcached:
      image: memcached:${VERSION}
      restart: unless-stopped
      ports: ["${BIND}:${PORT}:11211"]
      healthcheck:
        test: ["CMD-SHELL", "nc -z 127.0.0.1 11211"]
        interval: 3s
        retries: 20

outputs:
  - { label: Address, value: "localhost:${PORT}" }
```

Validate it:

```bash
spinup validate ~/.spinup/apps/memcached.yaml
```

Then refresh the catalog (restart spinup to pick up new files).

### Template reference

| Key | Required | Description |
|---|:---:|---|
| `id` | ✔ | Unique id: lowercase letters, digits, dashes. |
| `name` | ✔ | Display name. |
| `category` | | Database, Cache, Messaging, Web, Observability, Stack, … |
| `description` | | One sentence shown on the card. |
| `icon` | | 1–3 character badge, e.g. `PG`. |
| `color` | | Accent color in hex, e.g. `"#4f8fdc"`. |
| `docs` | | Link to the image documentation. |
| `versions` | ✔ | Suggested tags; the first is the default. |
| `ports` | | List of `{key, label, default, help}`. |
| `fields` | | List of `{key, label, default, secret, generate, optional, pattern, help}`. |
| `compose` | ✔ | Compose block with `services` (optional `volumes`, `networks`). |
| `files` | | `{filename: content}` written next to the compose file (variables substituted). |
| `outputs` | | List of `{label, value, secret, link}` shown after install. |
| `permissions` | | Advanced permissions: `net_admin`, `host_folder`. Users must confirm them. |
| `notes` | | Important information shown at the top of the configure page. |
| `min_memory_gb` | | Warn if Docker has less memory than this. |
| `wait_timeout` | | Seconds to wait for health checks (default 180, max 3600). |

**Field options:** `choices: [...]` shows a dropdown; `type: folder` asks for a folder on the
user's computer (requires `host_folder`; use it as a volume source `"${KEY}:/path"`, and
`{project}` in its default is replaced with the project name).

### Variables

| Variable | Value |
|---|---|
| `${VERSION}` | The chosen image tag. |
| `${BIND}` | `127.0.0.1`, or `0.0.0.0` when *Expose on my network* is on. |
| `${<KEY>}` | Any port or field key from your template. |
| `$$` | A literal `$` for the container's shell, e.g. `$${POSTGRES_USER}` in health checks. |

### Template rules

Templates are validated on load and in CI. A template is rejected if it:

- uses `privileged`, `cap_add`, `devices`, `network_mode`, `pid`, `ipc`, `uts`, `security_opt`,
  `userns_mode`, `sysctls`, `runtime`, `build`, `env_file`, `extends`, `volumes_from` or `container_name`
- mounts the Docker socket or any host path (bind mounts may only point at files declared in `files:`)
- publishes ports without the `${BIND}:` prefix
- references undefined variables

Built-in templates must also define a **health check** for every service.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full guide.

---

## Security

spinup controls your Docker engine, so it is locked down by default:

- 🔒 **Localhost only.** The UI binds to `127.0.0.1`.
- 🌐 **DNS-rebinding & CSRF protection.** Requests with a non-local `Host` or `Origin` header are
  rejected, and state-changing requests must send JSON.
- 🧱 **No shell injection.** Docker is always called with argument lists, never via a shell.
- ✅ **Strict input validation.** Names, tags, ports and values are checked; quotes, newlines and
  control characters are rejected.
- 🛡️ **Template sandboxing.** Privileged mode, host namespaces, Docker socket and host-path mounts
  are blocked.
- 🔑 **Secrets.** Stored in a `.env` file readable only by you; masked in the UI and excluded from
  exports (replaced with `change-me` in `.env.example`).
- 🏠 **Ports bind to `127.0.0.1`** unless you explicitly choose to expose them.

### Advanced permissions

A few apps (like the Windows VM) can't work inside the normal sandbox. A template can request
these, and **only** these, extra permissions:

| Permission | What it allows | Limits |
|---|---|---|
| `net_admin` | Adds the `NET_ADMIN` capability (VM networking). | Exactly `cap_add: [NET_ADMIN]`; nothing else. |
| `host_folder` | Stores data in a folder on your computer. | Must be inside your home folder. Protected folders (`~/.ssh`, `~/.docker`, `~/.aws`, `~/.kube`, `~/.config`, `~/Library`, `AppData`, …) and symlink escapes are rejected. Never deleted by spinup. |

The configure page shows an **Advanced permissions** panel, and installation is refused until you
tick **"I understand"**. Devices (e.g. `/dev/kvm`), privileged mode and host networking remain
blocked for every template.

Found a vulnerability? Please report it privately. See [SECURITY.md](SECURITY.md).

---

## Troubleshooting

<details>
<summary><b>"Engine offline" / Docker engine is not reachable</b></summary>

Start Docker Desktop and wait until it says *Engine running*, then refresh the page. Check with:

```bash
docker info
```
</details>

<details>
<summary><b>"Port is already in use"</b></summary>

Another program, or another spinup project, uses that port. Pick a different port in the form.
Find what's using it:

```bash
lsof -i :5432                     # macOS / Linux
netstat -ano | findstr :5432      # Windows (PowerShell / cmd)
```
</details>

<details>
<summary><b>Install fails at "Pulling images"</b></summary>

- Check the version tag exists on Docker Hub.
- Check your internet connection or proxy.
- Hit the Docker Hub rate limit? Run `docker login`.
</details>

<details>
<summary><b>Install fails at "Start & health check"</b></summary>

The log shows the last container output. Common causes:

- Not enough memory for Docker. Increase it in Docker Desktop → Settings → Resources.
- An existing volume from an earlier install with different credentials. Remove the project with
  **Also delete all data** and install again.
</details>

<details>
<summary><b>"Image is built for amd64" warning on Apple Silicon</b></summary>

The image has no arm64 build, so it runs under emulation and will be slower. Try a different tag
or an alternative image if performance matters.
</details>

<details>
<summary><b>`spinup: command not found`</b></summary>

- pipx: run `pipx ensurepath` and open a new terminal.
- From source: activate the venv (`source .venv/bin/activate`) or run `.venv/bin/spinup`.
</details>

<details>
<summary><b>Python version error during install</b></summary>

spinup needs Python 3.10+. On macOS: `brew install python`, then recreate the venv with it.
</details>

---

## FAQ

**Does spinup need internet access?**
Only to pull images. The UI itself has no external dependencies or CDNs.

**Can I use projects without spinup?**
Yes. Use **Export**, or `cd ~/.spinup/projects/<name>` and run `docker compose` directly.

**Will removing a project delete my data?**
Not unless you tick **Also delete all data**. Otherwise volumes are kept and **Start** brings the
project back with its data.

**Does it work with Podman / Colima / OrbStack?**
Anything that provides a working `docker` CLI with `docker compose` v2 should work, but
Docker Desktop is what's tested.

**Can I run it on a server and access it remotely?**
Possible with `--host 0.0.0.0`, but v0.1 has **no authentication**. Only do this on a trusted
network, or put it behind an authenticating reverse proxy.

---

## Development

```bash
git clone https://github.com/linkan-d/spinup.git
cd spinup
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

| Task | Command |
|---|---|
| Run the UI (isolated data dir) | `SPINUP_HOME=/tmp/spinup-dev spinup --port 7979` |
| Run tests | `pytest -q` |
| Lint | `ruff check .` |
| Validate templates | `spinup validate` |
| Let Docker Compose check every template | `python scripts/compose_check.py` |

CI (GitHub Actions) runs lint, template validation and tests on macOS, Linux and Windows, plus a
`docker compose config` check of every template.

---

## Project structure

```
spinup/
├── src/spinup/
│   ├── apps/              # built-in app & stack templates (YAML)
│   ├── web/
│   │   ├── templates/     # HTML pages (Jinja2)
│   │   └── static/        # style.css, app.js (no build step)
│   ├── app.py             # FastAPI routes + security middleware
│   ├── catalog.py         # template schema, loading, safety rules
│   ├── render.py          # input validation, compose/.env generation
│   ├── projects.py        # project folders, status, export
│   ├── jobs.py            # background install/start/stop jobs with live logs
│   ├── docker.py          # docker CLI wrapper
│   ├── cli.py             # `spinup` command
│   └── paths.py           # data directory locations
├── skills/spinup/         # Claude Code skill
│   ├── SKILL.md           # instructions Claude follows
│   ├── reference/         # template-writing guide for Claude
│   └── scripts/spinup     # bootstrap: installs & runs the CLI
├── .claude-plugin/        # plugin.json + marketplace.json
├── tests/                 # pytest suite
├── scripts/compose_check.py
├── .github/workflows/ci.yml
├── CONTRIBUTING.md
├── SECURITY.md
├── LICENSE
└── pyproject.toml
```

---

## Roadmap

- [x] Catalog with 8 apps, 2 stacks and a Windows VM
- [x] Live preview, live install log, health-checked readiness
- [x] Dashboard, logs, export, remove with or without data
- [x] Windows virtual machine template with advanced-permission confirmation
- [x] Full command-line interface
- [x] Claude Code plugin
- [ ] Custom image card (any image, with safety checks)
- [ ] Update to a newer version
- [ ] Volume backup & restore
- [ ] Docker Scout vulnerability scan button
- [ ] Import an existing `docker-compose.yml`
- [ ] Resource usage (CPU / memory) per project
- [ ] Docker Desktop extension

Have an idea? [Open an issue](https://github.com/linkan-d/spinup/issues).

---

## Contributing

Contributions are welcome, especially **new app templates**!

1. Fork the repo and create a branch.
2. Add or change things, then run `pytest -q`, `ruff check .` and `spinup validate`.
3. Open a pull request.

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

---

## License

Released under the [MIT License](LICENSE).

© 2026 Linkan Dash
