from __future__ import annotations

import json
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
            return _fetch(req, retries, timeout)
        except urllib.error.HTTPError as e:
            # A shared site that still says "too many requests" after the retries: stop asking it
            # for the rest of this run (its other companies fail fast and keep their roles), rather
            # than retrying every company in turn. It's tried again next run.
            if e.code == 429 and site in SHARED_SITES:
                _refused.add(site)
            raise


class RefusedThisRun(Exception):
    """A shared job system said "too many requests" earlier in this run, so it isn't asked again."""


_refused: set = set()


# Job systems where each company has its own address but they all run on the same servers,
# so they're treated as one site: one request at a time across all their companies, with a
# pause between requests. From GitHub's servers, Workday answered "too many requests" when
# several companies were checked at once (1 Dec 2026).
SHARED_SITES = {"myworkdayjobs.com": 1.5}  # seconds between requests


def _site_key(host: str) -> str:
    for shared in SHARED_SITES:
        if host == shared or host.endswith("." + shared):
            return shared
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


def _fetch(req, retries: int, timeout: int) -> bytes:
    # 429 "Too Many Requests" gets more patient retries than other errors: several companies on
    # the same job system (e.g. Workable) are checked at once, and the site asks us to slow down.
    max_attempts = max(retries, 4) + 1
    for attempt in range(max_attempts):
        wait = 2 * (attempt + 1)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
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
