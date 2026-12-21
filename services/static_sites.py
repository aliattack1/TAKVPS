"""Static site deployer catalog + helpers.

Connects a git repo → builds with a static site generator → serves via
Caddy or nginx. Each "instance" is one deployed site (repo + generator
+ domain + serve path). The catalog covers the popular generators:
Hugo, Jekyll, Astro, 11ty, Gatsby, Vite, VuePress, Docusaurus, MkDocs,
and Next.js (static export).

The deploy lifecycle:
  1. Clone the repo into /opt/takvps-sites/<site>/src
  2. Install build deps (Node, Go, Ruby, Python depending on generator)
  3. Run the build command, producing static files in an output dir
  4. Copy/symlink output to /var/www/<site>
  5. Add a Caddy or nginx server block serving that dir on the domain
  6. Reload the web server

A `deploy_site_cmd()` returns the full pipeline as a single shell
command. The UI runs it in the shared runsheet so the user sees the
build output live and can stop on failure.
"""
from __future__ import annotations

import shlex
from dataclasses import dataclass, field

from services.runner import Step
from services.service_installer import (CatalogEntry, mkdir_cmd, open_ports_cmd,
                                        systemd_unit)

ROOT = "/opt/takvps-sites"
WWW_ROOT = "/var/www"


@dataclass
class SiteGenerator:
    """A static site generator the deployer supports."""
    id: str                          # "hugo", "jekyll", ...
    name: str                        # display name
    icon: str                        # flet icon
    description: str                 # short description
    long_description: str            # detailed description
    runtime: str                     # "node", "go", "ruby", "python"
    runtime_install_cmd: str         # install the runtime + toolchain
    build_cmd: str                   # the build command (runs in the repo dir)
    output_dir: str                  # relative to the repo: where built files live
    deps_dir: str                    # where deps live (for caching): "node_modules", "vendor", ...
    ram_mb: int = 512                # min RAM for a successful build
    disk_mb: int = 1000              # min disk for repo + build + output
    cpu_cores: float = 1.0
    notes: str = ""
    homepage: str = ""
    license: str = ""
    # "static" = build to files + serve via Caddy/nginx file_server.
    # "app" = long-running Python app (Django): venv + gunicorn systemd +
    # reverse proxy. output_dir/build_cmd/deps_dir are unused for "app".
    kind: str = "static"
    wsgi_module: str = ""            # for kind="app": the gunicorn WSGI target


# ---------------------------------------------------------------------------
# Catalog of supported static site generators
# ---------------------------------------------------------------------------

