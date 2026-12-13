#!/usr/bin/env python3
"""Fetch Google Play app metadata + reviews into public/apps.json.

Reads the app list from config/apps.json ({"apps": [{"appId": ...,
"category": ..., "state": ...}]}) and writes the schema documented in
README, which is all the frontend depends on. Replaces the old broken
Python stubs (main.py / dashboard.py / google_play_reviews.py) that were
split out of agristack-farmers-voice with this project.

Data source is swappable through config: the config may carry top-level
"source" and "baseUrl" fields. Supported backends:
  - "scraper"  (default): google-play-scraper, direct from the Play Store.
  - "gplayapi": a deployed google-play-api instance (default base URL
    https://gplayapi.cashlessconsumer.in); stdlib HTTP only, no pip deps.
--source / --base-url CLI flags override the config for one-off runs.
Both backends map into the exact same output schema; the UI never knows
which one produced the file.

Usage:
    pip install google-play-scraper   # only for the scraper backend
    python3 scripts/fetch_reviews.py [--config config/apps.json]
                                     [--out public/apps.json]
                                     [--count 200] [--lang en] [--country in]
                                     [--only com.example.app]
                                     [--source scraper|gplayapi]
                                     [--base-url https://gplayapi.cashlessconsumer.in]

A single failing app is logged and skipped; the run still writes the rest.
Exit code is non-zero only if the config is unreadable or no app succeeds.
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def to_iso(value):
    """google-play-scraper gives epoch seconds / datetime; gplayapi gives
    epoch milliseconds and date-only strings ("2026-12-12"). Normalise all
    to full UTC ISO timestamps."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 1e11 else value  # epoch ms -> s
        return datetime.fromtimestamp(seconds, tz=timezone.utc).isoformat().replace("+00:00", "Z")
    text = str(value)
    if len(text) == 10 and text[4] == "-" and text[7] == "-":  # YYYY-MM-DD
        return f"{text}T00:00:00Z"
    return text


def map_review(r, app_id):
    rid = r.get("reviewId")
    return {
        "id": rid,
        "userName": r.get("userName") or "Anonymous",
        "date": to_iso(r.get("at")),
        "score": r.get("score"),
        "scoreText": str(r.get("score")) if r.get("score") is not None else None,
        "url": f"https://play.google.com/store/apps/details?id={app_id}&reviewId={rid}" if rid else None,
        "title": r.get("title"),
        "text": (r.get("content") or "").strip(),
    }


def fetch_one_scraper(entry, *, count, lang, country):
    from google_play_scraper import app as scraper_app, reviews as scraper_reviews

    app_id = entry["appId"]
    meta = scraper_app(app_id, lang=lang, country=country)
    raw_reviews, _ = scraper_reviews(app_id, lang=lang, country=country, count=count)
    return {
        "appId": app_id,
        "name": meta.get("title") or app_id,
        # Labels come from our config, not the store.
        "state": entry.get("state"),
        "category": entry.get("category"),
        "installs": meta.get("installs"),
        "minInstalls": meta.get("minInstalls"),
        "maxInstalls": meta.get("maxInstalls"),
        "score": meta.get("score"),
        "ratingsCount": meta.get("ratings"),
        "developerEmail": meta.get("developerEmail"),
        "icon": meta.get("icon"),
        "url": meta.get("url") or f"https://play.google.com/store/apps/details?id={app_id}",
        "updated": to_iso(meta.get("updated")),
        "version": meta.get("version"),
        "contentRating": meta.get("contentRating"),
        "privacyPolicy": meta.get("privacyPolicy"),
        "reviews": [map_review(r, app_id) for r in raw_reviews],
    }


def _http_get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "uservoice-fetch/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def map_review_gplayapi(r, app_url):
    # gplayapi reviews carry no userName; keep the schema's null-tolerant
    # shape and link to the app page (api review ids are not Play reviewIds,
    # so do not fabricate a Play deep link).
    return {
        "id": r.get("id"),
        "userName": r.get("userName") or "Anonymous",
        "date": to_iso(r.get("date")),
        "score": r.get("score"),
        "scoreText": str(r.get("score")) if r.get("score") is not None else None,
        "url": app_url,
        "title": r.get("title"),
        "text": (r.get("text") or "").strip(),
    }


