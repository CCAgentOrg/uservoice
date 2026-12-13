---
name: uservoice-video
description: >-
  Turn a UserVoice apps.json snapshot (any preset/demo in this repo) into a
  HyperFrames film — title/stats, lowest-rated apps, complaint themes, and
  verbatim quality-ranked review quotes — for TV panels, lobby screens, or
  sharing. Use when asked to make a video, film, reel, or HyperFrames
  composition from UserVoice/Google Play review data in this repo.
---

# UserVoice Video (HyperFrames)

Generate a film from the same `public/apps.json` the dashboard renders.
The generator is generic: demo identity (title, subtitle, site line) is
passed in, never hardcoded — e.g. the eRupee Voice demo passes
`--title "eRupee Voice"`.

## Prerequisites

- Fresh data: `python3 scripts/fetch_reviews.py` (active preset decides
  apps + backend, see README).
- Node 22+, FFmpeg, and the HyperFrames CLI via `npx hyperframes …`
  (check with `npx hyperframes --version`).

## Generate

```sh
# Demo instance (eRupee Voice):
python3 scripts/make_video.py \
  --title "eRupee Voice" \
  --subtitle "What India says about its CBDC apps" \
  --site-line "ccagentorg.github.io/uservoice" \
  --out video-projects/erupee-voice

# Generic product film from the active preset (public/apps.json):
python3 scripts/make_video.py --out video-projects/uservoice

# Per-list film on a multi-dashboard instance (apps/reviews are per list;
# reviews live in Parquet next to <list>-apps.json metadata):
python3 scripts/make_video.py --data public/data/aeps.parquet \
  --title "AePS Voice" --out video-projects/aeps-voice

# Generate + render in one step (draft quality):
python3 scripts/make_video.py --title "eRupee Voice" --render \
  --out video-projects/erupee-voice
```

Output project: standalone 1920×1080 @30fps composition (`index.html`,
monolithic by design for a generator), GSAP vendored into `assets/` when
the network allows (CDN fallback otherwise). Scenes: intro stats →
lowest-rated apps (bars = score/5) → 1–2★ complaint themes (keyword
counts) → quality-ranked quotes → outro.

## Editorial rules (do not weaken)

- **Verbatim quotes, selected not edited.** Selection mirrors the
  dashboard rotator's quality pool (≥20 chars; ranked by length, low/mid
  scores, non-English), narrowed to 40–240 chars and spread across apps.
  Never paraphrase, trim mid-sentence, or cherry-pick silently — quote
  scenes show app, stars, author (or Anonymous), and date.
- **Reading-time holds:** each quote scene lasts ≥ 1s + 0.3s/word
  (HyperFrames craft floor) with a slow push-in; data scenes hold long
  enough to read every row.
- **Honest counts:** fetched-sample counts are labelled as such; store
  rating totals come from metadata, never from the fetched sample.
- **Silent by default for ambient screens.** Lobby/TV playback is usually
  muted, so the default film has no audio track (the `film_silent` check
  warning is deliberate here). When the user asks for music/audio: make a
  bed with the HyperFrames media engine
  (`hyperframes-media` `scripts/audio.mjs --only bgm`, after its auth
  preflight — HeyGen retrieval signed-in, else local Lyria/MusicGen),
  wait with `wait-bgm.mjs`, then pass `--music <file>` to regenerate:
  the generator loop-extends the bed to full length with crossfades,
  loudness-normalises it, and fades it in/out via timeline volume tweens.
  Narration/VO is a separate step (media tooling), not baked in here.

## Verify, preview, render

```sh
cd video-projects/erupee-voice
npx hyperframes check --json    # gate: 0 errors; read the newest report
                                # in .hyperframes/artifacts/checks/ by mtime
npx hyperframes snapshot --at 3,10,18,30,60,100   # eyeball the contact sheet
npx hyperframes preview         # Studio preview — the user can edit there;
                                # or open it in the HyperFrames desktop app
npx hyperframes render --quality draft -o renders/erupee-voice.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 renders/erupee-voice.mp4
```

Expect duration ≈ root `data-duration` (quote holds make it ~1¾ min for
6 quotes). Known accepted warnings: monolithic-structure lint notes
(generator emits one standalone file on purpose) and `film_silent`.

## Publishing

Renders and `.hyperframes/` state are gitignored — regenerate, don't
commit MP4s. The raw generated bed (`assets/bgm/track.wav`, logs) is also
gitignored; the loop-extended `assets/bgm/music-bed.mp3` is committed so
the film re-renders identically from a fresh clone (pass it as `--music`).
Commit the generator/script/skill changes plus the generated project
(`index.html`, vendored GSAP is fine), then publish the site with
`scripts/publish.sh` as usual.