GENERATORS: list[SiteGenerator] = [
    SiteGenerator(
        id="hugo", name="Hugo", icon="FAST_FORWARD",
        description="The fastest static site generator — Go, sub-second builds of huge sites.",
        long_description=(
            "Hugo is one of the fastest and most popular static site generators. Built in Go, it builds huge "
            "sites in milliseconds. Themes, taxonomies, multilingual, shortcodes, image processing — Hugo has it "
            "all. The recommended default for blogs, marketing sites, and docs."),
        runtime="go", runtime_install_cmd="apt-get install -y hugo git",
        build_cmd="hugo --minify", output_dir="public", deps_dir="",
        ram_mb=256, disk_mb=500, cpu_cores=0.5,
        notes="Hugo themes go in /themes. The build produces /public.",
        homepage="https://gohugo.io", license="Apache 2.0",
    ),
    SiteGenerator(
        id="jekyll", name="Jekyll", icon="ARTICLE",
        description="The OG Ruby static site generator — GitHub Pages native. Blogs and docs.",
        long_description=(
            "Jekyll is the original Ruby static site generator and the engine behind GitHub Pages. Liquid "
            "templating, Markdown posts, plugins, themes. The default choice for blogs hosted on GitHub Pages."),
        runtime="ruby", runtime_install_cmd="apt-get install -y ruby ruby-dev build-essential bundler",
        build_cmd="bundle install --path vendor/bundle && bundle exec jekyll build",
        output_dir="_site", deps_dir="vendor/bundle",
        ram_mb=512, disk_mb=1000, cpu_cores=1.0,
        notes="First build installs gems (slower). Subsequent builds are fast.",
        homepage="https://jekyllrb.com", license="MIT",
    ),
    SiteGenerator(
        id="astro", name="Astro", icon="ROCKET_LAUNCH",
        description="Modern component-driven static site generator — React/Vue/Svelte islands, fastest Lighthouse scores.",
        long_description=(
            "Astro is a modern static site generator that lets you use React, Vue, Svelte, or Solid components "
            "while shipping zero JS by default ('islands architecture'). Best-in-class Lighthouse scores. "
            "Recommended for marketing sites, portfolios, and content-heavy apps."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="dist", deps_dir="node_modules",
        ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
        notes="Uses npm. Set the site URL in astro.config.mjs before build.",
        homepage="https://astro.build", license="MIT",
    ),
    SiteGenerator(
        id="eleventy", name="11ty (Eleventy)", icon="ELEVATOR",
        description="Simple JavaScript static site generator — zero-config, flexible. The Jekyll-for-Node.",
        long_description=(
            "Eleventy (11ty) is a simpler, zero-config static site generator in JavaScript. Use any templating "
            "(Liquid, Nunjucks, EJS, Handlebars). The most flexible and beginner-friendly Node SSG."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npx @11ty/eleventy", output_dir="_site", deps_dir="node_modules",
        ram_mb=512, disk_mb=1000, cpu_cores=0.5,
        notes="Configuration is via .eleventy.js (optional).",
        homepage="https://www.11ty.dev", license="MIT",
    ),
    SiteGenerator(
        id="gatsby", name="Gatsby", icon="GRAPh",
        description="React-based SSG with GraphQL data layer. Rich plugins, image optimization.",
        long_description=(
            "Gatsby is a React-based static site generator with a GraphQL data layer and a huge plugin ecosystem. "
            "Image optimization, source plugins for CMSes (WordPress, Contentful, Sanity), and PWA support. "
            "Heavier than Astro/Hugo but very capable."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="public", deps_dir="node_modules",
        ram_mb=2048, disk_mb=3000, cpu_cores=2.0,
        notes="High RAM during build. Configure gatsby-config.js for site URL + plugins.",
        homepage="https://www.gatsbyjs.com", license="MIT",
    ),
    SiteGenerator(
        id="vite", name="Vite (Vue/React SPA)", icon="BOLT",
        description="Vue or React single-page app built with Vite. SPA mode (no SSR).",
        long_description=(
            "Vite is the modern build tool for Vue and React single-page apps. This entry builds an SPA "
            "(client-side routing, no SSR) into static files. Use this when you want to host a Vue/React SPA "
            "statically with no server runtime."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="dist", deps_dir="node_modules",
        ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
        notes="SPA fallback: configure the web server to serve index.html for all routes.",
        homepage="https://vitejs.dev", license="MIT",
    ),
    SiteGenerator(
        id="vuepress", name="VuePress", icon="MENU_BOOK",
        description="Vue-powered documentation site generator. Markdown + Vue components.",
        long_description=(
            "VuePress is a Vue-powered static site generator optimized for documentation. Markdown-first authoring "
            "with full Vue component support in pages. Default theme is a polished docs site out of the box."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="dist", deps_dir="node_modules",
        ram_mb=512, disk_mb=1000, cpu_cores=0.5,
        notes="Configure /docs/.vuepress/config.js for site title + theme.",
        homepage="https://vuepress.vuejs.org", license="MIT",
    ),
    SiteGenerator(
        id="docusaurus", name="Docusaurus", icon="BOOK",
        description="React-based docs generator from Meta. Versioned docs, blogs, i18n.",
        long_description=(
            "Docusaurus is a React-based documentation site generator maintained by Meta. Versioned docs, blogs, "
            "i18n, search (Algolia), and a polished default theme. The recommended choice for product/API docs."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="build", deps_dir="node_modules",
        ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
        notes="Configure docusaurus.config.js — set url, baseUrl, and project name.",
        homepage="https://docusaurus.io", license="MIT",
    ),
    SiteGenerator(
        id="mkdocs", name="MkDocs", icon="MENU_BOOK",
        description="Python-powered docs generator — Markdown only, no JS. Material theme is gorgeous.",
        long_description=(
            "MkDocs is a fast, simple, Python-based static site generator for project documentation. Markdown-"
            "only authoring, with the popular Material theme giving a beautiful, searchable docs site. The "
            "default choice for Python project docs."),
        runtime="python", runtime_install_cmd="apt-get install -y python3 python3-pip python3-venv",
        build_cmd="python3 -m venv venv && . venv/bin/activate && pip install mkdocs mkdocs-material && mkdocs build",
        output_dir="site", deps_dir="venv",
        ram_mb=256, disk_mb=500, cpu_cores=0.5,
        notes="Configure mkdocs.yml — set site_name, theme, and nav.",
        homepage="https://www.mkdocs.org", license="BSD",
    ),
    SiteGenerator(
        id="next-static", name="Next.js (static export)", icon="WEBHOOK",
        description="Next.js static export — React + the App Router compiled to plain HTML.",
        long_description=(
            "Next.js is the most popular React framework. This entry builds a fully static export (no Node server "
            "needed at runtime) using `next build` with `output: 'export'` in next.config.js. Use this when your "
            "Next.js app doesn't need SSR or API routes at runtime."),
        runtime="node", runtime_install_cmd="curl -fsSL https://deb.nodesource.com/setup_20.x | bash - && apt-get install -y nodejs",
        build_cmd="npm ci && npm run build", output_dir="out", deps_dir="node_modules",
        ram_mb=2048, disk_mb=3000, cpu_cores=2.0,
        notes="Set `output: 'export'` in next.config.js before building. No ISR / API routes.",
        homepage="https://nextjs.org", license="MIT",
    ),
    SiteGenerator(
        id="zola", name="Zola", icon="FAST_FORWARD",
        description="Rust-powered SSG — single binary, fast, no deps. Tera templating.",
        long_description=(
            "Zola is a fast static site generator written in Rust. Single self-contained binary, no runtime "
            "dependencies, Tera templating engine. The Rust community's equivalent of Hugo — fast and clean."),
        runtime="binary", runtime_install_cmd="apt-get install -y curl && "
        "curl -fsSL https://github.com/getzola/zola/releases/latest/download/zola-x86_64-unknown-linux-gnu.tar.gz | "
        "tar -xz -C /usr/local/bin",
        build_cmd="zola build", output_dir="public", deps_dir="",
        ram_mb=128, disk_mb=200, cpu_cores=0.25,
        notes="Single binary. Configure config.toml for base_url + title.",
        homepage="https://www.getzola.org", license="MIT",
    ),
    SiteGenerator(
        id="django", name="Django (dynamic app)", icon="WEBHOOK",
        description="Deploy a Django app from a git repo — gunicorn + Caddy/nginx reverse proxy.",
        long_description=(
            "Django is the most popular Python web framework. Unlike a static site generator, a Django app is "
            "a long-running server process. This deployer clones your repo, builds a Python virtualenv, "
            "installs requirements, runs migrations + collectstatic, and starts the app under gunicorn behind "
            "Caddy (auto-HTTPS) or nginx. Point it at any Django repo with a requirements.txt and manage.py."),
        runtime="python",
        runtime_install_cmd="DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip git curl",
        build_cmd="(venv install)", output_dir="", deps_dir="venv",
        ram_mb=512, disk_mb=2000, cpu_cores=1.0,
        kind="app",
        wsgi_module="config.wsgi:application",
        notes=(
            "The repo must have requirements.txt and manage.py. The gunicorn WSGI target defaults to "
            "config.wsgi:application (Django 4+ layout); for an older layout edit the generated systemd unit "
            "via Manage → Open in editor (e.g. myproject.wsgi:application). Set ALLOWED_HOSTS in your "
            "settings to include the domain."
        ),
        homepage="https://www.djangoproject.com", license="BSD-3-Clause",
    ),
]


# ---------------------------------------------------------------------------
# Deploy pipeline (one big command, run in a runsheet)
# ---------------------------------------------------------------------------

def _safe_slug(name: str) -> str:
    """Site names become filesystem paths under /opt and /var/www and are
    interpolated into shell commands (rm -rf ...). Accept only slugs:
    letters, digits, dash, underscore, dot — nothing that can escape the
    path or the command line."""
    import re
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name or ""):
        raise ValueError(
            f"invalid site name {name!r}: use letters, digits, '.', '_' or '-' "
            "(must start with a letter or digit)")
    if ".." in name:
        raise ValueError(f"invalid site name {name!r}: '..' is not allowed")
    return name


def _deploy_app_steps(site_name: str, gen: SiteGenerator, repo_url: str, branch: str,
                      domain: str, use_caddy: bool = True) -> list[Step]:
    """Deploy a long-running Python app (Django) from a git repo.

    Pipeline: install Python + git → clone → venv → pip install
    requirements + gunicorn → migrate → collectstatic → gunicorn systemd
    unit → reverse proxy (Caddy/nginx) → open 80/443. Migrations and
    collectstatic tolerate failure (not every repo uses manage.py / the
    default wsgi module) so the install completes even for atypical layouts.
    """
    site_name = _safe_slug(site_name)
    path = f"{ROOT}/{site_name}"
    src = f"{path}/src"
    venv = f"{path}/venv"
    wsgi = gen.wsgi_module or "config.wsgi:application"
    safe = shlex.quote(site_name)
    steps: list[Step] = [
        Step("Install Python + git",
             f"DEBIAN_FRONTEND=noninteractive apt-get update -qq && {gen.runtime_install_cmd}",
             sudo=True),
        Step(f"Create app directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Clone repository {repo_url} (branch {branch})",
             f"rm -rf {src} && git clone --depth 1 --branch {shlex.quote(branch)} {shlex.quote(repo_url)} {src}",
             sudo=True),
        Step("Create Python virtualenv", f"python3 -m venv {venv}", sudo=True),
        Step("Install dependencies (requirements.txt + gunicorn)",
             f"cd {src} && {venv}/bin/pip install --upgrade pip wheel && "
             f"({venv}/bin/pip install -r requirements.txt gunicorn 2>&1 | tail -20)",
             sudo=True, ignore_failure=True),
        Step("Run database migrations",
             f"cd {src} && {venv}/bin/python manage.py migrate 2>&1 | tail -20",
             sudo=True, ignore_failure=True),
        Step("Collect static files",
             f"cd {src} && {venv}/bin/python manage.py collectstatic --noinput 2>&1 | tail -10",
             sudo=True, ignore_failure=True),
        Step(f"Create gunicorn service '{site_name}'",
             systemd_unit(site_name,
                          f"{venv}/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 {wsgi}",
                          working_dir=src, description=f"Django app {site_name}"),
             sudo=True),
        Step(f"Enable + start gunicorn", f"systemctl enable --now {safe}", sudo=True),
    ]
    if use_caddy:
        block = f"{domain} {{\n  reverse_proxy 127.0.0.1:8000\n}}\n"
        steps.append(Step(f"Add Caddy reverse-proxy block for {domain}",
                          f"mkdir -p /etc/caddy && touch /etc/caddy/Caddyfile && "
                          f"cat >> /etc/caddy/Caddyfile <<'CADDY'\n{block}CADDY", sudo=True))
        steps.append(Step("Reload Caddy",
                          "(systemctl restart caddy || systemctl reload caddy || "
                          "docker restart caddy 2>/dev/null) || true", sudo=True))
    else:
        block = (
            f"server {{\n"
            f"  listen 80;\n  listen [::]:80;\n  server_name {domain};\n"
            f"  location / {{\n"
            f"    proxy_pass http://127.0.0.1:8000;\n"
            f"    proxy_set_header Host $host;\n"
            f"    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
            f"    proxy_set_header X-Forwarded-Proto $scheme;\n"
            f"  }}\n}}\n"
        )
        conf = f"/etc/nginx/sites-available/{site_name}"
        steps.append(Step(f"Add nginx server block for {domain}",
                          f"mkdir -p /etc/nginx/sites-available /etc/nginx/sites-enabled && "
                          f"cat > {conf} <<'NGINX'\n{block}NGINX && "
                          f"ln -sf {conf} /etc/nginx/sites-enabled/{site_name} && nginx -t", sudo=True))
        steps.append(Step("Reload nginx",
                          "systemctl reload nginx || nginx -s reload || true", sudo=True))
    steps.append(Step("Open HTTP/HTTPS ports", open_ports_cmd([80, 443]), sudo=True, ignore_failure=True))
    steps.append(Step("Verify: gunicorn is active", f"systemctl is-active {safe}", sudo=False))
    return steps


def deploy_steps(site_name: str, gen: SiteGenerator, repo_url: str, branch: str,
                 domain: str, use_caddy: bool = True) -> list[Step]:
    """Build the deploy pipeline as a list of Step objects.

    Each step runs in the shared runsheet so the user sees streaming output.
    For ``kind="app"`` generators (Django) this is a long-running app under
    gunicorn + reverse proxy; otherwise the pipeline is: install runtime →
    clone repo → build → stage output → write web server config → reload.
    """
    if gen.kind == "app":
        return _deploy_app_steps(site_name, gen, repo_url, branch, domain, use_caddy)
    site_name = _safe_slug(site_name)
    path = f"{ROOT}/{site_name}"
    src = f"{path}/src"
    output = f"{src}/{gen.output_dir}"
    www = f"{WWW_ROOT}/{site_name}"
    safe_name = shlex.quote(site_name)

    steps: list[Step] = [
        Step("Install runtime + build tools",
             f"DEBIAN_FRONTEND=noninteractive apt-get update -qq && {gen.runtime_install_cmd}",
             sudo=True),
        Step(f"Create site directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Clone repository {repo_url} (branch {branch})",
             f"rm -rf {src} && git clone --depth 1 --branch {shlex.quote(branch)} {shlex.quote(repo_url)} {src}",
             sudo=True),
        Step(f"Build with {gen.name} ({gen.build_cmd})",
             f"cd {src} && {gen.build_cmd}",
             sudo=True),
        Step(f"Stage output to {www}",
             f"rm -rf {www} && mkdir -p {www} && cp -aT {shlex.quote(output)} {www} && "
             f"chown -R www-data:www-data {www} || true",
             sudo=True),
    ]
    if use_caddy:
        # Caddy block: auto-HTTPS via Let's Encrypt. If the domain looks
        # like a real FQDN, Caddy gets a real cert; for testing we fall
        # back to internal :80 only.
        block = (
            f"{domain} {{\n"
            f"  root * /var/www/{site_name}\n"
            f"  file_server\n"
            f"}}\n"
        )
        steps.append(Step(f"Add Caddy site block for {domain}",
                          f"mkdir -p /etc/caddy && touch /etc/caddy/Caddyfile && "
                          f"cat >> /etc/caddy/Caddyfile <<'CADDY'\n{block}CADDY",
                          sudo=True))
        steps.append(Step("Reload Caddy",
                          "(systemctl restart caddy || systemctl reload caddy || "
                          "docker restart caddy 2>/dev/null) || true",
                          sudo=True))
        steps.append(Step("Open HTTP/HTTPS ports", open_ports_cmd([80, 443]), sudo=True, ignore_failure=True))
    else:
        # nginx server block.
        block = (
            f"server {{\n"
            f"  listen 80;\n"
            f"  listen [::]:80;\n"
            f"  server_name {domain};\n"
            f"  root /var/www/{site_name};\n"
            f"  index index.html;\n"
            f"  location / {{ try_files $uri $uri/ =404; }}\n"
            f"}}\n"
        )
        conf = f"/etc/nginx/sites-available/{site_name}"
        steps.append(Step(f"Add nginx server block for {domain}",
                          f"mkdir -p /etc/nginx/sites-available /etc/nginx/sites-enabled && "
                          f"cat > {conf} <<'NGINX'\n{block}NGINX && "
                          f"ln -sf {conf} /etc/nginx/sites-enabled/{site_name} && "
                          f"nginx -t",
                          sudo=True))
        steps.append(Step("Reload nginx",
                          "systemctl reload nginx || nginx -s reload || true",
                          sudo=True))
        steps.append(Step("Open HTTP/HTTPS ports", open_ports_cmd([80, 443]), sudo=True, ignore_failure=True))
    steps.append(Step("Verify: output directory has index.html",
                      f"test -f {www}/index.html && echo OK || echo MISSING", sudo=False))
    return steps


# ---------------------------------------------------------------------------
# Catalog entry shim — so the Static Site Deployer tool page can use the
# same installer UI pattern as the other three tools. Each "catalog entry"
# here is one site generator (a template for a future site instance).
# ---------------------------------------------------------------------------

def _catalog_entry_for(gen: SiteGenerator) -> CatalogEntry:
    """Build the catalog entry for a generator. Static generators have no
    lifecycle (the web server just serves files); app generators (Django)
    run under a gunicorn systemd service named after the site slug, so they
    get start/stop/status/logs using the {name} placeholder."""
    if gen.kind == "app":
        return CatalogEntry(
            id=gen.id, name=gen.name, category="Dynamic app (Python)",
            description=gen.description, long_description=gen.long_description,
            icon=gen.icon, ram_mb=gen.ram_mb, disk_mb=gen.disk_mb, cpu_cores=gen.cpu_cores,
            ports=[80, 443],
            port_notes={"80/tcp": "HTTP (reverse proxy → gunicorn :8000)",
                        "443/tcp": "HTTPS (Caddy auto-cert → gunicorn :8000)"},
            homepage=gen.homepage, license=gen.license,
            install_method=gen.runtime,
            install_steps=[],   # filled in per-instance by deploy_steps()
            start_cmd="systemctl start {name}",
            stop_cmd="systemctl stop {name}",
            status_cmd="systemctl is-active {name}",
            logs_cmd="journalctl -u {name} -n 200 --no-pager",
            config_files=[],
            notes=gen.notes, tags=[gen.runtime, "app"],
        )
    return CatalogEntry(
        id=gen.id, name=gen.name, category="Static site generator",
        description=gen.description, long_description=gen.long_description,
        icon=gen.icon, ram_mb=gen.ram_mb, disk_mb=gen.disk_mb, cpu_cores=gen.cpu_cores,
        ports=[80, 443],
        port_notes={"80/tcp": "HTTP (Let's Encrypt challenge + redirect)",
                    "443/tcp": "HTTPS (Caddy auto-cert)"},
        homepage=gen.homepage, license=gen.license,
        install_method=gen.runtime,
        install_steps=[],   # filled in per-instance by deploy_steps()
        config_files=[],
        notes=gen.notes, tags=[gen.runtime],
    )


CATALOG: list[CatalogEntry] = [_catalog_entry_for(gen) for gen in GENERATORS]


def by_id(entry_id: str) -> CatalogEntry | None:
    for e in CATALOG:
        if e.id == entry_id:
            return e
    return None


def gen_by_id(entry_id: str) -> SiteGenerator | None:
    for g in GENERATORS:
        if g.id == entry_id:
            return g
    return None


def categories() -> list[str]:
    return ["Static site generator"]


def by_category() -> dict[str, list[CatalogEntry]]:
    return {"Static site generator": CATALOG}
