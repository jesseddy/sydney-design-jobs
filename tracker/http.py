from __future__ import annotations

import email.message
import io
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "sydney-design-jobs-tracker/0.1"


def get(
    url: str,
    *,
    accept: str = "application/json",
    data: bytes | None = None,
    content_type: str | None = None,
    retries: int = 2,
    timeout: int = 30,
) -> bytes:
    headers = {"User-Agent": USER_AGENT, "Accept": accept}
    if content_type:
        headers["Content-Type"] = content_type
    req = urllib.request.Request(url, data=data, headers=headers)  # POST when data is given
    # One request at a time per site, so companies sharing a job system (many Ashby, Lever or
    # Workable boards) don't hit it all at once. Different sites still run in parallel.
    site = _site_key(urllib.parse.urlsplit(url).hostname or "")
    with _host_lock(site):
        if site in _refused:
            raise RefusedThisRun(f"{site} refused requests earlier in this run; skipped until next run")
        _pace(site)
        try:
            return _fetch(req, retries, timeout, via_curl=site in CURL_SITES)
        except urllib.error.HTTPError as e:
            # A shared site that still says "too many requests" after the retries: stop asking it
            # for the rest of this run (its other companies fail fast and keep their roles), rather
            # than retrying every company in turn. It's tried again next run.
            if e.code == 429 and site in SITES:
                _refused.add(site)
            raise


class RefusedThisRun(Exception):
    """A shared job system said "too many requests" earlier in this run, so it isn't asked again."""


_refused: set = set()


# Per-site rules, keyed by host suffix (so "myworkdayjobs.com" covers every company's
# <tenant>.wdN.myworkdayjobs.com). A site here is treated as one site across all its companies:
# one request at a time, then:
#   gap:  seconds to wait between requests (shared servers or rate-limit pools)
#   curl: send requests through the curl program instead of Python's urllib. Workday's Cloudflare
#         bot check challenges Python on Debian, Ubuntu (GitHub's servers) and Fedora on the very
#         first request, but let curl through on every build tested: Fedora, Alpine, macOS and
#         Ubuntu (5 Dec 2026). It judges the client's TLS/HTTP "fingerprint", not the IP or rate.
# Add a site with curl=True only after testing that curl gets through and urllib doesn't.
SITES: dict[str, dict] = {
    "myworkdayjobs.com": {"gap": 1.5, "curl": True},
    "apply.workable.com": {"gap": 1.0},  # Workable rate-limited back-to-back requests (29 Nov 2026)
}
SHARED_SITES = {k: r["gap"] for k, r in SITES.items() if r.get("gap")}
CURL_SITES = {k for k, r in SITES.items() if r.get("curl")}


def _site_key(host: str) -> str:
    for site in SITES:
        if host == site or host.endswith("." + site):
            return site
    return host


_last_request: dict = {}


def _pace(site: str) -> None:
    """Wait out the pause since the last request to a shared site. Called holding its lock."""
    gap = SHARED_SITES.get(site)
    if gap:
        wait = _last_request.get(site, 0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last_request[site] = time.monotonic()


_locks: dict = {}
_locks_guard = threading.Lock()


def _host_lock(host: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(host, threading.Lock())


def _urlopen(req, timeout: int) -> bytes:
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _curl_open(req, timeout: int) -> bytes:
    """Make the request with the curl program. Returns the body like urlopen, and raises the same
    errors (HTTPError for 4xx/5xx, URLError when no answer), so retries work the same."""
    curl = shutil.which("curl")
    if not curl:
        raise RuntimeError("curl is needed for this site but isn't installed")
    fd, header_path = tempfile.mkstemp(prefix="tracker-curl-")
    os.close(fd)
    try:
        cmd = [curl, "--silent", "--show-error", "--location", "--max-time", str(timeout),
               "--dump-header", header_path, "--request", req.get_method()]
        for name, value in req.header_items():
            cmd += ["--header", f"{name}: {value}"]
        if req.data is not None:
            cmd += ["--data-binary", "@-"]  # body from stdin, so it isn't limited or escaped
        cmd.append(req.full_url)
        try:
            done = subprocess.run(cmd, input=req.data or b"", capture_output=True, timeout=timeout + 10)
        except subprocess.TimeoutExpired:
            raise TimeoutError(f"curl timed out after {timeout}s") from None
        if done.returncode != 0:
            raise urllib.error.URLError(f"curl exit {done.returncode}: {done.stderr.decode(errors='replace').strip()}")
        with open(header_path, encoding="latin-1") as f:
            code, reason, headers = _parse_curl_headers(f.read())
    finally:
        os.unlink(header_path)
    if code >= 400:
        raise urllib.error.HTTPError(req.full_url, code, reason, headers, io.BytesIO(done.stdout))
    return done.stdout


def _parse_curl_headers(text: str):
    """Status code, reason and headers of the last response in curl's header dump (it holds one
    block per response when redirects are followed)."""
    blocks = [b for b in text.replace("\r\n", "\n").split("\n\n") if b.strip().startswith("HTTP/")]
    if not blocks:
        raise urllib.error.URLError("curl returned no response headers")
    status, *lines = blocks[-1].strip().split("\n")
    parts = status.split(" ", 2)  # "HTTP/2 429" or "HTTP/1.1 429 Too Many Requests"
    headers = email.message.Message()
    for line in lines:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip()] = value.strip()
    return int(parts[1]), (parts[2] if len(parts) > 2 else ""), headers


def _fetch(req, retries: int, timeout: int, via_curl: bool = False) -> bytes:
    # 429 "Too Many Requests" gets more patient retries than other errors: several companies on
    # the same job system (e.g. Workable) are checked at once, and the site asks us to slow down.
    max_attempts = max(retries, 4) + 1
    for attempt in range(max_attempts):
        wait = 2 * (attempt + 1)
        try:
            return (_curl_open if via_curl else _urlopen)(req, timeout)
        except urllib.error.HTTPError as e:
            # A Cloudflare challenge (cf-mitigated: challenge) won't clear by retrying; fail fast.
            if e.code == 429 and e.headers and e.headers.get("cf-mitigated"):
                raise
            if e.code == 429 and attempt < max_attempts - 1:
                retry_after = e.headers.get("Retry-After", "")
                # Some sites send "Retry-After: 0"; still back off rather than retrying instantly.
                wait = int(retry_after) if retry_after.isdigit() and int(retry_after) > 0 else 5 * (attempt + 1)
                wait = min(wait, 60)
            # Other 4xx means the URL or slug is wrong; retrying won't help.
            elif e.code < 500 or attempt >= retries:
                raise
        except (urllib.error.URLError, TimeoutError):
            if attempt >= retries:
                raise
        time.sleep(wait)
    raise RuntimeError("unreachable")


def get_json(url: str):
    return json.loads(get(url))


def post_json(url: str, body: dict):
    return json.loads(get(url, data=json.dumps(body).encode(), content_type="application/json"))
