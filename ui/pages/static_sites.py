"""Static Site Deployer page.

Differs from the other three tools: installing a "site" requires the
user to supply the repo URL, branch, domain, and web server choice
(Caddy vs nginx) before the install pipeline runs. We feed those via
the shared wizard's `deploy_form` + `build_steps` hooks.
"""
from __future__ import annotations

from typing import Callable, Optional

import flet as ft

from services import static_sites as SS
from services.runner import Step
from services.service_installer import CatalogEntry
from ui import theme
from ui.components.common import toast
from ui.components.installer_wizard import wizard_page
from ui.context import AppContext


def _make_deploy_form(entry: CatalogEntry, fields: list[ft.Control],
                      _t: Callable[[str], str]) -> "callable":
    """Append form fields to `fields` and return a collector that reads them.

    ``_t`` is the wizard's translate function so labels follow the user's
    language (the app defaults to Persian).
    """
    page_ref: list = []
    name_f = ft.TextField(label=_t("Site name (slug)"), hint_text="my-blog",
                          value="my-site", autofocus=True, border_radius=theme.RADIUS_MD)
    repo_f = ft.TextField(label=_t("Git repo URL"),
                          hint_text="https://github.com/me/my-site.git",
                          border_radius=theme.RADIUS_MD)
    branch_f = ft.TextField(label=_t("Branch / tag"), value="main",
                            border_radius=theme.RADIUS_MD)
    domain_f = ft.TextField(label=_t("Domain (Caddy auto-HTTPS / nginx server_name)"),
                            hint_text="my-site.example.org",
                            border_radius=theme.RADIUS_MD)
    web_dd = ft.Dropdown(label=_t("Web server"), value="caddy",
                         options=[ft.DropdownOption(key="caddy", text=_t("Caddy (auto-HTTPS via Let's Encrypt)")),
                                  ft.DropdownOption(key="nginx", text=_t("nginx (HTTP only, manual HTTPS)"))])
    fields.extend([
        ft.Container(height=4),
        ft.Text(_t("Deploy settings"), size=13, weight=ft.FontWeight.W_600),
        name_f, repo_f, branch_f, domain_f, web_dd,
        ft.Text(_t("Caddy fetches a real Let's Encrypt cert automatically if the domain points here and port 80 is open. "
                   "For a local test, set the domain to localhost:2015 (no cert)."),
                size=11, opacity=0.7),
    ])

    def collect() -> Optional[dict]:
        name = (name_f.value or "").strip()
        repo = (repo_f.value or "").strip()
        branch = (branch_f.value or "").strip() or "main"
        domain = (domain_f.value or "").strip() or "localhost"
        if not name or not repo:
            try:
                toast(name_f.page, _t("Fill in the site name and repo URL."), error=True)
            except Exception:  # noqa: BLE001
                pass
            return None
        return {"name": name, "repo": repo, "branch": branch,
                "domain": domain, "web": web_dd.value or "caddy"}

    return collect


def _build_steps(entry: CatalogEntry, form: dict) -> list[Step]:
    """Translate form data + catalog entry into the deploy pipeline."""
    gen = SS.gen_by_id(entry.id)
    if gen is None:
        return []
    return SS.deploy_steps(
        site_name=form.get("name", entry.id),
        gen=gen,
        repo_url=form["repo"],
        branch=form.get("branch", "main"),
        domain=form.get("domain", "localhost"),
        use_caddy=form.get("web", "caddy") == "caddy",
    )


def static_sites_page(ctx: AppContext) -> ft.Control:
    """Browse the static-site-generator catalog and deploy sites from git repos."""
    return wizard_page(
        ctx, tool_id="static_sites",
        title="Static Sites",
        catalog=SS.CATALOG, module=SS,
        icon=ft.Icons.WEB,
        deploy_form=_make_deploy_form,
        build_steps=_build_steps,
    )
