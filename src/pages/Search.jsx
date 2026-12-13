import { useState, useEffect, useMemo, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Search as SearchIcon, Star } from "lucide-react";
import { APP_TITLE } from "../config";
import { fetchAppReviews, fetchApps, fetchManifest, iconUrl, pickDashboard } from "../data";
import { prettyDate } from "../summary";
import { useTheme } from "../theme";
import ThemeCustomizer from "../components/ThemeCustomizer";

// Power search across the whole instance:
//  - Apps mode: instant search over every list's app metadata (name,
//    appId, developer, category, AI summary), with deep links to the
//    app's summary / reviews list / Watch view in its own list.
//  - Reviews mode: text search streaming per-app Parquet files on
//    demand (scope = one list or all lists), results accumulate as
//    apps load; cancellable, capped at 500 matches.
const REVIEW_CAP = 500;

function formatInstalls(n) {
  if (!n) return "—";
  if (n >= 1e7) return (n / 1e7).toFixed(1) + " Cr";
  if (n >= 1e5) return (n / 1e5).toFixed(1) + " L";
  if (n >= 1e3) return Math.round(n / 1e3) + "K";
  return String(n);
}

function Stars({ score }) {
  const on = Math.round(score || 0);
  return (
    <span className="flex gap-0.5 shrink-0">
      {[1, 2, 3, 4, 5].map((v) => (
        <Star key={v} size={12} className={v <= on ? "fill-yellow-400 text-yellow-400" : "text-zinc-600"} />
      ))}
    </span>
  );
}

