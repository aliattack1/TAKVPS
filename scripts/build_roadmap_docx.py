"""Build the TakVPS feature roadmap .docx (grounded in the real codebase).

Uses python-docx (clean internal-style report — no client cover recipe).
Output: download/takvps-roadmap.docx
"""
from __future__ import annotations

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Cm, Pt, RGBColor

OUT = "/home/z/my-project/download/takvps-roadmap.docx"

# Palette (matches the app's dark/indigo vibe)
INK = RGBColor(0x0B, 0x0F, 0x19)
ACCENT = RGBColor(0x3D, 0x5A, 0xFF)   # indigo
MUTED = RGBColor(0x5B, 0x63, 0x73)
GREEN = RGBColor(0x1B, 0x8E, 0x3E)
AMBER = RGBColor(0xB2, 0x6A, 0x00)
RED = RGBColor(0xC0, 0x39, 0x2B)

BODY_FONT = "Calibri"


# ---------- helpers ----------
def set_font(run, size=11, bold=False, color=INK, italic=False, name=BODY_FONT):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    # ensure east-asian fallback uses same font
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), name)


def shade(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def add_para(doc, text, size=11, bold=False, color=INK, italic=False,
             align=None, space_after=6, space_before=0, indent=None):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing = 1.25
    if indent is not None:
        pf.left_indent = Cm(indent)
    r = p.add_run(text)
    set_font(r, size=size, bold=bold, color=color, italic=italic)
    return p


def add_heading(doc, text, level=1):
    sizes = {0: 22, 1: 15, 2: 13}
    colors = {0: ACCENT, 1: ACCENT, 2: INK}
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_font(r, size=sizes[level], bold=True, color=colors[level])
    # thin rule under H1
    if level == 1:
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "4")
        bottom.set(qn("w:color"), "3D5AFF")
        pbdr.append(bottom)
        pPr.append(pbdr)
    return p


