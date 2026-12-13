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

Review volume:
  - Default: --count reviews per app (both backends honour it; the
    gplayapi backend passes num=<count> instead of its 100 default).
  - --all-reviews: paginate until the backend is exhausted (gplayapi:
    streaming export endpoint where available, else num=500 token
    pages; scraper: continuation-token loop). Note some deployments
    cap pages (export cap 10k/app; older gplayapi builds return at
    most one 500-review page with an empty token — the fetch logs what
    it got per app, and manifest/output counts stay honest).
  - --max-reviews-per-app N caps --all-reviews runs (0 = no extra cap).

Multi-dashboard instances:
    python3 scripts/fetch_reviews.py --instance config/instance.json --all-reviews
fetches every dashboard preset listed in the instance file and publishes,
per dashboard, <stem>-apps.json (metadata + summaries, no reviews) and
<stem>/<appId>.parquet per app (snappy; needs pyarrow, else a JSON
fallback), plus the public/dashboards.json manifest the site switches on.
Single-preset mode still writes plain JSON to --out.

Usage:
    pip install google-play-scraper   # only for the scraper backend
    python3 scripts/fetch_reviews.py [--config config/apps.json]
                                     [--out public/apps.json]
                                     [--instance config/instance.json]
                                     [--count 200] [--all-reviews]
                                     [--max-reviews-per-app 0]
                                     [--lang en] [--country in]
                                     [--only com.example.app]
                                     [--source scraper|gplayapi]
                                     [--base-url https://gplayapi.cashlessconsumer.in]

A single failing app is logged and skipped; the run still writes the rest.
Exit code is non-zero only if the config is unreadable or no app succeeds.
"""

import argparse
import html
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


def fetch_one_scraper(entry, *, wanted, lang, country):
    from google_play_scraper import app as scraper_app, reviews as scraper_reviews

    app_id = entry["appId"]
    meta = scraper_app(app_id, lang=lang, country=country)
    if wanted is None:  # all reviews: continuation-token loop to exhaustion
        raw_reviews, token = [], None
        while True:
            data, token = scraper_reviews(
                app_id, lang=lang, country=country, count=1000,
                continuation_token=token)
            raw_reviews.extend(data)
            if not data or not token:
                break
    else:
        raw_reviews, _ = scraper_reviews(app_id, lang=lang, country=country, count=wanted)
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
    # Paged v1 reviews carry no userName; export rows may. Keep the
    # schema's null-tolerant shape and link to the app page (api review
    # ids are not Play reviewIds, so do not fabricate a Play deep link).
    # Handles both shapes: paged {id,date,text} and export {reviewId,at,content}.
    return {
        "id": r.get("id") or r.get("reviewId"),
        "userName": r.get("userName") or "Anonymous",
        "date": to_iso(r.get("date") or r.get("at")),
        "score": r.get("score"),
        "scoreText": str(r.get("score")) if r.get("score") is not None else None,
        "url": app_url,
        "title": r.get("title"),
        "text": (r.get("text") or r.get("content") or "").strip(),
    }


def _gplayapi_export(base, quoted):
    """Stream all reviews via the export endpoint (newer deployments).
    Returns the review list, or None when the endpoint is absent (404)
    so the caller can fall back to paged v1 reviews."""
    url = f"{base}/api/apps/{quoted}/reviews/export?format=ndjson"
    req = urllib.request.Request(url, headers={"User-Agent": "uservoice-fetch/1.0"})
    try:
        resp = urllib.request.urlopen(req, timeout=300)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    rows = []
    with resp:
        for line in resp:
            line = line.strip()
            if line:
                rows.append(json.loads(line.decode("utf-8")))
    return rows


def fetch_reviews_gplayapi(base, app_id, wanted):
    """All reviews (`wanted is None`) or up to `wanted`, from gplayapi.

    All-mode tries the streaming export first (server-capped, currently
    10k/app), then falls back to num=500 pages following
    nextPaginationToken until the page is short or the token empties.
    Older deployments expose neither export nor a token, which caps a
    run at one 500-review page — visible in the per-app counts we log.
    """
    quoted = urllib.parse.quote(app_id, safe="")
    if wanted is None:
        exported = _gplayapi_export(base, quoted)
        if exported is not None:
            return exported
    collected, token = [], None
    while wanted is None or len(collected) < wanted:
        num = 500 if wanted is None else min(500, wanted - len(collected))
        params = {"num": num, "sort": "newest"}
        if token:
            params["nextPaginationToken"] = token
        url = f"{base}/api/apps/{quoted}/reviews?" + urllib.parse.urlencode(params)
        raw = _http_get_json(url)
        results = raw.get("results", {}) if isinstance(raw, dict) else {}
        data = results.get("data", [])
        collected.extend(data)
        token = (results.get("nextPaginationToken") or "").strip()
        if not data or len(data) < num or not token:
            break
    return collected if wanted is None else collected[:wanted]


def fetch_one_gplayapi(entry, *, wanted, base_url):
    app_id = entry["appId"]
    quoted = urllib.parse.quote(app_id, safe="")
    base = base_url.rstrip("/")
    meta = _http_get_json(f"{base}/api/apps/{quoted}")
    reviews_data = fetch_reviews_gplayapi(base, app_id, wanted)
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
        "reviews": [map_review_gplayapi(r, app_url) for r in reviews_data],
    }


def fetch_one(entry, *, wanted, lang, country, source, base_url):
    if source == "gplayapi":
        return fetch_one_gplayapi(entry, wanted=wanted, base_url=base_url)
    return fetch_one_scraper(entry, wanted=wanted, lang=lang, country=country)


THEMES = [
    ("Blocked / locked wallet", ["blocked", "lock"]),
    ("Money stuck", ["stuck"]),
    ("Support unresponsive", ["support", "no response", "no reply", "customer care"]),
    ("Debited, not credited", ["debited", "not credited", "not received"]),
    ("Worst / terrible", ["worst", "terrible", "pathetic"]),
    ("Uninstalled", ["uninstall"]),
    ("Slow / glitchy", ["slow", "glitch", "bug", "crash"]),
    ("Location / privacy", ["location permission", "privacy"]),
]


def _score_dist(reviews):
    dist = {str(s): 0 for s in range(1, 6)}
    for r in reviews:
        s = round(r.get("score") or 0)
        if str(s) in dist:
            dist[str(s)] += 1
    return dist


def _theme_counts(reviews, limit):
    low = [r for r in reviews if (r.get("score") or 5) <= 2]
    out = []
    for label, keys in THEMES:
        n = sum(1 for r in low
                if any(k in (r.get("text") or "").lower() for k in keys))
        if n:
            out.append({"label": label, "count": n})
    return sorted(out, key=lambda t: -t["count"])[:limit]


def _date_range(reviews):
    dates = [r["date"] for r in reviews if r.get("date")]
    return {"newest": max(dates) if dates else None,
            "oldest": min(dates) if dates else None}


def app_summary(app):
    reviews = app.get("reviews") or []
    avg = (sum(r.get("score") or 0 for r in reviews) / len(reviews)
           if reviews else None)
    return {"reviewCount": len(reviews),
            "avgScore": round(avg, 3) if avg is not None else None,
            "dist": _score_dist(reviews),
            "themes": _theme_counts(reviews, 3),
            **_date_range(reviews)}


def list_summary(apps):
    reviews = [r for a in apps for r in (a.get("reviews") or [])]
    total_ratings = sum(a.get("ratingsCount") or 0 for a in apps)
    weighted = sum((a.get("score") or 0) * (a.get("ratingsCount") or 0)
                   for a in apps)
    return {"appCount": len(apps),
            "reviewCount": len(reviews),
            "totalRatings": total_ratings,
            "weightedScore": (round(weighted / total_ratings, 3)
                              if total_ratings else None),
            "dist": _score_dist(reviews),
            "themes": _theme_counts(reviews, 5),
            **_date_range(reviews)}


def auto_category(app):
    """Deterministic auto-categorisation from name/developer/appId.

    First match wins (order matters: agent/merchant surfaces before the
    generic payment/bank buckets they often also match). The preset's
    own category is preserved separately as presetCategory."""
    text = " ".join(str(app.get(k) or "") for k in
                    ("name", "appId", "developerEmail")).lower()
    rules = [
        ("Government", [".gov", "govt", "uidai", "nic.", "npci"]),
        ("Merchant / Agent", ["merchant", "agent", "aeps", "aadhaar", "matm",
                              "mitra", "paynearby", "spice money", "relipay",
                              "payworld", "merchants", "business app", "for business"]),
        ("Insurance", ["insurance", "policy", "assurance"]),
        ("Investment", ["mutual fund", "stocks", "stock ", "shares", "demat",
                        "invest", "sip", "gold", "trading", "broker"]),
        ("Lending", ["loan", "lending", "emi", "bnpl", "pay later",
                     "credit score", "instant loan"]),
        ("Payments / UPI", ["upi", "wallet", "pay", "payment", "bharatpe"]),
        ("Bank", ["bank", "banking"]),
    ]
    for label, keys in rules:
        if any(k in text for k in keys):
            return label
    return "Fintech"


def write_dashboard_outputs(apps, stem, public_dir):
    """Write one dashboard's published outputs under public/:
    <stem>-apps.json (app metadata + per-app summary, NO reviews — this
    is all the apps dashboard needs) and <stem>/<appId>.parquet per app
    (flattened reviews, snappy + dictionary encoded, read client-side
    via WASM codecs; per-app files so static gzip hosting needs no
    byte-range reads). Without pyarrow, falls back to a single JSON file.
    Returns (apps_data_rel, parquet_rel_or_None) relative to public/."""
    # Preserve AI summaries from a previous publish of this dashboard
    # (scripts/generate_summaries.py owns them; refetch must not wipe them).
    prior_ai = {}
    prior_path = stem.with_name(stem.name + "-apps.json")
    if prior_path.exists():
        try:
            for old in json.loads(prior_path.read_text()):
                if old.get("aiSummary"):
                    prior_ai[old["appId"]] = old
        except Exception:
            prior_ai = {}
    apps_meta = []
    for a in apps:
        meta = {k: v for k, v in a.items() if k != "reviews"}
        meta["presetCategory"] = meta.get("category")
        meta["category"] = auto_category(meta)
        meta["summary"] = app_summary(a)
        old = prior_ai.get(a["appId"])
        if old:
            for k in ("aiSummary", "aiSummaryProvider", "aiSummaryReviews"):
                if old.get(k):
                    meta[k] = old[k]
        apps_meta.append(meta)
    apps_data_path = stem.with_name(stem.name + "-apps.json")
    apps_data_path.parent.mkdir(parents=True, exist_ok=True)
    apps_data_path.write_text(json.dumps(apps_meta, ensure_ascii=False, indent=1))
    apps_rel = str(apps_data_path.relative_to(public_dir))
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError:
        full_path = stem.with_suffix(".json")
        full_path.write_text(json.dumps(apps, ensure_ascii=False, indent=1))
        print("warning: pyarrow not installed; wrote full JSON instead of "
              "Parquet (pip install pyarrow for the compact format)",
              file=sys.stderr)
        return str(full_path.relative_to(public_dir)), None
    schema = pa.schema([
        ("app_id", pa.string()), ("app_name", pa.string()),
        ("state", pa.string()), ("category", pa.string()),
        ("id", pa.string()), ("user_name", pa.string()),
        ("date", pa.string()), ("score", pa.int16()),
        ("score_text", pa.string()), ("url", pa.string()),
        ("title", pa.string()), ("text", pa.string()),
    ])
    columns = list(schema.names)
    # One Parquet FILE per app (public/data/<stem>/<appId>.parquet):
    # the client fetches only the apps it shows (on-demand), and plain
    # whole-file GETs work on gzip static hosting where byte-range
    # reads against a gzipped Parquet stream would corrupt offsets.
    out_dir = stem.parent / stem.name
    out_dir.mkdir(parents=True, exist_ok=True)
    for a in apps:
        cols = {name: [] for name in columns}
        for r in a.get("reviews") or []:
            cols["app_id"].append(a["appId"])
            cols["app_name"].append(a.get("name"))
            cols["state"].append(a.get("state"))
            cols["category"].append(a.get("category"))
            cols["id"].append(r.get("id"))
            cols["user_name"].append(r.get("userName"))
            cols["date"].append(r.get("date"))
            cols["score"].append(r.get("score"))
            cols["score_text"].append(r.get("scoreText"))
            cols["url"].append(r.get("url"))
            cols["title"].append(r.get("title"))
            cols["text"].append(r.get("text"))
        pq.write_table(pa.table(cols, schema=schema),
                       out_dir / f"{a['appId']}.parquet",
                       compression="snappy", use_dictionary=True,
                       write_statistics=True)
    return apps_rel, str(out_dir.relative_to(public_dir))


def _manifest_entries(doc):
    """Manifest may be the current object form or a legacy bare array."""
    if isinstance(doc, dict):
        return doc.get("dashboards") or []
    return doc if isinstance(doc, list) else []


def write_seo_files(entries, instance_cfg, public_dir, unique_app_count):
    """Write crawlers/AEO-GEO files for the instance: llms.txt, sitemap.xml,
    robots.txt, and one static SEO shell page per list (<id>/index.html)
    linking into the SPA hash routes. Absolute URLs come from the instance
    config's siteUrl when set; otherwise links stay relative."""
    site = (instance_cfg.get("siteUrl") or "").strip()
    base = site.rstrip("/") + "/" if site else ""
    instance_name = instance_cfg.get("instance") or "UserVoice"

    def U(p):
        return f"{base}{p.lstrip('/')}" if base else p

    total_reviews = sum(e.get("reviewCount") or 0 for e in entries)
    total_listings = sum(e.get("appCount") or 0 for e in entries)

    # --- llms.txt -----------------------------------------------------------
    lines = [
        f"# UserVoice · {instance_name}",
        "",
        f"> UserVoice is an open, static dashboard over Google Play reviews. "
        f"This {instance_name} instance covers {len(entries)} review lists, "
        f"{unique_app_count} unique apps ({total_listings} app-listings) and "
        f"{total_reviews:,} fetched reviews of Indian fintech apps, in users' "
        f"own words, verbatim from Google Play.",
        "",
        "## Lists",
        "",
    ]
    for e in entries:
        lines.append(
            f"- [{e['title']}]({U(e['id'] + '/')}): {e.get('subtitle', '')} "
            f"— {e.get('appCount', 0)} apps, {e.get('reviewCount', 0):,} fetched reviews. "
            f"[Apps]({base}#/{e['id']}/dashboard) · "
            f"[Reviews list]({base}#/{e['id']}/reviews) · "
            f"[Watch (TV)]({base}#/{e['id']}/watch)")
    lines += [
        "",
        "## Data",
        "",
        f"- [Instance overall dashboard]({base}#/)",
        f"- [Lists index]({base}#/lists)",
        f"- [Manifest (all lists + summaries)]({U('dashboards.json')})",
    ]
    for e in entries:
        lines.append(
            f"- {e['title']} data: [apps metadata]({U(e.get('appsData', ''))})"
            + (f" · [reviews Parquet dir]({U(e['parquetDir'] + '/')})" if e.get("parquetDir") else ""))
    lines += [
        "",
        "## Method",
        "",
        "- Review text is verbatim as posted on Google Play; counts labelled "
        "'fetched reviews' are a fetched sample (per-app caps apply, see manifest), "
        "while store rating totals come from app metadata.",
        "- Per-app AI summaries in apps metadata are generated from sampled "
        "reviews + rating distributions (see scripts/generate_summaries.py).",
        "- Built with the open UserVoice engine; data refreshes via "
        "scripts/fetch_reviews.py --instance.",
        "",
    ]
    (public_dir / "llms.txt").write_text("\n".join(lines))

    # --- robots.txt + sitemap.xml -------------------------------------------
    robots = "User-agent: *\nAllow: /\n"
    if base:
        robots += f"Sitemap: {base}sitemap.xml\n"
    (public_dir / "robots.txt").write_text(robots)
    if base:
        urls = [base] + [f"{base}{e['id']}/" for e in entries]
        items = "\n".join(
            f"  <url><loc>{html.escape(u)}</loc></url>" for u in urls)
        (public_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{items}\n</urlset>\n")

    # --- Per-list SEO shell pages --------------------------------------------
    for e in entries:
        summary = e.get("summary") or {}
        desc = (f"{e['title']} — {e.get('subtitle', '')} "
                f"{e.get('appCount', 0)} apps, {e.get('reviewCount', 0):,} fetched "
                f"Google Play reviews in users' own words. UserVoice · {instance_name}.")
        canonical = f'<link rel="canonical" href="{html.escape(base + e["id"] + "/")}" />\n' if base else ""
        og_url = f'<meta property="og:url" content="{html.escape(base + e["id"] + "/")}" />\n' if base else ""
        ld = {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "name": f"{e['title']} — UserVoice · {instance_name}",
            "description": desc,
            "inLanguage": "en-IN",
            "creator": {"@type": "Organization", "name": instance_name},
            **({"url": base + e["id"] + "/"} if base else {}),
            "distribution": [
                {"@type": "DataDownload", "encodingFormat": "application/json",
                 "contentUrl": (base + e["appsData"]) if base else e.get("appsData", "")},
            ] if e.get("appsData") else [],
        }
        ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
        themes = summary.get("themes") or []
        themes_txt = (", ".join(f"{t['label']} ({t['count']})" for t in themes)
                      if themes else "—")
        page = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{html.escape(e['title'])} — UserVoice · {html.escape(instance_name)}</title>
    <meta name="description" content="{html.escape(desc, quote=True)}" />
    {canonical}<meta property="og:type" content="website" />
    <meta property="og:title" content="{html.escape(e['title'] + ' — UserVoice', quote=True)}" />
    <meta property="og:description" content="{html.escape(desc, quote=True)}" />
    {og_url}<meta name="twitter:card" content="summary" />
    <script type="application/ld+json">{ld_json}</script>
  </head>
  <body>
    <h1>{html.escape(e['title'])}</h1>
    <p>{html.escape(e.get('subtitle', ''))}</p>
    <p>{e.get('appCount', 0)} apps · {e.get('reviewCount', 0):,} fetched Google Play reviews
    {f"· weighted rating {summary.get('weightedScore')}★" if summary.get('weightedScore') else ""}
    {f"· newest review {summary.get('newest')}" if summary.get('newest') else ""}</p>
    <p>Top 1–2★ complaint themes: {html.escape(themes_txt)}</p>
    <ul>
      <li><a href="../#/{e['id']}/dashboard">Apps dashboard (with summaries)</a></li>
      <li><a href="../#/{e['id']}/reviews">Reviews list</a></li>
      <li><a href="../#/{e['id']}/watch">Watch (TV rotator)</a></li>
      <li><a href="../dashboards.json">Instance manifest (all lists)</a></li>
    </ul>
    <p>Reviews are verbatim as posted on Google Play. Built with UserVoice.</p>
  </body>
</html>
"""
        list_dir = public_dir / e["id"]
        list_dir.mkdir(parents=True, exist_ok=True)
        (list_dir / "index.html").write_text(page)
    print(f"wrote SEO files (llms.txt, robots.txt, sitemap, {len(entries)} list pages)")


class FetchConfigError(Exception):
    pass


def fetch_entries(entries, cfg, *, wanted, lang, country, source_override,
                  base_override, only):
    """Fetch one preset's apps. `wanted` is reviews-per-app (None = all).
    Returns (apps, failures, source, base_url); raises FetchConfigError
    for config-level problems (bad source, missing scraper dep, --only
    matched nothing). Per-app failures are logged and skipped."""
    source = source_override or cfg.get("source") or "scraper"
    if source not in ("scraper", "gplayapi"):
        raise FetchConfigError(
            f"unknown source {source!r} in config (expected scraper|gplayapi)")
    base_url = base_override or cfg.get("baseUrl") or cfg.get("base_url") \
        or "https://gplayapi.cashlessconsumer.in"
    print(f"source: {source}" + (f" ({base_url})" if source == "gplayapi" else "")
          + f"  wanted: {'all' if wanted is None else wanted} reviews/app")

    if source == "scraper":
        try:
            from google_play_scraper import app as _  # noqa: F401
        except ImportError:
            raise FetchConfigError(
                "google-play-scraper not installed. Run: pip install google-play-scraper")
    if only:
        entries = [e for e in entries if e.get("appId") == only]
        if not entries:
            raise FetchConfigError(f"appId {only} not found in config")

    apps, failures = [], 0
    for entry in entries:
        app_id = entry.get("appId")
        try:
            result = fetch_one(entry, wanted=wanted, lang=lang, country=country,
                               source=source, base_url=base_url)
            apps.append(result)
            print(f"ok    {app_id}: {len(result['reviews'])} reviews, score={result['score']}")
        except Exception as e:  # keep going: one bad app must not kill the refresh
            failures += 1
            print(f"FAIL  {app_id}: {type(e).__name__}: {e}", file=sys.stderr)
    return apps, failures, source, base_url


def _resolve(path_str, instance_dir):
    p = Path(path_str)
    if p.is_absolute():
        return p
    for cand in (ROOT / p, instance_dir / p, p):
        if cand.exists():
            return cand
    return ROOT / p


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--config", default=str(ROOT / "config" / "apps.json"))
    p.add_argument("--out", default=str(ROOT / "public" / "apps.json"))
    p.add_argument("--instance", help="instance file (multi-dashboard mode; overrides --config/--out)")
    p.add_argument("--dashboard", help="instance mode: fetch only this dashboard id")
    p.add_argument("--seo-only", action="store_true",
                   help="instance mode: regenerate manifest/SEO files from existing published data, no fetching")
    p.add_argument("--count", type=int, default=200, help="reviews per app (default 200)")
    p.add_argument("--all-reviews", action="store_true",
                   help="paginate to exhaustion instead of --count (see docstring for backend caps)")
    p.add_argument("--max-reviews-per-app", type=int, default=0,
                   help="cap for --all-reviews runs (0 = no extra cap)")
    p.add_argument("--lang", default="en")
    p.add_argument("--country", default="in")
    p.add_argument("--only", help="fetch only this appId (config entry still supplies labels)")
    p.add_argument("--source", choices=["scraper", "gplayapi"],
                   help="data backend (default: config 'source', else scraper)")
    p.add_argument("--base-url", help="gplayapi base URL (default: config 'baseUrl')")
    args = p.parse_args(argv)

    wanted = (args.max_reviews_per_app or None) if args.all_reviews else args.count
    fetch_kw = dict(wanted=wanted, lang=args.lang, country=args.country,
                    source_override=args.source, base_override=args.base_url,
                    only=args.only)

    # --- Multi-dashboard instance mode -------------------------------------
    if args.instance:
        instance_path = _resolve(args.instance, ROOT / "config")
        try:
            instance = json.loads(instance_path.read_text())
            dashboards = instance["dashboards"]
        except Exception as e:
            print(f"error: cannot read instance {instance_path}: {e}", file=sys.stderr)
            return 2
        dashboards_all = dashboards
        if args.dashboard:
            dashboards = [d for d in dashboards if d.get("id") == args.dashboard]
            if not dashboards:
                print(f"error: dashboard {args.dashboard!r} not in instance file", file=sys.stderr)
                return 2
        public_dir = ROOT / "public"
        manifest_path = public_dir / "dashboards.json"
        if args.seo_only:
            # Regenerate manifest (object form) + SEO files from already
            # published per-list data — no fetching.
            if not manifest_path.exists():
                print("error: no existing dashboards.json to regenerate from", file=sys.stderr)
                return 1
            existing = {e["id"]: e for e in _manifest_entries(json.loads(manifest_path.read_text()))}
            ordered = [existing[d["id"]] for d in dashboards_all if d["id"] in existing]
            if not ordered:
                print("error: existing manifest has no dashboards from this instance", file=sys.stderr)
                return 1
            union_ids = set()
            for e in ordered:
                apps_file = public_dir / (e.get("appsData") or e.get("data") or "")
                if apps_file.exists():
                    union_ids.update(a["appId"] for a in json.loads(apps_file.read_text()))
            unique = len(union_ids) or sum(e.get("appCount", 0) for e in ordered)
            doc = {"instance": instance.get("instance"), "uniqueAppCount": unique,
                   "dashboards": ordered}
            manifest_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
            write_seo_files(ordered, instance, public_dir, unique)
            print(f"wrote manifest + SEO from existing data ({len(ordered)} dashboards, {unique} unique apps)")
            return 0
        manifest = []
        union_ids = set()
        for d in dashboards:
            print(f"\n=== dashboard {d.get('id')}: {d.get('title', '')} ===")
            preset_path = _resolve(d["preset"], instance_path.parent)
            try:
                cfg_doc = json.loads(preset_path.read_text())
                entries = cfg_doc["apps"] if isinstance(cfg_doc, dict) else cfg_doc
                cfg = cfg_doc if isinstance(cfg_doc, dict) else {}
                dash_kw = dict(fetch_kw)
                if args.all_reviews and d.get("maxReviewsPerApp"):
                    dash_kw["wanted"] = int(d["maxReviewsPerApp"])
                apps, failures, source, _base = fetch_entries(entries, cfg, **dash_kw)
            except FetchConfigError as e:
                print(f"skip dashboard {d.get('id')}: {e}", file=sys.stderr)
                continue
            except Exception as e:
                print(f"skip dashboard {d.get('id')}: cannot read preset {preset_path}: {e}",
                      file=sys.stderr)
                continue
            if not apps:
                print(f"skip dashboard {d.get('id')}: no apps fetched", file=sys.stderr)
                continue
            # Published outputs per dashboard: <stem>-apps.json (metadata +
            # per-app summary, no reviews) and <stem>/<appId>.parquet (reviews).
            # The instance entry's appsData/data names the apps file; the
            # stem is its basename minus a trailing "-apps".
            rel = Path(d.get("appsData") or d["data"])
            stem_name = rel.stem[:-5] if rel.stem.endswith("-apps") else rel.stem
            stem = public_dir / rel.parent / stem_name
            apps_rel, parquet_rel = write_dashboard_outputs(apps, stem, public_dir)
            union_ids.update(a["appId"] for a in apps)
            summary = list_summary(apps)
            manifest.append({
                "id": d["id"],
                "title": d.get("title", d["id"]),
                "subtitle": d.get("subtitle", ""),
                "data": apps_rel,
                "appsData": apps_rel,
                "parquetDir": parquet_rel,
                "preset": d["preset"],
                "source": source,
                "appCount": len(apps),
                "reviewCount": summary["reviewCount"],
                "failures": failures,
                "newestReviewDate": summary["newest"],
                "summary": summary,
            })
            print(f"wrote {len(apps)} apps ({failures} failed, "
                  f"{summary['reviewCount']} reviews) -> {apps_rel}"
                  + (f" + {parquet_rel}" if parquet_rel else " (JSON fallback)"))
        if not manifest:
            print("error: no dashboards fetched; leaving output untouched", file=sys.stderr)
            return 1
        if args.dashboard and manifest_path.exists():
            # Merge the refreshed dashboard into the existing manifest
            # instead of replacing the whole instance with one entry.
            existing_doc = json.loads(manifest_path.read_text())
            existing = {e["id"]: e for e in _manifest_entries(existing_doc)}
            fetched = {e["id"]: e for e in manifest}
            manifest = [fetched.get(d["id"]) or existing.get(d["id"])
                        for d in dashboards_all]
            manifest = [e for e in manifest if e]
            unique = (existing_doc.get("uniqueAppCount") if isinstance(existing_doc, dict)
                      else None) or sum(e.get("appCount", 0) for e in manifest)
        else:
            unique = len(union_ids)
        doc = {"instance": instance.get("instance"), "uniqueAppCount": unique,
               "dashboards": manifest}
        manifest_path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n")
        write_seo_files(manifest, instance, public_dir, unique)
        print(f"\nwrote manifest -> {manifest_path} ({len(manifest)} dashboards, {unique} unique apps)")
        return 0

    # --- Single-preset mode (original behaviour) ----------------------------
    try:
        config = json.loads(Path(args.config).read_text())
        entries = config["apps"] if isinstance(config, dict) else config
    except Exception as e:
        print(f"error: cannot read config {args.config}: {e}", file=sys.stderr)
        return 2

    cfg = config if isinstance(config, dict) else {}
    try:
        apps, failures, _source, _base = fetch_entries(entries, cfg, **fetch_kw)
    except FetchConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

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
