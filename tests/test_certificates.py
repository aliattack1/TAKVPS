"""Tests for the TLS certificate manager (services/certificates.py)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from services.certificates import (CertInfo, due_for_renewal, expiry_color,
                                   issue_cmd, list_certs_cmd, parse_certs,
                                   parse_live_scan, renew_cmd, scan_live_dirs_cmd)

NOW = datetime(2024, 1, 1, 0, 0, 0, tzinfo=timezone.utc)

SAMPLE = """Found the following certs:
  Certificate Name: example.com
    Domains: example.com www.example.com
    Expiry Date: 2024-03-15 12:00:00+00:00 (VALID: 74 days)
    Certificate Path: /etc/letsencrypt/live/example.com/fullchain.pem
    Private Key Path: /etc/letsencrypt/live/example.com/privkey.pem
  Certificate Name: blog.example.org
    Domains: blog.example.org
    Expiry Date: 2024-01-01 00:00:00+00:00 (INVALID: EXPIRED)
    Certificate Path: /etc/letsencrypt/live/blog.example.org/fullchain.pem
"""


def test_list_certs_cmd_is_readonly_certbot():
    assert "certbot certificates" in list_certs_cmd()


def test_scan_live_dirs_uses_openssl_on_letsencrypt_live():
    cmd = scan_live_dirs_cmd()
    assert "/etc/letsencrypt/live/" in cmd
    assert "openssl x509 -enddate" in cmd


def test_parse_certs_extracts_domains_expiry_path_and_days():
    certs = parse_certs(SAMPLE, now=NOW)
    assert len(certs) == 2
    c0 = certs[0]
    assert c0.name == "example.com"
    assert "example.com" in c0.domains and "www.example.com" in c0.domains
    assert c0.path.endswith("/fullchain.pem")
    assert c0.days_left == 74                      # Jan 1 → Mar 15


def test_parse_certs_expired_cert_has_zero_or_negative_days():
    certs = parse_certs(SAMPLE, now=NOW)
    expired = next(c for c in certs if c.name == "blog.example.org")
    assert expired.days_left is not None and expired.days_left <= 0


def test_parse_certs_empty_output():
    assert parse_certs("") == []
    assert parse_certs("No certs found.") == []


def test_parse_live_scan_parses_openssl_notafter():
    out = "example.com|notAfter=Mar 15 12:00:00 2024 GMT\nblog|notAfter=Jan 10 00:00:00 2024 GMT\n"
    certs = parse_live_scan(out, now=NOW)
    assert len(certs) == 2
    assert certs[0].name == "example.com"
    assert certs[0].source == "scan"
    assert certs[0].path == "/etc/letsencrypt/live/example.com/cert.pem"
    assert certs[0].days_left is not None and certs[0].days_left > 0


def test_renew_cmd_all_vs_one():
    assert "certbot renew --quiet" in renew_cmd()
    assert "--cert-name example.com" in renew_cmd("example.com")


def test_issue_cmd_nginx_builds_certonly_command():
    cmd = issue_cmd("example.com", "me@example.com")
    assert "certbot certonly --nginx" in cmd
    assert "-d example.com" in cmd
    assert "-m me@example.com" in cmd
    assert "--agree-tos" in cmd


def test_issue_cmd_standalone_plugin():
    assert "--standalone" in issue_cmd("x.org", "a@b.org", plugin="standalone")


def test_issue_cmd_rejects_bad_input():
    with pytest.raises(ValueError):
        issue_cmd("", "a@b.org")
    with pytest.raises(ValueError):
        issue_cmd("x.org", "not-an-email")


def test_due_for_renewal_filters_within_window():
    certs = [
        CertInfo("a", ["a"], "", 74, ""),
        CertInfo("b", ["b"], "", 5, ""),
        CertInfo("c", ["c"], "", -1, ""),
        CertInfo("d", ["d"], "", None, ""),
    ]
    due = due_for_renewal(certs, within_days=14)
    names = {c.name for c in due}
    assert names == {"b", "c"}          # 74 not due, None excluded


def test_expiry_color_thresholds():
    assert expiry_color(74) == "green"
    assert expiry_color(20) == "amber"
    assert expiry_color(5) == "red"
    assert expiry_color(-1) == "red"
    assert expiry_color(None) == "grey"
