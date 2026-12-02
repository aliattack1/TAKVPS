"""Tests for the public status page generator (services/statuspage.py)."""
from __future__ import annotations

from services.statuspage import deploy_steps, generate_html


def test_generate_html_lists_services_and_title():
    html = generate_html("My status", [("nginx", "active"), ("ssh", "active")])
    assert "My status" in html
    assert "nginx" in html and "ssh" in html
    assert 'name="viewport"' in html          # responsive
    assert 'class="banner ok"' in html        # all active → ok banner


def test_generate_html_down_banner_when_any_down():
    html = generate_html("S", [("nginx", "active"), ("db", "failed")])
    assert 'class="banner down"' in html
    assert "Some services are down" in html


def test_generate_html_escapes_service_names():
    html = generate_html("S", [("<script>", "active")])
    assert "<script>" not in html          # raw tag not present
    assert "&lt;script&gt;" in html        # escaped


def test_generate_html_empty_services_shows_all_ok():
    html = generate_html("S", [])
    assert 'class="banner ok"' in html


def test_deploy_steps_writes_html_and_adds_caddy_block():
    steps = deploy_steps("<html></html>", "/var/www/s", "index.html",
                         domain="status.example.com", use_caddy=True)
    names = " ".join(s.name for s in steps)
    cmds = " ".join(s.cmd for s in steps)
    assert "Write index.html" in names
    assert "Add Caddy site block" in names
    assert "Reload Caddy" in names
    assert "status.example.com" in cmds
    assert "<html></html>" in cmds          # the content is written via heredoc


def test_deploy_steps_nginx_branch_tests_and_reloads():
    steps = deploy_steps("<html></html>", "/var/www/s", "index.html",
                         domain="status.example.org", use_caddy=False)
    names = " ".join(s.name for s in steps)
    assert "nginx server block" in names
    assert "Test + reload nginx" in names


def test_deploy_steps_no_domain_omits_server_block():
    steps = deploy_steps("<html></html>", "/var/www/s", "index.html", domain="", use_caddy=True)
    assert all("Caddy site block" not in s.name for s in steps)
    assert all("nginx" not in s.name for s in steps)
