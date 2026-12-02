"""Multi-container app stacks: one-tap compose of an app + its database +
cache, brought up as a single manageable unit.

The self-hosted catalog installs ONE container per app, which forces apps
that need a database (Nextcloud, Outline, Ghost, …) onto SQLite or manual
DB wiring. This catalog ships curated multi-service docker-compose stacks
that bring the whole stack (app + Postgres/MariaDB + Redis) up together,
with one lifecycle (start / stop / logs / status) and one backup target.

Built on the shared installer wizard: each stack is a CatalogEntry whose
`install_steps` write a compose.yaml to /opt/takvps-stacks/<id>/ and run
`docker compose up -d`. The app's host port uses {port} so the wizard's
port-fallback can re-locate it if the default is busy.

Passwords in the generated compose are fixed defaults — fine for a
first cut on a private server, but change them (edit docker-compose.yml
in the instance's Config tab) before exposing the stack publicly.
"""
from __future__ import annotations

import shlex

from services.runner import Step
from services.service_installer import CatalogEntry, mkdir_cmd, open_ports_cmd

ROOT = "/opt/takvps-stacks"


def write_file_cmd(path: str, content: str) -> str:
    """Write `content` to `path` via a quoted heredoc (no shell expansion).

    The content may contain {port}; the wizard substitutes it before the
    command runs.
    """
    q = shlex.quote
    return f"cat > {q(path)} <<'TAKVPS_EOF'\n{content}\nTAKVPS_EOF"


def compose_yaml(stack_id: str) -> str:
    """Pure: return the docker-compose YAML for a curated stack."""
    yamls = {
        "nextcloud-stack": """\
services:
  nextcloud:
    image: nextcloud:apache
    ports: ["{port}:80"]
    environment:
      POSTGRES_HOST: postgres
      POSTGRES_DB: nextcloud
      POSTGRES_USER: nextcloud
      POSTGRES_PASSWORD: nxc-changeme
      REDIS_HOST: redis
    volumes: ["./html:/var/www/html", "./apps:/var/www/html/custom_apps"]
    depends_on: [postgres, redis]
    restart: unless-stopped
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: nextcloud
      POSTGRES_USER: nextcloud
      POSTGRES_PASSWORD: nxc-changeme
    volumes: ["./db:/var/lib/postgresql/data"]
    restart: unless-stopped
  redis:
    image: redis:7
    restart: unless-stopped
""",
        "outline-stack": """\
services:
  outline:
    image: outlinewiki/outline:latest
    ports: ["{port}:3000"]
    environment:
      DATABASE_URL: postgres://outline:outline-changeme@postgres:5432/outline
      REDIS_URL: redis://redis:6379
      URL: http://localhost:{port}
      SECRET_KEY: outline-secret-changeme
    depends_on: [postgres, redis]
    restart: unless-stopped
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: outline
      POSTGRES_USER: outline
      POSTGRES_PASSWORD: outline-changeme
    volumes: ["./db:/var/lib/postgresql/data"]
    restart: unless-stopped
  redis:
    image: redis:7
    restart: unless-stopped
""",
        "n8n-stack": """\
services:
  n8n:
    image: n8nio/n8n:latest
    ports: ["{port}:5678"]
    environment:
      DB_TYPE: postgresdb
      DB_POSTGRESDB_HOST: postgres
      DB_POSTGRESDB_DATABASE: n8n
      DB_POSTGRESDB_USER: n8n
      DB_POSTGRESDB_PASSWORD: n8n-changeme
      N8N_HOST: localhost
      N8N_PORT: 5678
    volumes: ["./n8n:/home/node/.n8n"]
    depends_on: [postgres]
    restart: unless-stopped
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: n8n
      POSTGRES_USER: n8n
      POSTGRES_PASSWORD: n8n-changeme
    volumes: ["./db:/var/lib/postgresql/data"]
    restart: unless-stopped
""",
        "redmine-stack": """\
services:
  redmine:
    image: redmine:5
    ports: ["{port}:3000"]
    environment:
      REDMINE_DB_POSTGRES: postgres
      REDMINE_DB_DATABASE: redmine
      REDMINE_DB_USERNAME: redmine
      REDMINE_DB_PASSWORD: redmine-changeme
    volumes: ["./files:/usr/src/redmine/files"]
    depends_on: [postgres]
    restart: unless-stopped
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: redmine
      POSTGRES_USER: redmine
      POSTGRES_PASSWORD: redmine-changeme
    volumes: ["./db:/var/lib/postgresql/data"]
    restart: unless-stopped
""",
        "ghost-stack": """\
services:
  ghost:
    image: ghost:5
    ports: ["{port}:2368"]
    environment:
      database__client: mysql
      database__connection__host: mysql
      database__connection__database: ghost
      database__connection__user: ghost
      database__connection__password: ghost-changeme
      url: http://localhost:{port}
    volumes: ["./content:/var/lib/ghost/content"]
    depends_on: [mysql]
    restart: unless-stopped
  mysql:
    image: mysql:8
    environment:
      MYSQL_DATABASE: ghost
      MYSQL_USER: ghost
      MYSQL_PASSWORD: ghost-changeme
      MYSQL_ROOT_PASSWORD: ghost-root-changeme
    volumes: ["./db:/var/lib/mysql"]
    restart: unless-stopped
""",
        "gitea-stack": """\
services:
  gitea:
    image: gitea/gitea:1
    ports: ["{port}:3000", "2222:22"]
    environment:
      DB_TYPE: postgres
      DB_HOST: postgres:5432
      DB_NAME: gitea
      DB_USER: gitea
      DB_PASSWD: gitea-changeme
    volumes: ["./data:/data", "./config:/etc/gitea"]
    depends_on: [postgres]
    restart: unless-stopped
  postgres:
    image: postgres:16
    environment:
      POSTGRES_DB: gitea
      POSTGRES_USER: gitea
      POSTGRES_PASSWORD: gitea-changeme
    volumes: ["./db:/var/lib/postgresql/data"]
    restart: unless-stopped
""",
    }
    return yamls.get(stack_id, "")


