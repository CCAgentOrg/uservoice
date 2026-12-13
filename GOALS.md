# GOALS — UserVoice (google-play-reviews-dashboard)

> **Product:** UserVoice — a generic, ready-to-run static dashboard over
> Google Play reviews: see which apps people rate/install, and surface what
> users are actually saying — in their own words and languages — without a
> backend, accounts, or API keys.
>
> **Demo instances are presets, not forks.** A demo = a `config/presets/*.json`
> app set + a copyable agent prompt (`config/demo-prompts.json`) + a title
> supplied by env (`VITE_APP_TITLE`). No demo name (app set, sector, sponsor)
> may appear in `src/` code. Current demos:
> - **CashlessConsumer instance** — discrete Indian-fintech lists, top 50
>   apps per theme by installs (banking-apps-india inventory):
>   eRupee (24 CBDC apps), AePS (BHIM Aadhaar), UPI,
>   Lending, Investment, Insurance. (AgriStack, the
>   original sample sector, is not a CashlessConsumer category and is not
>   shipped in this org's instance.)
>
> This engine was split out of `agristack-farmers-voice` (2026-12-13) so the
> dashboard is reusable for **any** Google Play app(s), a sector suite, or a
> competitor set — not just one sector's apps.

## Mission

Give any team a ready-to-run UserVoice engine over Google Play reviews, with
two kinds of consumers:

1. **Casual viewers** — employees, visitors, and the public who encounter
   review text on TV panels / lobby screens / conference fillers and should
   be able to hear the customer voice in passing, in users' own words.
2. **Analysts and their agents** — PMs, engineers, and agentic workflows that
   identify bugs, prioritise fixes, compare a product against competitors or
   a whole sector/suite, and make product decisions from the same data.

The site *displays* reviews; analysis is done by the people/agents consuming
the exported data (G7 demos, Roadmap), not by a backend inside this repo.

## Goals

### G1. App-agnostic dashboard
- One dashboard works for a single app or a whole directory of apps.
- Apps are data, not code: the app set comes from a JSON data file
  (`public/apps.json`, schema in README) produced from the active config
  (`config/apps.json`, copied from a preset in `config/presets/`).
- One deployed *instance* can host multiple dashboards (lists/views):
  `config/instance.json` + `fetch_reviews.py --instance …` publish a
  `public/dashboards.json` manifest with one data file per dashboard
  (`public/data/<id>.json`). Apps and reviews are per-list — never merged:
  each list owns its views (`#/<listId>/dashboard` with list- and per-app
  summaries, `#/<listId>/reviews` list page, `#/<listId>/watch` TV rotator,
  linked from a `#/lists` landing page; legacy `?list=<id>` still works).
  Videos are generated per list from that list's data file.
  The CashlessConsumer instance ships seven discrete BFSI lists — eRupee,
  AePS, Banking, UPI, Lending, Investment, Insurance — covering regulated
  entities with a significant consumer base (≥1M installs; top 50 per list).
  Rural/cooperative bank apps with ≥1M installs belong to Banking;
  SEBI-registered brokers/AMCs to Investment; categories within lists are
  auto-derived at fetch time (`auto_category` in the fetcher).
- Directory view: search, category filter, sortable columns (name, installs,
  rating, review count, state/region), expandable per-app detail.
- Explicitly *not* hardcoded to any sector, sponsor, state, or category set.

### G2. "User voice" reviews view
- A full-screen rotator over real review text (play/pause, prev/next, shuffle,
  auto-rotate), so the reviews can be shown/read as-is — this is the TV-panel
  surface for cafeterias, lobbies, and conference fillers.
- Quality-ranked pool: longer, substantive reviews first (low/mid scores and
  non-English reviews boosted); trivial one-liners filtered out. Language/
  script detected (English + Indic scripts) and shown. The ranking is a
  documented curation choice, never presented as random or chronological.

### G3. Configuration-driven, zero-code-change reuse
- New app set = copy a preset (or edit) `config/apps.json` + run the fetcher.
  No JSX edits.
- Title, data URL, and category labels/colours come from `src/config.js` /
  env (`VITE_APP_TITLE`, `VITE_DATA_URL`, `VITE_BASE`). Product default title
  is "UserVoice"; demo instances override it by env at deploy/build time.
- Unknown categories get a label and colour automatically.

### G4. Repeatable, source-swappable data refresh
- `scripts/fetch_reviews.py` refetches app metadata + reviews into the exact
  schema the UI consumes. Refresh is a single command; the site itself never
  scrapes at runtime.
- Review volume: `--count N` per app by default (honoured by both
  backends — no silent 100-review truncation); `--all-reviews` paginates
  to exhaustion (gplayapi: streaming export where deployed, else
  `num=500` token pages; scraper: continuation-token loop), optionally
  capped by `--max-reviews-per-app`. Backend/deployment caps (export
  10k/app; older gplayapi builds at one 500 page) stay visible in the
  logged per-app counts — never silently presented as complete.
- Backend is selected by config (`source` + optional `baseUrl` in the active
  preset), overridable per-run with `--source`/`--base-url`:
  - `scraper` (default): `google-play-scraper`, direct from the Play Store.
  - `gplayapi`: a deployed google-play-api instance (default
    `https://gplayapi.cashlessconsumer.in`), stdlib HTTP, no pip deps.
  Both map into the identical `apps.json` schema; swapping source must not
  require UI changes. Published instance data is Parquet (snappy) for
  reviews + small apps-metadata JSON with precomputed summaries — the apps
  dashboard never downloads reviews; review pages decode Parquet lazily
  client-side (WASM snappy codecs). Single-preset mode still emits JSON.
- (Roadmap) scheduled refresh via GitHub Actions so the data stays fresh
  without a human running it.

### G5. Static, private, cheap to host
- Build output is a static site (GitHub Pages via `.github/workflows/deploy.yml`).
- No backend, no database, no auth, no Play Console/OAuth keys, no tracking.
- All review data is baked in at build time — this project *displays* reviews,
  it does not collect them.

### G6. Honest demo data & provenance
- Ships with real demo presets (the CashlessConsumer fintech lists) so it
  runs out of the box and proves the engine. Swapping demos is one preset
  copy (single mode) or one instance entry (multi-dashboard) + one fetch.
- Demo data is labelled as such everywhere it appears (README, config
  comments) and is fully replaceable by G4.
- Advocacy-facing instances (e.g. eRupee) must not mislead: review text
  is verbatim with app + rating + date attached; fetched-sample counts are
  never presented as total rating counts (per-app totals come from metadata);
  the dashboard shows a provenance line (snapshot freshness, source).

### G7. Demo presets with 1-click reproducible prompts
- Every named demo ships as: preset (`config/presets/<id>.json`) + copyable
  agent prompt (`config/demo-prompts.json`, surfaced on the dashboard as
  "Demo instances" cards with a Copy button).
- A prompt must be self-contained enough to recreate its demo from a fresh
  UserVoice clone: app list with categories, config source/baseUrl, title
  env, and build/verify steps. AppIds embedded in a prompt must match its
  preset exactly (drift-checked at build time).
- A demo that cannot be recreated from its prompt is not done. A
  prompt-*builder* UI (arbitrary app sets) is deferred until demos multiply.

## Non-goals

- Replying/moderating reviews, or any write access to the Play Console.
- Sentiment/topic analysis, charts over time, alerting (see Roadmap — only
  if there is a real consumer for them). Agents do analysis on exported data.
- Runtime scraping/API calls from the browser.
- Hardcoding any demo instance (sector, sponsor, advocacy position) into the
  product code or its mission. Demos live in `config/` + env only.
- Being an official statement of a sponsor/regulator, adjudicating incidents,
  or filing grievances on users' behalf — instances *expose* feedback; claims
  are investigated elsewhere.
- Guaranteeing scrape/API freshness/completeness: Play Store access via
  either backend is best-effort and can break or rate-limit (see Risks).

## Success criteria

Done for the v1 split when **all** of these hold:

- [x] `bun run build` + `bun run lint` pass in this repo standalone.
- [x] Dashboard and reviews rotator render from `public/apps.json` with no
      demo-specific strings in the UI code (demo names appear only in
      `config/` data, docs, presets, and env-supplied titles).
- [x] Adding an app requires only editing `config/apps.json` and re-running
      `scripts/fetch_reviews.py` (verified against the live Play Store).
- [x] `agristack-farmers-voice` no longer contains the dashboard pages, the
      old Python stubs, or the sample dataset, and still builds.

Done for a demo instance (e.g. eRupee) when **all** of these hold:

- [x] Its preset is the active `config/apps.json`, fetched via its configured
      source, and `bun run build` (with its `VITE_APP_TITLE`) + lint pass.
- [x] No demo-specific strings in `src/` (`grep` clean).
- [x] Its entry in `config/demo-prompts.json` copies a prompt whose embedded
      appIds match its preset exactly, and following the prompt recreates it.

## Roadmap

- **Now (v1):** split done, generic UI, fetcher script with swappable
  scraper/gplayapi backends and `--all-reviews` pagination (past the
  deployed gplayapi 500/app ceiling via scraper continuation, capped per
  list), Parquet per-list reviews with on-demand client loading,
  multi-dashboard instances (CashlessConsumer: eRupee, AePS, UPI, Lending,
  Investment, Insurance lists in one deployment), 1-click demo prompts on
  the dashboard, HyperFrames video generation per list
  (`scripts/make_video.py` + `skills/uservoice-video/`).
- **Next:** scheduled data refresh (GitHub Actions cron committing
  `public/apps.json`); review filters in the UI (rating, date, language,
  app) on the rotator; per-app detail linking from dashboard row to that
  app's reviews; agent/PM export script (filtered JSONL/CSV from
  `apps.json`) so agentic workflows do bug-triage/competitor analysis on
  clean data without a backend here.
