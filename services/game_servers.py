"""Game Server Manager catalog: open-source / free-to-host game servers.

Every entry includes the hardware requirements (RAM, disk, CPU) and a
description shown to the user BEFORE install, plus the install / lifecycle
commands. No SteamCMD-only games (Valheim, Palworld, Rust, ARK, ...).
SteamCMD games are intentionally out of scope.

Install methods used:
  - apt   : the game ships in Debian/Ubuntu repos (wesnoth, openttd, ...)
  - binary: an official tarball/jar we download + a generated systemd unit
  - java  : Java headless jar (Mindustry, Minecraft/PaperMC, TripleA)
  - docker: the game has an official/community Docker image (complex setups)

All lifecycle commands use {path} / {name} placeholders filled in by
services.service_installer.substitute() at runtime.
"""
from __future__ import annotations

import shlex

from services.runner import Step
from services.service_installer import (CatalogEntry, ConfigField, ConfigFile,
                                        ContentDir, download_cmd, mkdir_cmd,
                                        open_ports_cmd, systemd_unit)

# Default install root for game servers on the box.
ROOT = "/opt/takvps-games"


# ---------------------------------------------------------------------------
# Helper to build a standard "download jar + systemd unit" install plan.
# ---------------------------------------------------------------------------

def _java_jar_steps(name: str, jar_url: str, jar_file: str, jvm_args: str,
                    ports: list[int], description: str, java_pkg: str = "openjdk-17-jre-headless") -> list[Step]:
    """Install a Java-jar server: Java + jar + systemd unit + open ports."""
    path = f"{ROOT}/{name}"
    steps = [
        Step("Install Java runtime",
             f"DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
             f"DEBIAN_FRONTEND=noninteractive apt-get install -y {java_pkg} curl",
             sudo=True),
        Step(f"Create install directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Download {jar_file}", download_cmd(jar_url, f"{path}/{jar_file}"), sudo=True),
        Step(f"Create systemd service '{name}'",
             systemd_unit(name, f"java {jvm_args} -jar {path}/{jar_file} nogui",
                          working_dir=path, description=description),
             sudo=True),
        Step("Open firewall ports", open_ports_cmd(ports), sudo=True, ignore_failure=True),
        Step(f"Start {name}", f"systemctl start {name}", sudo=True),
        Step("Verify: service is active", f"systemctl is-active {name}", sudo=False),
    ]
    return steps


def _binary_steps(name: str, url: str, decompress: str, binary: str,
                  ports: list[int], description: str,
                  deps: str = "curl ca-certificates") -> list[Step]:
    """Download a binary tarball, write a systemd unit, open ports, start."""
    path = f"{ROOT}/{name}"
    steps = [
        Step("Install dependencies",
             f"DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
             f"DEBIAN_FRONTEND=noninteractive apt-get install -y {deps}",
             sudo=True),
        Step(f"Create install directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Download {binary}", download_cmd(url, f"{path}/{binary}", decompress), sudo=True),
        Step(f"Create systemd service '{name}'",
             systemd_unit(name, f"{path}/{binary}",
                          working_dir=path, description=description),
             sudo=True),
        Step("Open firewall ports", open_ports_cmd(ports), sudo=True, ignore_failure=True),
        Step(f"Start {name}", f"systemctl start {name}", sudo=True),
        Step("Verify: service is active", f"systemctl is-active {name}", sudo=False),
    ]
    return steps


def _apt_steps(name: str, pkg: str, svc: str, ports: list[int],
               start_cmd: str = "", extra_config: str = "") -> list[Step]:
    """Install via apt, open ports, start the service."""
    steps = [
        Step("Install dependencies",
             f"DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
             f"DEBIAN_FRONTEND=noninteractive apt-get install -y {pkg}",
             sudo=True),
    ]
    if extra_config:
        steps.append(Step("Apply default config", extra_config, sudo=True))
    steps.append(Step("Open firewall ports", open_ports_cmd(ports), sudo=True, ignore_failure=True))
    steps.append(Step(f"Enable and start {svc}", f"systemctl enable --now {svc}", sudo=True))
    steps.append(Step("Verify: service is active", f"systemctl is-active {svc}", sudo=False))
    return steps


def _docker_steps(name: str, image: str, ports: list[int],
                  volumes: dict[str, str], env: dict[str, str], description: str) -> list[Step]:
    """Install via Docker. Assumes Docker is already installed (the Docker
    manager page installs it). Idempotent: removes an old container first."""
    from services.service_installer import docker_run_cmd
    path = f"{ROOT}/{name}"
    run = docker_run_cmd(name, image, ports, volumes, env)
    steps = [
        Step(f"Create data directory {path}", mkdir_cmd(path), sudo=True),
        Step(f"Pull image {image}", f"docker pull {image}", sudo=True),
        Step(f"Run container '{name}'", run, sudo=True),
        Step("Open firewall ports", open_ports_cmd(ports), sudo=True, ignore_failure=True),
        Step("Verify: container is running", f"docker ps --filter name={name} --format {{{{.Status}}}}",
             sudo=False),
    ]
    return steps


# ---------------------------------------------------------------------------
# CATALOG
# ---------------------------------------------------------------------------

