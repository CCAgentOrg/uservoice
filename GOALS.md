# GOALS — google-play-reviews-dashboard

> This project's own goals. It was split out of `agristack-farmers-voice`
> (2026-12-13) so the dashboard is reusable for **any** Google Play app(s),
> not just AgriStack. The AgriStack apps bundled in `public/apps.json` are
> sample/demo data only.

## Mission

Give any team a ready-to-run, static web dashboard over Google Play reviews:
see which apps people rate/install, and surface what users are actually
saying — in their own words and languages — without a backend, accounts, or
API keys.

## Goals

### G1. App-agnostic dashboard
- One dashboard works for a single app or a whole directory of apps.
- Apps are data, not code: the app set comes from a JSON data file
  (`public/apps.json`, schema in README) produced from `config/apps.json`.
- Directory view: search, category filter, sortable columns (name, installs,
  rating, review count, state/region), expandable per-app detail.
- Explicitly *not* hardcoded to AgriStack, a state, or a category set.

### G2. "User voice" reviews view
- A full-screen rotator over real review text (play/pause, prev/next, shuffle,
  auto-rotate), so the reviews can be shown/read as-is.
- Quality-ranked pool: longer, substantive reviews first; trivial one-liners
  filtered out. Language/script detected (English + Indic scripts) and shown.

### G3. Configuration-driven, zero-code-change reuse
- New app set = new `config/apps.json` + run the fetcher. No JSX edits.
- Title, data URL, and category labels/colours come from `src/config.js` /
  env (`VITE_APP_TITLE`, `VITE_DATA_URL`, `VITE_BASE`).
- Unknown categories get a label and colour automatically.

### G4. Repeatable data refresh
- `scripts/fetch_reviews.py` refetches app metadata + reviews from the Play
  Store (via `google-play-scraper`) into the exact schema the UI consumes.
- Refresh is a single command; the site itself never scrapes at runtime.
- (Roadmap) scheduled refresh via GitHub Actions so the data stays fresh
  without a human running it.

### G5. Static, private, cheap to host
- Build output is a static site (GitHub Pages via `.github/workflows/deploy.yml`).
- No backend, no database, no auth, no Play Console/OAuth keys, no tracking.
- All review data is baked in at build time — this project *displays* reviews,
  it does not collect them.

### G6. Honest sample data
- Ships with a real sample dataset (the 26 AgriStack apps formerly in
  `agristack-farmers-voice`) so it runs out of the box and proves the UI.
- Sample data is labelled as such everywhere it appears (README, config
  comments) and is fully replaceable by G4.

## Non-goals

- Replying/moderating reviews, or any write access to the Play Console.
- Sentiment/topic analysis, charts over time, alerting (see Roadmap — only
  if there is a real consumer for them).
- Runtime scraping/API calls from the browser.
- Being the AgriStack farmers'-voice site — that project keeps its own
  identity; this one only borrows its former sample data.
- Guaranteeing scrape freshness/completeness: Play Store scraping is
  best-effort and can break when Google changes pages (see Risks).

## Success criteria

Done for the v1 split when **all** of these hold:

- [x] `bun run build` + `bun run lint` pass in this repo standalone.
- [x] Dashboard and reviews rotator render from `public/apps.json` with no
      AgriStack-specific strings in the UI code (AgriStack appears only in
      sample data / starter config, labelled as sample).
- [x] Adding an app requires only editing `config/apps.json` and re-running
      `scripts/fetch_reviews.py` (verified against the live Play Store).
- [x] `agristack-farmers-voice` no longer contains the dashboard pages, the
      old Python stubs, or the sample dataset, and still builds.
- [ ] Deployed site (GitHub Pages) loads dashboard + reviews under the
      repo sub-path (base-path safe: hash routing + `VITE_BASE`).

## Roadmap

- **Now (v1):** split done, generic UI, fetcher script, sample data.
- **Next:** scheduled data refresh (GitHub Actions cron committing
  `public/apps.json`); review filters in the UI (rating, date, language,
  app) on the rotator; per-app detail linking from dashboard row to that
  app's reviews.
- **Later, only with a named consumer:** rating/install trends over time
  (needs historical snapshots from the refresh job), topic/sentiment
  summaries, CSV export.

## Principles

- **Data in, UI out.** Keep the fetcher and the frontend decoupled by the
  documented JSON schema; either side can change without touching the other.
- **No backend by default.** If a feature needs a server, it needs its own
  goal added here first.
- **Sample ≠ product.** Demo data must never silently become the product's
  data — make replacement one command and obvious.
- **Small surface.** Two pages (directory, rotator). New pages must earn
  their place against G1/G2.

## Risks & constraints

- **Scraping fragility / ToS:** `google-play-scraper` reads public Play
  Store pages; it can break or be rate-limited at any time. Mitigation:
  the UI only depends on the JSON schema, so the fetcher can be swapped
  (e.g. for the sibling `google-play-api` project) without UI changes.
- **Stale sample data:** `public/apps.json` is a snapshot. Until the
  scheduled refresh lands, treat dates/counts in the sample as historical.
- **Personal data:** reviews contain public display names + text as posted
  on the Play Store. Don't add fields that deanonymise users beyond that.

## Relationship to sibling projects

- `../agristack-farmers-voice` — origin of this code/sample data; now a
  separate project with its own goals. No code dependency in either direction.
- `../google-play-api` — possible future data source behind the same
  `apps.json` schema (G4 swap point).