export default function Search() {
  const theme = useTheme();
  const [searchParams, setSearchParams] = useSearchParams();
  const [entries, setEntries] = useState([]);
  const [index, setIndex] = useState([]); // [{...appMeta, listId, listTitle}]
  const [loadingIndex, setLoadingIndex] = useState(true);
  const [q, setQ] = useState(searchParams.get("q") || "");
  const [mode, setMode] = useState(searchParams.get("mode") === "reviews" ? "reviews" : "apps");
  const [scope, setScope] = useState(searchParams.get("list") || "all");
  const [reviewHits, setReviewHits] = useState([]);
  const [progress, setProgress] = useState(null); // {done,total,matches}
  const [searching, setSearching] = useState(false);
  const cancelRef = useRef(false);

  useEffect(() => {
    let alive = true;
    (async () => {
      const m = await fetchManifest();
      const ents = m?.entries || [pickDashboard(null, null)];
      if (!alive) return;
      setEntries(ents);
      const byList = await Promise.all(ents.map(async (e) => {
        try {
          const apps = await fetchApps(e);
          return apps.map((a) => ({ ...a, listId: e.id, listTitle: e.title, _entry: e }));
        } catch { return []; }
      }));
      if (alive) { setIndex(byList.flat()); setLoadingIndex(false); }
    })();
    return () => { alive = false; };
  }, []);

  const appHits = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return [];
    return index.filter((a) =>
      (scope === "all" || a.listId === scope) &&
      [a.name, a.appId, a.developerEmail, a.category, a.aiSummary, a.listTitle]
        .some((f) => (f || "").toLowerCase().includes(needle)));
  }, [index, q, scope]);

  const runReviewSearch = async () => {
    const needle = q.trim().toLowerCase();
    if (!needle || searching) return;
    cancelRef.current = false;
    setSearching(true);
    setReviewHits([]);
    const scoped = scope === "all" ? entries : entries.filter((e) => e.id === scope);
    const scopedApps = index.filter((a) => scope === "all" || a.listId === scope);
    setProgress({ done: 0, total: scopedApps.length, matches: 0 });
    let matches = 0;
    outer: for (const e of scoped) {
      const meta = index.filter((a) => a.listId === e.id);
      for (let i = 0; i < meta.length; i++) {
        if (cancelRef.current) break outer;
        const app = meta[i];
        let revs = [];
        try { revs = await fetchAppReviews(e, meta, i); } catch { revs = []; }
        const hits = revs
          .filter((r) => (r.text || "").toLowerCase().includes(needle))
          .map((r) => ({ app, entry: e, review: r }));
        if (hits.length) {
          matches += hits.length;
          setReviewHits((prev) =>
            [...prev, ...hits]
              .sort((x, y) => String(y.review.date || "").localeCompare(String(x.review.date || "")))
              .slice(0, REVIEW_CAP));
        }
        setProgress({ done: i + 1, total: scopedApps.length, matches });
        if (matches >= REVIEW_CAP) break outer;
      }
    }
    setSearching(false);
  };

  const stop = () => { cancelRef.current = true; };

  return (
    <main className="min-h-screen" style={{ background: theme.bg, color: theme.fg }}>
      <div className="max-w-6xl mx-auto px-4 py-6">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <Link to="/" className="hover:underline" style={{ color: theme.muted }}>← Overall dashboard</Link>
          <Link to="/lists" className="hover:underline" style={{ color: theme.muted }}>All lists</Link>
          <span className="ml-auto"><ThemeCustomizer /></span>
        </div>

        <h1 className="mt-4 text-2xl font-bold tracking-tight">Power search</h1>
        <p className="mt-1 text-xs" style={{ color: theme.muted }}>
          Search apps across every list in {APP_TITLE}, or stream-search review text across lists (per-app Parquet files load on demand).
        </p>

        <form className="mt-4 flex flex-wrap gap-2 items-center" onSubmit={(e) => { e.preventDefault(); if (mode === "reviews") void runReviewSearch(); }}>
          <div className="relative flex-1 min-w-[240px]">
            <SearchIcon size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: theme.muted }} />
            <input type="text" autoFocus placeholder="Search apps or review text…" value={q}
              onChange={(e) => setQ(e.target.value)}
              className="w-full pl-9 pr-3 py-2.5 rounded-lg text-sm outline-none border"
              style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }} />
          </div>
          <select value={scope} onChange={(e) => { setScope(e.target.value); setSearchParams(e.target.value === "all" ? {} : { list: e.target.value }); }}
            className="px-3 py-2.5 rounded-lg text-sm outline-none border"
            style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }}>
            <option value="all">All lists</option>
            {entries.map((e) => <option key={e.id} value={e.id}>{e.title}</option>)}
          </select>
          <div className="flex gap-1.5">
            {[["apps", "Apps"], ["reviews", "Reviews"]].map(([v, label]) => (
              <button type="button" key={v} onClick={() => setMode(v)}
                className="px-3 py-2 rounded-lg text-xs font-medium"
                style={{
                  background: mode === v ? theme.accent : theme.card,
                  color: mode === v ? "#10100f" : theme.muted,
                  border: "1px solid rgba(255,255,255,0.06)",
                }}>
                {label}
              </button>
            ))}
          </div>
          {mode === "reviews" && (searching
            ? <button type="button" onClick={stop} className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: "#b91c1c", color: "#fff" }}>Stop</button>
            : <button type="submit" className="px-4 py-2 rounded-lg text-sm font-medium" style={{ background: theme.accent, color: "#10100f" }}>Search reviews</button>)}
        </form>

        {mode === "apps" && (
          <div className="mt-5">
            <p className="text-xs" style={{ color: theme.muted }}>
              {loadingIndex ? "Loading app index…" : `${appHits.length} apps${q.trim() ? " matching" : ""} · ${index.length} indexed apps`}
            </p>
            <div className="mt-3 rounded-xl border overflow-hidden" style={{ borderColor: "rgba(255,255,255,0.06)" }}>
              {appHits.slice(0, 200).map((a) => (
                <div key={`${a.listId}-${a.appId}`} className="px-4 py-3 border-t first:border-t-0 flex flex-wrap items-center gap-x-4 gap-y-1" style={{ borderColor: "rgba(255,255,255,0.04)", background: theme.card }}>
                  {a.icon && <img src={iconUrl(a.icon)} alt="" loading="lazy" decoding="async" className="w-8 h-8 rounded-lg" onError={(e) => { e.target.style.display = "none"; }} />}
                  <div className="min-w-[220px] flex-1">
                    <Link to={`/${a.listId}/dashboard?app=${a.appId}`} className="font-medium text-sm hover:underline">{a.name || a.appId}</Link>
                    <div className="text-[11px]" style={{ color: theme.muted }}>
                      <Link to="/lists" className="hover:underline">{a.listTitle}</Link> · {a.appId} · {a.category || "—"} · {(a.minInstalls || a.maxInstalls) ? formatInstalls(a.minInstalls || a.maxInstalls) + "+" : "—"} installs · {a.score ? `${Number(a.score).toFixed(1)}★` : "—"}
                    </div>
                    {a.aiSummary && <div className="mt-1 text-xs leading-relaxed" style={{ color: theme.muted }}>{a.aiSummary.slice(0, 220)}{a.aiSummary.length > 220 ? "…" : ""}</div>}
                  </div>
                  <span className="flex gap-2 text-xs">
                    <Link to={`/${a.listId}/reviews?app=${a.appId}`} className="hover:underline" style={{ color: theme.accent }}>Reviews list</Link>
                    <Link to={`/${a.listId}/watch?app=${a.appId}`} className="hover:underline" style={{ color: theme.accent }}>▶ Watch</Link>
                  </span>
                </div>
              ))}
              {!loadingIndex && q.trim() && appHits.length === 0 && (
                <div className="text-center py-14" style={{ color: theme.muted }}>No apps match.</div>
              )}
            </div>
          </div>
        )}

        {mode === "reviews" && (
          <div className="mt-5">
            <p className="text-xs" style={{ color: theme.muted }}>
              {searching
                ? `Searching… loaded ${progress?.done ?? 0}/${progress?.total ?? 0} apps · ${progress?.matches ?? 0} matches`
                : reviewHits.length
                  ? `${reviewHits.length} matches${reviewHits.length >= REVIEW_CAP ? " (capped — narrow the scope or query)" : ""}`
                  : "Enter a query and press Search reviews. Apps load on demand; results stream in newest-first as they arrive."}
            </p>
            <div className="mt-3 rounded-xl border overflow-hidden" style={{ borderColor: "rgba(255,255,255,0.06)" }}>
              {reviewHits.map(({ app, entry, review }, i) => (
                <div key={`${app.appId}-${review.id || i}`} className="px-4 py-3 border-t first:border-t-0" style={{ borderColor: "rgba(255,255,255,0.04)", background: theme.card }}>
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: theme.muted }}>
                    <Stars score={review.score} />
                    <Link to={`/${entry.id}/dashboard?app=${app.appId}`} className="font-medium hover:underline" style={{ color: theme.fg }}>{app.name || app.appId}</Link>
                    <span className="px-1.5 py-0.5 rounded text-[10px]" style={{ background: "rgba(255,255,255,0.06)" }}>{entry.title}</span>
                    <span>{review.userName || "Anonymous"}</span>
                    <span>{prettyDate(review.date)}</span>
                    <Link to={`/${entry.id}/watch?app=${app.appId}`} className="hover:underline" style={{ color: theme.accent }}>▶ watch this app</Link>
                  </div>
                  <p className="mt-1.5 text-sm leading-relaxed">{review.text}</p>
                </div>
              ))}
              {!searching && reviewHits.length === 0 && q.trim() && progress && (
                <div className="text-center py-14" style={{ color: theme.muted }}>No review text matches.</div>
              )}
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