def _row_no_split(row):
    """Prevent a table row from breaking across a page boundary."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _row_header_repeat(row):
    """Mark a row as a repeating header (repeats on each continuation page)."""
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_table(doc, headers, rows, col_widths_cm=None, header_fill="3D5AFF"):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.style = "Table Grid"
    t.autofit = False
    # header
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(h)
        set_font(r, size=10, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        shade(hdr[i], header_fill)
    # body
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
            # allow (text, color) tuples for status cells
            if isinstance(val, tuple):
                txt, col = val
            else:
                txt, col = val, INK
            r = p.add_run(str(txt))
            set_font(r, size=9.5, color=col, bold=False)
    if col_widths_cm:
        for i, w in enumerate(col_widths_cm):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    # Keep rows intact across page breaks and repeat the header row.
    _row_no_split(t.rows[0])
    _row_header_repeat(t.rows[0])
    for row in t.rows[1:]:
        _row_no_split(row)
    return t


def status(s):
    return {"GAP": ("GAP", RED), "PARTIAL": ("PARTIAL", AMBER),
            "EXISTS": ("EXISTS", GREEN)}.get(s, (s, INK))


def tier(t):
    return {"1": ("Phase 1", GREEN), "2": ("Phase 2", AMBER),
            "3": ("Phase 3", MUTED)}.get(t, (t, INK))


# ---------- build ----------
doc = Document()
# page margins
for s in doc.sections:
    s.top_margin = Cm(2.2)
    s.bottom_margin = Cm(2.2)
    s.left_margin = Cm(2.4)
    s.right_margin = Cm(2.2)

# base style
normal = doc.styles["Normal"]
normal.font.name = BODY_FONT
normal.font.size = Pt(11)
normal.font.color.rgb = INK
normal.paragraph_format.line_spacing = 1.25

# ---- Title block ----
add_para(doc, "TakVPS — Feature Roadmap & New Tool Categories",
         size=22, bold=True, color=ACCENT, space_after=2)
add_para(doc, "Grounded in the current codebase · prepared 2026-12-02",
         size=10.5, color=MUTED, italic=True, space_after=10)

# ---- 1. Executive summary ----
add_heading(doc, "1. Executive summary", 1)
add_para(doc,
    "TakVPS is already a mature VPS-management app: 34 tools in the hub plus a streaming "
    "AI assistant, spanning the full lifecycle of a server — packages, services, Docker, "
    "Nginx, reverse proxies, WireGuard, Kubernetes, four one-tap installer catalogs "
    "(game servers, self-hosted apps, mail, static + dynamic sites), and operational "
    "tooling for health, disk, databases, backups, alerts, logs, firewall, processes, "
    "network, users, tunnels, fleet, terminal, files and editor. The installer framework "
    "alone now covers 30 games, 94 self-hosted apps, 7 mail stacks and 12 site generators.")
add_para(doc,
    "Because the surface is already broad, this roadmap deliberately avoids re-inventing "
    "capabilities that exist. Instead it targets eleven genuine gaps found by reading "
    "every tool's page and service module, then proposes six new tool categories and five "
    "feature improvements, ranked by impact-to-effort ratio into three phases. The single "
    "highest-leverage theme is closing the reliability loop: alerts that actually reach "
    "you off-app, backups that leave the server, and a one-tap hardening flow — three "
    "things every production VPS needs that TakVPS does not yet provide.")

# ---- 2. Current state at a glance ----
add_heading(doc, "2. Current state at a glance", 1)
add_table(doc,
    ["Area", "Count / status", "Notes"],
    [
        ["Tools in hub", "34 + AI chat", "Tools hub + streaming assistant with tool/risk gating"],
        ["Self-hosted apps catalog", "94 entries", "Single-container Docker, 12 categories incl. Database"],
        ["Game servers catalog", "30 entries", "apt / binary / Docker / systemd across genres"],
        ["Mail stacks catalog", "7 entries", "Mailcow, Mailu, Stalwart, Maddy, Postfix stack, Postal, DMS"],
        ["Site deployers", "12 generators", "11 static SSGs + Django dynamic-app (gunicorn)"],
        ["Operational tools", "broad", "Health, disk, backups, alerts, logs, firewall, fleet, terminal…"],
        ["Installer framework", "shared", "CatalogEntry + InstallerWizard + runsheet + manage dialog"],
    ],
    col_widths_cm=[4.2, 3.4, 9.0])

# ---- 3. How derived ----
add_heading(doc, "3. How this roadmap was derived", 1)
add_para(doc,
    "Each of the 34 tools was read (its page in ui/pages/ and service module in services/) "
    "and summarised to one line of real capability. Then twelve candidate gaps were tested "
    "against the actual source — for example, services/risk.py was opened to confirm it is a "
    "command-risk classifier (safe/writes/destructive/dangerous) and not a security-hardening "
    "engine; services/alerts.py was opened to confirm its on_alert callback is the only fan-out "
    "point and that ui/context.py's system_notify hook is a no-op stub; services/backups.py was "
    "grepped for s3, b2, rclone, sftp, boto3 and returned nothing. The table below records the "
    "verdict per capability and the file that was checked, so every claim here is traceable.")

# ---- 4. Gap analysis ----
add_heading(doc, "4. Gap analysis (verified against source)", 1)
add_table(doc,
    ["Capability", "Status", "Checked", "Finding"],
    [
        ["SSL/TLS certificate manager", status("PARTIAL"), "nginx.py, reverse_proxy.py",
         "Issues new certs via certbot --nginx; no listing, no expiry view, no renew button, no pre-expiry alert"],
        ["DNS records manager (provider API)", status("GAP"), "services/ (no dns module), mail_server.py",
         "mail_server only generates MX/SPF/DKIM/DMARC text; no Cloudflare/Route53/Porkbun API integration"],
        ["Multi-container stack composer", status("GAP"), "selfhosted.py, docker.py, installplan.py",
         "Each catalog entry is one docker run; no way to author an app+DB+cache compose from scratch"],
        ["Security hardening checklist", status("GAP"), "risk.py, health.py, firewall.py",
         "risk.py = command classifier; health = metrics; no fail2ban / SSH-key-only / auto-updates / rkhunter"],
        ["Provisioning / config profiles", status("GAP"), "packs.py, installplan.py, connections.py",
         "packs exports snippets only; nothing records a server's tools+instances+cron as a replayable profile"],
        ["Outbound alert channels", status("GAP"), "alerts.py, context.py",
         "on_alert exists but system_notify is a stub; alerts show only while the app is open"],
        ["Off-server backup destinations", status("GAP"), "backups.py",
         "tar -czf to a server folder + download; no S3 / B2 / SFTP / rclone / MinIO destination"],
        ["Public status page", status("GAP"), "ui/, services/",
         "None; Uptime Kuma is only an installable app, not a built-in fed by monitor/alerts"],
        ["First-run onboarding wizard", status("GAP"), "chat.py",
         "Only the AI chat 3-tip tour; no guided secure-a-fresh-server flow"],
        ["Catalog search / filter", status("EXISTS"), "installer_wizard.py",
         "Already has a Search field + category grouping across 94 entries — no change needed"],
        ["Per-instance HTTP health probe", status("GAP"), "installer_wizard.py, selfhosted.py",
         "Status tab checks docker inspect / systemctl only; no curl of the app's HTTP port"],
        ["Bulk instance operations", status("GAP"), "installer_wizard.py, backups.py",
         "Only read-only status refresh across instances; no update-all / restart-all / backup-all"],
    ],
    col_widths_cm=[4.6, 1.7, 3.7, 6.6])
add_para(doc, "Of the twelve, one already exists (catalog search) and one is partial "
              "(cert issuance); the remaining ten are real openings for new value.",
         size=10, italic=True, color=MUTED, space_before=4)

# ---- 5. New tool categories ----
add_heading(doc, "5. Proposed new tool categories", 1)
add_para(doc,
    "Six new top-level tools, each fitting the app's established pattern (a catalog of "
    "actions + the shared InstallerWizard + runsheet, or a focused manager page). They are "
    "ordered by recommended priority, not alphabetically.")

add_heading(doc, "5.1  Hardening — security checklist (new category)", 2)
add_para(doc,
    "A one-tap security-hardening tool built exactly like the self-hosted app catalog: a "
    "list of CatalogEntry actions, each with install_steps that apply a concrete fix. "
    "Actions: install + enable fail2ban with sane SSH jails; switch SSH to key-only "
    "(PasswordAuthentication no, PermitRootLogin no) with a rollback snapshot; enable "
    "unattended-upgrades for security patches; install rkhunter/chkrootkit and run a scan; "
    "audit listening ports against the firewall; set a strong UFW default policy. Each "
    "entry shows the risk it removes and is reversible. Reuses the wizard and runsheet "
    "verbatim — no new UI primitives. Effort: medium. Impact: high (every production VPS "
    "needs this; today the app can monitor a breach but not prevent one).")

add_heading(doc, "5.2  Certificates — SSL/TLS manager (new category)", 2)
add_para(doc,
    "Promote certificate handling out of the Nginx page into its own tool. List every cert "
    "on the server (certbot certificates + a scan of /etc/letsencrypt/live and Caddy's "
    "store), show issuer, domains, and days-to-expiry sorted by soonest, with a Renew "
    "button and a one-tap 'issue a new cert for this domain'. Wire expiry into the alerts "
    "engine (≤14 days → warning, ≤3 → critical) so renewals never slip. Caddy auto-renews, "
    "but nginx + manual + mail TLS certs do not, and there is currently no way to see them "
    "in one place. Effort: medium. Impact: medium-high (closes the partial gap; prevents "
    "the most common self-hosted outage — an expired cert).")

add_heading(doc, "5.3  DNS — records manager (new category)", 2)
add_para(doc,
    "A DNS records tool that talks to provider APIs (Cloudflare, Route53, Porkbun, "
    "Namecheap) to list, create and update records. This closes the loop the mail and "
    "self-hosted tools already half-open: mail_server generates the exact MX/SPF/DKIM/DMARC "
    "records but tells the user 'the app can't publish DNS for you'. With a DNS tool, the "
    "post-install step becomes 'publish these N records → Apply' instead of 'go to your "
    "registrar'. Store provider tokens in the existing secrets vault. Effort: medium-high "
    "(one adapter per provider, but each is a thin HTTP client). Impact: high (removes the "
    "single most tedious manual step in self-hosting mail and apps).")

add_heading(doc, "5.4  Stacks — multi-container composer (new category)", 2)
add_para(doc,
    "Today every self-hosted app installs as one container; apps that need a database "
    "(Nextcloud, Outline, Redmine, Wallabag) either run on SQLite or expect you to provision "
    "Postgres/MariaDB/Redis separately and wire env vars by hand. A Stacks tool authors a "
    "multi-service compose.yaml from a template (app + db + cache), creates the network, "
    "and brings the whole stack up as one manageable unit with one lifecycle (start/stop/"
    "logs/back-up-all). Ship 8–10 curated stacks (Nextcloud+Postgres+Redis, Outline+Postgres, "
    "Mastodon+Postgres+Redis, n8n+Postgres, …). Effort: high (new data model + UI). Impact: "
    "high (unlocks the production-grade deployments the single-container model can't express).")

add_heading(doc, "5.5  Profiles — server provisioning & replay (new category)", 2)
add_para(doc,
    "Capture a server's installed tools, instances, cron jobs, snippets and env as a "
    "replayable profile, then apply that profile to a fresh server in one action. This "
    "turns the fleet page from a read-only dashboard into a provisioning system: build "
    "the ideal 'web-tier' or 'game-host' server once, then stamp out copies. Builds on "
    "packs.py (today command-bundles only) and installplan.py (per-run, not saved). Effort: "
    "high. Impact: high for anyone running more than one server; medium otherwise.")

add_heading(doc, "5.6  Status page — public (new category)", 2)
add_para(doc,
    "A lightweight hosted status page fed by the existing monitor and alerts engines: a "
    "static HTML page (served by Caddy/nginx) listing your services and their up/down "
    "state plus incident history, generated from the app's own checks. Lower priority than "
    "the above five — it is polish rather than a reliability gap — but it is a natural "
    "extension of monitoring and a frequent ask for self-hosters with public services. "
    "Effort: medium. Impact: low-medium.")

# ---- 6. Feature improvements ----
add_heading(doc, "6. Feature improvements to existing tools", 1)
add_para(doc,
    "Five smaller upgrades that materially raise the value of tools already shipped, "
    "without introducing new top-level categories.")

add_heading(doc, "6.1  Outbound alert channels (alerts)", 2)
add_para(doc,
    "Wire AlertEngine.on_alert to real delivery: Telegram, Discord, ntfy, Pushover, email "
    "(SMTP), and generic webhooks, configured per-server in settings. Today alerts show "
    "only inside the app while it is open — which defeats the purpose of an alert. The "
    "plumbing already exists (on_alert callback; system_notify is a no-op stub awaiting "
    "implementation). Each channel is a small async HTTP POST. Effort: medium. Impact: "
    "high — this is the single biggest reliability win for the least new surface area.")

add_heading(doc, "6.2  Off-server backup destinations (backups)", 2)
add_para(doc,
    "Extend backups.py beyond local tar + phone download: add destination adapters for "
    "S3 (and S3-compatible: B2, MinIO, R2), SFTP, and rclone (which covers everything "
    "else). A backup that stays on the server it backs up is not a backup. Let the user "
    "pick a destination per scheduled job, with retention and a restore-from-remote path. "
    "Effort: medium. Impact: high (closes the most dangerous reliability gap).")

add_heading(doc, "6.3  Per-instance HTTP health probes (manage dialog)", 2)
add_para(doc,
    "The manage dialog's Status tab currently checks container running-state (docker "
    "inspect .State.Running) or systemd active-state — a container can be 'running' while "
    "the app inside returns 502. Add an HTTP probe: curl -fsS the app's mapped port on "
    "127.0.0.1 and show the status code + latency, for any catalog entry that declares a "
    "web port. Effort: low. Impact: medium (turns 'is the process up' into 'is the service "
    "actually serving').")

add_heading(doc, "6.4  Bulk instance operations (installer wizard)", 2)
add_para(doc,
    "Add multi-select + bulk actions across one tool's instances: update-all (pull + "
    "recreate for Docker entries), restart-all, backup-all (feed each instance's data dir "
    "to the backups tool), and stop-all. Today only a read-only status refresh runs across "
    "instances. Effort: low-medium. Impact: medium (matters most once a server runs 10+ "
    "containers, which the 94-app catalog makes realistic).")

add_heading(doc, "6.5  Certificate expiry alerts + first-run onboarding", 2)
add_para(doc,
    "Two small bundlings. (a) Certificate expiry alerts: once the Certificates tool exists, "
    "register a check with the alerts engine (≤14 d warning, ≤3 d critical) so renewals "
    "never slip. (b) First-run onboarding wizard: a guided, skippable flow that sequences "
    "the existing standalone tools — update packages → enable firewall → harden SSH → "
    "install fail2ban → set up unattended-upgrades → take a baseline backup — turning the "
    "first session on a fresh VPS from a menu of 34 tiles into a 6-step checklist. Effort: "
    "medium. Impact: medium (chiefly onboarding + retention of new users).")

# ---- 7. Priority matrix ----
add_heading(doc, "7. Priority matrix", 1)
add_para(doc,
    "Every idea above, scored on effort and impact and assigned to a phase. Tier 1 = "
    "highest impact-to-effort ratio and do first; Tier 3 = largest builds or lower payoff.",
    space_after=6)
add_table(doc,
    ["Idea", "Type", "Effort", "Impact", "Phase"],
    [
        ["Outbound alert channels", "Feature", "Medium", "High", tier("1")],
        ["Security hardening checklist", "New category", "Medium", "High", tier("1")],
        ["Off-server backup destinations", "Feature", "Medium", "High", tier("1")],
        ["SSL/TLS certificate manager", "New category", "Medium", "Med-High", tier("2")],
        ["Per-instance HTTP health probes", "Feature", "Low", "Medium", tier("2")],
        ["Bulk instance operations", "Feature", "Low-Med", "Medium", tier("2")],
        ["DNS records manager", "New category", "Med-High", "High", tier("2")],
        ["Multi-container stack composer", "New category", "High", "High", tier("3")],
        ["Provisioning / config profiles", "New category", "High", "High", tier("3")],
        ["First-run onboarding wizard", "Feature", "Medium", "Medium", tier("3")],
        ["Public status page", "New category", "Medium", "Low-Med", tier("3")],
    ],
    col_widths_cm=[5.6, 2.7, 2.0, 2.0, 2.2])

# ---- 8. Recommended roadmap ----
add_heading(doc, "8. Recommended roadmap", 1)
add_para(doc,
    "A phased sequence that front-loads reliability and ships visible new categories early.")
add_heading(doc, "Phase 1 — close the reliability loop", 2)
add_para(doc,
    "1. Outbound alert channels (Telegram/Discord/ntfy/email/webhook). "
    "2. Security Hardening tool — new category, reuses the installer wizard. "
    "3. Off-server backup destinations (S3/B2/SFTP/rclone). "
    "All three are medium effort, high impact, and each makes the existing tools "
    "meaningfully safer to rely on in production.")
add_heading(doc, "Phase 2 — extend existing tools + the obvious new category", 2)
add_para(doc,
    "4. Certificates tool (new category) + expiry alerts. "
    "5. Per-instance HTTP health probes + bulk instance operations. "
    "6. DNS records manager (new category) — closes the mail/self-hosted DNS loop.")
add_heading(doc, "Phase 3 — the bigger builds", 2)
add_para(doc,
    "7. Stacks — multi-container composer (app+DB+cache). "
    "8. Profiles — replayable server provisioning. "
    "9. First-run onboarding wizard. "
    "10. Public status page. These are larger investments best undertaken once the "
    "Phase-1 reliability gaps are closed and the user base is bigger.")

# ---- 9. Closing ----
add_heading(doc, "9. Next step", 1)
add_para(doc,
    "Each item is sized to be implementable in a single working session following the "
    "established pattern (service module + page + registration in ui/pages/tools.py + "
    "tests + headless render + rebuild zip + push + CI). The recommendation is to start "
    "with Phase 1 — alert channels, the Hardening tool, and off-server backup destinations "
    "— because together they turn TakVPS from a tool that monitors and installs into one "
    "that actively keeps a production server safe. Say which to build and I will implement "
    "it end-to-end in one session.")

doc.save(OUT)
print("saved:", OUT)
print("paragraphs:", len(doc.paragraphs), "tables:", len(doc.tables))
