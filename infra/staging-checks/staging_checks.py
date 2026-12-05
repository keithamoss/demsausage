#!/usr/bin/env python3
"""
D9's staging checks (doc 20 D9, doc 15 §10): how Cloudflare caches the site.

Run by the maintainer at the rehearsal, on the flipped staging, through Access
with the service token. The procedure, including the temporary changes some
checks need, is in this folder's README. Python 3.10+ standard library only.

Each subcommand fetches the given paths and reports what came back:

    prime       fetch each path twice; ok if the second answer came from Cloudflare's cache
    revalidate  check 3: fetch each path three times; ok if the 2nd and 3rd were revalidated
    stale       checks 1 and 2, while the origin is broken: ok if Cloudflare served stale
    brotli      check 4: fetch a points file with Accept-Encoding br, gzip and none

Usage:
    export CF_ACCESS_CLIENT_ID=... CF_ACCESS_CLIENT_SECRET=...
    python3 staging_checks.py prime --base-url https://staging.democracysausage.org /_d9/index.html
    python3 staging_checks.py brotli --json --base-url https://staging.democracysausage.org \\
        /data/12/v3-20270104093000/points.json

The token's headers are sent only over https and when both variables are set; neither they
nor any cookie is ever printed. Exit status: 0 when every result is ok, 1 when
any isn't, 2 on a usage error.
"""

import argparse
import gzip
import http.client
import json
import os
import sys
import time
import zlib
from urllib.parse import urlsplit

# Cloudflare's cf-cache-status values that mean the answer came from its cache.
CACHED = {"HIT", "REVALIDATED", "EXPIRED", "UPDATING", "STALE"}
# REVALIDATED: the cached copy was checked with the origin (304).
# EXPIRED: it was cached but the origin sent the whole file again (200).
# Either way max-age=0 is cached, not bypassed (BYPASS or DYNAMIC).
REVALIDATED = {"REVALIDATED", "EXPIRED"}

# The response headers recorded; everything else (cookies included) is dropped.
RECORDED_HEADERS = (
    "cf-cache-status",
    "age",
    "cache-control",
    "content-encoding",
    "content-type",
    "cf-ray",
)

# A connection Cloudflare can't make (52x) can take about 20 s before it answers.
TIMEOUT_SECONDS = 60


def fetch(base_url: str, path: str, accept_encoding: str | None = None) -> dict:
    """
    GET `path` from `base_url`, with the Access service token if it's set.

    Args:
        base_url: scheme and host, such as "https://staging.democracysausage.org".
        path: the path to fetch, such as "/_d9/index.html".
        accept_encoding: the Accept-Encoding header to send; None sends none at
            all (http.client would otherwise add "identity").

    Returns:
        {"path", "status", the RECORDED_HEADERS that came back, "bytes", "body"};
        "body" is the raw body, which callers drop before printing. If the
        request fails (a timeout, a reset), "status" is None and "error" says
        why, so one failed path doesn't lose the other results.
    """
    url = urlsplit(base_url)
    connection_class = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_class(url.netloc, timeout=TIMEOUT_SECONDS)

    try:
        connection.putrequest("GET", path, skip_accept_encoding=True)
        if accept_encoding is not None:
            connection.putheader("Accept-Encoding", accept_encoding)
        client_id = os.environ.get("CF_ACCESS_CLIENT_ID")
        client_secret = os.environ.get("CF_ACCESS_CLIENT_SECRET")
        connection.putheader("User-Agent", "demsausage-d9-checks")
        # Never send the token over plain HTTP (the local nginx test uses http).
        if client_id and client_secret and url.scheme == "https":
            connection.putheader("CF-Access-Client-Id", client_id)
            connection.putheader("CF-Access-Client-Secret", client_secret)
        connection.endheaders()

        response = connection.getresponse()
        body = response.read()
    except (OSError, http.client.HTTPException) as err:
        result = {"path": path, "status": None, "error": f"{type(err).__name__}: {err}"}
        result.update(dict.fromkeys(RECORDED_HEADERS))
        result.update(bytes=0, body=b"")
        return result
    finally:
        connection.close()

    result = {"path": path, "status": response.status}
    for name in RECORDED_HEADERS:
        result[name] = response.getheader(name)
    result["bytes"] = len(body)
    result["body"] = body
    return result


def without_body(result: dict) -> dict:
    """Return `result` without its raw body, ready to print."""
    return {key: value for key, value in result.items() if key != "body"}


def check_prime(base_url: str, paths: list[str]) -> list[dict]:
    """Fetch each path twice; ok if the second answer is a 200 from Cloudflare's cache."""
    results = []
    for path in paths:
        fetches = [without_body(fetch(base_url, path))]
        time.sleep(1)
        fetches.append(without_body(fetch(base_url, path)))
        last = fetches[-1]
        ok = last["status"] == 200 and last["cf-cache-status"] in CACHED
        results.append({"check": "prime", "path": path, "ok": ok, "fetches": fetches})
    return results