def fetch_one_gplayapi(entry, *, count, base_url):
    app_id = entry["appId"]
    quoted = urllib.parse.quote(app_id, safe="")
    base = base_url.rstrip("/")
    meta = _http_get_json(f"{base}/api/apps/{quoted}")
    raw = _http_get_json(f"{base}/api/apps/{quoted}/reviews")
    reviews_data = raw.get("results", {}).get("data", []) if isinstance(raw, dict) else []
    app_url = (
        meta.get("playstoreUrl")
        or f"https://play.google.com/store/apps/details?id={app_id}"
    )
    return {
        "appId": app_id,
        "name": meta.get("title") or app_id,
        # Labels come from our config, not the store.
        "state": entry.get("state"),
        "category": entry.get("category"),
        "installs": meta.get("installs"),
        "minInstalls": meta.get("minInstalls"),
        "maxInstalls": meta.get("maxInstalls"),
        "score": meta.get("score"),
        "ratingsCount": meta.get("ratings"),
        "developerEmail": meta.get("developerEmail"),
        "icon": meta.get("icon"),
        # meta["url"] points at the API itself; playstoreUrl is the store page.
        "url": app_url,
        "updated": to_iso(meta.get("updated")),
        "version": meta.get("version"),
        "contentRating": meta.get("contentRating"),
        "privacyPolicy": meta.get("privacyPolicy"),
        "reviews": [map_review_gplayapi(r, app_url) for r in reviews_data[:count]],
    }


def fetch_one(entry, *, count, lang, country, source, base_url):
    if source == "gplayapi":
        return fetch_one_gplayapi(entry, count=count, base_url=base_url)
    return fetch_one_scraper(entry, count=count, lang=lang, country=country)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", default=str(ROOT / "config" / "apps.json"))
    p.add_argument("--out", default=str(ROOT / "public" / "apps.json"))
    p.add_argument("--count", type=int, default=200, help="reviews per app (default 200)")
    p.add_argument("--lang", default="en")
    p.add_argument("--country", default="in")
    p.add_argument("--only", help="fetch only this appId (config entry still supplies labels)")
    p.add_argument("--source", choices=["scraper", "gplayapi"],
                   help="data backend (default: config 'source', else scraper)")
    p.add_argument("--base-url", help="gplayapi base URL (default: config 'baseUrl')")
    args = p.parse_args(argv)

    try:
        config = json.loads(Path(args.config).read_text())
        entries = config["apps"] if isinstance(config, dict) else config
    except Exception as e:
        print(f"error: cannot read config {args.config}: {e}", file=sys.stderr)
        return 2

    cfg = config if isinstance(config, dict) else {}
    source = args.source or cfg.get("source") or "scraper"
    if source not in ("scraper", "gplayapi"):
        print(f"error: unknown source {source!r} in config (expected scraper|gplayapi)", file=sys.stderr)
        return 2
    base_url = args.base_url or cfg.get("baseUrl") or cfg.get("base_url") \
        or "https://gplayapi.cashlessconsumer.in"
    print(f"source: {source}" + (f" ({base_url})" if source == "gplayapi" else ""))

    if source == "scraper":
        try:
            from google_play_scraper import app as _  # noqa: F401
        except ImportError:
            print("error: google-play-scraper not installed. Run: pip install google-play-scraper", file=sys.stderr)
            return 2
    if args.only:
        entries = [e for e in entries if e.get("appId") == args.only]
        if not entries:
            print(f"error: appId {args.only} not found in config", file=sys.stderr)
            return 2

    apps, failures = [], 0
    for entry in entries:
        app_id = entry.get("appId")
        try:
            result = fetch_one(entry, count=args.count, lang=args.lang, country=args.country,
                               source=source, base_url=base_url)
            apps.append(result)
            print(f"ok    {app_id}: {len(result['reviews'])} reviews, score={result['score']}")
        except Exception as e:  # keep going: one bad app must not kill the refresh
            failures += 1
            print(f"FAIL  {app_id}: {type(e).__name__}: {e}", file=sys.stderr)

    if not apps:
        print("error: no apps fetched; leaving output untouched", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(apps, ensure_ascii=False, indent=1))
    print(f"\nwrote {len(apps)} apps ({failures} failed) -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
