"""Check each pin of requirements.lock against the PyPI JSON API.

A pin passes when each locked file has an upload time on or before the limit and is not yanked.
Usage: python check_lock.py [requirements.lock]
"""
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

LIMIT = "2026-10-31T23:59:59.999999Z"  # uploaded on or before 2026-10-31 (UTC)
text = open(sys.argv[1] if len(sys.argv) > 1 else "requirements.lock").read()
pins = re.findall(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)(.*?)(?=^\S|\Z)", text, re.M | re.S)


def check(pin):
    name, version, rest = pin
    locked = set(re.findall(r"sha256:([0-9a-f]{64})", rest))
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json") as r:
        files = [f for f in json.load(r)["urls"] if f["digests"]["sha256"] in locked]
    newest = max(f["upload_time_iso_8601"] for f in files)
    ok = len(files) == len(locked) and newest <= LIMIT and not any(f["yanked"] for f in files)
    return ok, newest, f"{name}=={version}", len(files), len(locked)


with ThreadPoolExecutor(8) as pool:
    rows = sorted(pool.map(check, pins), key=lambda r: r[1])
for ok, newest, pin, found, locked in rows:
    print("ok  " if ok else "FAIL", newest, pin, f"files={found}/{locked}")
bad = [r for r in rows if not r[0]]
print(f"{len(rows)} pins, {len(bad)} failures, newest upload {rows[-1][1]} ({rows[-1][2]})")
sys.exit(1 if bad else 0)
