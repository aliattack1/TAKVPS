"""Self-hosted app catalog: one-tap install for popular open-source apps.

All entries are Docker-based (the Docker manager installs Docker if it's
missing). Each entry has hardware requirements + description shown BEFORE
install, and a generated `docker run` command that mounts a persistent data
directory under /opt/takvps-apps/<id>.

The catalog covers everything a server commonly hosts: cloud storage,
media servers, photos, wikis, blogs/federation, password managers, ad
blockers, automation, monitoring, analytics, chat, code/git, project
management, CRM/ERP, office, drawing, dashboards, databases, AI hosts,
and more.
"""
from __future__ import annotations

from services.runner import Step
from services.service_installer import (CatalogEntry, docker_run_cmd, mkdir_cmd,
                                        open_ports_cmd)

ROOT = "/opt/takvps-apps"


def _docker_app(entry_id: str, image: str, ports: list[int],
                volumes: dict[str, str], env: dict[str, str] | None = None,
                extra: str = "") -> list[Step]:
    """Standard docker-pull + docker-run plan for an app. Idempotent."""
    path = f"{ROOT}/{entry_id}"
    env = env or {}
    return [
        Step(f"Create data directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Pull image {image}", f"docker pull {image}", sudo=True),
        Step(f"Run container '{entry_id}'", docker_run_cmd(entry_id, image, ports, volumes, env, extra),
             sudo=True),
        Step("Open firewall ports", open_ports_cmd(ports), sudo=True, ignore_failure=True),
        Step("Verify: container is running",
             f"docker ps --filter name={entry_id} --format {{{{.Status}}}}", sudo=False),
    ]


def _entry(entry_id: str, name: str, category: str, *, icon: str,
           description: str, long_description: str,
           ram_mb: int, disk_mb: int, cpu_cores: float,
           ports: list[int], port_notes: dict[str, str],
           image: str, volumes: dict[str, str], env: dict[str, str] | None = None,
           homepage: str = "", license: str = "", notes: str = "",
           config_files: list[str] | None = None, tags: list[str] | None = None,
           extra: str = "") -> CatalogEntry:
    """Compact constructor for a Docker-based app entry."""
    return CatalogEntry(
        id=entry_id, name=name, category=category, icon=icon,
        description=description, long_description=long_description,
        ram_mb=ram_mb, disk_mb=disk_mb, cpu_cores=cpu_cores,
        ports=ports, port_notes=port_notes,
        homepage=homepage, license=license,
        install_method="docker",
        install_steps=_docker_app(entry_id, image, ports, volumes, env, extra),
        start_cmd=f"docker start {entry_id}",
        stop_cmd=f"docker stop {entry_id}",
        status_cmd=f"docker inspect -f '{{{{.State.Running}}}}' {entry_id}",
        logs_cmd=f"docker logs --tail 200 {entry_id}",
        config_files=config_files or [f"{ROOT}/{entry_id}/config"],
        notes=notes,
        tags=tags or ["docker"],
        # v1.7: web apps get an HTTP health probe; databases don't (no HTTP UI).
        http_probe=(category != "Database"),
    )


