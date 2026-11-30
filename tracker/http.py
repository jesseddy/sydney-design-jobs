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
    with _host_lock(urllib.parse.urlsplit(url).hostname or ""):
        return _fetch(req, retries, timeout)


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
