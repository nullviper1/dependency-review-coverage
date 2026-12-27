"""Read public lock and server metadata. Never fetch package artifacts or server endpoints."""

import base64
import hashlib
import json
import re
import sys
import time
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

from packaging.version import InvalidVersion, Version

SEED = "2026122705"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def serialize(row):
    return json.dumps(
        row, separators=(",", ":"), sort_keys=True, ensure_ascii=True
    ).encode()


def epoch(stamp):
    dt = datetime.fromisoformat(stamp)
    if not dt.tzinfo:
        raise ValueError("unspecified zone")
    return int(dt.timestamp())


def fetch(url, path):
    if path.exists():
        data = path.read_bytes()
        record = json.loads(path.with_suffix(".meta").read_bytes())
        if (
            digest(data) != record["sha256"]
            or digest(url.encode()) != record["urlhash"]
        ):
            raise ValueError("changed input cache")
        return data
    if urlsplit(url).hostname not in {
        "raw.githubusercontent.com",
        "registry.modelcontextprotocol.io",
        "api.deps.dev",
    } or not url.startswith("https://"):
        raise ValueError("non-registry source")
    for wait in (1, 4, 15, 45):
        time.sleep(wait)
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": "dependency-review-coverage/1.0 (research; nullviper1)"
                },
            )
            with urlopen(req, timeout=35) as response:  # nosec B310
                data = response.read(12_000_001)
            if len(data) > 12_000_000:
                raise ValueError("oversize metadata")
            break
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(int(exc.headers.get("Retry-After", "5")))
        except URLError as exc:
            if "CERTIFICATE" in str(exc):
                raise
    else:
        raise RuntimeError("metadata unavailable, resume later")
    meta = {
        "urlhash": digest(url.encode()),
        "sha256": digest(data),
        "utc": datetime.now(UTC).isoformat(),
    }
    path.with_suffix(".meta").write_bytes(serialize(meta))
    path.write_bytes(data)
    return data


def identity(eco, name, version):
    if not isinstance(name, str) or not isinstance(version, str):
        return
    if eco == "PYPI" and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name):
        try:
            v = str(Version(version))
        except InvalidVersion:
            return
        return re.sub(r"[-_.]+", "-", name.lower()), v
    if eco == "NPM" and not re.fullmatch(
        r"(?:@[a-z0-9._-]+/)?[a-z0-9_][a-z0-9_.-]*", name
    ):
        return
    if eco == "CARGO" and not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        return
    if eco in ("NPM", "CARGO") and re.fullmatch(
        r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?(?:\+[a-zA-Z0-9.-]+)?", version
    ):
        return name, version


def sha(value):
    return bool(isinstance(value, str) and re.fullmatch("[0-9a-fA-F]{64}", value))


def sri(value):
    for tag in (value or "").split():
        kind, _, token = tag.partition("-")
        if kind not in ("sha256", "sha384", "sha512"):
            continue
        try:
            if len(base64.b64decode(token, validate=True)) == int(kind[3:]) // 8:
                return True
        except ValueError:
            pass
    return False


def lock_rows(info, raw, stats):
    repo = info["repo"]
    anchor = epoch(info["time"])
    eco = {"uv.lock": "PYPI", "Cargo.lock": "CARGO", "package-lock.json": "NPM"}[
        info["file"]
    ]
    items = (
        json.loads(raw)["packages"].items()
        if eco == "NPM"
        else enumerate(tomllib.loads(raw.decode())["package"])
    )
    for k, x in items:
        name = x.get("name")
        ok = False
        if eco == "NPM":
            loc = urlsplit(x.get("resolved", ""))
            leaf = k.rsplit("node_modules/", 1)[-1]
            if (
                not k
                or "node_modules/" not in k
                or x.get("link")
                or loc.hostname != "registry.npmjs.org"
                or name
                and name != leaf
            ):
                stats["npm_source_or_alias"] += 1
                continue
            name = leaf
            ok = sri(x.get("integrity"))
        elif eco == "CARGO":
            if (
                x.get("source")
                != "registry+https://github.com/rust-lang/crates.io-index"
            ):
                stats["cargo_source"] += 1
                continue
            ok = sha(x.get("checksum"))
        else:
            if x["source"].get("registry", "").rstrip("/") != "https://pypi.org/simple":
                stats["python_source"] += 1
                continue
            files = [x.get("sdist", {})] + x.get("wheels", [])
            ok = any(
                re.fullmatch("sha256:[a-fA-F0-9]{64}", f.get("hash", "")) for f in files
            )
        key = identity(eco, name, x.get("version"))
        if not key:
            stats[eco + "_invalid"] += 1
            continue
        yield [eco, repo, anchor, eco, *key, int(ok)]


