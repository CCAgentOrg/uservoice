#!/usr/bin/env python3
"""Generate per-app AI summaries for a UserVoice instance (or one list).

For every app in each list's apps-metadata file, sample its fetched
reviews from the per-app Parquet files (longest low-rated, high-rated
and mid-rated reviews), prompt an LLM with the rating distribution +
theme counts + samples, and store the result back into the apps
metadata as `aiSummary` (+ `aiSummaryProvider`, `aiSummaryReviews`).
The site displays it in the per-app expanded summary. Apps that already
have a summary are skipped unless --force.

Provider resolution (first available):
  1. Gemini  — $GEMINI_API_KEY (models gemini-2.5-flash-lite, then
     gemini-2.0-flash-lite)
  2. OpenRouter — $OPENROUTER_API_KEY (google/gemini-2.5-flash-lite)

Usage:
    python3 scripts/generate_summaries.py [--instance config/instance.json]
        [--dashboard upi] [--force] [--limit N] [--concurrency 4]
        [--provider auto|gemini|openrouter]

Needs: pyarrow (to read per-app Parquet). API keys come from the
environment only — never write them into the repo.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PROMPT_TEMPLATE = """Summarise what users say about this app, based ONLY on the sampled Google Play reviews and rating stats below. Do not invent features, prices, or facts not in the samples.

App: {name} (developer/category: {category}, store rating {score}, {ratings} store ratings)
Fetched sample: {count} reviews; average {avg} stars; distribution 5★:{d5} 4★:{d4} 3★:{d3} 2★:{d2} 1★:{d1}.
Top complaint themes (1-2 star reviews): {themes}

Sampled reviews:
{samples}

Write 3-5 sentences of plain text (no markdown, no bullets): what users praise, the main complaints or failure modes, and any recurring context (who seems to use it / for what). Mention the rating pattern only if it is notable. Stay neutral and specific; quote no long passages."""


def sample_reviews(reviews):
    """Longest low / high / mid reviews — substantive, readable samples."""
    def longest(pool, n):
        return sorted(pool, key=lambda r: -len(r.get("text") or ""))[:n]
    picked, seen = [], set()
    for pool, n in [(lambda r: (r.get("score") or 5) <= 2, 6),
                    (lambda r: (r.get("score") or 0) >= 4, 4),
                    (lambda r: r.get("score") == 3, 2)]:
        for r in longest([x for x in reviews if pool(x)], n):
            if id(r) not in seen:
                seen.add(id(r))
                picked.append(r)
    return picked[:12]


def build_prompt(app, reviews):
    s = app.get("summary") or {}
    dist = s.get("dist") or {}
    samples = sample_reviews(reviews)
    lines = []
    for r in samples:
        text = (r.get("text") or "").strip()
        if len(text) > 240:
            text = text[:240].rstrip() + "…"
        lines.append(f"- [{r.get('score')}★] {text}")
    themes = ", ".join(f"{t['label']} ({t['count']})" for t in s.get("themes") or []) or "none counted"
    return PROMPT_TEMPLATE.format(
        name=app.get("name") or app["appId"], category=app.get("category") or "app",
        score=app.get("score"), ratings=f"{app.get('ratingsCount') or 0:,}",
        count=s.get("reviewCount", len(reviews)), avg=s.get("avgScore"),
        d5=dist.get("5", dist.get(5, 0)), d4=dist.get("4", dist.get(4, 0)),
        d3=dist.get("3", dist.get(3, 0)), d2=dist.get("2", dist.get(2, 0)),
        d1=dist.get("1", dist.get(1, 0)), themes=themes,
        samples="\n".join(lines) or "(no sampled reviews)", ), len(samples)


def _post(url, payload, headers):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode())


GEMINI_MODELS = [m.strip() for m in os.environ.get(
    "GEMINI_MODELS",
    "gemini-2.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash-lite,"
    "gemini-2.5-flash,gemini-3-flash-preview").split(",") if m.strip()]


def call_gemini(prompt):
    """Try each configured model once: free-tier quotas are per-model
    (e.g. flash-lite is 20/day), so a quota error means move on to the
    next model's bucket immediately instead of retrying the same one."""
    key = os.environ["GEMINI_API_KEY"]
    last_err = None
    for model in GEMINI_MODELS:
        try:
            out = _post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"contents": [{"parts": [{"text": prompt}]}],
                 "generationConfig": {"temperature": 0.3, "maxOutputTokens": 700}},
                {"x-goog-api-key": key})
            text = out["candidates"][0]["content"]["parts"][0]["text"]
            return text.strip(), model
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (429, 403, 404):  # quota / missing model -> next bucket
                continue
            raise
        except Exception as e:  # transient network etc: next model may work
            last_err = e
    raise last_err