def _stack(entry_id: str, name: str, category: str, *, icon: str,
           description: str, long_description: str, port: int,
           ram_mb: int, disk_mb: int, license: str = "MIT",
           homepage: str = "", notes: str = "") -> CatalogEntry:
    path = f"{ROOT}/{entry_id}"
    yaml = compose_yaml(entry_id)
    steps = [
        Step(f"Create stack directory {path}", mkdir_cmd(path), sudo=True),
        Step("Write docker-compose.yml", write_file_cmd(f"{path}/docker-compose.yml", yaml), sudo=True),
        Step("Pull images + start the stack",
             f"cd {shlex.quote(path)} && docker compose pull && docker compose up -d", sudo=True),
        Step("Open firewall ports", open_ports_cmd([port] + ([2222] if entry_id == "gitea-stack" else [])),
             sudo=True, ignore_failure=True),
    ]
    return CatalogEntry(
        id=entry_id, name=name, category=category, icon=icon,
        description=description, long_description=long_description,
        ram_mb=ram_mb, disk_mb=disk_mb, cpu_cores=1.0,
        ports=[port], port_notes={f"{port}/tcp": "Web UI"},
        port_fallback=True,
        homepage=homepage, license=license,
        install_method="docker",
        install_steps=steps,
        start_cmd=f"docker compose -f {{path}}/docker-compose.yml start",
        stop_cmd=f"docker compose -f {{path}}/docker-compose.yml stop",
        status_cmd="docker compose -f {path}/docker-compose.yml ps -q | grep -q . && echo active || echo inactive",
        logs_cmd="docker compose -f {path}/docker-compose.yml logs --tail 200",
        config_files=[f"{path}/docker-compose.yml"],
        notes=notes,
        tags=["docker", "stack"],
        http_probe=True,
    )