- **Later, only with a named consumer:** rating/install trends over time
  (needs historical snapshots from the refresh job), topic/sentiment
  summaries, prompt-builder UI for arbitrary demo sets.

## Principles

- **Data in, UI out.** Keep the fetcher and the frontend decoupled by the
  documented JSON schema; either side can change without touching the other.
- **Engine vs. instance.** Product code stays generic; sectors, sponsors,
  and advocacy framings are presets + prompts + env. If a feature only makes
  sense for one demo, it belongs in that demo's data/config, not in `src/`.
- **No backend by default.** If a feature needs a server, it needs its own
  goal added here first.
- **Sample ≠ product.** Demo data must never silently become the product's
  data — make replacement one command and obvious.
- **Small surface.** Two pages (directory, rotator) plus a data-driven demo
  panel on the directory. New pages must earn their place against G1/G2/G7.

## Risks & constraints

- **Upstream fragility / ToS:** both backends read public Play Store data
  (directly, or via a deployed google-play-api) and can break or be
  rate-limited at any time. Mitigation: the UI only depends on the JSON
  schema, so the fetcher backend can be swapped via config (G4) without UI
  changes; a single failing app is logged and skipped.
- **Stale snapshots:** `public/apps.json` is a snapshot. Until the scheduled
  refresh lands, treat dates/counts in the shipped data as historical; the
  dashboard provenance line (G6) shows snapshot freshness.
- **Personal data:** reviews contain public display names + text as posted on
  the Play Store (gplayapi payloads carry no names → "Anonymous"). Don't add
  fields that deanonymise users beyond that.

## Relationship to sibling projects

- `../agristack-farmers-voice` — origin of this code/sample data; now a
  separate project with its own goals. No code dependency in either direction.
  Its app set survives here as the `agristack` demo preset.
- `../google-play-api` — the gplayapi backend: a deployed instance
  (`https://gplayapi.cashlessconsumer.in`) is the `gplayapi` source behind
  the same `apps.json` schema (G4 swap point, now implemented).
- `../cbdc-wallet-incident` — CashlessConsumer's e₹ incident investigation;
  context for the eRupee demo's advocacy purpose. No code dependency:
  the demo exposes review feedback, it does not adjudicate incidents.