def call_openrouter(prompt):
    key = os.environ["OPENROUTER_API_KEY"]
    out = _post(
        "https://openrouter.ai/api/v1/chat/completions",
        {"model": "google/gemini-2.5-flash-lite",
         "messages": [{"role": "user", "content": prompt}],
         "temperature": 0.3, "max_tokens": 700},
        {"Authorization": f"Bearer {key}"})
    return out["choices"][0]["message"]["content"].strip(), "openrouter:google/gemini-2.5-flash-lite"


def pick_provider(want):
    providers = []
    if want in ("auto", "gemini") and os.environ.get("GEMINI_API_KEY"):
        providers.append(("gemini", call_gemini))
    if want in ("auto", "openrouter") and os.environ.get("OPENROUTER_API_KEY"):
        providers.append(("openrouter", call_openrouter))
    if not providers:
        raise SystemExit(
            "error: no LLM provider available — set GEMINI_API_KEY or "
            "OPENROUTER_API_KEY in the environment (never in the repo).")
    return providers


def generate_one(app, reviews, providers):
    prompt, n_used = build_prompt(app, reviews)
    last_err = None
    for name, fn in providers:
        for attempt in range(3):
            try:
                text, model = fn(prompt)
                text = " ".join(text.split())  # single paragraph
                return app["appId"], text, f"{name}:{model}", n_used
            except Exception as e:
                last_err = e
                # Quota errors won't clear within this call (per-day buckets
                # rotate inside call_gemini); only brief backoff for bursts.
                time.sleep(min(30, 2 * 2 ** attempt))
    raise last_err


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--instance", default=str(ROOT / "config/instance.json"))
    p.add_argument("--dashboard", help="only this dashboard id")
    p.add_argument("--force", action="store_true", help="regenerate apps that already have summaries")
    p.add_argument("--limit", type=int, default=0, help="max apps per dashboard (0 = all)")
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--provider", choices=["auto", "gemini", "openrouter"], default="auto")
    args = p.parse_args(argv)

    try:
        import pyarrow.parquet as pq
    except ImportError:
        print("error: pyarrow not installed. Run: pip install pyarrow", file=sys.stderr)
        return 2
    providers = pick_provider(args.provider)
    print(f"provider chain: {[n for n, _ in providers]}")

    instance = json.loads(Path(args.instance).read_text())
    total_done = total_fail = 0
    for d in instance["dashboards"]:
        if args.dashboard and d["id"] != args.dashboard:
            continue
        apps_path = ROOT / "public" / d["appsData"]
        apps = json.loads(apps_path.read_text())
        todo = [a for a in apps if args.force or not a.get("aiSummary")]
        if args.limit:
            todo = todo[:args.limit]
        already = sum(1 for a in apps if a.get("aiSummary"))
        print(f"\n=== {d['id']}: {len(todo)} to summarise ({already} already done) ===")
        if not todo:
            continue
        by_id = {a["appId"]: a for a in apps}

        def work(app):
            rows = pq.read_table(
                ROOT / "public" / d["parquetDir"] / f"{app['appId']}.parquet").to_pylist()
            return generate_one(app, rows, providers)

        with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
            futs = {ex.submit(work, a): a["appId"] for a in todo}
            for fut in as_completed(futs):
                aid = futs[fut]
                try:
                    _aid, text, provider, n_used = fut.result()
                    by_id[aid]["aiSummary"] = text
                    by_id[aid]["aiSummaryProvider"] = provider
                    by_id[aid]["aiSummaryReviews"] = n_used
                    total_done += 1
                    print(f"  ok {aid}: {text[:70]}…")
                except Exception as e:
                    total_fail += 1
                    print(f"  FAIL {aid}: {type(e).__name__}: {e}", file=sys.stderr)
        apps_path.write_text(json.dumps(apps, ensure_ascii=False, indent=1))
        print(f"wrote {apps_path} (+{total_done} cumulative, {total_fail} failed)")
    print(f"\ndone: {total_done} summaries, {total_fail} failures")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
