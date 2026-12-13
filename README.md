# UserVoice — Google Play Reviews Dashboard

The **UserVoice engine**: a static, app-agnostic dashboard over Google Play
Store apps and their reviews — a searchable/sortable app directory plus a
full-screen rotator that surfaces real review text ("user voice") for
TV-panel display. No backend, no API keys.

**Goals:** see [GOALS.md](./GOALS.md) — the product's own goals, non-goals,
and roadmap.

> **Demos are presets, not forks.** A demo instance = a preset in
> `config/presets/` + a title from env. Nothing demo-specific is hardcoded
> in `src/`. Shipped demos:
>
> - **eRupee Voice** (`config/presets/erupee.json`, currently active in
>   `config/apps.json`) — CashlessConsumer advocacy dashboard over 24 CBDC
>   apps in India (retail / merchant / loan), data via gplayapi.
> - **AgriStack Farmers' Voice** (`config/presets/agristack.json`) — the
>   original 26-app sample this engine was split out of.
>
> Or skip the manual steps: the dashboard's **Demo instances** panel has a
> 1-click **Copy prompt** button per demo — paste it into your agent and it
> recreates that demo from a fresh clone.

## Quick start

```sh
bun install
bun run dev      # http://localhost:5173  →  /#/dashboard
bun run build    # static output in dist/
bun run lint
```

Pages: `#/dashboard` (app directory, incl. demo-instance prompts) and
`#/reviews` (review rotator). Hash routing is used so the built site works
from any static sub-path (e.g. GitHub Pages project sites) without server
rewrites.

## Use it for your own apps (or switch demos)

Presets live in `config/presets/<id>.json`. To activate one:

```sh
cp config/presets/<id>.json config/apps.json
python3 scripts/fetch_reviews.py
VITE_APP_TITLE="<Demo Title>" bun run build
```

Or write your own `config/apps.json` — list your apps, and optionally pick
the data backend:

```json
{
  "source": "gplayapi",
  "baseUrl": "https://gplayapi.cashlessconsumer.in",
  "apps": [ { "appId": "com.example.myapp", "category": "utilities", "state": "National" } ]
}
```

`source` is `"gplayapi"` (deployed google-play-api, stdlib HTTP — no pip
deps) or `"scraper"` (default; `google-play-scraper` direct from the Play
Store). `category` and `state` are optional labels used by the dashboard
filters; unknown categories are labelled/coloured automatically.

Fetch fresh data:

```sh
pip install google-play-scraper   # only needed for the scraper backend
python3 scripts/fetch_reviews.py            # → public/apps.json
python3 scripts/fetch_reviews.py --help     # options: --count, --lang, --country,
                                            #   --only <appId>, --source, --base-url
```

Both backends write the identical schema below; swapping `source` never
requires UI changes. Rebuild/redeploy: `bun run build`.

### Optional configuration (`src/config.js` / env)

| Env var | Default | Purpose |
|---|---|---|
| `VITE_APP_TITLE` | `UserVoice` | Heading shown on the dashboard (demo instances override) |
| `VITE_DATA_URL` | `<base>/apps.json` | Data file URL (external JSON allowed) |
| `VITE_BASE` | `/` | Build base path (the deploy workflow sets this) |

## Data schema (`public/apps.json`)

A JSON array of app objects. Only `appId` is required by the UI; everything
else degrades gracefully when null/absent.

```json
[{
  "appId": "com.example.myapp",
  "name": "My App",
  "state": "National",
  "category": "utilities",
  "installs": "1,000,000+", "minInstalls": 1000000, "maxInstalls": 1000000,
  "score": 4.3, "ratingsCount": 12345,
  "developerEmail": "dev@example.com",
  "icon": "https://…", "url": "https://play.google.com/store/apps/details?id=…",
  "updated": "2026-01-01T00:00:00Z", "version": "1.2.3",
  "contentRating": "Everyone", "privacyPolicy": "https://…",
  "dataEncrypted": true,
  "reviews": [{
    "id": "…", "userName": "Display Name", "date": "2026-01-01T00:00:00Z",
    "score": 5, "scoreText": "5", "url": "https://…", "title": null,
    "text": "Review text…"
  }]
}]
```

