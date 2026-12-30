#!/usr/bin/env python3
"""Bounded public FGO queries. No ADB, accounts, login, bulk exports, or assets."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, HTTPRedirectHandler, build_opener

ATLAS = "https://api.atlasacademy.io"
MOON = "https://fgo.wiki/api.php"
CHALDEA = "https://raw.githubusercontent.com/chaldea-center/chaldea-data/main/mappings/"
ALLOWED_HOSTS = {"api.atlasacademy.io", "fgo.wiki", "raw.githubusercontent.com"}
REGIONS = ("CN", "JP", "NA")
CONSTANTS = {
    "class": "NiceClassAttackRate.json", "class-affinity": "NiceClassRelation.json",
    "attribute": "NiceAttributeRelation.json", "card": "NiceCard.json",
    "constant": "NiceConstant.json", "buff": "NiceBuffList.ActionList.json",
    "trait": "nice_trait.json",
}
MAPPINGS = {"servant": "svt_names.json", "ce": "ce_names.json", "trait": "trait.json"}
UNIT_KEYS = ("id", "collectionNo", "name", "originalName", "className", "classId",
             "rarity", "attribute", "cost", "atkMax", "hpMax", "lvMax", "traits",
             "gender", "cards", "atkGrowth", "hpGrowth")
SMALL_KEYS = ("id", "collectionNo", "name", "originalName", "className", "classId",
              "rarity", "attribute", "atkMax", "hpMax", "traits")
CACHE_LIMIT = 32 * 1024 * 1024
CACHE_ENTRIES = 128
SCHEMA = 1

class FetchError(RuntimeError):
    pass

class RestrictedRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        # Do not follow redirects to another host (including authentication sites).
        if parsed.scheme != "https" or parsed.hostname != urlparse(req.full_url).hostname:
            raise FetchError("redirect to a different origin declined")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def make_url(base, params):
    return base + "?" + urlencode(params)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def bounded_int(value):
    x = int(value)
    if not 0 < x < 1_000_000_001:
        raise argparse.ArgumentTypeError("positive ID/phase required")
    return x

def name(value):
    if not value.strip() or len(value) > 160 or any(ord(c) < 32 for c in value):
        raise argparse.ArgumentTypeError("provide one bounded text name")
    return value.strip()

def version_tag(value):
    if not re.fullmatch(r"[A-Za-z0-9_.-]{0,64}", value):
        raise argparse.ArgumentTypeError("bounded region version tag required")
    return value

def request_spec(a):
    command = a.command
    if command == "atlas-info":
        return ATLAS + "/info", 3600, 65536
    if command == "atlas-search":
        return make_url(f"{ATLAS}/basic/{a.region}/{a.kind}/search", {"name": a.name}), 3600, 262144
    if command == "atlas-unit":
        return f"{ATLAS}/nice/{a.region}/{a.kind}/{a.id}", 21600, 750000
    if command == "atlas-quest":
        return f"{ATLAS}/nice/{a.region}/quest/{a.id}/{a.phase}", 300, 750000
    if command == "atlas-constant":
        return f"{ATLAS}/export/{a.region}/{CONSTANTS[a.table]}", 86400, 400000
    if command == "chaldea-map":
        return CHALDEA + MAPPINGS[a.kind], 86400, 350000
    params = {"action": "query" if command == "mooncell-info" else "parse",
              "format": "json", "formatversion": 2}
    if command == "mooncell-info":
        params.update(titles=a.title, prop="info")
        return make_url(MOON, params), 900, 100000
    if command == "mooncell-sections":
        params.update(page=a.title, prop="sections")
        return make_url(MOON, params), 3600, 100000
    if command == "mooncell-section":
        params.update(page=a.title, section=a.section, prop="wikitext")
        return make_url(MOON, params), 3600, 200000
    raise FetchError("unsupported command")

def load_cache(path, url, tag, max_bytes):
    try:
        if path.is_symlink() or path.stat().st_size > 2 * max_bytes + 4096:
            return None
        item = json.loads(path.read_text(encoding="utf-8"))
        if item.get("schema") != SCHEMA or item.get("url") != url or item.get("tag") != tag:
            return None
        raw = base64.b64decode(item["body"], validate=True)
        if len(raw) > max_bytes or digest(raw) != item["sha256"]:
            return None
        item["raw"] = raw
        return item
    except (OSError, ValueError, KeyError, TypeError):
        return None

def prune_cache(root, keep):
    try:
        entries = [(p.stat().st_mtime, p.stat().st_size, p)
                   for p in root.glob("public-v1-*.json") if not p.is_symlink() and p.is_file()]
        total = sum(x[1] for x in entries)
        count = len(entries)
        for _, size, p in sorted(entries):
            if total <= CACHE_LIMIT and count <= CACHE_ENTRIES:
                break
            if p == keep:
                continue
            p.unlink()
            total -= size
            count -= 1
    except OSError:
        pass

def save_cache(root, path, item, raw):
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = {k: v for k, v in item.items() if k != "raw"}
    payload["body"] = base64.b64encode(raw).decode("ascii")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root,
                                         prefix=".fgp-", delete=False) as handle:
            temp = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(temp, path)
        prune_cache(root, path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()

def decode(raw):
    data = json.loads(raw)
    if isinstance(data, dict) and "error" in data:
        raise FetchError("public API returned an error; inspect its documentation")
    return data

def fetch(url, ttl, cap, cache_dir, tag="", refresh=False, offline=False,
          allow_stale=False, opener=None, now=None):
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.username:
        raise FetchError("only declared public HTTPS endpoints are permitted")
    now = time.time() if now is None else now
    path = cache_dir / ("public-v1-" + digest((url + "\n" + tag).encode()) + ".json")
    old = load_cache(path, url, tag, cap)

    def output(item, source, status, elapsed=None, warning=None):
        result = {"source": url, "cache": source, "http_status": status,
                  "fetched_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(item["fetched"])),
                  "age_seconds": max(0, round(now - item["fetched"])), "version_tag": tag or None,
                  "bytes": len(item["raw"]), "sha256": item["sha256"],
                  "etag_available": bool(item.get("etag")), "elapsed_ms": elapsed}
        if warning:
            result["warning"] = warning
        return result, decode(item["raw"])

    fresh = old and now - old["fetched"] <= ttl
    if offline:
        if not old:
            raise FetchError("offline: no cached public record")
        return output(old, "fresh-cache" if fresh else "stale-cache", None,
                      warning=None if fresh else "overdue; never treat as live data")
    if fresh and not refresh:
        return output(old, "fresh-cache", None)

    headers = {"User-Agent": "FGP-Public-Data/1.0 (read-only single-query)",
               "Accept": "application/json", "Accept-Encoding": "identity"}
    if old:
        if old.get("etag"):
            headers["If-None-Match"] = old["etag"]
        elif old.get("last_modified"):
            headers["If-Modified-Since"] = old["last_modified"]
    start = time.perf_counter()
    transport = opener or build_opener(RestrictedRedirect())
    try:
        with transport.open(Request(url, headers=headers), timeout=9) as response:
            raw = response.read(cap + 1)
            if len(raw) > cap:
                raise FetchError("public response exceeded bounded size; choose a narrower query")
            data = decode(raw) # validate before caching; never cache HTML/errors
            item = {"schema": SCHEMA, "url": url, "tag": tag, "raw": raw,
                    "sha256": digest(raw), "fetched": now, "etag": response.headers.get("ETag"),
                    "last_modified": response.headers.get("Last-Modified")}
            save_cache(cache_dir, path, item, raw)
            return output(item, "network", response.status, round((time.perf_counter()-start)*1000))
    except HTTPError as error:
        if error.code == 304 and old:
            old["fetched"] = now
            save_cache(cache_dir, path, old, old["raw"])
            return output(old, "revalidated", 304, round((time.perf_counter()-start)*1000))
        message = "HTTP " + str(error.code)
        if error.code == 429:
            message += " rate-limited; stop and respect Retry-After"
            if error.headers.get("Retry-After"):
                message += " (" + error.headers.get("Retry-After") + ")"
        if error.code in (401, 403):
            message += " unavailable/permission denied; do not bypass"
        if old and allow_stale:
            return output(old, "stale-cache", error.code, warning=message)
        raise FetchError(message) from error
    except (URLError, TimeoutError, OSError, ValueError, FetchError) as error:
        if old and allow_stale:
            return output(old, "stale-cache", None, warning=str(error))
        raise FetchError(str(error)) from error

def pick(obj, keys):
    return {k: obj[k] for k in keys if k in obj}

def get_field(obj, path):
    current = obj
    for part in path.split("."):
        if isinstance(current, list) and part.isdecimal():
            current = current[int(part)]
        elif isinstance(current, dict) and part in current:
            current = current[part]
        else:
            raise FetchError("field not present: " + path)
    return current

def compact_ability(item):
    return pick(item, ("id", "num", "name", "rank", "condQuestId", "strengthStatus",
                       "coolDown", "card", "npGain", "npDistribution", "effectFlags")) | {
        "functionTypes": [pick(x, ("funcId", "funcType", "funcTargetType", "funcTargetTeam"))
                          for x in item.get("functions", []) if isinstance(x, dict)]}

def result_for(a, data):
    if a.command == "chaldea-map":
        if a.key in data:
            return {a.key: data[a.key]}
        matches = {k: v for k, v in data.items() if isinstance(v, dict) and
                   any(str(x).casefold() == a.key.casefold() for x in v.values())}
        return {"matches": matches, "ambiguous": len(matches) > 1, "count": len(matches)}
    if a.field:
        return {f: get_field(data, f) for f in a.field}
    if a.command == "atlas-search":
        return [pick(x, SMALL_KEYS) for x in data]
    if a.command == "atlas-unit":
        out = pick(data, UNIT_KEYS)
        for key in ("skills", "noblePhantasms", "classPassive", "appendPassive"):
            if key in data:
                out[key] = [compact_ability(x) for x in data[key] if isinstance(x, dict)]
        return out
    if a.command == "atlas-quest":
        out = pick(data, ("id", "name", "phase", "warId", "spotId", "consume", "consumeType",
                          "recommendLv", "openedAt", "closedAt", "flags", "questClass", "bond"))
        out["stageCount"] = len(data.get("stages", []))
        out["note"] = "Use --field stages or a narrower actual field for enemy data; missing is not zero."
        return out
    if a.command == "mooncell-info":
        return [pick(x, ("pageid", "title", "lastrevid", "touched", "missing"))
                for x in data.get("query", {}).get("pages", [])]
    if a.command == "mooncell-sections":
        return [pick(x, ("index", "line", "anchor", "level"))
                for x in data.get("parse", {}).get("sections", [])]
    if a.command == "mooncell-section":
        return pick(data.get("parse", {}), ("title", "pageid", "wikitext"))
    return data

def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache-dir", type=Path, default=Path.home()/".cache"/"fgp-public-data")
    p.add_argument("--version-tag", default="", type=version_tag)
    p.add_argument("--refresh", action="store_true")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--allow-stale", action="store_true")
    p.add_argument("--field", action="append", default=[], type=name,
                   help="Select actual dotted field(s), e.g. skills.0.functions")
    s = p.add_subparsers(dest="command", required=True)
    s.add_parser("atlas-info")
    for command in ("atlas-search", "atlas-unit"):
        a = s.add_parser(command); a.add_argument("region", choices=REGIONS)
        a.add_argument("kind", choices=("servant", "equip"))
        a.add_argument("name" if command == "atlas-search" else "id",
                       type=name if command == "atlas-search" else bounded_int)
    a = s.add_parser("atlas-quest"); a.add_argument("region", choices=REGIONS)
    a.add_argument("id", type=bounded_int); a.add_argument("phase", type=bounded_int)
    a = s.add_parser("atlas-constant"); a.add_argument("region", choices=("JP", "NA"))
    a.add_argument("table", choices=CONSTANTS)
    a = s.add_parser("chaldea-map"); a.add_argument("kind", choices=MAPPINGS); a.add_argument("key", type=name)
    for command in ("mooncell-info", "mooncell-sections", "mooncell-section"):
        a = s.add_parser(command); a.add_argument("title", type=name)
        if command == "mooncell-section":
            a.add_argument("section", type=bounded_int)
    return p

def main(argv=None):
    p = parser()
    a = p.parse_args(argv)
    if a.offline and a.refresh:
        p.error("--offline and --refresh are mutually exclusive")
    try:
        url, ttl, cap = request_spec(a)
        meta, data = fetch(url, ttl, cap, a.cache_dir, a.version_tag,
                           a.refresh, a.offline, a.allow_stale)
        print(json.dumps({"metadata": meta, "data": result_for(a, data)}, ensure_ascii=False, indent=2))
        return 0
    except (FetchError, KeyError, IndexError, TypeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2

if __name__ == "__main__":
    sys.exit(main())

