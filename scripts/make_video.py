#!/usr/bin/env python3
"""Generate a HyperFrames video project from UserVoice data (per-list Parquet
or legacy JSON; see load_apps()).

Reads the same schema the dashboard consumes (see README) and writes a
standalone HyperFrames composition (1920x1080, 30 fps) to --out:
  intro (title + snapshot stats) -> lowest-rated apps -> complaint themes
  -> quality-ranked review quotes -> outro.
Then either preview/edit it (`npx hyperframes preview` in the project dir)
or render it (`--render` runs `npx hyperframes render` for you).

The script is generic: every demo-specific string (title, subtitle) is an
CLI argument / env default, never hardcoded. Quotes are selected, never
edited: the quality pool mirrors the dashboard rotator (>=20 chars,
ranked by length + low/mid scores + non-English), narrowed to a
readable 40-240 chars and de-duplicated by app.

Usage:
    python3 scripts/make_video.py --title "eRupee Voice" \\
        --subtitle "What India says about its CBDC apps" \\
        --out video-projects/erupee-voice
    cd video-projects/erupee-voice && npx hyperframes preview

    # with a music bed (any short audio file is loop-extended to full
    # length with crossfades, loudness-normalised, and faded in/out):
    python3 scripts/make_video.py --title "eRupee Voice" \\
        --music path/to/music-bed.wav --render

    # or generate + render in one go:
    python3 scripts/make_video.py --title "eRupee Voice" --render

    # generic product film from the active preset:
    python3 scripts/make_video.py --out video-projects/uservoice
"""

import argparse
import html
import json
import math
import os
import subprocess
import sys
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GSAP_URL = "https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"

THEMES = [
    ("Blocked / locked wallet", ["blocked", "lock"]),
    ("Money stuck", ["stuck"]),
    ("Support unresponsive", ["support", "no response", "no reply", "customer care"]),
    ("Debited, not credited", ["debited", "not credited", "not received", "not credited to"]),
    ("Worst / terrible experience", ["worst", "terrible", "pathetic"]),
    ("Uninstalled / uninstalling", ["uninstall"]),
    ("Slow / glitchy", ["slow", "glitch", "bug", "crash"]),
    ("Location / privacy concern", ["location permission", "privacy"]),
]

# Scene durations (seconds)
D_INTRO, D_LOWEST, D_THEMES, D_QUOTE, D_OUTRO = 6, 8, 8, 7, 6

CSS = """
* { margin: 0; padding: 0; box-sizing: border-box; }
body { background: #10100f; }
#root { position: relative; width: 1920px; height: 1080px; overflow: hidden;
        font-family: Inter, system-ui, -apple-system, sans-serif; color: #f5f1e8; }
.clip { position: absolute; inset: 0; overflow: hidden; }
.bg { position: absolute; inset: 0; background: #10100f; }
.bg-glow { background: radial-gradient(ellipse at 50% 28%, rgba(216,166,87,0.16) 0%, rgba(16,16,15,0) 62%), #10100f; }
.content { position: relative; height: 100%; padding: 84px 110px; display: flex; flex-direction: column; }
.kicker { color: #d8a657; font-size: 28px; font-weight: 700; letter-spacing: 5px; text-transform: uppercase; }
.foot { position: absolute; left: 110px; bottom: 44px; color: #aaa39a; font-size: 28px; letter-spacing: 2px; }
.muted { color: #aaa39a; }
h1.title { font-size: 118px; font-weight: 800; line-height: 1.04; margin-top: 28px; max-width: 1500px; }
.subtitle { font-size: 40px; line-height: 1.3; color: #e8e2d4; margin-top: 30px; max-width: 1300px; font-weight: 300; }
h2 { font-size: 62px; font-weight: 750; line-height: 1.12; max-width: 1500px; }
.stats { display: flex; gap: 90px; margin-top: 76px; }
.stat-num { font-size: 84px; font-weight: 800; color: #d8a657; font-variant-numeric: tabular-nums; }
.stat-label { font-size: 28px; color: #aaa39a; margin-top: 10px; max-width: 390px; line-height: 1.35; }
.rows { margin-top: 58px; display: flex; flex-direction: column; gap: 34px; }
.row { display: flex; align-items: center; gap: 36px; }
.row-label { width: 640px; font-size: 36px; font-weight: 600; line-height: 1.2; }
.row-sub { display: block; font-size: 28px; color: #aaa39a; font-weight: 400; margin-top: 6px; }
.bar-track { flex: 1; height: 28px; background: rgba(245,241,232,0.10); border-radius: 999px; }
.bar-fill { display: block; height: 100%; border-radius: 999px; background: #d8a657; transform-origin: left center; }
.row-val { width: 220px; font-size: 38px; font-weight: 750; font-variant-numeric: tabular-nums; text-align: right; }
.quote-app { display: flex; align-items: center; gap: 20px; margin-top: 40px; }
.quote-app-name { font-size: 34px; font-weight: 700; }
.stars { font-size: 38px; letter-spacing: 4px; }
.star-on { color: #d8a657; } .star-off { color: #8a8172; }
.quote-text { font-size: 46px; font-weight: 350; line-height: 1.38; margin-top: 44px; max-width: 1450px; }
.quote-by { margin-top: 40px; font-size: 28px; color: #aaa39a; }
.outro-url { font-size: 44px; color: #d8a657; font-weight: 650; margin-top: 52px; }
"""