CATALOG: list[CatalogEntry] = [
    _stack("nextcloud-stack", "Nextcloud + Postgres + Redis", "Cloud & docs",
           icon="CLOUD",
           description="Full Nextcloud with a real Postgres backend and Redis for locking/cache.",
           long_description=(
               "Nextcloud is a self-hosted cloud storage + collaboration platform. Running it on SQLite "
               "works for one user but falls over fast; this stack pairs it with Postgres (the recommended "
               "backend for scale) and Redis (for file locking and caching, which makes the UI snappy and "
               "prevents sync corruption). One compose brings up all three; map port 8080 (or the next free) "
               "to your reverse proxy for HTTPS. Change the DB password before going public."),
           port=8080, ram_mb=1024, disk_mb=5000, homepage="https://nextcloud.com", license="AGPLv3",
           notes="Default DB password is nxc-changeme — change it in docker-compose.yml before public exposure."),
    _stack("outline-stack", "Outline wiki + Postgres + Redis", "Cloud & docs",
           icon="ARTICLE",
           description="Outline (Notion-style team wiki) backed by Postgres + Redis.",
           long_description=(
               "Outline is a fast, beautiful team knowledge base (think self-hosted Notion). It needs "
               "Postgres and Redis to run at all. This stack brings up all three; you'll need to set up "
               "an OAuth provider (Slack or Google) for login separately. Map port 3000 to your reverse "
               "proxy. Good for teams that want a private wiki without SaaS lock-in."),
           port=3000, ram_mb=1024, disk_mb=2000, homepage="https://www.getoutline.com",
           notes="Outline requires an SSO provider (Slack/Google) for auth — configure separately."),
    _stack("n8n-stack", "n8n + Postgres", "Automation",
           icon="ACCOUNT_TREE",
           description="n8n workflow automation with a Postgres backend (survives restarts, scales).",
           long_description=(
               "n8n is a self-hostable workflow automation tool (a Zapier/Make alternative). On the default "
               "SQLite it loses history on restart and can't scale; this stack uses Postgres so workflows "
               "and execution history persist. One compose, one port. Great for gluing your self-hosted "
               "apps together (e.g. webhook → Nextcloud → email)."),
           port=5678, ram_mb=512, disk_mb=1000, homepage="https://n8n.io",
           notes="First run sets up the owner account on the web UI."),
    _stack("redmine-stack", "Redmine + Postgres", "Project mgmt",
           icon="TASK_ALT",
           description="Redmine project tracker (issues, time, wiki) with a Postgres backend.",
           long_description=(
               "Redmine is a mature, flexible project management tool — issues, time tracking, Gantt, "
               "wiki, forums. It's the rugged self-hosted alternative to Jira. This stack pairs it with "
               "Postgres for reliability. Lighter than the cloud stacks; runs on a 1 GB VPS."),
           port=3000, ram_mb=512, disk_mb=1000, homepage="https://www.redmine.org", license="GPLv2"),
    _stack("ghost-stack", "Ghost + MySQL", "Publishing",
           icon="NEWSPAPER",
           description="Ghost publishing / newsletter platform with a MySQL backend.",
           long_description=(
               "Ghost is a fast, modern publishing platform (blog + newsletters + membership). It needs "
               "MySQL (not Postgres). This stack brings up Ghost + MySQL; map port 2368 to your reverse "
               "proxy and set the URL env once you have a domain. The cleanest self-hosted blog engine."),
           port=2368, ram_mb=512, disk_mb=1000, homepage="https://ghost.org", license="MIT",
           notes="Set the `url` env to your real domain before launch."),
    _stack("gitea-stack", "Gitea + Postgres (git + SSH)", "Code & git",
           icon="CODE",
           description="Gitea (lightweight GitHub) with Postgres, including SSH git on port 2222.",
           long_description=(
               "Gitea is a lightweight self-hosted Git service — repos, issues, pull requests, CI (Actions), "
               "a package registry. This stack pairs it with Postgres and exposes both the web UI and an "
               "SSH git port (2222) so you can push over git+ssh. Far lighter than GitLab; ideal for a "
               "personal or small-team forge."),
           port=3000, ram_mb=512, disk_mb=2000, homepage="https://gitea.io", license="MIT",
           notes="Git over SSH uses port 2222 (also opened in the firewall)."),
]


def by_id(entry_id: str) -> CatalogEntry | None:
    for e in CATALOG:
        if e.id == entry_id:
            return e
    return None


def categories() -> list[str]:
    seen: list[str] = []
    for e in CATALOG:
        if e.category not in seen:
            seen.append(e.category)
    return seen
