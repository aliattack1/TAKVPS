"""DNS records manager: list / create / update / delete records at popular
managed-DNS providers via their HTTP APIs.

Closes the loop the mail and self-hosted tools half-open: mail_server
generates the exact MX/SPF/DKIM/DMARC records but can't publish them.
With this tool the post-install step is "apply these records" instead of
"go to your registrar's web UI".

Providers (all simple bearer/key auth, no AWS SigV4):
  - Cloudflare  (Bearer token)
  - Porkbun     (apikey + secretapikey)
  - DigitalOcean (Bearer token)

Design mirrors services/notifiers.py: `build_request(action, provider,
...)` is PURE (returns a normalized HTTP request dict, no network) so it
is fully testable; `call()` does the single httpx request; the page lists
zones → records and offers add / edit / delete through the runsheet-free
async calls (DNS edits are quick API POSTs, not long shell jobs).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

ENC_PREFIX = "enc:"


@dataclass
class ProviderSpec:
    kind: str
    label: str
    fields: list[tuple[str, str]]
    optional: set[str] = field(default_factory=set)
    icon: str = "DNS"


PROVIDERS: list[ProviderSpec] = [
    ProviderSpec("cloudflare", "Cloudflare",
                 [("token", "API token (Zone.DNS edit)")], icon="PUBLIC"),
    ProviderSpec("porkbun", "Porkbun",
                 [("apikey", "API key"), ("secretapikey", "Secret API key")], icon="FASTFOOD"),
    ProviderSpec("digitalocean", "DigitalOcean",
                 [("token", "Personal access token")], icon="CLOUD"),
]


def provider_spec(kind: str) -> Optional[ProviderSpec]:
    for p in PROVIDERS:
        if p.kind == kind:
            return p
    return None


def validate_provider(provider: dict) -> Optional[str]:
    kind = provider.get("kind", "")
    spec = provider_spec(kind)
    if spec is None:
        return f"Unknown provider: {kind}"
    cfg = provider.get("config", {})
    for key, _label in spec.fields:
        if not str(cfg.get(key, "")).strip():
            return f"{kind}: missing {key}"
    return None


@dataclass
class Record:
    id: str
    type: str
    name: str
    content: str
    ttl: int = 3600
    proxied: bool = False


# ---------------------------------------------------------------------------
# Request builders (PURE — no network)
# ---------------------------------------------------------------------------

def _auth_headers(provider: dict) -> dict:
    kind = provider.get("kind", "")
    cfg = provider.get("config", {})
    if kind == "cloudflare":
        return {"Authorization": f"Bearer {cfg.get('token', '')}", "Content-Type": "application/json"}
    if kind == "digitalocean":
        return {"Authorization": f"Bearer {cfg.get('token', '')}", "Content-Type": "application/json"}
    if kind == "porkbun":
        return {"Content-Type": "application/json"}     # creds go in the JSON body
    return {}


def build_request(action: str, provider: dict, **params) -> dict:
    """Pure: build a normalized HTTP request for a DNS action.

    Actions: list_zones | list_records | create_record | update_record |
    delete_record. `params` carries zone_id/domain/record_id/type/name/
    content/ttl/proxied as needed. Returns {method, url, headers, json}.
    """
    kind = provider.get("kind", "")
    cfg = provider.get("config", {})
    h = _auth_headers(provider)
    if kind == "cloudflare":
        base = "https://api.cloudflare.com/client/v4"
        zid = params.get("zone_id", "")
        rid = params.get("record_id", "")
        if action == "list_zones":
            return {"method": "GET", "url": f"{base}/zones", "headers": h, "json": None}
        if action == "list_records":
            return {"method": "GET", "url": f"{base}/zones/{zid}/dns_records", "headers": h, "json": None}
        body = {"type": params.get("type", "A"), "name": params.get("name", ""),
                "content": params.get("content", ""), "ttl": int(params.get("ttl", 3600)),
                "proxied": bool(params.get("proxied", False))}
        if action == "create_record":
            return {"method": "POST", "url": f"{base}/zones/{zid}/dns_records", "headers": h, "json": body}
        if action == "update_record":
            return {"method": "PUT", "url": f"{base}/zones/{zid}/dns_records/{rid}",
                    "headers": h, "json": body}
        if action == "delete_record":
            return {"method": "DELETE", "url": f"{base}/zones/{zid}/dns_records/{rid}",
                    "headers": h, "json": None}
    if kind == "porkbun":
        base = "https://api.porkbun.com/api/json/v3"
        domain = params.get("domain", "")
        body = {"apikey": cfg.get("apikey", ""), "secretapikey": cfg.get("secretapikey", "")}
        if action == "list_zones":
            return {"method": "POST", "url": f"{base}/domain/list", "headers": h, "json": body}
        if action == "list_records":
            return {"method": "POST", "url": f"{base}/dns/retrieve/{domain}", "headers": h, "json": body}
        rec = {**body, "type": params.get("type", "A"), "name": params.get("name", ""),
               "content": params.get("content", ""), "ttl": str(params.get("ttl", 3600))}
        if action == "create_record":
            return {"method": "POST", "url": f"{base}/dns/create/{domain}", "headers": h, "json": rec}
        if action == "delete_record":
            return {"method": "POST", "url": f"{base}/dns/delete/{domain}/{params.get('record_id','')}",
                    "headers": h, "json": body}
        if action == "update_record":
            # Porkbun has no direct update; delete + create. Caller handles that.
            return {}
    if kind == "digitalocean":
        base = "https://api.digitalocean.com/v2"
        domain = params.get("domain", "")
        rid = params.get("record_id", "")
        if action == "list_zones":
            return {"method": "GET", "url": f"{base}/domains", "headers": h, "json": None}
        if action == "list_records":
            return {"method": "GET", "url": f"{base}/domains/{domain}/records", "headers": h, "json": None}
        body = {"type": params.get("type", "A"), "name": params.get("name", ""),
                "data": params.get("content", ""), "ttl": int(params.get("ttl", 3600))}
        if action == "create_record":
            return {"method": "POST", "url": f"{base}/domains/{domain}/records", "headers": h, "json": body}
        if action == "update_record":
            return {"method": "PUT", "url": f"{base}/domains/{domain}/records/{rid}",
                    "headers": h, "json": body}
        if action == "delete_record":
            return {"method": "DELETE", "url": f"{base}/domains/{domain}/records/{rid}",
                    "headers": h, "json": None}
    return {}


# ---------------------------------------------------------------------------
# Response parsers (pure — normalize each provider's JSON into Record[])
# ---------------------------------------------------------------------------

def parse_zones(provider: dict, data: Any) -> list[tuple[str, str]]:
    """-> [(zone_id_or_domain, display_name), ...]"""
    kind = provider.get("kind", "")
    out: list[tuple[str, str]] = []
    try:
        if kind == "cloudflare":
            for z in data.get("result", []):
                out.append((z.get("id", ""), z.get("name", "")))
        elif kind == "porkbun":
            for d in data.get("domains", []):
                out.append((d.get("domain", ""), d.get("domain", "")))
        elif kind == "digitalocean":
            for d in data.get("domains", []):
                out.append((d.get("name", ""), d.get("name", "")))
    except (AttributeError, TypeError):
        pass
    return out


def parse_records(provider: dict, data: Any) -> list[Record]:
    kind = provider.get("kind", "")
    out: list[Record] = []
    try:
        if kind == "cloudflare":
            for r in data.get("result", []):
                out.append(Record(str(r.get("id", "")), r.get("type", ""), r.get("name", ""),
                                  r.get("content", ""), int(r.get("ttl", 3600) or 3600),
                                  bool(r.get("proxied", False))))
        elif kind == "porkbun":
            for r in data.get("records", []):
                out.append(Record(str(r.get("id", "")), r.get("type", ""), r.get("name", ""),
                                  r.get("content", ""), int(r.get("ttl", 3600) or 3600)))
        elif kind == "digitalocean":
            for r in data.get("domain_records", []):
                out.append(Record(str(r.get("id", "")), r.get("type", ""), r.get("name", ""),
                                  r.get("data", ""), int(r.get("ttl", 3600) or 3600)))
    except (AttributeError, TypeError):
        pass
    return out


# ---------------------------------------------------------------------------
# Network (thin; payload builders above are what tests cover)
# ---------------------------------------------------------------------------

async def call(request: dict, client: Any = None) -> dict:
    """Execute one normalized request; return the parsed JSON ({} on error)."""
    if not request or not request.get("url"):
        return {}
    import httpx
    own = client is None
    if own:
        client = httpx.AsyncClient(timeout=20.0)
    try:
        r = await client.request(request.get("method", "GET"), request["url"],
                                 headers=request.get("headers"), json=request.get("json"))
        try:
            return r.json()
        except ValueError:
            return {}
    except Exception:  # noqa: BLE001
        return {}
    finally:
        if own:
            await client.aclose()


def api_ok(provider: dict, data: Any) -> bool:
    """Provider-independent success check on a parsed response."""
    kind = provider.get("kind", "")
    if kind == "cloudflare":
        return bool(data.get("success"))
    if kind == "porkbun":
        return str(data.get("status", "")).upper() == "SUCCESS"
    if kind == "digitalocean":
        return "id" in data or "domain_records" in data or "domains" in data
    return False


# ---- secret encryption (same pattern as notifiers/backups) ----

def _is_secret_key(k: str) -> bool:
    kl = k.lower()
    return any(w in kl for w in ("key", "secret", "password", "token"))


def encrypt_provider_config(provider: dict, vault) -> dict:
    if vault is None or getattr(vault, "locked", False):
        return dict(provider)
    cfg = dict(provider.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if not _is_secret_key(k) or not isinstance(v, str) or not v.strip() or v.startswith(ENC_PREFIX):
            out[k] = v
            continue
        try:
            out[k] = ENC_PREFIX + vault.encrypt(v)
        except Exception:  # noqa: BLE001
            out[k] = v
    return {**provider, "config": out}


def decrypt_provider_config(provider: dict, vault) -> dict:
    cfg = dict(provider.get("config", {}))
    out = {}
    for k, v in cfg.items():
        if isinstance(v, str) and v.startswith(ENC_PREFIX) and vault is not None \
                and not getattr(vault, "locked", False):
            try:
                out[k] = vault.decrypt(v[len(ENC_PREFIX):])
            except Exception:  # noqa: BLE001
                out[k] = v
        else:
            out[k] = v
    return {**provider, "config": out}