def esc(s):
    return html.escape(str(s), quote=True)


def pretty_date(iso):
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y")
    except ValueError:
        return str(iso)[:10]


def format_installs(n):
    n = n or 0
    if n >= 1e7:
        return f"{n / 1e7:.1f} Cr"
    if n >= 1e5:
        return f"{n / 1e5:.1f} L"
    if n >= 1e3:
        return f"{n / 1e3:.0f}K"
    return str(int(n))


def detect_script(text):
    # Mirrors buildCommentPool() in src/pages/Reviews.jsx.
    for lo, hi, code in [(0x0900, 0x097F, "hi"), (0x0B80, 0x0BFF, "ta"),
                          (0x0C00, 0x0C7F, "te"), (0x0C80, 0x0CFF, "kn"),
                          (0x0D00, 0x0D7F, "ml"), (0x0A80, 0x0AFF, "gu"),
                          (0x0980, 0x09FF, "bn"), (0x0A00, 0x0A7F, "pa")]:
        if any(lo <= ord(ch) <= hi for ch in text):
            return code
    return "en"


def quote_rank(text, score):
    lang = detect_script(text)
    return (math.log(len(text) + 1) * 50
            + {1: 5, 2: 12, 3: 15, 4: 10}.get(score, 3)
            + (3 if lang == "en" else 18))


def select_quotes(apps, wanted):
    pool = []
    for app in apps:
        for r in app.get("reviews") or []:
            text = (r.get("text") or "").strip()
            if len(text) < 20:
                continue
            pool.append((quote_rank(text, r.get("score")), app, r, text))
    pool.sort(key=lambda t: -t[0])
    # Readable on screen (selection only — text itself is never edited),
    # spread across different apps where possible.
    picked, seen_apps = [], set()
    for rank, app, r, text in pool:
        if len(picked) >= wanted:
            break
        if not (40 <= len(text) <= 240):
            continue
        if app["appId"] in seen_apps:
            continue
        picked.append((rank, app, r, text))
        seen_apps.add(app["appId"])
    if len(picked) < wanted:  # second pass: allow repeat apps
        for rank, app, r, text in pool:
            if len(picked) >= wanted:
                break
            if (rank, app, r, text) not in picked and 40 <= len(text) <= 240:
                picked.append((rank, app, r, text))
    picked.sort(key=lambda t: -t[0])
    return picked