`scripts/fetch_reviews.py` produces exactly this schema (either backend).
The frontend only depends on this file, so the fetcher can be swapped for
any other source without UI changes.

## Deploy

Push to GitHub and enable Pages: `.github/workflows/deploy.yml` builds with
`bun` and publishes `dist/` to GitHub Pages on pushes to `master`, setting
`VITE_BASE` to the repo sub-path automatically. The deployed site is a demo
instance: the workflow sets `VITE_APP_TITLE` (currently the active preset's
title), which is how the generic engine presents as that demo.

## Publishing a demo (`scripts/publish.sh`)

`scripts/publish.sh` is the end-to-end publishing flow: optionally re-fetch
data, lint + build check, commit, create/push the GitHub repo, and enable
GitHub Pages (Actions source). It is idempotent — re-running it for a data
refresh just fetches, commits, and pushes; the deploy workflow then
rebuilds the site.

```sh
# First publish (creates CCAgentOrg/uservoice if missing, enables Pages):
scripts/publish.sh

# Refresh data and republish the active demo:
scripts/publish.sh --fetch --title "eRupee Voice"

# Explicit target / overrides:
scripts/publish.sh CCAgentOrg/uservoice --fetch
GH_OWNER=<org-or-user> GH_REPO=<repo> COMMIT_MSG="Refresh snapshot" scripts/publish.sh --fetch
```

Prerequisites: `gh` (authenticated), `bun`, `git`, and Python 3. The
deployed demo's title comes from the workflow's `VITE_APP_TITLE` (see
Deploy above) — `--title` in the script only affects its local build check.

## Video (HyperFrames)

`scripts/make_video.py` turns the active preset's `public/apps.json` into a
HyperFrames film (1920×1080): title/stats → lowest-rated apps → complaint
themes → verbatim quality-ranked review quotes → outro. Demo identity is
passed in (`--title`/`--subtitle`/`--site-line`), never hardcoded.

```sh
python3 scripts/make_video.py --title "eRupee Voice" \
  --subtitle "What India says about its CBDC apps" \
  --site-line "ccagentorg.github.io/uservoice" \
  --out video-projects/erupee-voice
cd video-projects/erupee-voice
npx hyperframes preview    # edit in Studio / the HyperFrames desktop app
npx hyperframes render --quality draft -o renders/erupee-voice.mp4
```

Default film is silent (lobby/TV screens are usually muted). For a music
bed, generate one with the HyperFrames media engine (local Lyria/MusicGen
works without sign-in) and pass it in — it is loop-extended to full length
with crossfades, loudness-normalised, and faded in/out:

```sh
# --music takes any generated bed (wav/mp3); the committed extended bed
# re-renders the shipped film as-is:
python3 scripts/make_video.py --title "eRupee Voice" \
  --music video-projects/erupee-voice/assets/bgm/music-bed.mp3 \
  --out video-projects/erupee-voice --render
```

Agent workflow + editorial rules (verbatim-quote selection, reading-time
holds, deliberate silence for muted lobby screens): see
[`skills/uservoice-video/SKILL.md`](./skills/uservoice-video/SKILL.md).
Renders are gitignored — regenerate from data instead of committing MP4s.

## Limitations

- Data is a build-time snapshot — the site does **not** scrape at runtime.
  Re-run the fetcher (or a scheduled job, see GOALS.md roadmap) to refresh.
  The dashboard shows snapshot provenance (newest review date).
- Play Store access is best-effort via either backend (`google-play-scraper`
  direct, or a deployed google-play-api instance) and may break/rate-limit
  when Google changes its pages.