def tools(page, stats):
    for item in page["servers"]:
        server = item["server"]
        meta = item["_meta"]["io.modelcontextprotocol.registry/official"]
        if meta.get("status") != "active" or not meta.get("isLatest"):
            stats["mcp_status"] += 1
            continue
        try:
            anchor = epoch(meta["publishedAt"])
        except (TypeError, KeyError, ValueError):
            stats["mcp_date"] += 1
            continue
        eligible = False
        for pkg in server.get("packages", []) or []:
            eco = pkg.get("registryType", "").upper()
            if eco not in ("PYPI", "NPM"):
                continue
            reg = pkg.get("registryBaseUrl")
            if reg and urlsplit(reg).hostname not in {"pypi.org", "registry.npmjs.org"}:
                continue
            key = identity(eco, pkg.get("identifier"), pkg.get("version"))
            if not key:
                continue
            eligible = True
            yield [
                "MCP",
                server["name"],
                anchor,
                eco,
                *key,
                int(sha(pkg.get("fileSha256"))),
                server["version"],
            ]
        if not eligible:
            stats["mcp_no_coordinate"] += 1


def select(rows, used, stats):
    chosen = []
    seen = set()
    for row in sorted(rows, key=lambda r: digest(SEED.encode() + b":" + serialize(r))):
        key = tuple(row[3:5])
        if key in used or (row[0] == "MCP" and row[1] in seen):
            stats[row[0] + "_skipped_duplicate_before_quota"] += 1
            continue
        used.add(key)
        seen.add(row[1])
        chosen.append(row)
        if len(chosen) == 500:
            break
    return chosen


def main(cache):
    cache.mkdir(exist_ok=True, parents=True)
    stats = Counter()
    tasks = []
    used = set()
    rows = []
    for i, info in enumerate(json.loads(Path("data/sources.json").read_bytes())):
        url = "https://raw.githubusercontent.com/{repo}/{sha}/{file}".format(**info)
        raw = fetch(url, cache / f"lock{i}.raw")
        rows.extend(lock_rows(info, raw, stats))
    for eco in ("PYPI", "NPM", "CARGO"):
        pool = [r for r in rows if r[0] == eco]
        chosen = select(pool, used, stats)
        print(eco, len(pool), len(chosen), flush=True)
        tasks += chosen
    pool = []
    cursor = None
    pages = set()
    for i in range(100):
        params = {"limit": 100, "version": "latest"}
        if cursor:
            params["cursor"] = cursor
        url = "https://registry.modelcontextprotocol.io/v0.1/servers?" + urlencode(
            params
        )
        page = json.loads(fetch(url, cache / f"page{i}.raw"))
        sig = digest(
            serialize(
                [(s["server"]["name"], s["server"]["version"]) for s in page["servers"]]
            )
        )
        if sig in pages:
            stats["mcp_repeat"] += 1
            break
        pages.add(sig)
        pool.extend(tools(page, stats))
        if i % 10 == 0:
            print("pages", len(pages), "candidates", len(pool), flush=True)
        cursor = page["metadata"].get("nextCursor")
        if not cursor:
            break
    chosen = select(pool, used, stats)
    print("MCP", len(pool), len(chosen), flush=True)
    tasks += chosen
    stats["mcp_pages"] = len(pages)
    stats["mcp_candidates"] = len(pool)
    stats["lock_candidates"] = len(rows)
    (cache / "counts.json").write_bytes(serialize(stats))
    if len(tasks) != 2000:
        raise ValueError("quota unmet")
    (cache / "tasks.json").write_bytes(serialize(tasks))
    print("task digest", digest(serialize(tasks)))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
