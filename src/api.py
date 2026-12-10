"""Tiny SportDB.dev client (standard library only)."""
import json
import os
import urllib.parse
import urllib.request

BASE = "https://api.sportdb.dev"


class ApiError(Exception):
    pass


def get(path, params=None):
    key = os.environ.get("SPORTDB_API_KEY")
    if not key:
        raise ApiError("SPORTDB_API_KEY is not set")
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-API-Key": key, "User-Agent": "match-radar/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    print(f"[api] GET {path} ok")
    return body