CATALOG: list[CatalogEntry] = [
    # ============================ CLOUD STORAGE ============================
    _entry("nextcloud", "Nextcloud", "Cloud storage", icon="CLOUD",
           description="Self-hosted file sync, calendar, contacts, and an app store. The de-facto Google Workspace replacement.",
           long_description=(
               "Nextcloud is a self-hosted cloud storage and collaboration platform — files, calendars, contacts, "
               "photo galleries, office docs, and a huge app store. Replace Google Drive, Dropbox, and Google "
               "Workspace with one app you fully control. Scale from a personal 5-GB box to a 500-user org."),
           ram_mb=512, disk_mb=5000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="nextcloud:apache",
           volumes={f"{ROOT}/nextcloud/html": "/var/www/html", f"{ROOT}/nextcloud/apps": "/var/www/html/custom_apps"},
           env={"MYSQL_HOST": "nextcloud-db"},
           homepage="https://nextcloud.com", license="AGPLv3",
           notes="For production, pair with a separate MariaDB/Postgres container and a reverse proxy for HTTPS.",
           tags=["popular", "cloud"]),

    _entry("owncloud", "ownCloud", "Cloud storage", icon="CLOUD_QUEUE",
           description="Enterprise file sync & share. Drop-in alternative to Nextcloud with a focus on stability.",
           long_description=(
               "ownCloud is a self-hosted enterprise file sync and share platform. It's the original project that "
               "Nextcloud forked from; oCIS (ownCloud Infinite Scale) is the new Go-based rewrite with massive "
               "scalability. Great pick if you want long-term commercial support and a stable API."),
           ram_mb=512, disk_mb=5000, cpu_cores=1.0,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="owncloud/server:latest",
           volumes={f"{ROOT}/owncloud/data": "/var/lib/owncloud"},
           env={},
           homepage="https://owncloud.com", license="Apache 2.0",
           notes="oCIS is much lighter than classic ownCloud. Pair with a reverse proxy for HTTPS.",
           tags=["cloud"]),

    _entry("seafile", "Seafile", "Cloud storage", icon="DRIVE_FOLDER_UPLOAD",
           description="High-performance file sync with git-like internal storage. Best for very large libraries.",
           long_description=(
               "Seafile is a high-performance self-hosted file sync platform. Its storage backend uses git-style "
               "content-addressable chunking, which makes it the fastest choice for huge libraries (terabytes). "
               "Has a clean web UI, file sharing, and a version history."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[8082, 8000], port_notes={"8000/tcp": "Web UI", "8082/tcp": "File transfer"},
           image="seafileltd/seafile-mc:latest",
           volumes={f"{ROOT}/seafile/shared": "/shared"},
           env={},
           homepage="https://www.seafile.com", license="GPLv2",
           notes="Best with MariaDB + Memcached sidecars for production.",
           tags=["cloud"]),

    _entry("syncthing", "Syncthing", "Cloud storage", icon="SYNC",
           description="Decentralized peer-to-peer file sync between devices. No central server, no account.",
           long_description=(
               "Syncthing is a decentralized peer-to-peer file sync tool — your data never passes through a third "
               "party. Devices find each other via a global discovery network and sync folders directly. Run it on "
               "your VPS as an always-on peer so laptops/phones stay in sync across each other."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[8384, 22000], port_notes={"8384/tcp": "Web UI", "22000/tcp": "Sync protocol"},
           image="syncthing/syncthing",
           volumes={f"{ROOT}/syncthing/config": "/var/syncthing/config", f"{ROOT}/syncthing/data": "/var/syncthing/Sync"},
           env={},
           homepage="https://syncthing.net", license="MPL-2.0",
           notes="Open 22000/udp too if you want direct P2P (the container maps it).",
           tags=["lightweight", "p2p"]),

    # ============================ MEDIA SERVERS ============================
    _entry("jellyfin", "Jellyfin", "Media server", icon="MOVIE",
           description="Free open-source media server — stream movies, TV, music to any device. No tracking, no paywall.",
           long_description=(
               "Jellyfin is a free, open-source media server: it organizes your movies, TV shows, and music and "
               "streams them to phones, tablets, smart TVs, and browsers. The 100%-free alternative to Plex — no "
               "premium tier, no tracking, no client limits. Hardware transcoding supported with Intel/AMD/NVIDIA."),
           ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
           ports=[8096, 8920, 7359, 1900],
           port_notes={"8096/tcp": "Web UI + HTTP", "8920/tcp": "HTTPS", "7359/udp": "Discovery", "1900/udp": "DLNA"},
           image="jellyfin/jellyfin:latest",
           volumes={f"{ROOT}/jellyfin/config": "/config", f"{ROOT}/jellyfin/cache": "/cache", "/media": "/media"},
           env={},
           homepage="https://jellyfin.org", license="GPLv2",
           notes="Mount your media directory (e.g. /media) read-only. Add --device=/dev/dri for HW transcoding.",
           tags=["popular", "media"]),

    _entry("emby", "Emby", "Media server", icon="THEATER_COMEDY",
           description="Personal media server with live TV, DVR, and hardware transcoding. The original Plex alternative.",
           long_description=(
               "Emby is a personal media server that organizes movies, TV, and music and streams them to any "
               "device. It pioneered live TV + DVR support and offers premium hardware transcoding. Free server "
               "with optional Premiere features."),
           ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
           ports=[8096, 8920], port_notes={"8096/tcp": "Web UI + HTTP", "8920/tcp": "HTTPS"},
           image="emby/embyserver:latest",
           volumes={f"{ROOT}/emby/config": "/config", "/media": "/media"},
           env={"UID": "0", "GID": "0"},
           homepage="https://emby.media", license="Proprietary (free server)",
           notes="Mount your media read-only. --device=/dev/dri enables Intel/AMD HW transcoding.",
           tags=["media"]),

    _entry("navidrome", "Navidrome", "Music server", icon="LIBRARY_MUSIC",
           description="Lightweight self-hosted music server. Subsonic-compatible, scans huge libraries fast.",
           long_description=(
               "Navidrome is a self-hosted music server and streamer. It scans huge libraries fast, supports any "
               "Subsonic client (DSub, play:Sub, Symfonium), and tracks play counts, ratings, and playlists. Tiny "
               "footprint — perfect for a small VPS."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[4533], port_notes={"4533/tcp": "Web UI + Subsonic API"},
           image="deluan/navidrome:latest",
           volumes={f"{ROOT}/navidrome/data": "/data", "/media/music": "/music:ro"},
           env={"ND_SCANATSTARTTIME": "1"},
           homepage="https://www.navidrome.org", license="GPLv3",
           notes="Point /music at your library. Use any Subsonic-compatible mobile client.",
           tags=["lightweight", "music"]),

    _entry("funkwhale", "Funkwhale", "Music server", icon="LIBRARY_MUSIC",
           description="Self-hosted music streaming + federation. Share your library with other Funkwhale servers.",
           long_description=(
               "Funkwhale is a self-hosted music streaming platform with federation — your server can follow and "
               "share libraries with other Funkwhale instances. Supports podcasts, playlists, and per-user "
               "collections."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[5000], port_notes={"5000/tcp": "Web UI + API"},
           image="funkwhale/all-in-one:latest",
           volumes={f"{ROOT}/funkwhale/data": "/data"},
           env={"FUNKWHALE_HOSTNAME": "your.domain"},
           homepage="https://funkwhale.audio", license="AGPLv3",
           notes="Set FUNKWHALE_HOSTNAME to your domain. Pair with a reverse proxy for HTTPS.",
           tags=["music", "federation"]),

    # ============================ PHOTO GALLERIES =========================
    _entry("immich", "Immich", "Photos", icon="PHOTO_CAMERA",
           description="Self-hosted Google Photos replacement. Auto-upload from phones, face/object detection.",
           long_description=(
               "Immich is a self-hosted photo and video backup platform — the most popular Google Photos "
               "replacement. Auto-upload from the iOS/Android app, full-text and CLIP search, face detection, "
               "object detection, shared albums, and a clean timeline UI."),
           ram_mb=2048, disk_mb=5000, cpu_cores=2.0,
           ports=[2283, 3001], port_notes={"2283/tcp": "Web UI + API", "3001/tcp": "Machine learning"},
           image="immich-server:latest",
           volumes={f"{ROOT}/immich/upload": "/usr/src/app/upload"},
           env={"DB_HOSTNAME": "immich-postgres"},
           homepage="https://immich.app", license="AGPLv3",
           notes="Requires a Postgres + Redis sidecar. Use the official docker-compose.yml for a full stack.",
           tags=["popular", "photos"]),

    _entry("photoprism", "PhotoPrism", "Photos", icon="PHOTO_LIBRARY",
           description="AI-powered photo gallery — face, object, and location recognition. Browse huge libraries.",
           long_description=(
               "PhotoPrism is a self-hosted photo gallery with AI face/object/location recognition, full-text "
               "search, world maps, and a beautiful UI. Great for browsing libraries of 100k+ photos. Pairs "
               "naturally with Syncthing for auto-import from a phone."),
           ram_mb=2048, disk_mb=5000, cpu_cores=2.0,
           ports=[2342], port_notes={"2342/tcp": "Web UI"},
           image="photoprism/photoprism:latest",
           volumes={f"{ROOT}/photoprism/photos": "/photoprism/originals", f"{ROOT}/photoprism/storage": "/photoprism/storage"},
           env={"PHOTOPRISM_ADMIN_PASSWORD": "changeme"},
           homepage="https://photoprism.app", license="AGPLv3",
           notes="Set PHOTOPRISM_ADMIN_PASSWORD before first start. 4GB RAM recommended for face detection.",
           tags=["photos", "ai"]),

    _entry("lychee", "Lychee", "Photos", icon="PHOTO_SIZE_SELECT_ACTUAL",
           description="Simple, beautiful self-hosted photo gallery. Drag-drop upload, albums, sharing.",
           long_description=(
               "Lychee is a dead-simple self-hosted photo gallery. Drag-drop upload, create albums, share with "
               "links. No AI, no auto-upload — just a clean gallery for sharing photos with friends."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="lycheeorg/lychee:latest",
           volumes={f"{ROOT}/lychee/config": "/conf", f"{ROOT}/lychee/uploads": "/uploads", f"{ROOT}/lychee/sym": "/sym"},
           env={},
           homepage="https://lycheeorg.github.io", license="MIT",
           notes="Pair with a reverse proxy for HTTPS. Back up /uploads regularly.",
           tags=["lightweight", "photos"]),

    # ============================ WIKIS / NOTES ===========================
    _entry("outline", "Outline", "Wiki / docs", icon="MENU_BOOK",
           description="Fast collaborative team wiki — Notion-style, beautiful UI, full-text search, Slack/Teams auth.",
           long_description=(
               "Outline is a fast, beautiful team wiki and documentation platform. Notion-style editor with full-"
               "text search, version history, and Slack/Google/Microsoft SSO. The best self-hosted Notion "
               "alternative."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="outlinewiki/outline:latest",
           volumes={f"{ROOT}/outline/storage": "/var/lib/outline"},
           env={"DATABASE_URL": "postgres://outline@outline-postgres/outline", "REDIS_URL": "redis://outline-redis:6379"},
           homepage="https://www.getoutline.com", license="BUSL-1.1",
           notes="Needs Postgres + Redis sidecars. Configure SSO before first use.",
           tags=["wiki"]),

    _entry("bookstack", "BookStack", "Wiki / docs", icon="AUTO_STORIES",
           description="Simple self-hosted wiki platform — books, chapters, pages. WYSIWYG, no setup headaches.",
           long_description=(
               "BookStack is a simple, self-hosted wiki platform organized into Books → Chapters → Pages. WYSIWYG "
               "editor, role-based permissions, full-text search. The simplest wiki you can self-host — perfect "
               "for personal knowledge bases and small teams."),
           ram_mb=512, disk_mb=1000, cpu_cores=0.5,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="lscr.io/linuxserver/bookstack:latest",
           volumes={f"{ROOT}/bookstack/config": "/config"},
           env={"APP_URL": "http://YOUR-SERVER:8080"},
           homepage="https://www.bookstackapp.com", license="MIT",
           notes="Pair with a MariaDB sidecar. Set APP_URL to your real domain.",
           tags=["wiki"]),

    _entry("wikijs", "Wiki.js", "Wiki / docs", icon="ARTICLE",
           description="Modern open-source wiki — Markdown, diagrams, Git sync, multi-language, GraphQL API.",
           long_description=(
               "Wiki.js is a modern open-source wiki engine. Markdown with extensions (diagrams, math), built-in "
               "Git sync to a remote repo, full-text search, multi-lingual content, and a GraphQL API. A great "
               "developer-oriented wiki."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="requarks/wiki:latest",
           volumes={f"{ROOT}/wikijs/data": "/wiki/data/content"},
           env={"DB_TYPE": "postgres", "DB_HOST": "wikijs-db"},
           homepage="https://js.wiki", license="AGPLv3",
           notes="Needs Postgres sidecar. Configure Git sync in the admin panel.",
           tags=["wiki"]),

    _entry("hedgedoc", "HedgeDoc", "Notes / docs", icon="EDIT_NOTE",
           description="Realtime collaborative Markdown notes — Etherpad for Markdown. Share URLs, edit together.",
           long_description=(
               "HedgeDoc (formerly HackMD CE) is a realtime collaborative Markdown editor. Share a URL, edit with "
               "friends in real time, render slides and diagrams. The de-facto 'shared scratchpad' for teams."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="quay.io/hedgedoc/hedgedoc:latest",
           volumes={f"{ROOT}/hedgedoc/uploads": "/hedgedoc/public/uploads"},
           env={"CMD_DB_URL": "postgres://hedgedoc@hedgedoc-db/hedgedoc"},
           homepage="https://hedgedoc.org", license="AGPLv3",
           notes="Needs Postgres sidecar. Set CMD_DOMAIN to your real domain.",
           tags=["notes", "collaborative"]),

    _entry("joplin-server", "Joplin Server", "Notes", icon="EDIT",
           description="Self-hosted sync server for Joplin (Markdown notes). End-to-end encrypted notes.",
           long_description=(
               "Joplin Server is the official self-hosted sync server for Joplin, an open-source Markdown note app "
               "with end-to-end encryption. Sync your notes across phones, laptops, and the web UI — without "
               "relying on Dropbox/OneDrive."),
           ram_mb=512, disk_mb=2000, cpu_cores=0.5,
           ports=[22300], port_notes={"22300/tcp": "Web UI + API"},
           image="joplin/server:latest",
           volumes={f"{ROOT}/joplin/storage": "/var/lib/joplin"},
           env={"APP_BASE_URL": "http://YOUR-SERVER:22300", "APP_PORT": "22300"},
           homepage="https://joplinapp.org", license="AGPLv3",
           notes="Set APP_BASE_URL to your real domain. Pair with Postgres for production.",
           tags=["notes", "e2e"]),

    # ============================ DOCUMENTS / OCR =========================
    _entry("paperless-ngx", "Paperless-ngx", "Document management", icon="SCAN",
           description="Scan, OCR, and tag every document. The de-facto paperless office — search receipts, invoices, contracts.",
           long_description=(
               "Paperless-ngx is a document management system: scan, OCR, and auto-classify every document (receipts, "
               "contracts, mail). Full-text search across all your paper. The most popular self-hosted paperless "
               "office — one of the highest-ROI apps you can run."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[8000], port_notes={"8000/tcp": "Web UI"},
           image="ghcr.io/paperless-ngx/paperless-ngx:latest",
           volumes={f"{ROOT}/paperless/data": "/usr/src/paperless/data", f"{ROOT}/paperless/media": "/usr/src/paperless/media", "/consume": "/usr/src/paperless/consume"},
           env={"PAPERLESS_SECRET_KEY": "changeme"},
           homepage="https://docs.paperless-ngx.com", license="GPLv3",
           notes="Drop PDFs in /consume to auto-import. Needs Redis + Gotenberg + Tika sidecars for full OCR.",
           tags=["popular", "documents", "ocr"]),

    _entry("stirling-pdf", "Stirling-PDF", "Document tools", icon="PICTURE_AS_PDF",
           description="One-stop PDF toolbox — merge, split, OCR, convert, sign, watermark. Fully local, no upload.",
           long_description=(
               "Stirling-PDF is a powerful PDF manipulation tool: merge, split, rotate, OCR, convert to/from PDF, "
               "add watermarks and signatures. All processing is local — your PDFs never leave your server. A must-"
               "have for any self-hosted setup."),
           ram_mb=512, disk_mb=1000, cpu_cores=0.5,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="frooodle/s-pdf:latest",
           volumes={f"{ROOT}/stirling-pdf/config": "/configs", f"{ROOT}/stirling-pdf/logs": "/logs"},
           env={},
           homepage="https://stirlingpdf.com", license="GPLv3",
           notes="100% local processing — safe for confidential documents.",
           tags=["documents", "privacy"]),

    # ============================ RSS / FEEDS =============================
    _entry("miniflux", "Miniflux", "RSS reader", icon="NEWSPAPER",
           description="Minimalist self-hosted RSS reader. Fast, keyboard-driven, no tracking.",
           long_description=(
               "Miniflux is a minimalist self-hosted RSS reader. Clean keyboard-driven UI, no external JS, fast "
               "fetching, full-text search, and Fever/Google Reader API support for mobile clients."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[8080], port_notes={"8080/tcp": "Web UI + API"},
           image="miniflux/miniflux:latest",
           volumes={f"{ROOT}/miniflux/data": "/data"},
           env={"DATABASE_URL": "postgres://miniflux@miniflux-db/miniflux"},
           homepage="https://miniflux.app", license="Apache 2.0",
           notes="Needs a Postgres sidecar. Lightweight — perfect for a tiny VPS.",
           tags=["lightweight", "rss"]),

    _entry("freshrss", "FreshRSS", "RSS reader", icon="RSS_FEED",
           description="Self-hosted RSS reader with extensions. Google Reader API + mobile client support.",
           long_description=(
               "FreshRSS is a self-hosted RSS feed reader. Supports Google Reader + Fever APIs so any mobile "
               "client (Reeder, FeedMe, etc.) works. Extensions for custom rendering, themes, and notifications."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="freshrss/freshrss:latest",
           volumes={f"{ROOT}/freshrss/data": "/var/www/FreshRSS/data", f"{ROOT}/freshrss/extensions": "/var/www/FreshRSS/extensions"},
           env={},
           homepage="https://freshrss.org", license="AGPLv3",
           notes="Set up the Google Reader API password in Settings → Authentication.",
           tags=["lightweight", "rss"]),

    _entry("rsshub", "RSSHub", "Content feed", icon="RSS_FEED",
           description="Generate RSS feeds from anything — Twitter, YouTube, Reddit, Telegram. The everything-feed.",
           long_description=(
               "RSSHub is an open-source feed generator. It turns Twitter timelines, YouTube channels, Reddit "
               "subs, Telegram channels, news sites and hundreds of other sources into RSS feeds. Pair with "
               "Miniflux/FreshRSS to subscribe to the entire internet."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[1200], port_notes={"1200/tcp": "Feed API"},
           image="diygod/rsshub:latest",
           volumes={f"{ROOT}/rsshub/data": "/data"},
           env={"CACHE_TYPE": "memory"},
           homepage="https://docs.rsshub.app", license="MIT",
           notes="Set up a Redis sidecar for production-grade caching.",
           tags=["rss"]),

    # ============================ BLOG / CMS =============================
    _entry("ghost", "Ghost", "Blog / CMS", icon="EDIT_NOTE",
           description="Modern publishing platform — beautiful blog/newsletter UI, built-in member & email features.",
           long_description=(
               "Ghost is a modern publishing platform for bloggers and newsletters. Beautiful editor, built-in "
               "member management, email newsletter sending, and paid subscriptions. The cleanest self-hosted "
               "blog/CMS for writers."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[2368], port_notes={"2368/tcp": "Web UI + API"},
           image="ghost:latest",
           volumes={f"{ROOT}/ghost/content": "/var/lib/ghost/content"},
           env={"url": "http://YOUR-SERVER:2368", "database__client": "sqlite3"},
           homepage="https://ghost.org", license="MIT",
           notes="Set `url` to your real domain. Use MySQL for production (sqlite3 ok for a personal blog).",
           tags=["blog"]),

    _entry("writefreely", "WriteFreely", "Blog", icon="EDIT",
           description="Distraction-free writing blog platform. Federation (ActivityPub) built in — blog to Mastodon.",
           long_description=(
               "WriteFreely is a clean, distraction-free writing and blog platform. Federation is built in — your "
               "posts can be followed from Mastodon and other ActivityPub apps. Great for writers who want a "
               "minimalist blog with built-in reach."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="writeas/writefreely:latest",
           volumes={f"{ROOT}/writefreely/data": "/var/www/writefreely"},
           env={},
           homepage="https://writefreely.org", license="AGPLv3",
           notes="Edit config.ini for federation (enable Federation = true) before first run.",
           tags=["lightweight", "blog", "federation"]),

    # ============================ FEDERATION =============================
    _entry("mastodon", "Mastodon", "Federation", icon="FORUM",
           description="Self-hosted Twitter/X alternative — ActivityPub federation. Your own corner of the fediverse.",
           long_description=(
               "Mastodon is a free, open-source, federated social network. Run your own instance to own your "
               "social graph and connect with millions of users across the fediverse. Heavy: needs Postgres, Redis, "
               "ElasticSearch, and sidekiq workers."),
           ram_mb=4096, disk_mb=10000, cpu_cores=2.0,
           ports=[3000, 4000], port_notes={"3000/tcp": "Web UI", "4000/tcp": "Streaming API"},
           image="tootsuite/mastodon:latest",
           volumes={f"{ROOT}/mastodon/public": "/mastodon/public/system"},
           env={"DB_HOST": "mastodon-db", "REDIS_HOST": "mastodon-redis"},
           homepage="https://joinmastodon.org", license="AGPLv3",
           notes="Use the official docker-compose.yml for the full stack (4 containers + elasticsearch).",
           tags=["heavy", "federation"]),

    _entry("pixelfed", "Pixelfed", "Federation", icon="PHOTO_CAMERA",
           description="Self-hosted federated Instagram — photo sharing with ActivityPub. Follow from Mastodon.",
           long_description=(
               "Pixelfed is a free, open-source federated photo sharing platform — the self-hosted Instagram. "
               "Federation via ActivityPub means Pixelfed users can be followed from Mastodon and vice versa. "
               "Clean photo grid UI, stories, and direct messages."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="pixelfed/pixelfed:latest",
           volumes={f"{ROOT}/pixelfed/storage": "/var/www/storage"},
           env={"APP_URL": "http://YOUR-SERVER"},
           homepage="https://pixelfed.org", license="AGPLv3",
           notes="Needs Postgres + Redis sidecars. Configure APP_URL to your domain.",
           tags=["federation", "photos"]),

    _entry("gotosocial", "GoToSocial", "Federation", icon="GROUP",
           description="Lightweight ActivityPub server — Mastodon-compatible, single binary, perfect for tiny VPS.",
           long_description=(
               "GoToSocial is a fast, lightweight ActivityPub server. Mastodon-API compatible so any Mastodon "
               "client works, but with a tiny footprint: single Go binary, sqlite by default. The best choice "
               "for a personal single-user fediverse presence on a $5 VPS."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[8080], port_notes={"8080/tcp": "Web UI + API"},
           image="superseriousbusiness/gotosocial:latest",
           volumes={f"{ROOT}/gotosocial/data": "/gotosocial/storage"},
           env={"GTS_HOST": "your.domain"},
           homepage="https://gotosocial.org", license="AGPLv3",
           notes="Set GTS_HOST to your real domain. Pair with a reverse proxy + Let's Encrypt.",
           tags=["lightweight", "federation"]),

    _entry("lemmy", "Lemmy", "Federation", icon="FORUM",
           description="Self-hosted federated Reddit alternative — link aggregator with threaded comments.",
           long_description=(
               "Lemmy is a free, open-source federated link aggregator and discussion platform — the self-hosted "
               "Reddit alternative. ActivityPub federation lets your instance connect with other Lemmy, Mastodon, "
               "and Pleroma servers."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[8536], port_notes={"8536/tcp": "Web UI + API"},
           image="dessalines/lemmy:latest",
           volumes={f"{ROOT}/lemmy/config": "/config"},
           env={"LEMMY_DATABASE_URL": "postgres://lemmy@lemmy-db/lemmy"},
           homepage="https://join-lemmy.org", license="AGPLv3",
           notes="Needs Postgres sidecar. Use the official docker-compose for a full stack.",
           tags=["federation"]),

    # ============================ PASSWORD MANAGERS =====================
    _entry("vaultwarden", "Vaultwarden", "Password manager", icon="LOCK",
           description="Lightweight self-hosted Bitwarden server — passwords, TOTP, SSH keys, passkeys. Rust, tiny.",
           long_description=(
               "Vaultwarden (formerly Bitwarden_RS) is an unofficial lightweight self-hosted Bitwarden server "
               "written in Rust. 100% API-compatible with official Bitwarden clients (mobile, desktop, browser "
               "extensions) — passwords, TOTP, SSH keys, passkeys, and organizations."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[80, 3012], port_notes={"80/tcp": "Web UI + API", "3012/tcp": "WebSocket notifications"},
           image="vaultwarden/server:latest",
           volumes={f"{ROOT}/vaultwarden/data": "/data"},
           env={"DOMAIN": "https://your.domain"},
           homepage="https://github.com/dani-garcia/vaultwarden", license="AGPLv3",
           notes="MUST be behind HTTPS for browser extension + passkey support. Pair with a reverse proxy.",
           tags=["popular", "lightweight", "security"]),

    # ============================ AD BLOCKING / DNS =====================
    _entry("pihole", "Pi-hole", "DNS / ad blocker", icon="SHIELD",
           description="Network-wide ad blocking via DNS. Block ads for every device on your network at once.",
           long_description=(
               "Pi-hole is a network-wide ad blocker. Acting as your DNS server, it blocks ads and trackers for "
               "every device on your network — phones, smart TVs, IoT — at the DNS level, with no per-device "
               "setup. Beautiful dashboard with per-client stats."),
           ram_mb=256, disk_mb=500, cpu_cores=0.25,
           ports=[53, 80], port_notes={"53/tcp+udp": "DNS", "80/tcp": "Web UI"},
           image="pihole/pihole:latest",
           volumes={f"{ROOT}/pihole/etc-pihole": "/etc/pihole", f"{ROOT}/pihole/etc-dnsmasq": "/etc/dnsmasq.d"},
           env={"TZ": "Etc/UTC", "WEBPASSWORD": "changeme"},
           homepage="https://pi-hole.net", license="EUPL",
           notes="Set your router's DNS to this server's IP. Set WEBPASSWORD before first start.",
           tags=["popular", "lightweight", "network"]),

    _entry("adguardhome", "AdGuard Home", "DNS / ad blocker", icon="SECURITY",
           description="Network-wide ad & tracker blocking with DNS. Family-friendly, parental controls, DoH/DoT.",
           long_description=(
               "AdGuard Home is a network-wide ad and tracker blocker via DNS. Like Pi-hole but with built-in DNS-"
               "over-HTTPS/TLS, parental controls, and per-client profiles. Block ads for every device on your "
               "network at the DNS level."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[53, 80, 443, 3000],
           port_notes={"53/tcp+udp": "DNS", "80/tcp": "HTTP setup", "443/tcp": "HTTPS admin", "3000/tcp": "Initial setup"},
           image="adguard/adguardhome:latest",
           volumes={f"{ROOT}/adguard/work": "/opt/adguardhome/work", f"{ROOT}/adguard/conf": "/opt/adguardhome/conf"},
           env={},
           homepage="https://adguard.com/en/adguard-home/overview.html", license="GPLv3",
           notes="Open 53/udp. Set your router's DNS to this server.",
           tags=["lightweight", "network"]),

    _entry("technitium-dns", "Technitium DNS", "DNS server", icon="DNS",
           description="Self-hosted authoritative + recursive DNS server. Web UI, DNS-over-HTTPS/TLS/QUIC, ad blocking.",
           long_description=(
               "Technitium DNS is a self-hosted authoritative and recursive DNS server with a slick web UI. "
               "Supports DNS-over-HTTPS, DNS-over-TLS, DNS-over-QUIC, and built-in ad blocking. Run your own "
               "recursive resolver to escape ISP DNS and ad networks."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[53, 5380, 443], port_notes={"53/tcp+udp": "DNS", "5380/tcp": "Web UI", "443/tcp": "DoH/DoT"},
           image="technitium/dnsserver:latest",
           volumes={f"{ROOT}/technitium/config": "/etc/dns"},
           env={},
           homepage="https://technitium.com/dnsserver/", license="GPLv3",
           notes="Configure DNS-over-HTTPS/TLS in the web UI for encrypted client queries.",
           tags=["dns"]),

    # ============================ AUTOMATION / WORKFLOW ==================
    _entry("n8n", "n8n", "Automation", icon="WORKSPACES",
           description="Self-hosted Zapier — node-based workflows connecting 400+ apps. Free for self-hosting.",
           long_description=(
               "n8n is a self-hosted workflow automation tool — node-based visual workflows connecting 400+ apps "
               "(Slack, Gmail, GitHub, Notion, ...). The self-hostable Zapier/Make alternative. Free for self-"
               "hosting; supports custom code nodes for full flexibility."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[5678], port_notes={"5678/tcp": "Web UI + API"},
           image="n8nio/n8n:latest",
           volumes={f"{ROOT}/n8n/data": "/home/node/.n8n"},
           env={"N8N_HOST": "your.domain", "N8N_PROTOCOL": "https"},
           homepage="https://n8n.io", license="Sustainable Use License",
           notes="Set N8N_HOST to your real domain. Pair with Postgres for production workflows.",
           tags=["popular", "automation"]),

    _entry("node-red", "Node-RED", "Automation", icon="DEVICE_HUB",
           description="Flow-based programming for IoT and home automation. Wire hardware, APIs, and services.",
           long_description=(
               "Node-RED is a flow-based programming tool for wiring together hardware devices, APIs, and online "
               "services. Popular with the home automation and IoT communities — wire MQTT, Home Assistant, "
               "Telegram, and sensors into rules visually."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[1880], port_notes={"1880/tcp": "Web UI"},
           image="nodered/node-red:latest",
           volumes={f"{ROOT}/nodered/data": "/data"},
           env={},
           homepage="https://nodered.org", license="Apache 2.0",
           notes="Pairs naturally with Home Assistant and an MQTT broker.",
           tags=["automation", "iot"]),

    _entry("activepieces", "Activepieces", "Automation", icon="ROUTER",
           description="Open-source no-code automation alternative to Zapier. Friendlier UI than n8n.",
           long_description=(
               "Activepieces is an open-source no-code business automation tool. Drag-drop triggers and actions "
               "across 150+ apps. The most user-friendly Zapier alternative, with a clean modern UI."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="activepieces/activepieces:latest",
           volumes={f"{ROOT}/activepieces/data": "/data"},
           env={"AP_FRONTEND_URL": "http://YOUR-SERVER:8080"},
           homepage="https://www.activepieces.com", license="MIT",
           notes="Needs Postgres sidecar. Set AP_FRONTEND_URL to your real domain.",
           tags=["automation"]),

    # ============================ MONITORING / UPTIME ====================
    _entry("uptime-kuma", "Uptime Kuma", "Monitoring", icon="FAVORITE",
           description="Self-hosted uptime monitor — ping HTTP/TCP/DNS/ping, get alerts via 90+ channels.",
           long_description=(
               "Uptime Kuma is a self-hosted uptime monitor. Track HTTP(s), TCP, DNS, ping, and container health; "
               "alert via 90+ channels (Telegram, Discord, Slack, email, ...). Beautiful status pages. The most "
               "popular self-hosted alternative to Uptime Robot."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[3001], port_notes={"3001/tcp": "Web UI"},
           image="louislam/uptime-kuma:latest",
           volumes={f"{ROOT}/uptime-kuma/data": "/app/data"},
           env={},
           homepage="https://github.com/louislam/uptime-kuma", license="MIT",
           notes="Add monitors after first start. Set up notification channels in Settings.",
           tags=["popular", "lightweight", "monitoring"]),

    _entry("glances", "Glances", "Monitoring", icon="MONITOR_HEART",
           description="Cross-platform system monitor — CPU, RAM, disk, network, processes, docker in one web UI.",
           long_description=(
               "Glances is a cross-platform system monitoring tool with a clean web UI and a terminal mode. "
               "Shows CPU, RAM, disk, network, processes, Docker containers, and sensors in real time. Export "
               "metrics to InfluxDB, Prometheus, or CSV."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[61208], port_notes={"61208/tcp": "Web UI"},
           image="nicolargo/glances:latest",
           volumes={"/var/run/docker.sock": "/var/run/docker.sock:ro"},
           env={},
           extra="--restart unless-stopped -e GLANCES_OPT=-w",
           homepage="https://nicolargo.github.io/glances/", license="LGPLv3",
           notes="Mounts the Docker socket (read-only) to monitor containers.",
           tags=["lightweight", "monitoring"]),

    _entry("changedetection", "Changedetection.io", "Monitoring", icon="CHANGE_CIRCLE",
           description="Self-hosted website change monitor — get alerts when a webpage changes.",
           long_description=(
               "Changedetection.io is a self-hosted tool that watches a webpage and alerts you when it changes. "
               "Stock drops, price changes, government pages, docs — anything. Supports visual selectors, JSON "
               "diffing, and 70+ notification channels."),
           ram_mb=256, disk_mb=1000, cpu_cores=0.25,
           ports=[5000], port_notes={"5000/tcp": "Web UI"},
           image="ghcr.io/dgtlmoon/changedetection.io:latest",
           volumes={f"{ROOT}/changedetection/data": "/data"},
           env={},
           homepage="https://changedetection.io", license="Apache 2.0",
           notes="Pair with a Playwright/Chrome sidecar for JavaScript-rendered pages.",
           tags=["monitoring"]),

    # ============================ ANALYTICS ==============================
    _entry("plausible", "Plausible", "Analytics", icon="INSIGHTS",
           description="Privacy-friendly Google Analytics alternative. No cookies, GDPR-by-default, lightweight.",
           long_description=(
               "Plausible is a privacy-friendly, GDPR-compliant web analytics tool. No cookies, no personal data, "
               "no consent banner needed. Lightweight script (~1KB). The most popular self-hosted Google Analytics "
               "alternative."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[8000], port_notes={"8000/tcp": "Web UI"},
           image="ghcr.io/plausible/community-edition:latest",
           volumes={f"{ROOT}/plausible/data": "/var/lib/plausible"},
           env={"BASE_URL": "http://YOUR-SERVER:8000", "SECRET_KEY_BASE": "changeme-long"},
           homepage="https://plausible.io", license="AGPLv3",
           notes="Needs Postgres + ClickHouse sidecars. Use the official docker-compose for the full stack.",
           tags=["analytics", "privacy"]),

    _entry("umami", "Umami", "Analytics", icon="QUERY_STATS",
           description="Simple, fast, privacy-focused web analytics. Realtime, no cookies, single script.",
           long_description=(
               "Umami is a simple, fast, privacy-focused web analytics tool. Simple dashboard, realtime data, "
               "no cookies, GDPR-friendly. A lighter alternative to Plausible/Matomo."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="ghcr.io/umami-software/umami:postgresql-latest",
           volumes={f"{ROOT}/umami/data": "/data"},
           env={"DATABASE_URL": "postgres://umami@umami-db/umami"},
           homepage="https://umami.is", license="MIT",
           notes="Needs Postgres sidecar. Add sites in the admin panel; embed the script tag.",
           tags=["analytics"]),

    _entry("matomo", "Matomo", "Analytics", icon="ANALYTICS",
           description="Full-featured Google Analytics alternative. On-prem, privacy-respecting, full data ownership.",
           long_description=(
               "Matomo is a full-featured on-premises web analytics platform. The most feature-complete self-"
               "hosted alternative to Google Analytics — heatmaps, session recordings, A/B testing, SEO web "
               "Vitals. Full data ownership (GDPR-friendly by default)."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="matomo:latest",
           volumes={f"{ROOT}/matomo/config": "/var/www/html/config", f"{ROOT}/matomo/data": "/var/www/html"},
           env={},
           homepage="https://matomo.org", license="GPLv3",
           notes="Pair with MariaDB sidecar. Pair with a reverse proxy for HTTPS.",
           tags=["analytics"]),

    # ============================ CHAT / MESSAGING ======================
    _entry("mattermost", "Mattermost", "Chat", icon="FORUM",
           description="Self-hosted Slack alternative — channels, DMs, threads, integrations. Open-source team chat.",
           long_description=(
               "Mattermost is a self-hosted team chat platform — the open-source Slack alternative. Channels, "
               "DMs, threads, calls, file sharing, webhooks, and a huge integration catalog. Designed for "
               "engineering teams; ideal when you can't or won't use Slack."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[8065], port_notes={"8065/tcp": "Web UI + API"},
           image="mattermost/mattermost-enterprise-edition:latest",
           volumes={f"{ROOT}/mattermost/config": "/mattermost/config", f"{ROOT}/mattermost/data": "/mattermost/data"},
           env={"MM_SERVICESETTINGS_SITEURL": "http://YOUR-SERVER:8065"},
           homepage="https://mattermost.com", license="MIT / Enterprise",
           notes="Pair with Postgres + MySQL sidecars. Use the official docker-compose for the full stack.",
           tags=["chat"]),

    _entry("rocketchat", "Rocket.Chat", "Chat", icon="CHAT",
           description="Self-hosted team chat with omnichannel — livechat, video calls, federation.",
           long_description=(
               "Rocket.Chat is a self-hosted team communication platform. Channels, DMs, threads, video calls, "
               "livechat, federation, and omnichannel support. The most feature-rich open-source Slack "
               "alternative."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI + API"},
           image="rocketchat/rocket.chat:latest",
           volumes={f"{ROOT}/rocketchat/uploads": "/app/uploads"},
           env={"MONGO_URL": "mongodb://rocketchat-db:27017/rocketchat"},
           homepage="https://rocket.chat", license="MIT",
           notes="Needs MongoDB sidecar. Use the official docker-compose for the full stack.",
           tags=["chat"]),

    _entry("matrix-synapse", "Matrix Synapse", "Chat / federation", icon="SCATTER_PLOT",
           description="Self-hosted Matrix homeserver — decentralized encrypted chat. Bridges to Slack/Telegram/IRC.",
           long_description=(
               "Matrix Synapse is the reference homeserver for Matrix, the open standard for decentralized, "
               "end-to-end encrypted chat. Bridges to Slack, Telegram, IRC, WhatsApp, Discord. The federated "
               "alternative to Slack/Discord that you fully own."),
           ram_mb=512, disk_mb=5000, cpu_cores=1.0,
           ports=[8008, 8448], port_notes={"8008/tcp": "Web client", "8448/tcp": "Federation"},
           image="matrixdotorg/synapse:latest",
           volumes={f"{ROOT}/matrix/data": "/data"},
           env={"SYNAPSE_SERVER_NAME": "your.domain", "SYNAPSE_REPORT_STATS": "no"},
           homepage="https://matrix.org", license="AGPLv3",
           notes="Run `generate` first to create the config. MUST be behind HTTPS + a real domain for federation.",
           tags=["chat", "federation", "e2e"]),

    _entry("zulip", "Zulip", "Chat", icon="FORUM",
           description="Self-hosted team chat organized by topics. Threaded Slack for distributed teams.",
           long_description=(
               "Zulip is a self-hosted team chat platform organized by topics — every message lives in a stream "
               "+ topic, so threaded conversations stay readable for hundreds of participants. Theorized to be "
               "better than Slack for distributed teams."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI + API"},
           image="zulip/docker-zulip:latest",
           volumes={f"{ROOT}/zulip/data": "/data"},
           env={"ZULIP_DOMAIN": "your.domain"},
           homepage="https://zulip.com", license="Apache 2.0",
           notes="Use the official docker-compose (Postgres, Redis, RabbitMQ sidecars).",
           tags=["chat"]),

    # ============================ CODE / GIT =============================
    _entry("gitea", "Gitea", "Code / git", icon="CODE",
           description="Lightweight self-hosted Git server — repos, issues, PRs, Actions, packages. GitHub-lite.",
           long_description=(
               "Gitea is a lightweight self-hosted Git server — repos, issues, pull requests, Actions CI, package "
               "registry, wiki. The most popular self-hosted GitHub alternative. Single Go binary, runs on a $5 "
               "VPS. Pairs perfectly with a static site deployer for auto-build-and-deploy."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[3000, 22], port_notes={"3000/tcp": "Web UI + API", "22/tcp": "SSH git push (use 2222 if 22 is taken)"},
           image="gitea/gitea:latest",
           volumes={f"{ROOT}/gitea/data": "/data"},
           env={"USER_UID": "1000", "USER_GID": "1000"},
           homepage="https://gitea.io", license="MIT",
           notes="Map SSH to a non-22 port if your server uses 22 for system SSH. SQLite is fine for small teams.",
           tags=["popular", "lightweight", "git"]),

    _entry("forgejo", "Forgejo", "Code / git", icon="CODE",
           description="Community-owned Gitea fork — repos, Actions CI, packages. Soft-fork of Gitea with co-op governance.",
           long_description=(
               "Forgejo is a self-hosted, community-governed soft fork of Gitea. Repos, issues, PRs, Actions CI, "
               "package registry — same UX as Gitea, but under a non-profit. The recommended choice if you care "
               "about long-term community governance."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[3000, 22], port_notes={"3000/tcp": "Web UI + API", "22/tcp": "SSH git push"},
           image="codeberg.org/forgejo/forgejo:latest",
           volumes={f"{ROOT}/forgejo/data": "/data"},
           env={"USER_UID": "1000", "USER_GID": "1000"},
           homepage="https://forgejo.org", license="MIT",
           notes="Drop-in replacement for Gitea — migrations are documented.",
           tags=["lightweight", "git"]),

    _entry("woodpecker-ci", "Woodpecker CI", "CI / CD", icon="CONSTRUCTION",
           description="Self-hosted CI/CD — GitHub/Gitea/Forgejo-native, YAML pipelines, no vendor lock-in.",
           long_description=(
               "Woodpecker is a self-hosted CI/CD engine — a community fork of Drone. YAML pipelines run in "
               "Docker containers, source control integration with Gitea/Forgejo/GitHub/GitLab. Lightweight and "
               "free for unlimited pipelines."),
           ram_mb=256, disk_mb=1000, cpu_cores=1.0,
           ports=[8000, 9000], port_notes={"8000/tcp": "Web UI", "9000/tcp": "Agent gRPC"},
           image="woodpeckerci/woodpecker-server:latest",
           volumes={f"{ROOT}/woodpecker/data": "/var/lib/woodpecker"},
           env={"WOODPECKER_OPEN": "true", "WOODPECKER_HOST": "http://YOUR-SERVER:8000"},
           homepage="https://woodpecker-ci.org", license="Apache 2.0",
           notes="Pair with a Gitea/Forgejo OAuth app. Add agent containers for parallel pipelines.",
           tags=["ci", "git"]),

    # ============================ PROJECT MANAGEMENT ====================
    _entry("plane", "Plane", "Project management", icon="VIEW_KANBAN",
           description="Open-source Linear/Jira alternative — issues, sprints, cycles, roadmaps. Beautiful UI.",
           long_description=(
               "Plane is an open-source project management platform — the self-hosted alternative to Linear and "
               "Jira. Issues, sprints, cycles, roadmaps, modules, pages. Beautiful, fast, modern UI. The "
               "strongest open-source Linear alternative today."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="makeplane/plane-frontend:latest",
           volumes={f"{ROOT}/plane/data": "/data"},
           env={},
           homepage="https://plane.so", license="AGPLv3",
           notes="Use the official docker-compose (Postgres, Redis, MinIO, RabbitMQ sidecars).",
           tags=["project-mgmt"]),

    _entry("vikunja", "Vikunja", "Project management", icon="TASK_ALT",
           description="Self-hosted to-do + Kanban app — GTD-style lists, projects, teams. Tiny footprint.",
           long_description=(
               "Vikunja is a self-hosted to-do application — lists, projects, Kanban boards, teams, filters, "
               "reminders. The lightweight self-hosted alternative to Todoist + Trello in one app."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[3456], port_notes={"3456/tcp": "Web UI + API"},
           image="vikunja/vikunja:latest",
           volumes={f"{ROOT}/vikunja/files": "/app/vikunja/files"},
           env={},
           homepage="https://vikunja.io", license="AGPLv3",
           notes="SQLite by default. Pair with Postgres or MySQL for production.",
           tags=["lightweight", "project-mgmt"]),

    _entry("wekan", "Wekan", "Project management", icon="VIEW_KANBAN",
           description="Self-hosted Trello alternative — Kanban boards, lists, cards. Open-source, mature.",
           long_description=(
               "Wekan is a self-hosted Kanban board — the open-source Trello alternative. Boards, lists, cards, "
               "labels, checklists, comments, swimlanes. Mature and stable; widely used by self-hosters."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="quay.io/wekan/wekan:latest",
           volumes={f"{ROOT}/wekan/data": "/data"},
           env={"MONGO_URL": "mongodb://wekan-db:27017/wekan"},
           homepage="https://wekan.github.io", license="MIT",
           notes="Needs MongoDB sidecar. Use the official docker-compose.",
           tags=["project-mgmt"]),

    _entry("planka", "Planka", "Project management", icon="VIEW_KANBAN",
           description="Lightweight Kanban board — Trello-style, real-time, no bloat.",
           long_description=(
               "Planka is a lightweight real-time Kanban board — Trello-style but minimal and fast. Boards, "
               "lists, cards, labels, comments. Open-source, no tracking, no bloat."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[1337], port_notes={"1337/tcp": "Web UI"},
           image="ghcr.io/plankanban/planka:latest",
           volumes={f"{ROOT}/planka/user-avatars": "/app/public/user-avatars", f"{ROOT}/planka/project-background-images": "/app/public/project-background-images"},
           env={"DATABASE_URL": "postgres://planka@planka-db/planka", "SECRET_KEY": "changeme"},
           homepage="https://planka.app", license="AGPLv3",
           notes="Needs Postgres sidecar. Set SECRET_KEY before first start.",
           tags=["lightweight", "project-mgmt"]),

    # ============================ CRM / ERP =============================
    _entry("odoo", "Odoo (Community)", "CRM / ERP", icon="BUSINESS_CENTER",
           description="All-in-one open-source business apps — CRM, invoicing, inventory, accounting, HR, website.",
           long_description=(
               "Odoo Community is a full open-source ERP/CRM — CRM, sales, invoicing, inventory, manufacturing, "
               "accounting, HR, e-commerce, and a website builder in one app. The most feature-complete self-"
               "hosted business suite."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[8069], port_notes={"8069/tcp": "Web UI", "8072/tcp": "Long-polling"},
           image="odoo:latest",
           volumes={f"{ROOT}/odoo/config": "/etc/odoo", f"{ROOT}/odoo/data": "/var/lib/odoo", "/addons": "/mnt/extra-addons"},
           env={"HOST": "odoo-db"},
           homepage="https://www.odoo.com", license="LGPLv3",
           notes="Needs Postgres sidecar. Install apps from the in-app store after first start.",
           tags=["erp", "crm"]),

    _entry("erpnext", "ERPNext", "CRM / ERP", icon="STORE",
           description="100% open-source ERP — accounting, HR, manufacturing, CRM. Built on the Frappe framework.",
           long_description=(
               "ERPNext is a 100% open-source ERP — accounting, HR, payroll, manufacturing, CRM, projects, "
               "helpdesk. Built on the Frappe framework (Python + JS). The leading fully-open-source alternative "
               "to SAP/Odoo Enterprise."),
           ram_mb=2048, disk_mb=5000, cpu_cores=2.0,
           ports=[8000], port_notes={"8000/tcp": "Web UI"},
           image="frappe/erpnext:latest",
           volumes={f"{ROOT}/erpnext/sites": "/home/frappe/frappe-bench/sites"},
           env={},
           homepage="https://erpnext.com", license="GPLv3",
           notes="Use the official docker-compose (MariaDB + Redis sidecars). 4GB RAM recommended.",
           tags=["erp", "heavy"]),

    _entry("mautic", "Mautic", "Marketing automation", icon="CAMPAIGN",
           description="Open-source marketing automation — email campaigns, lead scoring, landing pages.",
           long_description=(
               "Mautic is an open-source marketing automation platform — email campaigns, lead scoring, "
               "segmentation, landing pages, forms. The self-hosted alternative to HubSpot and Marketo."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="mautic/mautic:latest",
           volumes={f"{ROOT}/mautic/config": "/var/www/html/config", f"{ROOT}/mautic/media": "/var/www/html/media"},
           env={"MAUTIC_DB_HOST": "mautic-db"},
           homepage="https://www.mautic.org", license="GPLv3",
           notes="Needs MariaDB/MySQL sidecar. Configure SMTP in Settings before campaigns.",
           tags=["crm", "marketing"]),

    # ============================ OFFICE / COLLABORATION ================
    _entry("collabora", "Collabora (CODE)", "Office", icon="EDIT_DOCUMENT",
           description="Self-hosted online office — edit Word/Excel/PowerPoint in a browser. LibreOffice backend.",
           long_description=(
               "Collabora Online Development Edition (CODE) is a self-hosted online office suite. Edit Word, "
               "Excel, and PowerPoint documents in a browser with real-time co-authoring. The LibreOffice-backed "
               "alternative to Google Docs. Pairs with Nextcloud for full office integration."),
           ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
           ports=[9980], port_notes={"9980/tcp": "Web UI + WOPI"},
           image="collabora/code:latest",
           volumes={f"{ROOT}/collabora/config": "/etc/loolwsd"},
           env={"aliasgroup1": "https://YOUR-NEXTCLOUD:443"},
           homepage="https://www.collaboraoffice.com/code/", license="MPL-2.0",
           notes="Configure the aliasgroup to your Nextcloud's domain. Pair with Nextcloud's Collabora app.",
           tags=["office"]),

    _entry("onlyoffice", "OnlyOffice (Doc Server)", "Office", icon="EDIT_DOCUMENT",
           description="Self-hosted online office — edit Word/Excel/PowerPoint in browser. Tighter UI than Collabora.",
           long_description=(
               "OnlyOffice Document Server is a self-hosted online office suite — Word, Excel, PowerPoint editing "
               "in the browser with real-time co-authoring. Pairs with Nextcloud, ownCloud, or any WOPI host."),
           ram_mb=2048, disk_mb=2000, cpu_cores=1.0,
           ports=[80, 443], port_notes={"80/tcp": "Web UI + WOPI", "443/tcp": "HTTPS"},
           image="onlyoffice/documentserver:latest",
           volumes={f"{ROOT}/onlyoffice/logs": "/var/log/onlyoffice", f"{ROOT}/onlyoffice/data": "/var/www/onlyoffice/Data"},
           env={},
           homepage="https://www.onlyoffice.com", license="AGPLv3",
           notes="Pair with Nextcloud's OnlyOffice app. 4GB RAM recommended for production.",
           tags=["office"]),

    _entry("etherpad", "Etherpad", "Office", icon="EDIT_NOTE",
           description="Real-time collaborative text pad. Lightweight, no signup, share a URL.",
           long_description=(
               "Etherpad is a highly customizable real-time collaborative text editor. Share a URL, edit "
               "together in real time — no signup, no friction. Great for meeting notes, brainstorming, and "
               "collaborative writing."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[9001], port_notes={"9001/tcp": "Web UI"},
           image="etherpad/etherpad:latest",
           volumes={f"{ROOT}/etherpad/data": "/opt/etherpad-lite/var"},
           env={},
           homepage="https://etherpad.org", license="Apache 2.0",
           notes="SQLite by default. Pair with a database for production.",
           tags=["lightweight", "office"]),

    # ============================ DRAWING / WHITEBOARD ==================
    _entry("excalidraw", "Excalidraw", "Drawing", icon="DRAW",
           description="Hand-drawn-style whiteboard — sketch diagrams, flowcharts, mind maps collaboratively.",
           long_description=(
               "Excalidraw is a virtual whiteboard with a hand-drawn aesthetic — sketch diagrams, flowcharts, "
               "mind maps, and wireframes collaboratively in real time. The most popular open-source whiteboard."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="excalidraw/excalidraw:latest",
           volumes={f"{ROOT}/excalidraw/data": "/data"},
           env={},
           homepage="https://excalidraw.com", license="MIT",
           notes="Pair with the room server for shared links.",
           tags=["lightweight", "drawing"]),

    _entry("drawio", "draw.io (diagrams.net)", "Drawing", icon="SCHEMA",
           description="Open-source diagramming — flowcharts, UML, network diagrams, BPMN. Visio alternative.",
           long_description=(
               "draw.io (diagrams.net) is a free, open-source diagramming app — flowcharts, UML, network diagrams, "
               "BPMN, AWS/Azure/GCP architecture. The self-hosted alternative to Visio and Lucidchart."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="jgraph/drawio:latest",
           volumes={f"{ROOT}/drawio/data": "/data"},
           env={},
           homepage="https://www.drawio.com", license="Apache 2.0",
           notes="Diagrams save locally. Pair with a git repo or Nextcloud for cloud sync.",
           tags=["lightweight", "drawing"]),

    # ============================ DASHBOARD =============================
    _entry("dashy", "Dashy", "Dashboard", icon="DASHBOARD",
           description="Customizable self-hosted dashboard — bookmarks, widgets, status checks, multiple pages.",
           long_description=(
               "Dashy is a customizable self-hosted dashboard for your self-hosted apps. Bookmark grid, widgets "
               "(CPU/RAM, weather, RSS), status checks, and multiple pages. Config via YAML; the landing page "
               "for your homelab."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[4000], port_notes={"4000/tcp": "Web UI"},
           image="lissy93/dashy:latest",
           volumes={f"{ROOT}/dashy/conf.yml": "/app/public/conf.yml"},
           env={},
           homepage="https://dashy.to", license="MIT",
           notes="Edit conf.yml to define your tiles and widgets. Re-starts the build on config change.",
           tags=["lightweight", "dashboard"]),

    _entry("homarr", "Homarr", "Dashboard", icon="DASHBOARD_CUSTOMIZE",
           description="Modern dashboard for your self-hosted apps — drag-drop tiles, app statuses, integrations.",
           long_description=(
               "Homarr is a modern, drag-and-drop dashboard for self-hosted apps. Tiles with live status, "
               "integrations with Sonarr/Radarr/Prowlarr/qBittorrent, search bar, and a clean modern UI."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[7575], port_notes={"7575/tcp": "Web UI"},
           image="ghcr.io/homarr-labs/homarr:latest",
           volumes={f"{ROOT}/homarr/config": "/app/data/config", f"{ROOT}/homarr/data": "/data"},
           env={},
           homepage="https://homarr.dev", license="GPLv3",
           notes="Drag-drop your tiles in the web UI; integrates with media apps out of the box.",
           tags=["dashboard"]),

    # ============================ DATABASE / LOW-CODE ===================
    _entry("adminer", "Adminer", "Database tool", icon="STORAGE",
           description="Single-file database GUI — MySQL, Postgres, SQLite, MongoDB. Tiny and fast.",
           long_description=(
               "Adminer is a single-PHP-file database management GUI — MySQL, MariaDB, PostgreSQL, SQLite, MS SQL, "
               "MongoDB, Oracle, Elasticsearch. Tiny, fast, and more usable than phpMyAdmin."),
           ram_mb=128, disk_mb=100, cpu_cores=0.25,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="adminer:latest",
           volumes={f"{ROOT}/adminer/data": "/data"},
           env={},
           homepage="https://www.adminer.org", license="Apache 2.0 / GPLv2",
           notes="Point at any DB engine's host:port. Use a strong DB password.",
           tags=["lightweight", "database"]),

    _entry("metabase", "Metabase", "Analytics / BI", icon="INSIGHTS",
           description="Self-hosted business intelligence — SQL + no-code dashboards over your databases.",
           long_description=(
               "Metabase is an open-source business intelligence tool — build dashboards and ask questions of "
               "your databases with no-code or SQL. The most popular self-hosted BI alternative to Looker and "
               "Tableau."),
           ram_mb=1024, disk_mb=2000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="metabase/metabase:latest",
           volumes={f"{ROOT}/metabase/data": "/metabase.db"},
           env={},
           homepage="https://www.metabase.com", license="AGPLv3",
           notes="SQLite metadata DB by default; pair with Postgres for production metadata.",
           tags=["analytics", "database"]),

    _entry("nocodb", "NocoDB", "Low-code", icon="TABLE_VIEW",
           description="Self-hosted Airtable alternative — turns any database into a smart spreadsheet.",
           long_description=(
               "NocoDB is an open-source no-code platform that turns any relational database (Postgres, MySQL, "
               "SQLite) into a smart, Airtable-style spreadsheet UI. Build apps, forms, and APIs on top of your "
               "data without writing code."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="nocodb/nocodb:latest",
           volumes={f"{ROOT}/nocodb/data": "/usr/app/data"},
           env={"DATABASE_URL": "postgres://nocodb@nocodb-db/nocodb"},
           homepage="https://nocodb.com", license="AGPLv3",
           notes="Needs Postgres sidecar. Use any existing Postgres as the underlying data store.",
           tags=["low-code", "database"]),

    _entry("appsmith", "Appsmith", "Low-code", icon="WEBHOOK",
           description="Self-hosted low-code internal-app builder — drag-drop UI over your DB and APIs.",
           long_description=(
               "Appsmith is an open-source low-code platform for building internal tools — drag-drop UI components "
               "and wire them to databases, REST/GraphQL APIs. The self-hosted Retool alternative."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="appsmith/appsmith-ee:latest",
           volumes={f"{ROOT}/appsmith/stacks": "/appsmith-stacks"},
           env={},
           homepage="https://www.appsmith.com", license="Apache 2.0",
           notes="Use the official docker-compose (MongoDB + Redis sidecars).",
           tags=["low-code"]),

    # ============================ OBJECT STORAGE ========================
    _entry("minio", "MinIO", "Object storage", icon="CLOUD_UPLOAD",
           description="Self-hosted S3-compatible object storage — bucket store for backups, media, app data.",
           long_description=(
               "MinIO is a self-hosted, S3-compatible object storage server. Bucket store for backups, media, app "
               "data, and ML datasets. Drop-in for any S3 client (aws-cli, rclone, restic, s3fs). High-"
               "performance; runs on a single node or in distributed mode."),
           ram_mb=256, disk_mb=5000, cpu_cores=0.5,
           ports=[9000, 9001], port_notes={"9000/tcp": "S3 API", "9001/tcp": "Web console"},
           image="minio/minio:latest",
           volumes={f"{ROOT}/minio/data": "/data"},
           env={"MINIO_ROOT_USER": "admin", "MINIO_ROOT_PASSWORD": "changeme-long"},
           extra="--restart unless-stopped server /data --console-address ':9001'",
           homepage="https://min.io", license="AGPLv3",
           notes="Set MINIO_ROOT_USER and MINIO_ROOT_PASSWORD before first start. Mount a big disk at /data.",
           tags=["storage", "s3"]),

    # ============================ NOTIFICATIONS =========================
    _entry("ntfy", "ntfy", "Notifications", icon="NOTIFICATIONS",
           description="Self-hosted pub-sub for push notifications — send alerts to phones from any script.",
           long_description=(
               "ntfy is a simple HTTP-based pub-sub notification service. Send a curl POST, get a push "
               "notification on your phone. Use it for script completion alerts, CI failures, doorbells, "
               "anything. The self-hosted alternative to Pushover / ntfy.sh."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[80], port_notes={"80/tcp": "Web UI + publish/subscribe API"},
           image="binwiederhier/ntfy:latest",
           volumes={f"{ROOT}/ntfy/data": "/var/lib/ntfy", f"{ROOT}/ntfy/cache": "/var/cache/ntfy"},
           env={"NTFY_BASE_URL": "http://YOUR-SERVER"},
           homepage="https://ntfy.sh", license="Apache 2.0 / GPLv2",
           notes="Install the ntfy Android/iOS app and subscribe to a topic. Pair with Uptime Kuma.",
           tags=["lightweight", "notifications"]),

    _entry("gotify", "Gotify", "Notifications", icon="SMS",
           description="Self-hosted push notification server — send messages to Android/web clients via API.",
           long_description=(
               "Gotify is a self-hosted push-notification server. Send messages via a simple REST API, receive "
               "them in the official Android client or web UI. Lightweight, no external dependencies."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[80], port_notes={"80/tcp": "Web UI + API"},
           image="gotify/server:latest",
           volumes={f"{ROOT}/gotify/data": "/app/data"},
           env={},
           homepage="https://gotify.net", license="MIT",
           notes="Install the Gotify Android app. Create an app + token in the web UI.",
           tags=["lightweight", "notifications"]),

    # ============================ BOOKS / COMICS ========================
    _entry("calibre-web", "Calibre-Web", "Books", icon="BOOK",
           description="Self-hosted ebook library — browse, read, download your Calibre library via web UI.",
           long_description=(
               "Calibre-Web is a web app for browsing and reading an existing Calibre ebook library. Browse "
               "covers, read in-browser (EPUB, PDF, CBZ), download to your device, OPDS support for mobile "
               "readers. The self-hosted alternative to Kindle + Goodreads."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[8083], port_notes={"8083/tcp": "Web UI + OPDS"},
           image="lscr.io/linuxserver/calibre-web:latest",
           volumes={f"{ROOT}/calibre-web/config": "/config", f"{ROOT}/calibre-web/books": "/books"},
           env={},
           homepage="https://github.com/janeczku/calibre-web", license="GPLv3",
           notes="Point /books at your existing Calibre library (metadata.db).",
           tags=["books"]),

    _entry("komga", "Komga", "Comics", icon="BOOK",
           description="Self-hosted comic/manga library — browse, read, organize CBZ/CBR/EPUB collections.",
           long_description=(
               "Komga is a self-hosted media server for comics, manga, magazines, and ebooks. Browse and read "
               "CBZ/CBR/EPUB in the browser, organize into collections and read lists, OPDS support. The "
               "self-hosted alternative to Comixology."),
           ram_mb=256, disk_mb=2000, cpu_cores=0.5,
           ports=[25600], port_notes={"25600/tcp": "Web UI + OPDS"},
           image="gotson/komga:latest",
           volumes={f"{ROOT}/komga/config": "/config", f"{ROOT}/komga/books": "/books"},
           env={},
           homepage="https://komga.org", license="MIT",
           notes="Point /books at your comic library. Pair with Komga Android/iOS clients.",
           tags=["books", "comics"]),

    # ============================ AI / LLM ==============================
    _entry("ollama", "Ollama", "AI / LLM", icon="SMART_TOY",
           description="Self-hosted LLM server — run Llama, Qwen, Mistral, Gemma locally with one command.",
           long_description=(
               "Ollama is a self-hosted LLM runtime — run open-source models (Llama 3, Qwen, Mistral, Gemma, "
               "Phi, DeepSeek) locally with a single command. Exposes a clean OpenAI-compatible HTTP API. Pair "
               "with Open-WebUI for a ChatGPT-style UI."),
           ram_mb=4096, disk_mb=20000, cpu_cores=2.0,
           ports=[11434], port_notes={"11434/tcp": "HTTP API"},
           image="ollama/ollama:latest",
           volumes={f"{ROOT}/ollama/data": "/root/.ollama"},
           env={},
           homepage="https://ollama.com", license="MIT",
           notes="Pull a model with `docker exec ollama ollama pull llama3.1`. GPU passthrough with --gpus=all.",
           tags=["ai", "heavy"]),

    _entry("open-webui", "Open-WebUI", "AI / LLM", icon="SMART_TOY",
           description="ChatGPT-style web UI for Ollama + OpenAI. Multi-user, document RAG, model switching.",
           long_description=(
               "Open-WebUI is a ChatGPT-style web UI for local LLMs. Multi-user, model switching, document RAG "
               "(chat with your PDFs), tool calling, and OpenAI/Ollama backend support. The most popular self-"
               "hosted AI frontend."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="ghcr.io/open-webui/open-webui:main",
           volumes={f"{ROOT}/open-webui/data": "/app/backend/data"},
           env={"OLLAMA_BASE_URL": "http://ollama:11434"},
           homepage="https://open-webui.com", license="MIT",
           notes="Pair with the Ollama container. The first registered user becomes admin.",
           tags=["ai"]),

    _entry("stable-diffusion-webui", "Stable Diffusion WebUI (Forge)", "AI / image", icon="IMAGE",
           description="Self-hosted text-to-image generation — Stable Diffusion models, txt2img, img2img, inpainting.",
           long_description=(
               "Stable Diffusion WebUI (Forge) is a self-hosted text-to-image generation server. Run SDXL, SD1.5, "
               "and Flux models locally, with txt2img, img2img, inpainting, ControlNet, and extensions. The "
               "canonical self-hosted alternative to Midjourney + DALL·E."),
           ram_mb=8192, disk_mb=20000, cpu_cores=4.0,
           ports=[7860], port_notes={"7860/tcp": "Web UI + API"},
           image="ghcr.io/lllyasviel/stable-diffusion-webui-forge:latest",
           volumes={f"{ROOT}/sd-webui/models": "/models", f"{ROOT}/sd-webui/outputs": "/outputs"},
           env={},
           homepage="https://github.com/lllyasviel/stable-diffusion-webui-forge", license="AGPLv3",
           notes="GPU strongly recommended (--gpus=all). Download model checkpoints into /models/Stable-diffusion.",
           tags=["ai", "heavy", "image"]),

    # ============================ HOME AUTOMATION =======================
    _entry("homeassistant", "Home Assistant", "Home automation", icon="HOME",
           description="Open-source home automation platform — 2000+ integrations, automations, dashboards.",
           long_description=(
               "Home Assistant is a free, open-source home automation platform. Integrates with 2000+ devices "
               "and services (lights, thermostats, sensors, voice assistants, weather), with powerful automation "
               "and a customizable dashboard. The leading self-hosted smart-home hub."),
           ram_mb=1024, disk_mb=5000, cpu_cores=1.0,
           ports=[8123], port_notes={"8123/tcp": "Web UI + API"},
           image="homeassistant/home-assistant:stable",
           volumes={f"{ROOT}/homeassistant/config": "/config", "/etc/localtime": "/etc/localtime:ro"},
           env={},
           extra="--privileged --network host",
           homepage="https://www.home-assistant.io", license="Apache 2.0",
           notes="Network-mode host so it can discover local IoT devices. Pair with Node-RED for visual automations.",
           tags=["home-automation", "iot"]),

    # ============================ REVERSE PROXY (also via TAKVPS proxy tool) ==========
    _entry("caddy", "Caddy", "Web server / proxy", icon="ROUTE",
           description="Automatic HTTPS web server + reverse proxy. The simplest way to expose your apps over TLS.",
           long_description=(
               "Caddy is an open-source web server and reverse proxy with automatic HTTPS (Let's Encrypt). The "
               "simplest way to expose your self-hosted apps over TLS with valid certificates. A Caddyfile "
               "configures routing, TLS, and access logs in a few lines."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[80, 443], port_notes={"80/tcp": "HTTP (challenge + redirect)", "443/tcp": "HTTPS"},
           image="caddy:latest",
           volumes={f"{ROOT}/caddy/data": "/data", f"{ROOT}/caddy/config": "/config"},
           env={},
           homepage="https://caddyserver.com", license="Apache 2.0",
           notes="Mount your Caddyfile at /etc/caddy/Caddyfile. Required for other apps that need HTTPS.",
           tags=["lightweight", "proxy"]),

    # ============================ TICKETING / HELPDESK ===================
    _entry("zammad", "Zammad", "Helpdesk", icon="SUPPORT_AGENT",
           description="Open-source helpdesk / ticketing system — email, chat, phone, social in one inbox.",
           long_description=(
               "Zammad is an open-source helpdesk and ticketing platform. Customer support across email, chat, "
               "phone, Twitter, Facebook, and Telegram in one shared inbox. The self-hosted alternative to "
               "Zendesk and Freshdesk."),
           ram_mb=2048, disk_mb=5000, cpu_cores=2.0,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="zammad/zammad-docker-compose:latest",
           volumes={f"{ROOT}/zammad/data": "/opt/zammad"},
           env={},
           homepage="https://zammad.org", license="AGPLv3",
           notes="Use the official docker-compose (Postgres, Redis, Elasticsearch, Memcached sidecars).",
           tags=["helpdesk", "heavy"]),

    # ============================ CONTAINER MGMT =========================
    _entry("portainer", "Portainer", "Container management", icon="VIEW_IN_AR",
           description="Web UI for Docker — manage containers, images, volumes, networks, stacks across hosts.",
           long_description=(
               "Portainer is a lightweight web UI for Docker and Kubernetes. Manage containers, images, volumes, "
               "networks, and stacks across multiple hosts from a single dashboard. The most popular Docker "
               "management UI."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[8000, 9443], port_notes={"9443/tcp": "HTTPS web UI", "8000/tcp": "Edge agent"},
           image="portainer/portainer-ce:latest",
           volumes={"/var/run/docker.sock": "/var/run/docker.sock", f"{ROOT}/portainer/data": "/data"},
           env={},
           homepage="https://www.portainer.io", license="Apache 2.0",
           notes="Mounts the Docker socket — full container control. Create an admin password on first launch.",
           tags=["lightweight", "docker"]),

    _entry("dockge", "Dockge", "Container management", icon="WIDGETS",
           description="Modern docker-compose stack manager — edit, up/down, view logs of compose stacks.",
           long_description=(
               "Dockge is a modern, reactive docker-compose stack manager. Edit compose YAML in the browser, "
               "up/down/restart stacks, view live logs. From the Uptime Kuma author — clean and focused."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[5001], port_notes={"5001/tcp": "Web UI"},
           image="louislam/dockge:latest",
           volumes={"/var/run/docker.sock": "/var/run/docker.sock", f"{ROOT}/dockge/data": "/app/data", f"{ROOT}/stacks": "/stacks"},
           env={},
           homepage="https://github.com/louislam/dockge", license="MIT",
           notes="Stacks you create live in /stacks as compose YAML files.",
           tags=["lightweight", "docker"]),

    # ============================ MISC UTILITIES =========================
    _entry("filebrowser", "FileBrowser", "Files", icon="FOLDER_OPEN",
           description="Web-based file manager — upload, download, share files from your server via browser.",
           long_description=(
               "FileBrowser is a web-based file manager. Browse, upload, download, rename, and share files on "
               "your server from any browser. Per-user accounts with permissions. The simplest self-hosted "
               "alternative to Nextcloud's files-only mode."),
           ram_mb=128, disk_mb=500, cpu_cores=0.25,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="filebrowser/filebrowser:latest",
           volumes={f"{ROOT}/filebrowser/data": "/data", f"{ROOT}/filebrowser/srv": "/srv"},
           env={},
           homepage="https://filebrowser.org", license="Apache 2.0",
           notes="Mount your share at /srv. Default admin user: admin / admin — change on first login.",
           tags=["lightweight", "files"]),

    _entry("code-server", "code-server", "Dev environment", icon="CODE",
           description="VS Code in a browser — code on your server from any device, anywhere.",
           long_description=(
               "code-server is VS Code running on your server, accessible from any browser. Develop, build, and "
               "debug on a beefy VPS from a thin client (tablet, Chromebook, phone). The canonical self-hosted "
               "IDE."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[8080], port_notes={"8080/tcp": "Web UI"},
           image="codercom/code-server:latest",
           volumes={f"{ROOT}/code-server/config": "/home/coder/.config", f"{ROOT}/code-server/project": "/home/coder/project"},
           env={"PASSWORD": "changeme"},
           homepage="https://coder.com/docs/code-server/", license="MIT",
           notes="Set PASSWORD before first start. Pair with a reverse proxy for HTTPS.",
           tags=["dev"]),

    _entry("shlink", "Shlink", "URL shortener", icon="LINK",
           description="Self-hosted URL shortener with REST API, custom domains, analytics, QR codes.",
           long_description=(
               "Shlink is a self-hosted URL shortener with a REST API, custom slugs, QR codes, visit analytics, "
               "and multi-domain support. Pair with a pretty web client (Shlink Web Client) for a full bit.ly "
               "alternative."),
           ram_mb=256, disk_mb=500, cpu_cores=0.5,
           ports=[8080], port_notes={"8080/tcp": "Web UI + API"},
           image="shlinkio/shlink:latest",
           volumes={f"{ROOT}/shlink/data": "/etc/shlink/data"},
           env={"DEFAULT_DOMAIN": "your.domain"},
           homepage="https://shlink.io", license="MIT",
           notes="Set DEFAULT_DOMAIN to your short domain. Pair with a database for production.",
           tags=["utility"]),

    _entry("watchtower", "Watchtower", "Container updates", icon="SYSTEM_UPDATE",
           description="Auto-update Docker containers when a new image is pushed. Set-and-forget container hygiene.",
           long_description=(
               "Watchtower watches your running Docker containers and automatically restarts them with the "
               "latest image when one is pushed. Set-and-forget container hygiene for self-hosted setups."),
           ram_mb=64, disk_mb=100, cpu_cores=0.1,
           ports=[], port_notes={},
           image="containrrr/watchtower:latest",
           volumes={"/var/run/docker.sock": "/var/run/docker.sock"},
           env={"WATCHTOWER_CLEANUP": "true", "WATCHTOWER_SCHEDULE": "0 0 4 * * *"},
           homepage="https://containrrr.dev/watchtower/", license="MIT",
           notes="Runs as a daemon. Updates all containers on a schedule (default 4am daily).",
           tags=["lightweight", "utility"]),
]

# ============================================================================
# ADDITIONAL APPS (media / databases / dev / project-mgmt / utilities)
# All single-container official Docker images, restart=unless-stopped.
# ============================================================================
CATALOG += [
    # ---------------- MEDIA ----------------
    _entry("audiobookshelf", "Audiobookshelf", "Media server", icon="AUDIO_FILE",
           description="Self-hosted audiobook and podcast server with apps, sync, and a polished web UI.",
           long_description=(
               "Audiobookshelf is a self-hosted audiobook and podcast server. It tracks listening progress, "
               "syncs across devices, auto-fetches metadata and covers, and has native Android/iOS apps plus a "
               "clean web player. The best open-source equivalent to Audible for audiobook lovers."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[13378], port_notes={"13378/tcp": "Web UI + API"},
           image="ghcr.io/advplyr/audiobookshelf:latest",
           volumes={f"{ROOT}/audiobookshelf/config": "/config",
                    f"{ROOT}/audiobookshelf/metadata": "/metadata",
                    f"{ROOT}/audiobookshelf/audiobooks": "/audiobooks"},
           env={},
           homepage="https://www.audiobookshelf.org", license="GPLv3",
           notes="Point the library folder at where your audiobooks/podcasts live. Mobile apps connect to "
                 "http://YOUR-SERVER:13378.",
           tags=["media", "popular"], extra="--restart unless-stopped"),

    _entry("kavita", "Kavita", "Books / comics", icon="MENU_BOOK",
           description="Fast self-hosted digital library for manga, comics, and books. Built-in reader.",
           long_description=(
               "Kavita is a self-hosted digital library built for manga, comics, and books. It has a fast "
               "built-in web reader (continuous scrolling, double-page), smart metadata, reading lists, and "
               "user accounts with age restrictions. The modern alternative to Komga for comic/manga readers."),
           ram_mb=256, disk_mb=1000, cpu_cores=0.5,
           ports=[5000], port_notes={"5000/tcp": "Web UI"},
           image="jvmilazz0/kavita:latest",
           volumes={f"{ROOT}/kavita/data": "/kavita/config"},
           env={},
           homepage="https://www.kavitareader.com", license="GPLv3",
           notes="Add your manga/comic folders as libraries from the web UI. The /kavita/config volume holds "
                 "the DB and settings.",
           tags=["media", "books"], extra="--restart unless-stopped"),

    _entry("jellyseerr", "Jellyseerr", "Media requests", icon="LIVE_TV",
           description="Request-management companion for Jellyfin/Plex — discover, request, track media.",
           long_description=(
               "Jellyseerr is a free, open-source request management and media discovery tool that complements "
               "Jellyfin or Plex. Users browse posters, request movies/series, and Jellyseerr talks to your "
               "media server (and *arr stack) to fetch and track them. The fork of Overseerr with extra "
               "Jellyfin support."),
           ram_mb=512, disk_mb=1000, cpu_cores=0.5,
           ports=[5055], port_notes={"5055/tcp": "Web UI"},
           image="fallenbagel/jellyseerr:latest",
           volumes={f"{ROOT}/jellyseerr/config": "/app/config"},
           env={},
           homepage="https://github.com/Fallenbagel/Jellyseerr", license="MIT",
           notes="After install, point Jellyseerr at your Jellyfin/Plex server and (optionally) Sonarr/Radarr.",
           tags=["media", "requests"], extra="--restart unless-stopped"),

    # ---------------- DATABASES ----------------
    _entry("postgres", "PostgreSQL", "Database", icon="STORAGE",
           description="The world's most advanced open-source relational database. Production-grade, SQL.",
           long_description=(
               "PostgreSQL is the leading open-source relational database, renowned for reliability, feature "
               "robustness, and standards compliance. Used by everyone from solo devs to giants. Run your own "
               "Postgres instance for apps that need a real SQL database (Django, Redmine, Nextcloud, ...)."),
           ram_mb=256, disk_mb=1000, cpu_cores=0.5,
           ports=[5432], port_notes={"5432/tcp": "PostgreSQL wire protocol"},
           image="postgres:16",
           volumes={f"{ROOT}/postgres/data": "/var/lib/postgresql/data"},
           env={"POSTGRES_PASSWORD": "changeme", "POSTGRES_USER": "takvps",
                "POSTGRES_DB": "app"},
           homepage="https://www.postgresql.org", license="PostgreSQL License",
           config_files=[],
           notes="CHANGE THE PASSWORD: the default is 'changeme' — recreate the container with a new "
                 "POSTGRES_PASSWORD before exposing port 5432. For production, keep 5432 on the LAN only.",
           tags=["database", "official"], extra="--restart unless-stopped"),

    _entry("mariadb", "MariaDB", "Database", icon="STORAGE",
           description="Fast, drop-in MySQL replacement. The default SQL DB for most LAMP/LEMP stacks.",
           long_description=(
               "MariaDB is a community-developed, high-performance, drop-in replacement for MySQL. It's the "
               "default relational database for most Linux stacks and powers countless web apps (WordPress, "
               "Nextcloud, Redmine, ...). Run your own MariaDB instance and point your apps at it."),
           ram_mb=256, disk_mb=1000, cpu_cores=0.5,
           ports=[3306], port_notes={"3306/tcp": "MySQL/MariaDB wire protocol"},
           image="mariadb:11",
           volumes={f"{ROOT}/mariadb/data": "/var/lib/mysql"},
           env={"MARIADB_ROOT_PASSWORD": "changeme", "MARIADB_DATABASE": "app",
                "MARIADB_USER": "takvps", "MARIADB_PASSWORD": "changeme"},
           homepage="https://mariadb.org", license="GPLv2",
           config_files=[],
           notes="CHANGE THE PASSWORDS: defaults are 'changeme'. Recreate the container with new values "
                 "before exposing port 3306. Compatible with any MySQL client.",
           tags=["database", "official"], extra="--restart unless-stopped"),

    _entry("redis", "Redis", "Database / cache", icon="MEMORY",
           description="In-memory key-value store — cache, session store, queue, pub/sub. Lightning fast.",
           long_description=(
               "Redis is an open-source, in-memory data structure store used as a database, cache, message "
               "broker, and session store. Sub-millisecond reads/writes make it the standard cache layer "
               "behind Django, Nextcloud, Mastodon, and most modern web apps. Pair it with Postgres/MariaDB."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[6379], port_notes={"6379/tcp": "Redis protocol"},
           image="redis:7-alpine",
           volumes={f"{ROOT}/redis/data": "/data"},
           env={},
           homepage="https://redis.io", license="RSALv2/SSPL (source-available)",
           config_files=[],
           notes="No password by default — bind to the LAN only, or set a password with `--requirepass` via "
                 "the container's extra args. Data persists to /data (AOF + RDB).",
           tags=["database", "cache"], extra="--restart unless-stopped"),

    _entry("mongodb", "MongoDB", "Database", icon="STORAGE",
           description="Leading document (NoSQL) database. JSON-like documents, flexible schemas.",
           long_description=(
               "MongoDB is the leading open-source document database. It stores data in flexible JSON-like "
               "documents, which makes it a natural fit for apps with evolving schemas (content platforms, "
               "analytics, IoT). Run your own MongoDB instance for apps that expect a document store."),
           ram_mb=512, disk_mb=2000, cpu_cores=1.0,
           ports=[27017], port_notes={"27017/tcp": "MongoDB wire protocol"},
           image="mongo:7",
           volumes={f"{ROOT}/mongodb/data": "/data/db"},
           env={"MONGO_INITDB_ROOT_USERNAME": "root", "MONGO_INITDB_ROOT_PASSWORD": "changeme"},
           homepage="https://www.mongodb.com", license="SSPL (source-available)",
           config_files=[],
           notes="CHANGE THE PASSWORD: default root password is 'changeme'. Recreate the container with new "
                 "credentials before exposing port 27017.",
           tags=["database", "nosql"], extra="--restart unless-stopped"),

    # ---------------- DEVELOPMENT ----------------
    _entry("it-tools", "IT-Tools", "Dev utilities", icon="CONSTRUCTION",
           description="Handy dev toolkit — encoders, formatters, JWT/UUID/color converters, crypto. One page.",
           long_description=(
               "IT-Tools is a self-hosted collection of small, fast developer utilities: base64/URL/JWT "
               "decoders, hash generators, UUID/nanoid makers, color converters, QR codes, regex testers, "
               "cron explainers, and dozens more. Runs entirely client-side, so it's a great always-on "
               "bookmark for your team's browser."),
           ram_mb=64, disk_mb=100, cpu_cores=0.1,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="corentinth/it-tools:latest",
           volumes={},
           env={},
           homepage="https://github.com/CorentinTh/it-tools", license="GPLv3",
           notes="Stateless — runs in the browser, no data stored server-side. Great behind a reverse proxy.",
           tags=["dev", "lightweight"], extra="--restart unless-stopped"),

    # ---------------- PROJECT MANAGEMENT ----------------
    _entry("redmine", "Redmine", "Project management", icon="VIEW_KANBAN",
           description="Battle-tested open-source project management + issue tracker. Flexible, extensible.",
           long_description=(
               "Redmine is a flexible, mature open-source project management and issue-tracking web app. "
               "Multiple projects, per-project roles, time tracking, Gantt + calendar views, wiki, forums, "
               "and a huge plugin ecosystem. The reliable workhorse for teams that want full control over "
               "their PM tool."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[3000], port_notes={"3000/tcp": "Web UI"},
           image="redmine:latest",
           volumes={f"{ROOT}/redmine/files": "/usr/src/redmine/files"},
           env={},
           homepage="https://www.redmine.org", license="GPLv2",
           notes="Runs on SQLite out of the box. For production, point REDMINE_DB_* env vars at a separate "
                 "PostgreSQL or MariaDB container for performance and durability.",
           tags=["pm", "issues"], extra="--restart unless-stopped"),

    # ---------------- OTHER UTILITIES ----------------
    _entry("memos", "Memos", "Notes", icon="EDIT_NOTE",
           description="Lightweight, self-hosted memo hub — quick thoughts + Markdown, Twitter-style timeline.",
           long_description=(
               "Memos is a lightweight, self-hosted memo hub. Capture quick ideas and notes in Markdown with "
               "a clean, Twitter-style timeline of your thoughts. Tags, search, sharing, and a REST API. "
               "Perfect personal scratchpad that you fully own — the fast, private alternative to Notion's "
               "quick-capture."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[5230], port_notes={"5230/tcp": "Web UI"},
           image="neosmemo/memos:latest",
           volumes={f"{ROOT}/memos": "/var/opt/memos"},
           env={},
           homepage="https://www.usememos.com", license="MIT",
           notes="First run creates an admin account from the web UI. Data lives in /var/opt/memos.",
           tags=["notes", "lightweight"], extra="--restart unless-stopped"),

    _entry("wallabag", "Wallabag", "Read-it-later", icon="ARTICLE",
           description="Self-hosted read-it-later — save articles, strip clutter, read offline. Pocket alt.",
           long_description=(
               "Wallabag is a self-hosted read-it-later application. Save web articles (via browser extension, "
               "bookmarklet, or the mobile app), Wallabag extracts the clean text, and you read them later "
               "without ads or clutter. Supports tags, annotations, RSS export, and offline reading. The "
               "open-source alternative to Pocket."),
           ram_mb=512, disk_mb=1000, cpu_cores=1.0,
           ports=[80], port_notes={"80/tcp": "Web UI"},
           image="wallabag/wallabag:latest",
           volumes={f"{ROOT}/wallabag/data": "/var/www/wallabag/data",
                    f"{ROOT}/wallabag/images": "/var/www/wallabag/web/assets/images"},
           env={"SYMFONY__ENV__DOMAIN_NAME": "http://localhost"},
           homepage="https://www.wallabag.org", license="MIT",
           notes="Set SYMFONY__ENV__DOMAIN_NAME to your real URL before first run. Uses SQLite by default; "
                 "for production point it at a Postgres/MariaDB container.",
           tags=["readitlater"], extra="--restart unless-stopped"),

    _entry("linkding", "Linkding", "Bookmarks", icon="BOOKMARK",
           description="Lightweight self-hosted bookmark manager. Tag, search, archive — no tracking.",
           long_description=(
               "Linkding is a lightweight, self-hosted bookmark manager. Save links via a bookmarklet or the "
               "web UI, tag them, search them, and optionally auto-archive a readable copy. Built-in "
               "accounts, an API, and a tiny resource footprint. The clean, fast, privacy-respecting "
               "alternative to Pinboard/Raindrop."),
           ram_mb=128, disk_mb=200, cpu_cores=0.25,
           ports=[9090], port_notes={"9090/tcp": "Web UI"},
           image="sissbruecker/linkding:latest",
           volumes={f"{ROOT}/linkding/data": "/etc/linkding/data"},
           env={},
           homepage="https://github.com/sissbruecker/linkding", license="MIT",
           notes="Create an admin account from the web UI on first run. Uses SQLite out of the box.",
           tags=["bookmarks", "lightweight"], extra="--restart unless-stopped"),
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


def by_category() -> dict[str, list[CatalogEntry]]:
    out: dict[str, list[CatalogEntry]] = {}
    for e in CATALOG:
        out.setdefault(e.category, []).append(e)
    return out
