"""Fetch Series Graph community ratings for the shows on my dashboard.

Runs in GitHub Actions (.github/workflows/seriesgraph.yml) with the repository secret
SERIESGRAPH_API_KEY. API docs and terms: https://seriesgraph.com/developers
  - max. 5 requests per second, responses may be cached for up to 12 hours
  - every displayed rating needs the Series Graph icon + name linked to attribution.url

Run locally:  SERIESGRAPH_API_KEY=... python tools/seriesgraph_ratings.py community.json
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.seriesgraph.com/v1"
DASHBOARD = Path(__file__).resolve().parent.parent / "data" / "dashboard.json"


def get(path, key):
    req = urllib.request.Request(API + path, headers={"X-API-Key": key, "User-Agent": "maximilianstickel.de dashboard"})
    for _ in range(4):
        time.sleep(0.3)  # stays below 5 requests per second
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None  # no community ratings yet
            if e.code != 429 and e.code < 500:
                raise
            time.sleep(float(e.headers.get("Retry-After") or 2))
    raise RuntimeError(f"Series Graph request failed: {path}")


def collect(dashboard, fetch):
    """Community ratings of every show I've watched, plus single episodes where I rated episodes."""
    shows = [s for s in dashboard["shows"] if s["status"] != "watchlist"]
    ids = [s["tmdb"] for s in shows]
    out = {}
    for i in range(0, len(ids), 50):
        res = fetch("/shows?ids=" + ",".join(map(str, ids[i:i + 50]))) or {}
        for x in res.get("data", []):
            out[str(x["show"]["tmdb_id"])] = {
                "rating": x["community"]["rating"], "votes": x["community"]["votes"],
                "url": x["attribution"]["url"], "icon": x["attribution"]["icon"],
            }
    for s in shows:
        entry = out.get(str(s["tmdb"]))
        if not entry or not s["episodesRated"]:
            continue
        res = fetch(f"/shows/{s['tmdb']}/episodes") or {}
        entry["episodes"] = {f"{e['season']}x{e['episode']}": e["rating"]
                             for e in res.get("episodes", []) if e.get("rating") is not None}
    return out


def main():
    key = os.environ.get("SERIESGRAPH_API_KEY")
    if not key:
        print("SERIESGRAPH_API_KEY ist noch nicht eingetragen, nichts zu tun.")
        return
    shows = collect(json.loads(DASHBOARD.read_text(encoding="utf-8")), lambda path: get(path, key))
    data = {"fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"), "shows": shows}
    Path(sys.argv[1]).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(shows)} Serien, {sum(len(s.get('episodes', {})) for s in shows.values())} Folgen")


if __name__ == "__main__":
    main()