def theme_counts(reviews):
    low = [r for r in reviews if (r.get("score") or 5) <= 2]
    out = []
    for label, keys in THEMES:
        n = sum(1 for r in low
                if any(k in (r.get("text") or "").lower() for k in keys))
        out.append((label, n))
    return sorted((t for t in out if t[1] > 0), key=lambda t: -t[1])[:6]


def extend_music(src, dest, total, crossfade=2.0):
    """Loop-extend a music file to exactly `total` seconds (crossfades
    between repeats, loudness-normalised) and write it as mp3 at `dest`.
    Returns the project-relative path for the composition."""
    src = Path(src)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-show_entries", "stream=channels", "-of", "json", str(src)],
        capture_output=True, text=True)
    if probe.returncode != 0:
        raise RuntimeError(f"ffprobe failed for music file {src}: {probe.stderr.strip()}")
    probed = json.loads(probe.stdout)
    src_dur = float(probed["format"]["duration"])
    channels = int(probed["streams"][0].get("channels", 2)) if probed.get("streams") else 2
    xf = crossfade if src_dur > crossfade + 4 else max(0.5, src_dur / 4)
    if src_dur >= total:
        n = 1
    else:
        n = math.ceil((total - xf) / (src_dur - xf))
    dest.parent.mkdir(parents=True, exist_ok=True)
    loud = "loudnorm=I=-16:TP=-1.5:LRA=11"
    if n == 1:
        filt = f"[0:a]atrim=0:{total},asetpts=PTS-STARTPTS,{loud}[a]"
    else:
        # acrossfade needs later segments timestamp-offset to their overlap
        # point (adelay), otherwise each segment collapses onto t=0.
        chain = [f"[0:a]asplit={n}" + "".join(f"[s{i}]" for i in range(n))]
        for i in range(1, n):
            ms = round(i * (src_dur - xf) * 1000)
            delays = "|".join([str(ms)] * channels)
            chain.append(f"[s{i}]adelay={delays},asetpts=PTS-STARTPTS[d{i}]")
        prev = "[s0]"
        for i in range(1, n):
            chain.append(f"{prev}[d{i}]acrossfade=d={xf}:c1=tri:c2=tri[x{i}]")
            prev = f"[x{i}]"
        chain.append(f"{prev}atrim=0:{total},asetpts=PTS-STARTPTS,{loud}[a]")
        filt = ";".join(chain)
    # Re-generating from the committed bed itself (src == dest) must go
    # via a temp file: ffmpeg refuses the same path for input and output.
    out_file = dest
    if src.resolve() == dest.resolve():
        out_file = dest.with_name(dest.name + ".tmp.mp3")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src),
           "-filter_complex", filt, "-map", "[a]",
           "-c:a", "libmp3lame", "-b:a", "128k", str(out_file)]
    subprocess.run(cmd, check=True)
    if out_file != dest:
        os.replace(out_file, dest)
    return "assets/bgm/music-bed.mp3"


def stars_html(score):
    on = max(0, min(5, round(score or 0)))
    return (f'<span class="star-on">{"★" * on}</span>'
            f'<span class="star-off">{"★" * (5 - on)}</span>')


