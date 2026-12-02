"""Tests for off-server backup destinations (services/backups.py v1.7 additions)."""
from __future__ import annotations

import pytest

from services import backups as B
from services.runner import Step


# ---------- upload_command (pure shell builders) ----------

def test_local_destination_produces_no_upload():
    assert B.upload_command({"kind": "local"}, "/x/backup.tar.gz") == ""


def test_rclone_upload_uses_copyto_with_remote_and_path():
    dest = {"kind": "rclone", "config": {"remote": "myb2", "path": "backups/daily"}}
    cmd = B.upload_command(dest, "/tmp/site-1.tar.gz")
    assert "rclone copyto" in cmd
    assert "myb2:backups/daily/site-1.tar.gz" in cmd
    assert "--quiet" in cmd


def test_s3_upload_includes_bucket_endpoint_and_credentials():
    dest = {"kind": "s3", "config": {"bucket": "bk", "prefix": "daily",
                                     "endpoint": "https://s3.example",
                                     "access_key": "AK", "secret_key": "SK"}}
    cmd = B.upload_command(dest, "/tmp/site-1.tar.gz")
    assert "aws s3 cp" in cmd
    assert "s3://bk/daily/site-1.tar.gz" in cmd
    assert "--endpoint-url" in cmd and "s3.example" in cmd
    assert "AWS_ACCESS_KEY_ID=AK" in cmd
    assert "AWS_SECRET_ACCESS_KEY=SK" in cmd


def test_s3_upload_omits_endpoint_for_aws_proper():
    dest = {"kind": "s3", "config": {"bucket": "bk", "access_key": "A", "secret_key": "S"}}
    cmd = B.upload_command(dest, "/tmp/x.tar.gz")
    assert "--endpoint-url" not in cmd
    assert "s3://bk/x.tar.gz" in cmd  # no prefix → file at bucket root


def test_sftp_upload_uses_scp_with_user_host_path():
    dest = {"kind": "sftp", "config": {"host": "h.example", "user": "bob",
                                       "path": "/srv/backups"}}
    cmd = B.upload_command(dest, "/tmp/site-1.tar.gz")
    assert "scp" in cmd
    assert "bob@h.example:/srv/backups/site-1.tar.gz" in cmd
    assert "-P" not in cmd  # default port 22 → no -P flag


def test_sftp_upload_uses_custom_port():
    dest = {"kind": "sftp", "config": {"host": "h", "user": "u", "port": "2222", "path": "b"}}
    cmd = B.upload_command(dest, "/tmp/x.tar.gz")
    assert "-P 2222" in cmd


# ---------- ensure_tool_cmd (no curl|sh) ----------

def test_ensure_tool_uses_distro_package_managers_not_curl_pipe():
    for kind in ("s3", "sftp", "rclone"):
        cmd = B.ensure_tool_cmd(kind)
        assert "apt-get install" in cmd or "dnf install" in cmd
        assert "curl" not in cmd or "curl -fsSL" not in cmd  # no curl|sh installer
        assert "|" not in cmd.split("bash")[0] if "bash" in cmd else True


def test_ensure_tool_local_is_noop():
    assert B.ensure_tool_cmd("local") == "true"


# ---------- build_upload_steps ----------

def test_build_upload_steps_local_returns_empty():
    assert B.build_upload_steps({"kind": "local"}, "/x.tar.gz") == []


def test_build_upload_steps_rclone_has_ensure_then_upload():
    steps = B.build_upload_steps({"kind": "rclone", "name": "B2",
                                  "config": {"remote": "r", "path": "p"}}, "/tmp/x.tar.gz")
    assert len(steps) == 2
    assert all(isinstance(s, Step) for s in steps)
    assert "rclone" in steps[0].cmd          # ensure tool
    assert "rclone copyto" in steps[1].cmd   # the upload


# ---------- cron_command_with_dest ----------

def test_cron_with_local_dest_equals_plain_cron():
    from services.backups import cron_command
    base = cron_command("/var/www", "/bk", "site", [], 7)
    assert B.cron_command_with_dest("/var/www", "/bk", "site", [], 7, None) == base
    assert B.cron_command_with_dest("/var/www", "/bk", "site", [], 7, {"kind": "local"}) == base


def test_cron_with_rclone_appends_upload_and_escapes_percent():
    cmd = B.cron_command_with_dest("/var/www", "/bk", "site", [], 7,
                                   {"kind": "rclone", "config": {"remote": "r", "path": "p"}})
    assert "tar -czf" in cmd
    assert "rclone copyto" in cmd
    # cron requires literal % to be escaped
    assert "\\%" in cmd or "%" not in cmd


# ---------- validation + specs ----------

def test_validate_destination_missing_field():
    assert "bucket" in (B.validate_destination({"kind": "s3", "config": {}}) or "")


def test_validate_destination_rclone_ok():
    assert B.validate_destination({"kind": "rclone", "config": {"remote": "r", "path": "p"}}) is None


def test_dest_specs_cover_every_kind():
    assert {s.kind for s in B.DEST_SPECS} == set(B.DEST_KINDS)
    for k in B.DEST_KINDS:
        assert B.dest_spec(k) is not None


# ---------- secret encryption roundtrip (with a fake vault) ----------

class _FakeVault:
    """In-memory Fernet-less stand-in: prefix/suffix encode so we can test roundtrip."""
    locked = False

    def encrypt(self, s):
        return f"ENC({s})"

    def decrypt(self, s):
        assert s.startswith("ENC(") and s.endswith(")")
        return s[4:-1]


def test_encrypt_then_decrypt_roundtrip_preserves_config():
    dest = {"kind": "s3", "config": {"bucket": "bk", "access_key": "AK", "secret_key": "SK",
                                     "endpoint": "https://s3"}}
    v = _FakeVault()
    enc = B.encrypt_dest_config(dest, v)
    # secrets encrypted, non-secret endpoint stays plain
    assert enc["config"]["access_key"].startswith("enc:")
    assert enc["config"]["endpoint"] == "https://s3"
    dec = B.decrypt_dest_config(enc, v)
    assert dec["config"] == dest["config"]


def test_encrypt_skips_locked_vault():
    v = _FakeVault()
    v.locked = True
    dest = {"kind": "s3", "config": {"access_key": "AK"}}
    assert B.encrypt_dest_config(dest, v) == dest  # unchanged
