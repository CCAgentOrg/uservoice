# Google Play Reviews Dashboard

A static, app-agnostic dashboard over Google Play Store apps and their
reviews: a searchable/sortable app directory plus a full-screen rotator
that surfaces real review text ("user voice"). No backend, no API keys.

**Goals:** see [GOALS.md](./GOALS.md) — this project's own goals, non-goals,
and roadmap.

> **Sample data:** `public/apps.json` currently holds a sample dataset —
> 26 AgriStack apps (formerly in `agristack-farmers-voice`) — so the site
> runs out of the box. Replace it with your own apps (below); nothing in
> the UI code is AgriStack-specific.

## Quick start

```sh
bun install
bun run dev      # http://localhost:5173  →  /#/dashboard
bun run build    # static output in dist/
bun run lint
```

Pages: `#/dashboard` (app directory) and `#/reviews` (review rotator).
Hash routing is used so the built site works from any static sub-path
(e.g. GitHub Pages project sites) without server rewrites.

## Use it for your own apps

1. Edit `config/apps.json` — list your apps:

   ```json
   { "apps": [ { "appId": "com.example.myapp", "category": "utilities", "state": "National" } ] }
   ```

   `category` and `state` are optional labels used by the dashboard
   filters; unknown categories are labelled/coloured automatically.

2. Fetch fresh data (needs Python + the scraper):

   ```sh
   pip install google-play-scraper
   python3 scripts/fetch_reviews.py            # → public/apps.json
   python3 scripts/fetch_reviews.py --help     # options: --count, --lang, --out, --only <appId>
   ```

3. Rebuild/redeploy: `bun run build`.

### Optional configuration (`src/config.js` / env)

| Env var | Default | Purpose |
|---|---|---|
| `VITE_APP_TITLE` | `Google Play Reviews Dashboard` | Heading shown on the dashboard |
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

`scripts/fetch_reviews.py` produces exactly this schema. The frontend only
depends on this file, so the fetcher can be swapped for any other source
(incl. the sibling `google-play-api` project) without UI changes.

## Deploy

Push to GitHub and enable Pages: `.github/workflows/deploy.yml` builds with
`bun` and publishes `dist/` to GitHub Pages on pushes to `master`, setting
`VITE_BASE` to the repo sub-path automatically.

## Limitations

- Data is a build-time snapshot — the site does **not** scrape at runtime.
  Re-run the fetcher (or a scheduled job, see GOALS.md roadmap) to refresh.
- Scraping the public Play Store via `google-play-scraper` is best-effort
  and may break/rate-limit when Google changes its pages.
