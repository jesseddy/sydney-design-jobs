# Temporary diagnostic: the same Workday requests as a normal run, at the same pace, logging
# each reply. Stops at the first refusal and prints it. Removed once read.
import time, urllib.request, urllib.error
from tracker import http
from tracker.__main__ import load_companies, COMPANIES
from tracker.sources import SOURCES
start = time.monotonic(); count = {"n": 0}
class Stop(Exception): pass
def logged(req, retries, timeout):
    count["n"] += 1
    t = time.monotonic() - start
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            print(f"{t:6.1f}s  #{count['n']:<3} {resp.status}  {req.full_url.split('/')[2]}")
            return resp.read()
    except urllib.error.HTTPError as e:
        print(f"{t:6.1f}s  #{count['n']:<3} {e.code}  {req.full_url.split('/')[2]}")
        print("---- refusal headers:")
        for k, v in e.headers.items():
            if k.lower() in ("server", "retry-after", "content-type", "cf-ray", "cf-mitigated") or k.lower().startswith(("x-rate", "x-wd")):
                print(f"  {k}: {v}")
        print("---- refusal body (first 400 chars):")
        print(e.read()[:400].decode("utf-8", "replace"))
        raise Stop()
http._fetch = logged
for c in [c for c in load_companies(COMPANIES) if c.system == "workday"]:
    try:
        SOURCES["workday"](c.slug)
    except Stop:
        print(f"Refused after {count['n']} requests, {time.monotonic()-start:.0f}s in, at {c.name}.")
        break
else:
    print(f"All {count['n']} requests succeeded in {time.monotonic()-start:.0f}s.")
