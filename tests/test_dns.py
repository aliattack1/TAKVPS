"""Tests for the DNS records manager (services/dns.py) — pure builders + parsers."""
from __future__ import annotations

import pytest

from services.dns import (PROVIDERS, Record, api_ok, build_request,
                          decrypt_provider_config, encrypt_provider_config,
                          parse_records, parse_zones, provider_spec,
                          validate_provider)

CF = {"kind": "cloudflare", "config": {"token": "CFTOK"}}
PB = {"kind": "porkbun", "config": {"apikey": "AK", "secretapikey": "SK"}}
DO = {"kind": "digitalocean", "config": {"token": "DOTOK"}}


# ---------- specs + validation ----------

def test_providers_cover_cloudflare_porkbun_digitalocean():
    kinds = {p.kind for p in PROVIDERS}
    assert {"cloudflare", "porkbun", "digitalocean"} <= kinds
    for k in ("cloudflare", "porkbun", "digitalocean"):
        assert provider_spec(k) is not None


def test_validate_provider_missing_secret():
    assert "secretapikey" in (validate_provider({"kind": "porkbun", "config": {"apikey": "A"}}) or "")
    assert validate_provider(CF) is None


# ---------- Cloudflare request builders ----------

def test_cf_list_zones_uses_bearer_token():
    req = build_request("list_zones", CF)
    assert req["method"] == "GET"
    assert "api.cloudflare.com/client/v4/zones" in req["url"]
    assert req["headers"]["Authorization"] == "Bearer CFTOK"


def test_cf_list_records_targets_zone():
    req = build_request("list_records", CF, zone_id="ZONE123")
    assert "/zones/ZONE123/dns_records" in req["url"]
    assert req["method"] == "GET"


def test_cf_create_record_posts_type_name_content():
    req = build_request("create_record", CF, zone_id="Z1", type="A",
                        name="www.example.com", content="1.2.3.4", ttl=300)
    assert req["method"] == "POST"
    assert req["url"].endswith("/zones/Z1/dns_records")
    body = req["json"]
    assert body["type"] == "A" and body["name"] == "www.example.com"
    assert body["content"] == "1.2.3.4" and body["ttl"] == 300


def test_cf_update_uses_put_to_record_id():
    req = build_request("update_record", CF, zone_id="Z1", record_id="R9",
                        type="TXT", name="x", content="v", ttl=3600)
    assert req["method"] == "PUT"
    assert "/zones/Z1/dns_records/R9" in req["url"]


def test_cf_delete_uses_delete():
    req = build_request("delete_record", CF, zone_id="Z1", record_id="R9")
    assert req["method"] == "DELETE"
    assert "/zones/Z1/dns_records/R9" in req["url"]


# ---------- Porkbun (creds in body, no Bearer) ----------

def test_porkbun_list_records_puts_creds_in_body():
    req = build_request("list_records", PB, domain="example.com")
    assert req["method"] == "POST"
    assert "/dns/retrieve/example.com" in req["url"]
    assert "Authorization" not in req["headers"]
    assert req["json"]["apikey"] == "AK" and req["json"]["secretapikey"] == "SK"


def test_porkbun_create_record():
    req = build_request("create_record", PB, domain="example.com",
                        type="A", name="www", content="1.2.3.4", ttl=600)
    assert "/dns/create/example.com" in req["url"]
    assert req["json"]["type"] == "A" and req["json"]["content"] == "1.2.3.4"


def test_porkbun_delete_record():
    req = build_request("delete_record", PB, domain="example.com", record_id="123")
    assert "/dns/delete/example.com/123" in req["url"]


# ---------- DigitalOcean ----------

def test_do_list_records_targets_domain():
    req = build_request("list_records", DO, domain="example.com")
    assert "/v2/domains/example.com/records" in req["url"]
    assert req["headers"]["Authorization"] == "Bearer DOTOK"


def test_do_create_record_uses_data_field():
    req = build_request("create_record", DO, domain="x.org",
                        type="A", name="@", content="1.2.3.4", ttl=3600)
    assert req["json"]["data"] == "1.2.3.4"   # DO calls it `data`, not `content`


# ---------- parsers ----------

def test_parse_zones_cloudflare():
    data = {"result": [{"id": "Z1", "name": "example.com"}, {"id": "Z2", "name": "x.org"}]}
    zones = parse_zones(CF, data)
    assert zones == [("Z1", "example.com"), ("Z2", "x.org")]


def test_parse_records_cloudflare_normalizes():
    data = {"result": [{"id": "r1", "type": "A", "name": "www.example.com",
                        "content": "1.2.3.4", "ttl": 300, "proxied": True}]}
    recs = parse_records(CF, data)
    assert len(recs) == 1
    r = recs[0]
    assert isinstance(r, Record)
    assert r.type == "A" and r.name == "www.example.com" and r.content == "1.2.3.4"
    assert r.ttl == 300 and r.proxied is True


def test_parse_records_porkbun():
    data = {"records": [{"id": "1", "type": "MX", "name": "example.com",
                         "content": "mail.example.com", "ttl": 3600}]}
    recs = parse_records(PB, data)
    assert recs[0].type == "MX" and recs[0].content == "mail.example.com"


def test_parse_records_digitalocean_maps_data_to_content():
    data = {"domain_records": [{"id": 9, "type": "TXT", "name": "@", "data": "v=spf1 -all", "ttl": 1800}]}
    recs = parse_records(DO, data)
    assert recs[0].content == "v=spf1 -all"   # DO `data` → Record.content
    assert recs[0].id == "9"


def test_parse_records_handles_empty_or_garbage():
    assert parse_records(CF, {}) == []
    assert parse_records(CF, "not a dict") == []
    assert parse_zones(CF, None) == []


# ---------- api_ok ----------

def test_api_ok_per_provider():
    assert api_ok(CF, {"success": True}) is True
    assert api_ok(CF, {"success": False}) is False
    assert api_ok(PB, {"status": "SUCCESS"}) is True
    assert api_ok(PB, {"status": "ERROR"}) is False
    assert api_ok(DO, {"id": 123}) is True


# ---------- secret encryption roundtrip ----------

class _FakeVault:
    locked = False
    def encrypt(self, s): return f"ENC({s})"
    def decrypt(self, s):
        assert s.startswith("ENC(") and s.endswith(")")
        return s[4:-1]


def test_encrypt_decrypt_roundtrip_keeps_non_secret_plain():
    p = {"kind": "porkbun", "config": {"apikey": "AK", "secretapikey": "SK"}}
    v = _FakeVault()
    enc = encrypt_provider_config(p, v)
    assert enc["config"]["apikey"].startswith("enc:")
    dec = decrypt_provider_config(enc, v)
    assert dec["config"] == p["config"]
