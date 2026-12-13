import { useState, useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { Smartphone } from "lucide-react";
import { APP_TITLE } from "../config";
import ThemeCustomizer from "../components/ThemeCustomizer";
import { fetchApps, fetchManifest, pickDashboard } from "../data";
import { normalizeSummary, prettyDate, summarizeApps } from "../summary";

// OVERALL instance dashboard (the site root): totals across ALL lists —
// unique apps, app-listings, fetched reviews, store ratings, weighted
// rating, score distribution, and complaint themes — aggregated from the
// manifest summaries (no per-list data downloads). Per-list views live
// under /<listId>/…; this page never merges review rows across lists.
// Legacy single-file deploys (no manifest) fall back to summarizing the
// one published list.
import { useTheme } from "../theme";

export default function InstanceDashboard() {
  const theme = useTheme();
  const [manifest, setManifest] = useState(null); // null=loading, false=none
  const [legacySummary, setLegacySummary] = useState(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      const m = await fetchManifest();
      if (!alive) return;
      if (m) { setManifest(m); return; }
      try {
        const apps = await fetchApps(pickDashboard(null, null));
        if (alive) setLegacySummary(summarizeApps(apps));
      } catch { /* both empty -> zeroed stats below */ }
      if (alive) setManifest(false);
    })();
    return () => { alive = false; };
  }, []);

  const agg = useMemo(() => {
    if (legacySummary) {
      return {
        lists: 1, listings: legacySummary.appCount, unique: legacySummary.appCount,
        reviews: legacySummary.reviewCount, ratings: legacySummary.totalRatings,
        weighted: legacySummary.weightedScore, dist: legacySummary.dist,
        themes: legacySummary.themes, newest: legacySummary.newest,
      };
    }
    const entries = manifest?.entries || [];
    const dist = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
    const themeMap = new Map();
    let ratings = 0, weightedSum = 0, newest = null;
    for (const e of entries) {
      const s = normalizeSummary(e.summary) || {}; // eslint-disable-line
      const d = normalizeSummary(e.summary)?.dist || {};
      for (const k of [1, 2, 3, 4, 5]) dist[k] += d[k] || 0;
      ratings += s.totalRatings || 0;
      if (s.weightedScore && s.totalRatings) weightedSum += s.weightedScore * s.totalRatings;
      for (const t of s.themes || []) themeMap.set(t.label, (themeMap.get(t.label) || 0) + t.count);
      if (s.newest && (!newest || s.newest > newest)) newest = s.newest;
    }
    const listings = entries.reduce((sum, e) => sum + (e.appCount || 0), 0);
    return {
      lists: entries.length,
      listings,
      unique: manifest?.uniqueAppCount ?? listings,
      reviews: entries.reduce((sum, e) => sum + (e.reviewCount || 0), 0),
      ratings,
      weighted: ratings ? weightedSum / ratings : null,
      dist,
      themes: [...themeMap.entries()].map(([label, count]) => ({ label, count }))
        .sort((a, b) => b.count - a.count).slice(0, 8),
      newest,
    };
  }, [manifest, legacySummary]);

  if (manifest === null && !legacySummary) {
    return (
      <main className="min-h-screen flex items-center justify-center" style={{ background: theme.bg, color: theme.muted }}>
        <div className="animate-pulse flex items-center gap-3 text-lg">Loading...</div>
      </main>
    );
  }

  const entries = manifest?.entries || (legacySummary ? [{ id: "default", title: APP_TITLE, subtitle: "Single-list deployment", appCount: agg.listings, reviewCount: agg.reviews, summary: legacySummary }] : []);

  return (
    <main className="min-h-screen" style={{ background: theme.bg, color: theme.fg }}>
      <div className="max-w-7xl mx-auto px-4 py-6">
        <div className="flex items-start justify-between gap-3">
          <h1 className="text-3xl font-bold tracking-tight flex items-center gap-3">
            <Smartphone className="inline" size={28} style={{ color: theme.accent }} />
            {APP_TITLE}
          </h1>
          <span className="flex gap-2 shrink-0">
            <Link to="/search" className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>Search</Link>
            <ThemeCustomizer />
          </span>
        </div>
        <p className="mt-1 text-sm" style={{ color: theme.muted }}>
          Overall instance dashboard — totals across all lists. Apps and reviews stay per list;
          drill into a list for its apps, reviews list, and TV watch view.
        </p>

        <section className="rounded-xl border px-4 py-5 mt-5" style={{ borderColor: "rgba(255,255,255,0.06)", background: theme.card }} aria-label="Instance summary">
          <div className="flex flex-wrap gap-x-10 gap-y-4 items-end">
            <div>
              <div className="text-3xl font-bold" style={{ color: theme.accent }}>{agg.weighted ? agg.weighted.toFixed(2) + "★" : "—"}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>overall weighted rating</div>
            </div>
            <div>
              <div className="text-3xl font-bold">{agg.unique.toLocaleString()}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>unique apps{agg.listings !== agg.unique ? ` (${agg.listings.toLocaleString()} app-listings)` : ""}</div>
            </div>
            <div>
              <div className="text-3xl font-bold">{agg.reviews.toLocaleString()}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>fetched reviews (all lists)</div>
            </div>
            <div>
              <div className="text-3xl font-bold">{agg.lists}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>lists</div>
            </div>
            <div>
              <div className="text-sm">{prettyDate(agg.newest)}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>newest fetched review</div>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-x-8 gap-y-2 items-center">
            {[5, 4, 3, 2, 1].map((s) => {
              const n = agg.dist?.[s] || 0;
              const pct = agg.reviews ? Math.round((n / agg.reviews) * 100) : 0;
              return (
                <span key={s} className="flex items-center gap-2 text-[11px]" style={{ color: theme.muted }}>
                  {s}★
                  <span className="inline-block h-2 rounded-full overflow-hidden" style={{ width: 90, background: "rgba(255,255,255,0.08)" }}>
                    <span className="block h-full" style={{ width: `${pct}%`, background: theme.accent }} />
                  </span>
                  {pct}%
                </span>
              );
            })}
          </div>
          {agg.themes?.length > 0 && (
            <p className="mt-3 text-[11px]" style={{ color: theme.muted }}>
              Top 1–2★ themes overall: {agg.themes.map((t) => `${t.label} (${t.count.toLocaleString()})`).join(" · ")}
            </p>
          )}
          <p className="mt-2 text-[11px]" style={{ color: theme.muted }}>
            Fetched-review counts are samples (per-app caps apply — see manifest); rating totals are store metadata. Reviews are verbatim as posted on Google Play.
          </p>
        </section>

        <h2 className="mt-8 text-lg font-semibold">Lists in this instance</h2>
        <div className="mt-3 rounded-xl border overflow-hidden" style={{ borderColor: "rgba(255,255,255,0.06)" }}>
          {entries.map((e) => {
            const s = normalizeSummary(e.summary) || summarizeApps(e.summary ? [] : []);
            const base = e.id === "default" ? "" : `/${e.id}`;
            const newest = prettyDate(s.newest || e.newestReviewDate);
            return (
              <div key={e.id} className="border-t first:border-t-0 px-4 py-4 flex flex-wrap items-center gap-x-6 gap-y-2" style={{ borderColor: "rgba(255,255,255,0.04)", background: theme.card }}>
                <div className="min-w-[240px] flex-1">
                  <div className="font-semibold text-sm">{e.title}</div>
                  <div className="text-xs" style={{ color: theme.muted }}>{e.subtitle}</div>
                </div>
                <div className="text-xs" style={{ color: theme.muted }}>
                  {(e.appCount ?? s.appCount ?? 0).toLocaleString()} apps · {(e.reviewCount ?? s.reviewCount ?? 0).toLocaleString()} reviews
                  {s.weightedScore ? ` · ${Number(s.weightedScore).toFixed(2)}★ weighted` : ""}
                  {newest !== "—" ? ` · newest ${newest}` : ""}
                </div>
                <div className="flex gap-2">
                  <Link to={`${base}/dashboard`} className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90" style={{ background: theme.accent, color: "#10100f" }}>View apps →</Link>
                  <Link to={base ? `${base}/reviews` : "/reviews-list"} className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90" style={{ background: "rgba(255,255,255,0.06)", color: theme.fg }}>Reviews list</Link>
                  <Link to={`${base}/watch`} className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90" style={{ background: "rgba(255,255,255,0.06)", color: theme.fg }}>▶ Watch</Link>
                </div>
              </div>
            );
          })}
          {entries.length === 0 && (
            <div className="text-center py-12" style={{ color: theme.muted }}>No lists published yet.</div>
          )}
        </div>

        <p className="mt-6 text-xs" style={{ color: theme.muted }}>
          <Link to="/lists" className="hover:underline" style={{ color: theme.accent }}>All lists →</Link>
          {" · "}Machine-readable: <Link to="/lists" className="hover:underline" style={{ color: theme.muted }}>dashboards.json manifest, llms.txt and sitemap are published with this site.</Link>
        </p>
      </div>
    </main>
  );
}