def build_html(apps, title, subtitle, site_line, quotes, gsap_src,
               music_src=None, music_volume=0.9):
    reviews = [r for a in apps for r in (a.get("reviews") or [])]
    total_reviews = len(reviews)
    total_ratings = sum(a.get("ratingsCount") or 0 for a in apps)
    total_installs = sum(a.get("maxInstalls") or a.get("minInstalls") or 0 for a in apps)
    newest = max((r.get("date") or "" for r in reviews), default="")
    lowest = sorted([a for a in apps if a.get("score") is not None],
                    key=lambda a: a["score"])[:5]
    themes = theme_counts(reviews)
    theme_max = max((n for _, n in themes), default=1)

    scenes, tweens = [], []
    t = 0.0

    def add_scene(body, dur):
        nonlocal t
        scenes.append((t, dur, body))
        start = t
        t += dur
        return start

    def drift(scene_id, start, dur):
        # Slow push-in across the whole scene: keeps the frame alive during
        # reading holds (no dead stretches) without repeating infinitely.
        tweens.append(
            f'tl.fromTo("#{scene_id} .content", {{scale: 1}}, '
            f'{{scale: 1.02, duration: {max(0.5, dur - 0.3):.1f}, ease: "none"}}, {start + 0.15});')

    # Scene 1 — title / snapshot stats
    s = add_scene(f"""
      <section id="scene-intro" class="clip" data-start="{t}" data-duration="{D_INTRO}" data-track-index="1" data-layout-allow-overflow="true">
        <div class="bg bg-glow"></div>
        <div class="content">
          <div class="kicker" id="intro-kicker">UserVoice · Google Play reviews</div>
          <h1 class="title" id="intro-title">{esc(title)}</h1>
          <p class="subtitle" id="intro-sub">{esc(subtitle)}</p>
          <div class="stats">
            <div id="stat-1"><div class="stat-num">{len(apps)}</div><div class="stat-label">apps tracked</div></div>
            <div id="stat-2"><div class="stat-num">{total_reviews:,}</div><div class="stat-label">reviews in this fetched snapshot</div></div>
            <div id="stat-3"><div class="stat-num">{format_installs(total_installs)}+</div><div class="stat-label">combined installs</div></div>
          </div>
        </div>
        <div class="foot">{esc(title)} · newest review {esc(pretty_date(newest))}</div>
      </section>""", D_INTRO)
    drift("scene-intro", s, D_INTRO)
    tweens += [
        f'tl.from("#intro-kicker", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 0.15});',
        f'tl.from("#intro-title", {{y: 50, opacity: 0, duration: 0.8, ease: "power3.out"}}, {s + 0.35});',
        f'tl.from("#intro-sub", {{y: 36, opacity: 0, duration: 0.7, ease: "power3.out"}}, {s + 0.7});',
        f'tl.from("#stat-1", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 1.1});',
        f'tl.from("#stat-2", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 1.3});',
        f'tl.from("#stat-3", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 1.5});',
    ]

    # Scene 2 — lowest-rated apps
    rows = ""
    for i, a in enumerate(lowest):
        pct = max(4, round(a["score"] / 5 * 100))
        rows += f"""<div class="row" id="low-row-{i}">
            <div class="row-label">{esc(a.get('name') or a['appId'])}<span class="row-sub">{a.get('ratingsCount') or 0:,} ratings · {a.get('category') or ''}</span></div>
            <div class="bar-track"><span class="bar-fill" id="low-bar-{i}" style="width:{pct}%"></span></div>
            <div class="row-val">{a['score']:.1f}★</div></div>"""
        tweens.append(f'tl.from("#low-row-{i}", {{y: 26, opacity: 0, duration: 0.55, ease: "power3.out"}}, {t + 0.5 + i * 0.35});')
        tweens.append(f'tl.from("#low-bar-{i}", {{scaleX: 0, duration: 1.0, ease: "power3.out"}}, {t + 0.7 + i * 0.35});')
    s = add_scene(f"""
      <section id="scene-lowest" class="clip" data-start="{t}" data-duration="{D_LOWEST}" data-track-index="1" data-layout-allow-overflow="true">
        <div class="bg"></div>
        <div class="content">
          <h2 id="lowest-h">Lowest-rated apps</h2>
          <p class="subtitle" id="lowest-sub" style="margin-top:16px;font-size:30px;">Store rating out of 5 · bar length is the score itself — short bars are the problem.</p>
          <div class="rows">{rows}</div>
        </div>
        <div class="foot">{esc(title)} · {total_ratings:,} total ratings across apps</div>
      </section>""", D_LOWEST)
    drift("scene-lowest", s, D_LOWEST)
    tweens += [
        f'tl.from("#lowest-h", {{y: 40, opacity: 0, duration: 0.7, ease: "power3.out"}}, {s + 0.15});',
        f'tl.from("#lowest-sub", {{opacity: 0, duration: 0.6, ease: "power2.out"}}, {s + 0.45});',
    ]

    # Scene 3 — complaint themes among 1-2 star reviews
    rows = ""
    for i, (label, n) in enumerate(themes):
        pct = max(4, round(n / theme_max * 100))
        rows += f"""<div class="row" id="theme-row-{i}">
            <div class="row-label">{esc(label)}</div>
            <div class="bar-track"><span class="bar-fill" id="theme-bar-{i}" style="width:{pct}%"></span></div>
            <div class="row-val">{n}</div></div>"""
        tweens.append(f'tl.from("#theme-row-{i}", {{y: 26, opacity: 0, duration: 0.55, ease: "power3.out"}}, {t + 0.5 + i * 0.35});')
        tweens.append(f'tl.from("#theme-bar-{i}", {{scaleX: 0, duration: 1.0, ease: "power3.out"}}, {t + 0.7 + i * 0.35});')
    s = add_scene(f"""
      <section id="scene-themes" class="clip" data-start="{t}" data-duration="{D_THEMES}" data-track-index="1" data-layout-allow-overflow="true">
        <div class="bg"></div>
        <div class="content">
          <h2 id="themes-h">What 1–2★ reviewers say, most often</h2>
          <p class="subtitle" id="themes-sub" style="margin-top:16px;font-size:30px;">Reviews mentioning each theme, in the fetched snapshot.</p>
          <div class="rows">{rows}</div>
        </div>
        <div class="foot">{esc(title)} · verbatim review themes, counted by keyword</div>
      </section>""", D_THEMES)
    drift("scene-themes", s, D_THEMES)
    tweens += [
        f'tl.from("#themes-h", {{y: 40, opacity: 0, duration: 0.7, ease: "power3.out"}}, {s + 0.15});',
        f'tl.from("#themes-sub", {{opacity: 0, duration: 0.6, ease: "power2.out"}}, {s + 0.45});',
    ]

    # Scenes 4..N — quality-ranked review quotes (verbatim, selected not edited)
    for i, (rank, app, r, text) in enumerate(quotes):
        # Reading-time hold (HyperFrames craft floor: 0.5 s + 0.3 s/word,
        # plus settle margin), at least D_QUOTE.
        qdur = max(D_QUOTE, round(1.0 + len(text.split()) * 0.3, 1))
        s = add_scene(f"""
      <section id="scene-quote-{i}" class="clip" data-start="{t}" data-duration="{qdur}" data-track-index="1" data-layout-allow-overflow="true">
        <div class="bg bg-glow"></div>
        <div class="content">
          <div class="kicker" id="quote-{i}-kick">In their own words</div>
          <div class="quote-app" id="quote-{i}-app">
            <span class="quote-app-name">{esc(app.get('name') or app['appId'])}</span>
            <span class="stars">{stars_html(r.get('score'))}</span>
          </div>
          <p class="quote-text" id="quote-{i}-text">“{esc(text)}”</p>
          <p class="quote-by" id="quote-{i}-by">— {esc(r.get('userName') or 'Anonymous')} · {esc(pretty_date(r.get('date')))} · as posted on Google Play</p>
        </div>
        <div class="foot">{esc(title)} · review {i + 1} of {len(quotes)}</div>
      </section>""", qdur)
        drift(f"scene-quote-{i}", s, qdur)
        tweens += [
            f'tl.from("#quote-{i}-kick", {{y: 24, opacity: 0, duration: 0.55, ease: "power3.out"}}, {s + 0.15});',
            f'tl.from("#quote-{i}-app", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 0.3});',
            f'tl.from("#quote-{i}-text", {{y: 40, opacity: 0, duration: 0.85, ease: "power3.out"}}, {s + 0.55});',
            f'tl.from("#quote-{i}-by", {{opacity: 0, duration: 0.6, ease: "power2.out"}}, {s + 1.0});',
        ]

    # Outro
    s = add_scene(f"""
      <section id="scene-outro" class="clip" data-start="{t}" data-duration="{D_OUTRO}" data-track-index="1" data-layout-allow-overflow="true">
        <div class="bg bg-glow"></div>
        <div class="content">
          <div class="kicker" id="outro-kick">Hear the full customer voice</div>
          <h1 class="title" id="outro-title" style="font-size:96px;">{esc(title)}</h1>
          <p class="subtitle" id="outro-sub">{esc(subtitle)}</p>
          <div class="outro-url" id="outro-url">{esc(site_line)}</div>
        </div>
        <div class="foot">Built with UserVoice · snapshot newest review {esc(pretty_date(newest))} · {total_reviews:,} reviews fetched</div>
      </section>""", D_OUTRO)
    drift("scene-outro", s, D_OUTRO)
    tweens += [
        f'tl.from("#outro-kick", {{y: 30, opacity: 0, duration: 0.6, ease: "power3.out"}}, {s + 0.15});',
        f'tl.from("#outro-title", {{y: 46, opacity: 0, duration: 0.8, ease: "power3.out"}}, {s + 0.35});',
        f'tl.from("#outro-sub", {{opacity: 0, duration: 0.6, ease: "power2.out"}}, {s + 0.8});',
        f'tl.from("#outro-url", {{y: 26, opacity: 0, duration: 0.65, ease: "power3.out"}}, {s + 1.1});',
    ]

    total = t
    if music_src:
        # Music bed: direct child of the composition root (HyperFrames owns
        # playback); fades are volume tweens on the paused timeline.
        tweens.append(
            f'tl.fromTo("#music-bed", {{volume: 0}}, {{volume: {music_volume}, duration: 2.5, ease: "power2.out"}}, 0);')
        tweens.append(
            f'tl.to("#music-bed", {{volume: 0, duration: 4, ease: "power2.in"}}, {max(0.0, total - 4):.1f});')
    # No data-volume: the timeline volume tweens below are the gain automation.
    audio_el = (f'<audio id="music-bed" src="{music_src}" data-start="0" '
                f'data-duration="{total}" data-track-index="10"></audio>\n') if music_src else ""
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <title>{esc(title)} — UserVoice video</title>
    <script src="{gsap_src}"></script>
    <style>{CSS}</style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-width="1920" data-height="1080" data-fps="30" data-duration="{total}">
{audio_el}{''.join(body for _, _, body in scenes)}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
{chr(10).join('      ' + tw for tw in tweens)}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
""", total


def load_apps(data_arg):
    """Load apps+reviews for one list. Accepts a .parquet file (reviews
    flattened in Parquet; app metadata from the sibling <stem>-apps.json),
    a legacy full JSON file, or None (first dashboard in
    public/dashboards.json manifest, else public/apps.json)."""
    if data_arg:
        path = Path(data_arg)
        if not path.is_absolute() and not path.exists():
            path = ROOT / data_arg
    else:
        manifest_path = ROOT / "public/dashboards.json"
        if manifest_path.exists():
            entry = json.loads(manifest_path.read_text())[0]
            rel = entry.get("parquetDir") or entry.get("parquet") or entry.get("data")
            path = ROOT / "public" / rel
        else:
            path = ROOT / "public/apps.json"
    if path.is_dir():
        # Per-app Parquet directory: <stem>/<appId>.parquet + <stem>-apps.json
        import pyarrow.parquet as pq

        apps = json.loads((path.parent / (path.name + "-apps.json")).read_text())
        for app in apps:
            rows = pq.read_table(path / f"{app['appId']}.parquet").to_pylist()
            app["reviews"] = [{
                "id": r["id"], "userName": r["user_name"], "date": r["date"],
                "score": r["score"], "scoreText": r["score_text"],
                "url": r["url"], "title": r["title"], "text": r["text"],
            } for r in rows]
        return apps
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        apps_path = path.with_name(path.stem + "-apps.json")
        apps = json.loads(apps_path.read_text())
        by_id = {a["appId"]: a for a in apps}
        for a in apps:
            a["reviews"] = []
        for r in pq.read_table(path).to_pylist():
            app = by_id.get(r["app_id"])
            if app:
                app["reviews"].append({
                    "id": r["id"], "userName": r["user_name"], "date": r["date"],
                    "score": r["score"], "scoreText": r["score_text"],
                    "url": r["url"], "title": r["title"], "text": r["text"],
                })
        return apps
    return json.loads(path.read_text())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--data", default=None,
                   help="data file: <list>.parquet (with sibling <list>-apps.json), "
                        "legacy apps.json, or omitted = first manifest dashboard")
    p.add_argument("--title", default=os.environ.get("VITE_APP_TITLE") or "UserVoice")
    p.add_argument("--subtitle", default="What users are saying, in their own words")
    p.add_argument("--site-line", default="Reviews as posted on Google Play")
    p.add_argument("--out", default=str(ROOT / "video-projects/uservoice"))
    p.add_argument("--quotes", type=int, default=6)
    p.add_argument("--music", help="music file to lay under the film (loop-extended to full length via ffmpeg)")
    p.add_argument("--music-volume", type=float, default=0.9, help="music bed volume 0-1 (default: 0.9, no narration)" )
    p.add_argument("--render", action="store_true", help="render mp4 after generating (npx hyperframes render)")
    p.add_argument("--quality", default="draft", help="hyperframes render quality (default: draft)")
    args = p.parse_args(argv)

    try:
        apps = load_apps(args.data)
    except Exception as e:
        print(f"error: cannot load data: {e}", file=sys.stderr)
        return 1
    if not apps:
        print("error: data file has no apps", file=sys.stderr)
        return 1
    quotes = select_quotes(apps, args.quotes)
    if not quotes:
        print("error: no reviews qualify for the quote scenes", file=sys.stderr)
        return 1

    out = Path(args.out)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    # Vendor GSAP into the project so renders need no network; fall back to CDN.
    gsap_src = GSAP_URL
    try:
        req = urllib.request.Request(GSAP_URL, headers={"User-Agent": "uservoice-make-video/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            (out / "assets/gsap.min.js").write_bytes(resp.read())
        gsap_src = "assets/gsap.min.js"
    except Exception as e:
        print(f"warning: could not vendor GSAP ({e}); using CDN", file=sys.stderr)

    music_src = "assets/bgm/music-bed.mp3" if args.music else None
    html_text, total = build_html(apps, args.title, args.subtitle,
                                  args.site_line, quotes, gsap_src,
                                  music_src=music_src,
                                  music_volume=args.music_volume)
    (out / "index.html").write_text(html_text)
    if args.music:
        src = Path(args.music)
        if not src.is_absolute() and not src.exists():
            src = ROOT / args.music
        if not src.exists():
            print(f"error: music file not found: {args.music}", file=sys.stderr)
            return 1
        rel = extend_music(src, out / "assets/bgm/music-bed.mp3", total)
        print(f"  music: {src} -> {out}/{rel} ({total:.1f}s, volume {args.music_volume})")

    reviews = sum(len(a.get("reviews") or []) for a in apps)
    print(f"generated {out}/index.html")
    print(f"  title={args.title!r} apps={len(apps)} reviews={reviews} "
          f"quotes={len(quotes)} duration={total:.0f}s gsap={gsap_src}")
    for rank, app, r, text in quotes:
        print(f"  quote: {app.get('name')} [{r.get('score')}★] {text[:80]!r}")

    if args.render:
        slug = "".join(c if c.isalnum() else "-" for c in args.title.lower()).strip("-")
        out_file = f"renders/{slug}.mp4"
        print(f"==> rendering: npx hyperframes render --quality {args.quality} -o {out_file}")
        subprocess.run(["npx", "-y", "hyperframes", "render", "--quality", args.quality,
                        "-o", out_file], cwd=out, check=True)
        print(f"rendered {out}/{out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