def check_revalidate(base_url: str, paths: list[str]) -> list[dict]:
    """
    Check 3: a max-age=0 file is cached and revalidated, not bypassed.

    Fetches each path three times, a second apart. ok when the 2nd and 3rd are
    200s with cf-cache-status REVALIDATED or EXPIRED.
    """
    results = []
    for path in paths:
        fetches = []
        for attempt in range(3):
            if attempt:
                time.sleep(1)
            fetches.append(without_body(fetch(base_url, path)))
        ok = all(
            f["status"] == 200 and f["cf-cache-status"] in REVALIDATED
            for f in fetches[1:]
        )
        results.append(
            {"check": "revalidate", "path": path, "ok": ok, "fetches": fetches}
        )
    return results


def check_stale(base_url: str, paths: list[str]) -> list[dict]:
    """
    Checks 1 and 2: with the origin broken, Cloudflare serves its stale copy.

    Run it at least 40 s after `prime`, so the short class's max-age=5 plus
    stale-while-revalidate=30 has passed and only stale-if-error is left.
    ok when the answer is a 200 with cf-cache-status STALE.
    """
    results = []
    for path in paths:
        result = without_body(fetch(base_url, path))
        ok = result["status"] == 200 and result["cf-cache-status"] == "STALE"
        results.append({"check": "stale", "path": path, "ok": ok, "fetches": [result]})
    return results


def readable(result: dict) -> bool:
    """
    Whether a client could read `result`'s body as JSON.

    Plain and gzip bodies are decoded and parsed. The standard library has no
    brotli decoder, so a br body counts as readable when it isn't plain JSON
    (that is, it really is compressed); its size is in the results.
    """
    body = result["body"]
    encoding = (result["content-encoding"] or "identity").lower()
    # json.loads raises ValueError (UnicodeDecodeError is one) on anything but JSON.
    try:
        if encoding == "br":
            if not body:
                return False
            json.loads(body)
            return False
        if encoding == "gzip":
            body = gzip.decompress(body)
        elif encoding != "identity":
            return False
        json.loads(body)
        return True
    except (OSError, EOFError, zlib.error, ValueError):
        return encoding == "br"


def check_brotli(base_url: str, paths: list[str]) -> list[dict]:
    """
    Check 4 (round 125): what a points file looks like to each kind of client.

    The file is stored brotli-only (doc 15 §4.1). Fetches it with
    Accept-Encoding "br", "gzip" and none. ok when each answer is a 200 the
    client can read: br may come back as br; gzip as gzip or plain (either is
    readable, doc 15 §10); none as plain.
    """
    results = []
    for path in paths:
        for accept_encoding in ("br", "gzip", None):
            result = fetch(base_url, path, accept_encoding)
            encoding = (result["content-encoding"] or "identity").lower()
            allowed = {
                "br": {"br", "identity"},
                "gzip": {"gzip", "identity"},
                None: {"identity"},
            }[accept_encoding]
            ok = result["status"] == 200 and encoding in allowed and readable(result)
            results.append(
                {
                    "check": "brotli",
                    "path": path,
                    "accept_encoding": accept_encoding or "none",
                    "ok": ok,
                    "fetches": [without_body(result)],
                }
            )
    return results


CHECKS = {
    "prime": check_prime,
    "revalidate": check_revalidate,
    "stale": check_stale,
    "brotli": check_brotli,
}


def print_text(results: list[dict]) -> None:
    """Print one line per fetch, for reading in a terminal."""
    for result in results:
        label = result["check"] + (
            f" ({result['accept_encoding']})" if "accept_encoding" in result else ""
        )
        print(f"{'ok  ' if result['ok'] else 'FAIL'} {label} {result['path']}")
        for f in result["fetches"]:
            print(
                f"     {f['status']} cf-cache-status={f['cf-cache-status']} age={f['age']} "
                f"content-encoding={f['content-encoding']} bytes={f['bytes']} cache-control={f['cache-control']!r}"
                + (f" error={f['error']}" if "error" in f else "")
            )


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments, run one check and print its results; return the exit status."""
    parser = argparse.ArgumentParser(
        description="D9's Cloudflare staging checks (see README.md)."
    )
    parser.add_argument("check", choices=sorted(CHECKS))
    parser.add_argument(
        "--base-url", required=True, help="such as https://staging.democracysausage.org"
    )
    parser.add_argument("--json", action="store_true", help="print the results as JSON")
    parser.add_argument("paths", nargs="+", help="paths to fetch, each starting with /")
    args = parser.parse_args(argv)

    if urlsplit(args.base_url).scheme not in ("http", "https") or not all(
        p.startswith("/") for p in args.paths
    ):
        parser.error(
            "--base-url needs http:// or https://, and each path must start with /"
        )

    results = CHECKS[args.check](args.base_url, args.paths)

    if args.json:
        print(json.dumps({"base_url": args.base_url, "results": results}, indent=2))
    else:
        print_text(results)
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
