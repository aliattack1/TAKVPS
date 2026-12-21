"""Public status page generator: a self-contained, responsive HTML page fed
by the app's own service checks, deployable to Caddy or nginx.

Not 24/7 monitoring — the page is a static snapshot the user generates on
demand (or via cron) from the services they watch in Alerts. It lists each
service and its up/down state with a colored overall banner, suitable for
linking from a company docs page or sharing with a team.
"""
from __future__ import annotations

import html
import time

from services.runner import Step
from services.service_installer import mkdir_cmd


def generate_html(title: str, services: list[tuple[str, str]], updated: str = "",
                  uptime_lines: list[str] | None = None) -> str:
    """Pure: build a responsive self-contained status page.

    `services` is a list of (name, state) where state is 'active' / anything
    else (treated as down).
    `uptime_lines` (v5 #10): optional 30-day uptime lines rendered under the
    service list — e.g. "example: 99.2% (30d, 213 probes)". None = hidden.
    """
    title = title or "Service status"
    updated = updated or time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime())
    overall_ok = all(s == "active" for _, s in services) if services else True
    banner = ("All systems operational" if overall_ok else "Some services are down")
    banner_class = "ok" if overall_ok else "down"
    rows = "\n".join(
        f'<li class="svc {"up" if st == "active" else "down"}">'
        f'<span class="dot"></span><span class="name">{html.escape(n)}</span>'
        f'<span class="state">{html.escape(st)}</span></li>'
        for n, st in services)
    uptime_html = ""
    if uptime_lines:
        ups = "\n".join(
            f'<li class="uprow"><span class="uname">{html.escape(ln.split(":")[0])}</span>'
            f'<span class="upct">{html.escape(ln.split(":", 1)[1].strip())}</span></li>'
            for ln in uptime_lines)
        uptime_html = (f'<h2>30-day uptime</h2><ul class="uptimes">{ups}</ul>')
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root {{--ok:#1b8e3e;--down:#c0392b;--ink:#0b0f19;--muted:#5b6373;--bg:#f5f6f8;--card:#fff;}}
  * {{box-sizing:border-box;}}
  body {{margin:0;font:16px/1.5 system-ui,Segoe UI,sans-serif;background:var(--bg);color:var(--ink);}}
  .wrap {{max-width:640px;margin:0 auto;padding:24px 16px;}}
  h1 {{font-size:clamp(1.3rem,4vw,1.8rem);margin:0 0 4px;}}
  .updated {{color:var(--muted);font-size:13px;margin-bottom:20px;}}
  .banner {{padding:16px;border-radius:12px;font-weight:600;text-align:center;margin-bottom:20px;color:#fff;}}
  .banner.ok {{background:var(--ok);}}
  .banner.down {{background:var(--down);}}
  ul {{list-style:none;margin:0;padding:0;}}
  .svc {{display:flex;align-items:center;gap:12px;background:var(--card);padding:14px 16px;border-radius:10px;margin-bottom:8px;box-shadow:0 1px 2px rgba(0,0,0,.04);}}
  .dot {{width:12px;height:12px;border-radius:50%;flex:0 0 auto;}}
  .svc.up .dot {{background:var(--ok);}}
  .svc.down .dot {{background:var(--down);}}
  .name {{flex:1 1 auto;font-weight:500;word-break:break-word;}}
  .state {{color:var(--muted);font-size:13px;text-transform:capitalize;}}
  h2 {{font-size:15px;margin:22px 0 10px;}}
  .uptimes {{list-style:none;margin:0;padding:0;}}
  .uprow {{display:flex;justify-content:space-between;gap:12px;background:var(--card);padding:10px 16px;border-radius:10px;margin-bottom:6px;font-size:13px;box-shadow:0 1px 2px rgba(0,0,0,.04);}}
  .uname {{font-weight:500;word-break:break-word;}}
  .upct {{color:var(--muted);}}
</style>
</head>
<body>
  <div class="wrap">
    <h1>{html.escape(title)}</h1>
    <div class="updated">Updated {html.escape(updated)}</div>
    <div class="banner {banner_class}">{html.escape(banner)}</div>
    <ul>{rows}</ul>
    {uptime_html}
  </div>
</body>
</html>"""


def deploy_steps(html_content: str, dest_dir: str, filename: str,
                 domain: str = "", use_caddy: bool = True) -> list[Step]:
    """Write the HTML to <dest_dir>/<filename> and (if domain given) add a
    Caddy or nginx site block serving it, then reload."""
    import shlex
    q = shlex.quote
    path = f"{dest_dir.rstrip('/')}/{filename}"
    write = (f"cat > {q(path)} <<'TAKVPS_HTML'\n{html_content}\nTAKVPS_HTML")
    steps = [
        Step(f"Create web root {dest_dir}", mkdir_cmd(dest_dir), sudo=True),
        Step(f"Write {filename}", write, sudo=True),
    ]
    if domain:
        if use_caddy:
            block = (f"{domain} {{\n  root * {q(dest_dir)}\n  file_server\n}}\n")
            steps.append(Step(f"Add Caddy site block for {domain}",
                              f"cat > /etc/caddy/Caddyfile.d/{q(domain)}.caddy <<'TAKVPS_CAD'\n{block}TAKVPS_CAD",
                              sudo=True))
            steps.append(Step("Reload Caddy", "systemctl reload caddy", sudo=True, ignore_failure=True))
        else:
            block = (f"server {{\n  listen 80;\n  server_name {domain};\n"
                     f"  root {dest_dir};\n  index {filename};\n}}\n")
            steps.append(Step(f"Add nginx server block for {domain}",
                              f"cat > /etc/nginx/sites-available/{q(domain)} <<'TAKVPS_NGX'\n{block}TAKVPS_NGX"
                              f" && ln -sf /etc/nginx/sites-available/{q(domain)} /etc/nginx/sites-enabled/{q(domain)}",
                              sudo=True))
            steps.append(Step("Test + reload nginx", "nginx -t && systemctl reload nginx",
                              sudo=True, ignore_failure=True))
    return steps
