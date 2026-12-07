"""Tiny API-Football client (standard library only)."""
import json
import os
import urllib.parse
import urllib.request

BASE = "https://v3.football.api-sports.io"


class ApiError(Exception):
    pass


def get(path, params=None):
    key = os.environ.get("API_FOOTBALL_KEY")
    if not key:
        raise ApiError("API_FOOTBALL_KEY is not set")
    url = f"{BASE}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-apisports-key": key})
    with urllib.request.urlopen(req, timeout=30) as r:
        left = r.headers.get("x-ratelimit-requests-remaining")
        body = json.load(r)
    if body.get("errors"):
        raise ApiError(str(body["errors"]))
    print(f"[api] {path} ok - requests left today: {left}")
    return body.get("response", [])