CATALOG: list[CatalogEntry] = [
    # ============================ TOWER DEFENSE ============================
    CatalogEntry(
        id="mindustry",
        name="Mindustry",
        category="Tower defense / factory",
        description="A hybrid of tower defense and factory-building — mine, build, defend. Headless Java server.",
        long_description=(
            "Mindustry is a free, open-source hybrid tower-defense / factory-building game. Players mine resources, "
            "build production chains, and defend their core against waves of enemies. The headless server is a single "
            "Java jar that hosts cross-platform multiplayer matches with schematics, plugins, and a custom gamemode "
            "system. Great for a small VPS — the server is light and the player count scales smoothly up to ~30 "
            "players on modest hardware."
        ),
        icon="GRID_GOLDENRATIO",
        ram_mb=512, disk_mb=300, cpu_cores=1.0,
        ports=[6567],
        port_notes={"6567/tcp": "Game + custom UDP traffic", "6567/udp": "Game packet stream"},
        homepage="https://mindustrygame.github.io",
        license="GPLv3",
        port_fallback=True,
        install_method="java-jar",
        install_steps=[
            Step("Install Java runtime",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y openjdk-17-jre-headless curl",
                 sudo=True),
            Step(f"Create install directory {ROOT}/mindustry", mkdir_cmd(f"{ROOT}/mindustry"), sudo=True),
            Step("Download server.jar",
                 download_cmd("https://github.com/Anuken/Mindustry/releases/download/v146/server-release.jar",
                              f"{ROOT}/mindustry/server.jar"),
                 sudo=True),
            # Write config BEFORE first start so the chosen port + name take effect.
            # {port} is substituted by the wizard (default or auto-picked free port).
            Step("Write config.properties (port + name)",
                 "cat > " + ROOT + "/mindustry/config.properties <<'CFG'\n"
                 "name=TakVPS Mindustry server\n"
                 "desc=Hosted with TakVPS\n"
                 "port={port}\n"
                 "CFG", sudo=True),
            Step("Create systemd service 'mindustry'",
                 systemd_unit("mindustry", f"java -Xms256m -Xmx512m -jar {ROOT}/mindustry/server.jar nogui",
                              working_dir=f"{ROOT}/mindustry", description="Mindustry headless server"),
                 sudo=True),
            Step("Open firewall ports",
                 "ufw allow {port}/tcp 2>/dev/null; ufw allow {port}/udp 2>/dev/null; "
                 "ufw status 2>/dev/null | grep -q 'Status: active' || yes | ufw enable",
                 sudo=True, ignore_failure=True),
            Step("Start mindustry", "systemctl start mindustry", sudo=True),
            Step("Verify: service is active", "systemctl is-active mindustry", sudo=False),
        ],
        start_cmd="systemctl start mindustry",
        stop_cmd="systemctl stop mindustry",
        status_cmd="systemctl is-active mindustry",
        logs_cmd="journalctl -u mindustry -n 200 --no-pager",
        config_tabs=[
            ConfigFile(path="config.properties", label="Server settings", format="properties", fields=[
                ConfigField("name", "Server name", "text", "TakVPS Mindustry server",
                            help="Shown in the server browser."),
                ConfigField("desc", "Description", "text", "Hosted with TakVPS"),
                ConfigField("port", "Port", "int", "6567",
                            help="If busy, install auto-picks a free port near this one."),
            ]),
        ],
        content_dirs=[
            ContentDir("mods", "Mods", "mods", [".zip"],
                       "Drop Mindustry mod .zip files here. They load on next restart."),
            ContentDir("maps", "Maps", "maps", [".msav"],
                       "Upload .msav map saves to play custom maps."),
            ContentDir("saves", "Server saves", "saves", [".msav"],
                       "Backups of the server's running saves."),
        ],
        notes="Manage mods/maps/saves and edit the server name + port from the Manage dialog. If port 6567 is busy, install auto-picks a free port.",
        tags=["official", "lightweight", "java"],
    ),

    # ============================ SANDBOX / VOXEL ==========================
    CatalogEntry(
        id="minecraft-paper",
        name="Minecraft (PaperMC)",
        category="Sandbox / voxel",
        description="High-performance Minecraft Java server with the PaperMC engine. Plugin ecosystem.",
        long_description=(
            "PaperMC is the most popular high-performance fork of the Minecraft Java server, with optimisations that "
            "let a single mid-tier VPS host 50+ players. It supports the full Bukkit/Spigot plugin ecosystem — "
            "EssentialsX, WorldEdit, LuckPerms, Vault, and tens of thousands more. The server jar is free to download "
            "and run; players need a legitimate Minecraft Java account to connect. Accept the EULA during install."
        ),
        icon="GRASS",
        ram_mb=2048, disk_mb=2048, cpu_cores=2.0,
        ports=[25565],
        port_notes={"25565/tcp": "Minecraft Java client connections"},
        homepage="https://papermc.io",
        license="Minecraft EULA (server is free to host)",
        port_fallback=True,
        install_method="java-jar",
        install_steps=[
            Step("Install Java 21 runtime",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y openjdk-21-jre-headless curl",
                 sudo=True),
            Step(f"Create install directory {ROOT}/minecraft-paper", mkdir_cmd(f"{ROOT}/minecraft-paper"), sudo=True),
            Step("Download PaperMC jar",
                 download_cmd(
                     "https://api.papermc.io/v2/projects/paper/versions/1.21.4/builds/166/downloads/paper-1.21.4-166.jar",
                     f"{ROOT}/minecraft-paper/paper.jar"),
                 sudo=True),
            Step("Accept the Mojang EULA",
                 f"echo 'eula=true' > {ROOT}/minecraft-paper/eula.txt", sudo=True),
            # Write server.properties BEFORE first start so the chosen port +
            # the main rules take effect. {port} is substituted by the wizard.
            Step("Write server.properties (port + rules)",
                 "cat > " + ROOT + "/minecraft-paper/server.properties <<'CFG'\n"
                 "motd=TakVPS Minecraft server\n"
                 "server-port={port}\n"
                 "max-players=20\n"
                 "gamemode=survival\n"
                 "difficulty=normal\n"
                 "pvp=true\n"
                 "white-list=false\n"
                 "online-mode=true\n"
                 "level-name=world\n"
                 "CFG", sudo=True),
            Step("Create systemd service 'minecraft-paper'",
                 systemd_unit("minecraft-paper",
                              f"java -Xms1G -Xmx2G -jar {ROOT}/minecraft-paper/paper.jar nogui",
                              working_dir=f"{ROOT}/minecraft-paper",
                              description="Minecraft PaperMC server"),
                 sudo=True),
            Step("Open firewall port",
                 "ufw allow {port}/tcp 2>/dev/null; "
                 "ufw status 2>/dev/null | grep -q 'Status: active' || yes | ufw enable",
                 sudo=True, ignore_failure=True),
            Step("Start minecraft-paper", "systemctl start minecraft-paper", sudo=True),
            Step("Verify: service is active", "systemctl is-active minecraft-paper", sudo=False),
        ],
        start_cmd="systemctl start minecraft-paper",
        stop_cmd="systemctl stop minecraft-paper",
        status_cmd="systemctl is-active minecraft-paper",
        logs_cmd="journalctl -u minecraft-paper -n 200 --no-pager",
        config_files=[f"{ROOT}/minecraft-paper/paper.yml"],
        config_tabs=[
            ConfigFile(path="server.properties", label="Server properties", format="properties", fields=[
                ConfigField("motd", "Server name (MOTD)", "text", "TakVPS Minecraft server"),
                ConfigField("server-port", "Port", "int", "25565",
                            help="If busy, install auto-picks a free port near this one."),
                ConfigField("max-players", "Max players", "int", "20"),
                ConfigField("gamemode", "Game mode", "select", "survival",
                            ["survival", "creative", "adventure", "spectator"]),
                ConfigField("difficulty", "Difficulty", "select", "normal",
                            ["peaceful", "easy", "normal", "hard"]),
                ConfigField("pvp", "PvP", "bool", "true"),
                ConfigField("white-list", "Whitelist", "bool", "false"),
                ConfigField("online-mode", "Online mode (verify accounts)", "bool", "true",
                            help="true = players need a legitimate Minecraft account."),
                ConfigField("level-name", "World name", "text", "world"),
            ]),
        ],
        content_dirs=[
            ContentDir("plugins", "Plugins", "plugins", [".jar"],
                       "Drop Bukkit/Spigot plugin .jar files (EssentialsX, WorldEdit, LuckPerms, Vault…). They load on next restart."),
            ContentDir("resourcepacks", "Resource packs", "resourcepacks", [".zip"],
                       "Server resource packs sent to players on join."),
            ContentDir("saves", "World backups", "saves", [".zip"],
                       "Upload world .zip archives here to keep backups; restore by unzipping over the world/ folder."),
        ],
        notes="Manage plugins / resource packs / world backups and edit the main rules (gamemode, PvP, difficulty, whitelist…) from the Manage dialog. If port 25565 is busy, install auto-picks a free port.",
        tags=["official", "popular", "plugins", "java"],
    ),

    CatalogEntry(
        id="minetest",
        name="Minetest / Luanti",
        category="Sandbox / voxel",
        description="Open-source voxel sandbox engine. Lua-moddable, infinite worlds, multiplayer out of the box.",
        long_description=(
            "Minetest (now named Luanti) is an open-source voxel sandbox game engine inspired by Minecraft, with native "
            "multiplayer and a Lua modding API. It ships hundreds of community mods, texture packs, and subgames. The "
            "server is lightweight and runs on a Raspberry Pi. Players connect with the free Minetest client on any "
            "platform. Ideal for a community/family server with custom rules and game modes."
        ),
        icon="TERRAIN",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[30000],
        port_notes={"30000/udp": "Game packet stream"},
        homepage="https://www.minetest.net",
        license="LGPLv2.1+ (engine) / CC-BY-SA (assets)",
        install_method="apt",
        install_steps=_apt_steps(
            "minetest", "minetest-server", "minetest-server",
            ports=[30000],
            extra_config=(
                f"sed -i 's/^#.*port = .*/port = 30000/' /etc/minetest/minetest.conf 2>/dev/null || "
                "cp /usr/share/doc/minetest-server/examples/minetest.conf /etc/minetest/minetest.conf"
            ),
        ),
        start_cmd="systemctl start minetest-server",
        stop_cmd="systemctl stop minetest-server",
        status_cmd="systemctl is-active minetest-server",
        logs_cmd="journalctl -u minetest-server -n 200 --no-pager",
        config_tabs=[
            ConfigFile(path="/etc/minetest/minetest.conf", label="Server settings",
                       format="properties", sudo_write=True, fields=[
                ConfigField("server_name", "Server name", "text", "TakVPS Minetest server"),
                ConfigField("port", "Port", "int", "30000"),
                ConfigField("max_users", "Max players", "int", "16"),
                ConfigField("motd", "Message of the day", "text", "Welcome!"),
            ]),
        ],
        content_dirs=[
            ContentDir("mods", "Mods", "/usr/share/minetest/mods", [".zip"],
                       "Drop mod .zip files here (from content.minetest.net). Enable them in the world settings."),
            ContentDir("textures", "Texture packs", "/usr/share/minetest/textures", [".zip"],
                       "Drop texture pack .zip files here."),
        ],
        notes="Manage mods / texture packs and edit the server name, port and max players from the Manage dialog. World data lives in /var/games/minetest.",
        tags=["official", "lightweight", "mods"],
    ),

    CatalogEntry(
        id="veloren",
        name="Veloren",
        category="Voxel RPG / sandbox",
        description="Open-source multiplayer voxel RPG written in Rust. Action combat, procedurally generated world.",
        long_description=(
            "Veloren is a community-driven, open-source multiplayer voxel RPG written in Rust. It features action "
            "combat, procedurally generated worlds, climbing, gliding, crafting, and a deep skill system. The server "
            "is a single self-contained binary (no runtime dependencies). It is still in active development, so expect "
            "regular updates and occasional rough edges. Great choice for an ambitious community RPG server."
        ),
        icon="EXPLORE",
        ram_mb=2048, disk_mb=1024, cpu_cores=2.0,
        ports=[14004, 14005],
        port_notes={"14004/udp": "Game traffic", "14005/tcp": "Metrics + admin"},
        homepage="https://veloren.net",
        license="GPLv3",
        install_method="binary",
        install_steps=_binary_steps(
            "veloren",
            url="https://gitlab.com/veloren/veloren/-/jobs/artifacts/master/raw/veloren-server-cli?job=linux-x86_64",
            decompress="", binary="veloren-server-cli",
            ports=[14004, 14005],
            description="Veloren multiplayer server",
            deps="curl ca-certificates libasound2",
        ),
        start_cmd="systemctl start veloren",
        stop_cmd="systemctl stop veloren",
        status_cmd="systemctl is-active veloren",
        logs_cmd="journalctl -u veloren -n 200 --no-pager",
        config_files=[f"{ROOT}/veloren/server_settings.ron"],
        notes="Configure world seed, max players and auth server URL in server_settings.ron.",
        tags=["official", "rpg", "rust"],
    ),

    # ============================ RTS ======================================
    CatalogEntry(
        id="openttd",
        name="OpenTTD",
        category="Transport / strategy",
        description="Open-source remake of Transport Tycoon Deluxe. Build trains, buses, ships and planes.",
        long_description=(
            "OpenTTD is an open-source simulation game based on the classic Transport Tycoon Deluxe. Players build "
            "a transport network of trains, buses, trucks, ships and aircraft, moving passengers and freight for "
            "profit. The dedicated server is tiny and very stable — perfect for a long-running co-op game with "
            "friends. Supports NewGRF add-ons and AI opponents."
        ),
        icon="TRAM",
        ram_mb=128, disk_mb=150, cpu_cores=0.5,
        ports=[3979],
        port_notes={"3979/tcp": "Game connections + admin", "3979/udp": "Master server discovery"},
        homepage="https://www.openttd.org",
        license="GPLv2",
        install_method="apt",
        install_steps=_apt_steps("openttd", "openttd", "openttd-server", ports=[3979]),
        start_cmd="systemctl start openttd-server || openttd -D",
        stop_cmd="systemctl stop openttd-server || pkill -f openttd",
        status_cmd="systemctl is-active openttd-server",
        logs_cmd="journalctl -u openttd-server -n 200 --no-pager",
        config_files=["/etc/openttd/openttd.cfg"],
        notes="Drop NewGRF files into /usr/share/games/openttd/newgrf.",
        tags=["official", "lightweight"],
    ),

    CatalogEntry(
        id="openra",
        name="OpenRA (Red Alert / Dune 2000)",
        category="Real-time strategy",
        description="Open-source modern engine for Command & Conquer: Red Alert, Tiberian Dawn, Dune 2000.",
        long_description=(
            "OpenRA is an open-source recreation of the classic Command & Conquer real-time strategy games — Red "
            "Alert, Tiberian Dawn and Dune 2000 — rebuilt with modern features: right-click controls, production "
            "queues, fog of war, idle harvester tracking. The dedicated server hosts multiplayer matches and supports "
            "mods. Requires the .NET runtime."
        ),
        icon="FLAG",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[1234],
        port_notes={"1234/tcp": "Game connections"},
        homepage="https://www.openra.net",
        license="GPLv3",
        install_method="binary",
        install_steps=[
            Step("Install .NET runtime",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y dotnet-runtime-8.0 curl",
                 sudo=True),
            Step(f"Create install directory {ROOT}/openra", mkdir_cmd(f"{ROOT}/openra"), sudo=True),
            Step("Download OpenRA release",
                 download_cmd(
                     "https://github.com/OpenRA/OpenRA/releases/download/release-20231010/openra-release-20231010.tar.gz",
                     f"{ROOT}/openra/openra.tar.gz", "tar.gz"),
                 sudo=True),
            Step("Create systemd service 'openra'",
                 systemd_unit("openra", f"{ROOT}/openra/OpenRA-20231010/server-launch.sh",
                              working_dir=f"{ROOT}/openra", description="OpenRA dedicated server"),
                 sudo=True),
            Step("Open firewall ports", open_ports_cmd([1234]), sudo=True, ignore_failure=True),
            Step("Start openra", "systemctl start openra", sudo=True),
        ],
        start_cmd="systemctl start openra",
        stop_cmd="systemctl stop openra",
        status_cmd="systemctl is-active openra",
        logs_cmd="journalctl -u openra -n 200 --no-pager",
        config_files=[f"{ROOT}/openra/Settings.yaml"],
        notes="Pick a mod (ra, cnc, d2k) and set the port in Settings.yaml.",
        tags=["official", "rts"],
    ),

    CatalogEntry(
        id="warzone2100",
        name="Warzone 2100",
        category="Real-time strategy",
        description="Open-source 3D real-time strategy — campaign + skirmish + multiplayer with full tech tree.",
        long_description=(
            "Warzone 2100 is a free, open-source 3D real-time strategy game originally developed by Pumpkin Studios "
            "and released as open source. Build vehicles, research a huge tech tree, and battle across a post-"
            "apocalyptic campaign or multiplayer matches. The dedicated server hosts up to 16 players."
        ),
        icon="MILITARY_TECH",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[2100],
        port_notes={"2100/udp": "Game packet stream"},
        homepage="https://wz2100.net",
        license="GPLv2+",
        install_method="binary",
        install_steps=_binary_steps(
            "warzone2100",
            url="https://github.com/Warzone2100/warzone2100/releases/download/4.5.3/warzone2100_linux-x86_64_installer.run",
            decompress="", binary="warzone2100_server",
            ports=[2100],
            description="Warzone 2100 dedicated server",
            deps="curl ca-certificates libc6",
        ),
        start_cmd="systemctl start warzone2100",
        stop_cmd="systemctl stop warzone2100",
        status_cmd="systemctl is-active warzone2100",
        logs_cmd="journalctl -u warzone2100 -n 200 --no-pager",
        config_files=[f"{ROOT}/warzone2100/config"],
        notes="Set admin password and max players with --password and --maxplayers flags.",
        tags=["official", "rts"],
    ),

    CatalogEntry(
        id="zero-k",
        name="Zero-K",
        category="Real-time strategy",
        description="Open-source RTS on the Spring engine — realistic physics, huge battles, single-player included.",
        long_description=(
            "Zero-K is a free, open-source real-time strategy game built on the Spring RTS engine, with realistic "
            "unit physics, terraforming, and massive battles of hundreds of units. It includes a single-player "
            "campaign and full multiplayer. The dedicated server (Spring dedicated headless) hosts large battles; "
            "Docker is the easiest way to run it on a VPS."
        ),
        icon="SATELLITE_ALT",
        ram_mb=1024, disk_mb=2048, cpu_cores=2.0,
        ports=[8452],
        port_notes={"8452/udp": "Spring engine game traffic"},
        homepage="https://zero-k.info",
        license="GPLv2",
        install_method="docker",
        install_steps=_docker_steps(
            "zero-k", "zero-k/zero-k-server",
            ports=[8452],
            volumes={f"{ROOT}/zero-k/data": "/data"},
            env={},
            description="Zero-K dedicated server",
        ),
        start_cmd="docker start zero-k",
        stop_cmd="docker stop zero-k",
        status_cmd="docker inspect -f '{{.State.Running}}' zero-k",
        logs_cmd="docker logs --tail 200 zero-k",
        config_files=[f"{ROOT}/zero-k/data/datdir/springsettings.cfg"],
        notes="Requires Docker. Maps auto-download from the Zero-K infrastructure on first run.",
        tags=["official", "rts", "docker"],
    ),

    CatalogEntry(
        id="widelands",
        name="Widelands",
        category="Real-time strategy",
        description="Open-source Settlers II clone — build a medieval economy with multiple playable tribes.",
        long_description=(
            "Widelands is a free, open-source real-time strategy game heavily inspired by Blue Byte's Settlers II. "
            "Build a complex medieval economy with roads, warehousing, and a chain of workers across four unique "
            "tribes. The dedicated server hosts multiplayer matches up to 8 players."
        ),
        icon="AGRICULTURE",
        ram_mb=512, disk_mb=400, cpu_cores=1.0,
        ports=[7394],
        port_notes={"7394/udp": "Game traffic"},
        homepage="https://www.widelands.org",
        license="GPLv2+",
        install_method="docker",
        install_steps=_docker_steps(
            "widelands", "widelands/widelands-server:latest",
            ports=[7394],
            volumes={f"{ROOT}/widelands/config": "/config"},
            env={},
            description="Widelands dedicated server",
        ),
        start_cmd="docker start widelands",
        stop_cmd="docker stop widelands",
        status_cmd="docker inspect -f '{{.State.Running}}' widelands",
        logs_cmd="docker logs --tail 200 widelands",
        config_files=[f"{ROOT}/widelands/config/config"],
        notes="Requires Docker. The community image builds the server headlessly.",
        tags=["official", "rts", "docker"],
    ),

    # ============================ TURN-BASED ===============================
    CatalogEntry(
        id="wesnoth",
        name="Battle for Wesnoth",
        category="Turn-based strategy",
        description="Free open-source turn-based strategy game in a high-fantasy setting. Hexes, units, campaigns.",
        long_description=(
            "The Battle for Wesnoth is a free, open-source turn-based strategy game with a high fantasy theme. "
            "Players command armies of units across hex maps, recruiting, leveling and fighting in campaigns or "
            "multiplayer. The official metaserver is light and stable; perfect for a friends group."
        ),
        icon="CASTLE",
        ram_mb=128, disk_mb=200, cpu_cores=0.5,
        ports=[15000],
        port_notes={"15000/tcp": "Game + lobby", "15000/udp": "Discovery"},
        homepage="https://www.wesnoth.org",
        license="GPLv2+",
        install_method="apt",
        install_steps=_apt_steps("wesnoth", "wesnoth-server", "wesnothd", ports=[15000]),
        start_cmd="systemctl start wesnothd",
        stop_cmd="systemctl stop wesnothd",
        status_cmd="systemctl is-active wesnothd",
        logs_cmd="journalctl -u wesnothd -n 200 --no-pager",
        config_files=["/etc/wesnoth/wesnothd.cfg"],
        notes="Set the lobby name and admin password in wesnothd.cfg.",
        tags=["official", "lightweight"],
    ),

    CatalogEntry(
        id="freeciv-web",
        name="Freeciv-web",
        category="Turn-based strategy",
        description="Browser-based open-source Civilization-style empire-builder. No client install needed.",
        long_description=(
            "Freeciv-web is an open-source, browser-based version of the classic Freeciv empire-building strategy "
            "game. Players connect with just a web browser — no client install. It includes both single-player and "
            "long-running multiplayer games. The Docker image bundles the Freeciv server, a web frontend and a "
            "meta-server, so install is one command."
        ),
        icon="PUBLIC",
        ram_mb=1024, disk_mb=500, cpu_cores=1.0,
        ports=[3000],
        port_notes={"3000/tcp": "Web client + game"},
        homepage="https://github.com/freeciv/freeciv-web",
        license="AGPLv3",
        install_method="docker",
        install_steps=_docker_steps(
            "freeciv-web", "freeciv/freeciv-web:latest",
            ports=[3000],
            volumes={f"{ROOT}/freeciv-web/savegames": "/freeciv-web/savegames"},
            env={},
            description="Freeciv-web server",
        ),
        start_cmd="docker start freeciv-web",
        stop_cmd="docker stop freeciv-web",
        status_cmd="docker inspect -f '{{.State.Running}}' freeciv-web",
        logs_cmd="docker logs --tail 200 freeciv-web",
        config_files=[f"{ROOT}/freeciv-web/savegames/settings.ini"],
        notes="Players open http://YOUR-SERVER:3000 in a browser — no client install.",
        tags=["official", "browser", "docker"],
    ),

    CatalogEntry(
        id="triplea",
        name="TripleA",
        category="Turn-based strategy",
        description="Open-source turn-based grand strategy — Axis & Allies style. Dozens of community maps.",
        long_description=(
            "TripleA is a free, open-source turn-based grand strategy game inspired by Axis & Allies. Players move "
            "units on a board-style map, fighting WWII-style or any of dozens of community-made maps. The headless "
            "server hosts PBEM/PBF play-by-post multiplayer matches. Single Java jar."
        ),
        icon="MAP",
        ram_mb=512, disk_mb=300, cpu_cores=1.0,
        ports=[3300],
        port_notes={"3300/tcp": "Game lobby + match"},
        homepage="https://triplea-game.org",
        license="GPLv3",
        install_method="java-jar",
        install_steps=_java_jar_steps(
            "triplea",
            jar_url="https://github.com/triplea-game/triplea/releases/latest/download/triplea-game-headless.jar",
            jar_file="triplea.jar",
            jvm_args="-Xms256m -Xmx768m",
            ports=[3300],
            description="TripleA headless server",
        ),
        start_cmd="systemctl start triplea",
        stop_cmd="systemctl stop triplea",
        status_cmd="systemctl is-active triplea",
        logs_cmd="journalctl -u triplea -n 200 --no-pager",
        config_files=[f"{ROOT}/triplea/config.properties"],
        notes="Maps auto-download from the TripleA infrastructure on first run.",
        tags=["official", "java"],
    ),

    # ============================ FACTORY ==================================
    CatalogEntry(
        id="factorio-headless",
        name="Factorio (headless)",
        category="Factory / automation",
        description="Build factories, automate, defend. Free headless server binary (no Steam account needed).",
        long_description=(
            "Factorio is a commercial factory-building game with a FREE official headless server binary — you do NOT "
            "need a Steam account to host. Players need a legitimate Factorio account only to download the game "
            "client. The server hosts co-op matches with mods, scenarios and a save system. Very stable, low CPU."
        ),
        icon="PRECISION_MANUFACTURING",
        ram_mb=1024, disk_mb=1024, cpu_cores=1.0,
        ports=[34197, 27015],
        port_notes={"34197/udp": "Game packet stream", "27015/tcp": "RCON admin"},
        homepage="https://factorio.com",
        license="Commercial (free headless server)",
        install_method="binary",
        install_steps=_binary_steps(
            "factorio-headless",
            url="https://factorio.com/get-download/1.1.110/headless/linux64",
            decompress="tarxz", binary="factorio/bin/x64/factorio",
            ports=[34197, 27015],
            description="Factorio headless server",
            deps="curl ca-certificates",
        ),
        start_cmd="systemctl start factorio-headless",
        stop_cmd="systemctl stop factorio-headless",
        status_cmd="systemctl is-active factorio-headless",
        logs_cmd="journalctl -u factorio-headless -n 200 --no-pager",
        config_tabs=[
            ConfigFile(path=f"{ROOT}/factorio-headless/data/server-settings.json",
                       label="Server settings", format="raw",
                       help="Name, description, visibility, RCON password, admins. Copy "
                            "server-settings.example.json here first if it is missing."),
        ],
        content_dirs=[
            ContentDir("saves", "Saves", "saves", [".zip"],
                       "Upload .zip save archives. Load one with --start-server saves/<name>.zip."),
            ContentDir("mods", "Mods", "mods", [".zip"],
                       "Drop mod .zip files (from mods.factorio.com). They load on next restart."),
        ],
        notes="Manage saves and mods from the Manage dialog. Edit data/server-settings.json (name, description, visibility, RCON password) via 'Open in editor'.",
        tags=["official", "factory", "binary"],
    ),

    # ============================ 2D SANDBOX / PLATFORMER ==================
    CatalogEntry(
        id="ddnet",
        name="DDNet",
        category="2D platformer",
        description="Co-op 2D platformer on Teeworlds engine — race through brutal obstacle maps with friends.",
        long_description=(
            "DDNet (DDraceNetwork) is a free, open-source co-op 2D platformer: you and your friends race through "
            "hundreds of brutally hard maps, helping (or sabotaging) each other. The dedicated server is tiny, "
            "stable and very light — perfect for a $5 VPS. Supports custom maps and a ranks system."
        ),
        icon="DIRECTIONS_RUN",
        ram_mb=128, disk_mb=80, cpu_cores=0.25,
        ports=[8303],
        port_notes={"8303/udp": "Game packet stream"},
        homepage="https://ddnet.tw",
        license="CC-BY-SA / zlib",
        install_method="binary",
        install_steps=_binary_steps(
            "ddnet",
            url="https://github.com/ddnet/ddnet/releases/download/v18.9.2/DDNet-18.9.2-linux_x86_64.tar.xz",
            decompress="tarxz", binary="DDNet-Server",
            ports=[8303],
            description="DDNet dedicated server",
            deps="curl ca-certificates",
        ),
        start_cmd="systemctl start ddnet",
        stop_cmd="systemctl stop ddnet",
        status_cmd="systemctl is-active ddnet",
        logs_cmd="journalctl -u ddnet -n 200 --no-pager",
        config_files=[f"{ROOT}/ddnet/autoexec_server.cfg"],
        notes="Drop custom maps into the maps/ subdirectory; they auto-load on server start.",
        tags=["official", "lightweight"],
    ),

    CatalogEntry(
        id="teeworlds",
        name="Teeworlds",
        category="2D platformer shooter",
        description="Free retro 2D platformer shooter — fast-paced, easy to mod, perfect for small community matches.",
        long_description=(
            "Teeworlds is a free, open-source 2D platformer shooter in the spirit of Quake and Worms. Players run, "
            "grapple, and shoot each other across small maps. The server is tiny, supports custom maps and rcon "
            "admin. Great lightweight pick for a friends server."
        ),
        icon="VIDEogame_ASSET",
        ram_mb=128, disk_mb=80, cpu_cores=0.25,
        ports=[8303],
        port_notes={"8303/udp": "Game packet stream"},
        homepage="https://teeworlds.com",
        license="zlib / BSD",
        install_method="apt",
        install_steps=_apt_steps("teeworlds", "teeworlds-server", "teeworlds", ports=[8303]),
        start_cmd="systemctl start teeworlds",
        stop_cmd="systemctl stop teeworlds",
        status_cmd="systemctl is-active teeworlds",
        logs_cmd="journalctl -u teeworlds -n 200 --no-pager",
        config_files=["/etc/teeworlds/server.cfg"],
        notes="Set rcon password + server name in /etc/teeworlds/server.cfg.",
        tags=["official", "lightweight"],
    ),

    # ============================ ARENA FPS ================================
    CatalogEntry(
        id="xonotic",
        name="Xonotic",
        category="Arena FPS",
        description="Free fast-paced arena FPS — bunny-hopping, weapon pickups, CTF, deathmatch. Quake-style.",
        long_description=(
            "Xonotic is a free, open-source arena FPS in the spirit of Quake. It features fast movement (bunny-"
            "hopping, strafe jumping), a wide arsenal of weapons, and modes like deathmatch, CTF, and Clan Arena. "
            "The dedicated server hosts 16+ player matches; supports custom maps and mutators."
        ),
        icon="GAMES",
        ram_mb=512, disk_mb=1024, cpu_cores=1.0,
        ports=[26000],
        port_notes={"26000/udp": "Game packet stream"},
        homepage="https://xonotic.org",
        license="GPLv2+",
        install_method="binary",
        install_steps=_binary_steps(
            "xonotic",
            url="https://dl.xonotic.org/xonotic-0.8.6.zip",
            decompress="zip", binary="Xonotic/server/xonotic-linux64-dedicated",
            ports=[26000],
            description="Xonotic dedicated server",
            deps="curl ca-certificates unzip",
        ),
        start_cmd="systemctl start xonotic",
        stop_cmd="systemctl stop xonotic",
        status_cmd="systemctl is-active xonotic",
        logs_cmd="journalctl -u xonotic -n 200 --no-pager",
        config_files=[f"{ROOT}/xonotic/server/server.cfg"],
        notes="Edit server.cfg for hostname, max players and map rotation.",
        tags=["official", "fps"],
    ),

    CatalogEntry(
        id="openarena",
        name="OpenArena",
        category="Arena FPS",
        description="Free open-source arena FPS based on Quake III Arena engine. Deathmatch, CTF, tournament.",
        long_description=(
            "OpenArena is a free, open-source arena FPS based on the ioquake3 engine (the open-sourced Quake III "
            "Arena code). Players fight in deathmatch, team deathmatch, CTF and tournament modes. The dedicated "
            "server is light and stable, supports custom maps and mods."
        ),
        icon="SPORTS_ESPORTS",
        ram_mb=256, disk_mb=500, cpu_cores=0.5,
        ports=[27960],
        port_notes={"27960/udp": "Game packet stream"},
        homepage="https://openarena.ws",
        license="GPLv2",
        install_method="apt",
        install_steps=_apt_steps("openarena", "openarena-server", "openarena-server", ports=[27960]),
        start_cmd="systemctl start openarena-server",
        stop_cmd="systemctl stop openarena-server",
        status_cmd="systemctl is-active openarena-server",
        logs_cmd="journalctl -u openarena-server -n 200 --no-pager",
        config_files=["/etc/openarena/server.cfg"],
        notes="Set rcon password and max clients in /etc/openarena/server.cfg.",
        tags=["official", "lightweight", "fps"],
    ),

    CatalogEntry(
        id="redeclipse",
        name="Red Eclipse",
        category="Arena FPS",
        description="Free open-source arena FPS with parkour movement. Deathmatch, CTF, survival, multiplayer.",
        long_description=(
            "Red Eclipse is a free, open-source arena FPS built on a heavily modified Cube 2 engine. It features "
            "parkour-style movement (wall-running, double jumping), configurable weapon loadouts and many modes "
            "(deathmatch, CTF, survival, bomber, ...). The dedicated server is single-binary and easy to run."
        ),
        icon="LOCAL_FIRE_DEPARTMENT",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[28800],
        port_notes={"28800/tcp": "Game + admin", "28800/udp": "Game packet stream"},
        homepage="https://redeclipse.net",
        license="zlib / CC-BY-SA",
        install_method="binary",
        install_steps=_binary_steps(
            "redeclipse",
            url="https://github.com/redeclipse/base/releases/download/v2.0.0/redeclipse_2.0.0_nix.tar.gz",
            decompress="tar.gz", binary="redeclipse_server.sh",
            ports=[28800],
            description="Red Eclipse dedicated server",
            deps="curl ca-certificates",
        ),
        start_cmd="systemctl start redeclipse",
        stop_cmd="systemctl stop redeclipse",
        status_cmd="systemctl is-active redeclipse",
        logs_cmd="journalctl -u redeclipse -n 200 --no-pager",
        config_files=[f"{ROOT}/redeclipse/config/servinit.cfg"],
        notes="Configure server name, password and game mode in config/servinit.cfg.",
        tags=["official", "fps"],
    ),

    CatalogEntry(
        id="assaultcube",
        name="AssaultCube",
        category="Tactical FPS",
        description="Free realistic tactical FPS — fast rounds, low hardware footprint, very light server.",
        long_description=(
            "AssaultCube is a free, open-source realistic tactical first-person shooter. Fast-paced rounds, a "
            "variety of weapons, and an extremely light dedicated server make it a great pick for a tiny VPS. "
            "Supports deathmatch, team deathmatch, CTF, coop and survival modes."
        ),
        icon="GAVEL",
        ram_mb=128, disk_mb=150, cpu_cores=0.25,
        ports=[28763],
        port_notes={"28763/udp": "Game packet stream", "28763/tcp": "Admin"},
        homepage="https://assault.cubers.net",
        license="AC + zlib",
        install_method="binary",
        install_steps=_binary_steps(
            "assaultcube",
            url="https://github.com/assaultcube/AC/releases/download/v1.3.0.2/AssaultCube_v1.3.0.2_Lockdown_Edition.tar.bz2",
            decompress="", binary="bin_unix/native_server",
            ports=[28763],
            description="AssaultCube dedicated server",
            deps="curl ca-certificates bzip2",
        ),
        start_cmd="systemctl start assaultcube",
        stop_cmd="systemctl stop assaultcube",
        status_cmd="systemctl is-active assaultcube",
        logs_cmd="journalctl -u assaultcube -n 200 --no-pager",
        config_files=[f"{ROOT}/assaultcube/config/server.cfg"],
        notes="Set admin password + max clients in config/server.cfg.",
        tags=["official", "lightweight", "fps"],
    ),

    CatalogEntry(
        id="sauerbraten",
        name="Cube 2: Sauerbraten",
        category="Arena FPS",
        description="Free open-source arena FPS with in-game 6-directional cube world editing. Fast matches.",
        long_description=(
            "Cube 2: Sauerbraten is a free, open-source arena FPS notable for its in-game 6-directional cube world "
            "editing — players can build the map during a match. Fast deathmatch and CTF gameplay; the server is "
            "tiny and ships in Debian repos."
        ),
        icon="CUBE",
        ram_mb=256, disk_mb=300, cpu_cores=0.5,
        ports=[28785, 28786],
        port_notes={"28785/udp": "Game traffic", "28786/udp": "Master server report"},
        homepage="https://sauerbraten.org",
        license="zlib / CC-BY-SA",
        install_method="apt",
        install_steps=_apt_steps("sauerbraten", "sauerbraten-server", "sauerbraten-server", ports=[28785, 28786]),
        start_cmd="systemctl start sauerbraten-server",
        stop_cmd="systemctl stop sauerbraten-server",
        status_cmd="systemctl is-active sauerbraten-server",
        logs_cmd="journalctl -u sauerbraten-server -n 200 --no-pager",
        config_files=["/etc/sauerbraten/server-init.cfg"],
        notes="Configure max clients and admin password in server-init.cfg.",
        tags=["official", "lightweight", "fps"],
    ),

    CatalogEntry(
        id="unvanquished",
        name="Unvanquished",
        category="Asymmetric FPS / RTS",
        description="Free open-source asymmetric FPS/RTS — humans with guns vs aliens. Daemon engine, multiplayer.",
        long_description=(
            "Unvanquished is a free, open-source asymmetric multiplayer FPS/RTS built on the Daemon engine. Two "
            "teams — humans with ranged weapons and aliens with melee evolution — fight across a strategic map. "
            "Each kill feeds a tech tree. Great choice for a community server."
        ),
        icon="AUDIOTRACK",
        ram_mb=512, disk_mb=800, cpu_cores=1.0,
        ports=[27666],
        port_notes={"27666/udp": "Game packet stream"},
        homepage="https://unvanquished.net",
        license="GPLv3 / CC-BY-SA",
        install_method="binary",
        install_steps=_binary_steps(
            "unvanquished",
            url="https://github.com/Unvanquished/Unvanquished/releases/download/v0.54.0/unvanquished_0.54.0.zip",
            decompress="zip", binary="unvanquished-server",
            ports=[27666],
            description="Unvanquished dedicated server",
            deps="curl ca-certificates unzip",
        ),
        start_cmd="systemctl start unvanquished",
        stop_cmd="systemctl stop unvanquished",
        status_cmd="systemctl is-active unvanquished",
        logs_cmd="journalctl -u unvanquished -n 200 --no-pager",
        config_files=[f"{ROOT}/unvanquished/config/server.cfg"],
        notes="Set server name, password and map rotation in config/server.cfg.",
        tags=["official", "fps"],
    ),

    CatalogEntry(
        id="ioquake3",
        name="Quake III (ioquake3)",
        category="Arena FPS",
        description="Open-source Quake III Arena engine — classic fast deathmatch, CTF, tournament. Free server.",
        long_description=(
            "ioquake3 is the open-source engine for Quake III Arena, the canonical arena FPS. Players need a copy of "
            "the Quake III pak files (the engine itself is free); the dedicated server hosts classic deathmatch, "
            "CTF, and tournament matches. Light, stable, and a nostalgia trip."
        ),
        icon="ROCKET_LAUNCH",
        ram_mb=128, disk_mb=200, cpu_cores=0.25,
        ports=[27960],
        port_notes={"27960/udp": "Game packet stream"},
        homepage="https://ioquake3.org",
        license="GPLv2",
        install_method="apt",
        install_steps=_apt_steps("ioquake3", "ioquake3-server", "ioquake3-server", ports=[27960]),
        start_cmd="systemctl start ioquake3-server",
        stop_cmd="systemctl stop ioquake3-server",
        status_cmd="systemctl is-active ioquake3-server",
        logs_cmd="journalctl -u ioquake3-server -n 200 --no-pager",
        config_files=["/etc/ioquake3/server.cfg"],
        notes="Players need the Quake III pak files in the baseq3 directory.",
        tags=["official", "lightweight", "fps"],
    ),

    CatalogEntry(
        id="openspades",
        name="OpenSpades",
        category="Voxel FPS",
        description="Free open-source Ace of Spades clone — voxel building + shooting. Coop and team modes.",
        long_description=(
            "OpenSpades is a free, open-source clone of Ace of Spades: a voxel-based multiplayer FPS where players "
            "build and destroy terrain while fighting. Combine Minecraft-like building with Quake-like combat. The "
            "server hosts up to 32 players; supports custom maps and a kill counter."
        ),
        icon="CONSTRUCTION",
        ram_mb=512, disk_mb=300, cpu_cores=1.0,
        ports=[32887],
        port_notes={"32887/udp": "Game packet stream", "32887/tcp": "Admin"},
        homepage="https://github.com/yvt/openspades",
        license="GPLv3",
        install_method="binary",
        install_steps=_binary_steps(
            "openspades",
            url="https://github.com/yvt/openspades/releases/download/v0.1.3/OpenSpades-0.1.3-linux-x86_64.tar.gz",
            decompress="tar.gz", binary="openspades",
            ports=[32887],
            description="OpenSpades dedicated server (pyspades)",
            deps="curl ca-certificates python3 python3-pip",
        ),
        start_cmd="systemctl start openspades",
        stop_cmd="systemctl stop openspades",
        status_cmd="systemctl is-active openspades",
        logs_cmd="journalctl -u openspades -n 200 --no-pager",
        config_files=[f"{ROOT}/openspades/config.txt"],
        notes="Uses the pyspades Python server. Drop maps in the /maps directory.",
        tags=["official", "fps", "voxel"],
    ),

    # ============================ 2D SANDBOX (Terraria) ====================
    CatalogEntry(
        id="terraria",
        name="Terraria (dedicated)",
        category="2D sandbox / adventure",
        description="2D action-adventure sandbox — dig, build, fight bosses. Free standalone dedicated server.",
        long_description=(
            "Terraria is a 2D action-adventure sandbox game. Players dig, build, fight bosses, and explore a "
            "procedurally generated world together. The dedicated server binary is FREE and standalone — it does NOT "
            "require Steam or a Terraria account to host. Players need a legitimate Terraria client to connect. The "
            "server supports custom worlds, password protection, and up to 16 players."
        ),
        icon="TERRAIN",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[7777],
        port_notes={"7777/tcp": "Game connections"},
        homepage="https://terraria.org",
        license="Commercial (free dedicated server)",
        install_method="binary",
        install_steps=[
            Step("Install dependencies",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y curl ca-certificates unzip libmono",
                 sudo=True),
            Step(f"Create install directory {ROOT}/terraria", mkdir_cmd(f"{ROOT}/terraria"), sudo=True),
            Step("Download Terraria dedicated server",
                 download_cmd(
                     "https://terraria.org/api/download/pc-server",
                     f"{ROOT}/terraria/terraria-server.zip", "zip"),
                 sudo=True),
            Step("Create systemd service 'terraria'",
                 systemd_unit("terraria", f"{ROOT}/terraria/TerrariaServer.bin.x86_64 -server",
                              working_dir=f"{ROOT}/terraria", description="Terraria dedicated server"),
                 sudo=True),
            Step("Open firewall port 7777", open_ports_cmd([7777]), sudo=True, ignore_failure=True),
            Step("Start terraria", "systemctl start terraria", sudo=True),
        ],
        start_cmd="systemctl start terraria",
        stop_cmd="systemctl stop terraria",
        status_cmd="systemctl is-active terraria",
        logs_cmd="journalctl -u terraria -n 200 --no-pager",
        config_files=[f"{ROOT}/terraria/serverconfig.txt"],
        notes="Generate a world with -autocreate, set password in serverconfig.txt.",
        tags=["official", "sandbox", "binary"],
    ),

    # ============================ ARTILLERY ================================
    CatalogEntry(
        id="hedgewars",
        name="Hedgewars",
        category="Artillery / turn-based",
        description="Free open-source Worms-style turn-based artillery game. Hedgehogs, ridiculous weapons, fun.",
        long_description=(
            "Hedgewars is a free, open-source turn-based artillery game in the style of Worms. Players command teams "
            "of hedgehogs armed with absurd weapons across destructible 2D maps. The dedicated server is tiny and "
            "ships in Debian repos — perfect for a friends league."
        ),
        icon="PETS",
        ram_mb=128, disk_mb=200, cpu_cores=0.25,
        ports=[46631],
        port_notes={"46631/tcp": "Game + lobby"},
        homepage="https://hedgewars.org",
        license="GPLv2+",
        install_method="apt",
        install_steps=_apt_steps("hedgewars", "hedgewars-server", "hedgewars-server", ports=[46631]),
        start_cmd="systemctl start hedgewars-server",
        stop_cmd="systemctl stop hedgewars-server",
        status_cmd="systemctl is-active hedgewars-server",
        logs_cmd="journalctl -u hedgewars-server -n 200 --no-pager",
        config_files=["/etc/hedgewars/hedgewars-server.cfg"],
        notes="Set the lobby name and admin password in hedgewars-server.cfg.",
        tags=["official", "lightweight"],
    ),

    # ============================ RACING ===================================
    CatalogEntry(
        id="supertuxkart",
        name="SuperTuxKart",
        category="Kart racer",
        description="Free open-source 3D kart racer. Tux, mascots, item-based chaos. Single + multiplayer modes.",
        long_description=(
            "SuperTuxKart is a free, open-source 3D kart racing game featuring Tux the penguin and other free/"
            "open-source mascots. The dedicated server hosts up to 8-player multiplayer races with items, battle "
            "modes, and soccer. The server is single-binary and supports addons."
        ),
        icon="SPORTS_MOTORSPORTS",
        ram_mb=512, disk_mb=500, cpu_cores=1.0,
        ports=[2757, 2758],
        port_notes={"2757/udp": "Game packet stream", "2758/tcp": "Server info + addons"},
        homepage="https://supertuxkart.net",
        license="GPLv3",
        install_method="binary",
        install_steps=_binary_steps(
            "supertuxkart",
            url="https://github.com/supertuxkart/stk-code/releases/download/1.4/SuperTuxKart-1.4-linux-x86_64.tar.xz",
            decompress="tarxz", binary="run_server.sh",
            ports=[2757, 2758],
            description="SuperTuxKart dedicated server",
            deps="curl ca-certificates libcurl4",
        ),
        start_cmd="systemctl start supertuxkart",
        stop_cmd="systemctl stop supertuxkart",
        status_cmd="systemctl is-active supertuxkart",
        logs_cmd="journalctl -u supertuxkart -n 200 --no-pager",
        config_files=[f"{ROOT}/supertuxkart/server_config.xml"],
        notes="Register a STK online account (free) for ranked servers, or run a LAN-only server.",
        tags=["official", "racing"],
    ),

    # ============================ ACTION RPG ===============================
    CatalogEntry(
        id="flarerpg",
        name="Flare (action RPG)",
        category="Action RPG",
        description="Free open-source 2D action RPG engine in the Diablo style. Moddable, single + multiplayer.",
        long_description=(
            "Flare (Flare-Engine) is a free, open-source 2D action RPG engine in the spirit of Diablo. The engine "
            "is moddable; the community game 'Flare: Empyrean Campaign' ships as a default. A simple network "
            "multiplayer mode (alpha) lets you co-op through the campaign."
        ),
        icon="SWORD_ROCKET",
        ram_mb=256, disk_mb=300, cpu_cores=0.5,
        ports=[25666],
        port_notes={"25666/tcp": "Co-op network play"},
        homepage="https://flarerpg.org",
        license="CC-BY-SA / GPLv3",
        install_method="apt",
        install_steps=_apt_steps("flare", "flare-game", "flare", ports=[25666]),
        start_cmd="systemctl start flare || flare-game",
        stop_cmd="systemctl stop flare || pkill -f flare",
        status_cmd="systemctl is-active flare",
        logs_cmd="journalctl -u flare -n 200 --no-pager",
        config_files=["/etc/flare/settings.txt"],
        notes="Multiplayer is alpha. Best run as a LAN co-op server.",
        tags=["official", "rpg"],
    ),

    # ============================ ROGUELIKE ================================
    CatalogEntry(
        id="nethack",
        name="NetHack (dgamelaunch)",
        category="Roguelike",
        description="Classic free open-source roguelike. Public server with dgamelaunch — watch + play in a browser.",
        long_description=(
            "NetHack is the classic free open-source roguelike game. A public NetHack server (with dgamelaunch) lets "
            "players log in over SSH/TELNET and play in a persistent world; other players can watch live games. "
            "The server is famously light and has run for decades on minimal hardware."
        ),
        icon="SKULL",
        ram_mb=128, disk_mb=100, cpu_cores=0.25,
        ports=[23],
        port_notes={"23/tcp": "Telnet login (ssh optional)"},
        homepage="https://nethack.org",
        license="NetHack General Public License",
        install_method="apt",
        install_steps=_apt_steps("nethack", "nethack-server", "nethack-server", ports=[23]),
        start_cmd="systemctl start nethack-server",
        stop_cmd="systemctl stop nethack-server",
        status_cmd="systemctl is-active nethack-server",
        logs_cmd="journalctl -u nethack-server -n 200 --no-pager",
        config_files=["/etc/nethack/sysconf"],
        notes="Players log in with telnet YOUR-SERVER then 'play'. Watch live games with the dgamelaunch menu.",
        tags=["official", "lightweight", "roguelike"],
    ),

    # ============================ NEW ADDITIONS ============================

    CatalogEntry(
        id="bzflag",
        name="BZFlag",
        category="Multiplayer tank battle",
        description="Classic free multiplayer 3D tank battle. Run a bzfs server for your friends.",
        long_description=(
            "BZFlag is a classic free, open-source multiplayer 3D tank battle game that has been running since "
            "1993. Players drive tanks around a 3D battlefield, shooting each other and capturing flags. The "
            "dedicated server (bzfs) is extremely light and can host dozens of players on a tiny VPS. "
            "Custom maps, game modes (capture-the-flag, rabbit chase), and admin controls make it a great "
            "pick for a friends-group game night."),
        icon="SMART_TOY",
        ram_mb=128, disk_mb=50, cpu_cores=0.5,
        ports=[5154],
        port_notes={"5154/udp": "Game traffic"},
        homepage="https://bzflag.org",
        license="LGPL-2.1 / MPL-2.0",
        install_method="apt",
        install_steps=[
            Step("Install BZFlag server",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y bzflag-server",
                 sudo=True),
            Step(f"Create data directory {ROOT}/bzflag", mkdir_cmd(f"{ROOT}/bzflag"), sudo=True),
            Step("Create systemd service 'bzflag'",
                 systemd_unit("bzflag", "/usr/games/bzfs",
                              working_dir=f"{ROOT}/bzflag", description="BZFlag dedicated server (bzfs)"),
                 sudo=True),
            Step("Open firewall port 5154/udp",
                 "ufw allow 5154/udp 2>/dev/null; "
                 "ufw status 2>/dev/null | grep -q 'Status: active' || yes | ufw enable",
                 sudo=True, ignore_failure=True),
            Step("Start bzflag", "systemctl start bzflag", sudo=True),
            Step("Verify: service is active", "systemctl is-active bzflag", sudo=False),
        ],
        start_cmd="systemctl start bzflag",
        stop_cmd="systemctl stop bzflag",
        status_cmd="systemctl is-active bzflag",
        logs_cmd="journalctl -u bzflag -n 200 --no-pager",
        config_files=[f"{ROOT}/bzflag/bzfs.conf"],
        notes="bzfs runs on UDP 5154 with sane defaults. For custom maps/rules/admin passwords, create bzfs.conf "
              "in the install dir and edit the systemd unit to pass `-conf /opt/takvps-games/bzflag/bzfs.conf` "
              "(use the Manage dialog → Open in editor).",
        tags=["official", "lightweight"],
    ),

    CatalogEntry(
        id="armagetronad",
        name="Armagetron Advanced",
        category="Tron lightcycle",
        description="Free open-source Tron-style lightcycle game. Walls, arenas, fast multiplayer rounds.",
        long_description=(
            "Armagetron Advanced is a free open-source multiplayer game inspired by the lightcycle scenes from "
            "Tron. Players ride lightcycles that leave walls behind them; the last rider alive wins. The "
            "dedicated server (armagetronad-dedicated) is light and supports custom maps, sumo/fortress modes, "
            "team play, and a built-in chat. A fun, fast, low-resource game server for a community."),
        icon="GRID_VIEW",
        ram_mb=128, disk_mb=50, cpu_cores=0.5,
        ports=[4534],
        port_notes={"4534/udp": "Game traffic"},
        homepage="https://www.armagetronad.org",
        license="GPLv2",
        install_method="apt",
        install_steps=[
            Step("Install Armagetron Advanced dedicated server",
                 "DEBIAN_FRONTEND=noninteractive apt-get update -qq && "
                 "DEBIAN_FRONTEND=noninteractive apt-get install -y armagetronad-dedicated",
                 sudo=True),
            Step(f"Create data directory {ROOT}/armagetronad", mkdir_cmd(f"{ROOT}/armagetronad"), sudo=True),
            Step("Create systemd service 'armagetronad'",
                 systemd_unit("armagetronad", "/usr/games/armagetronad-dedicated",
                              working_dir=f"{ROOT}/armagetronad",
                              description="Armagetron Advanced dedicated server"),
                 sudo=True),
            Step("Open firewall port 4534/udp",
                 "ufw allow 4534/udp 2>/dev/null; "
                 "ufw status 2>/dev/null | grep -q 'Status: active' || yes | ufw enable",
                 sudo=True, ignore_failure=True),
            Step("Start armagetronad", "systemctl start armagetronad", sudo=True),
            Step("Verify: service is active", "systemctl is-active armagetronad", sudo=False),
        ],
        start_cmd="systemctl start armagetronad",
        stop_cmd="systemctl stop armagetronad",
        status_cmd="systemctl is-active armagetronad",
        logs_cmd="journalctl -u armagetronad -n 200 --no-pager",
        config_files=[f"{ROOT}/armagetronad/autoexec.cfg"],
        notes="The dedicated server binds UDP 4534. Settings live in /etc/armagetronad/ and the working dir's "
              "autoexec.cfg (server name, cycle speed, game mode, admin). Edit via Manage → Open in editor.",
        tags=["official", "lightweight"],
    ),
]


# ---------------------------------------------------------------------------
# Lookup + categories
# ---------------------------------------------------------------------------

def by_id(entry_id: str) -> CatalogEntry | None:
    for e in CATALOG:
        if e.id == entry_id:
            return e
    return None


def categories() -> list[str]:
    """All category names in catalog order (no duplicates)."""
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
