import { useState, useEffect, useMemo } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { Search, Star } from "lucide-react";
import { APP_TITLE, theme } from "../config";
import { fetchManifest, fetchReviewsData, pickDashboard } from "../data";
import { prettyDate } from "../summary";

// Reviews LIST view (vs. Watch = TV rotator): every fetched review in this
// list as rows, with text search, app + score filters, and sorting.
// Data is strictly per-list: only the selected list's file is loaded.
const PAGE = 100;

function Stars({ score }) {
  const on = Math.round(score || 0);
  return (
    <span className="flex gap-0.5 shrink-0" title={`${score} stars`}>
      {[1, 2, 3, 4, 5].map((v) => (
        <Star key={v} size={13} className={v <= on ? "fill-yellow-400 text-yellow-400" : "text-zinc-600"} />
      ))}
    </span>
  );
}

export default function ReviewsList() {
  const [searchParams, setSearchParams] = useSearchParams();
  const { listId: routeListId } = useParams();
  const listId = routeListId || searchParams.get("list");
  const appFilter = searchParams.get("app") || "all";

  const [apps, setApps] = useState([]);
  const [entry, setEntry] = useState(null);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");
  const [scoreFilter, setScoreFilter] = useState("all");
  const [sort, setSort] = useState("newest");
  const [shown, setShown] = useState(PAGE);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const manifest = await fetchManifest();
        const e = pickDashboard(manifest, listId);
        const data = await fetchReviewsData(e); // Parquet via WASM codecs when available
        if (!alive) return;
        setEntry(e);
        setApps(data);
      } catch { /* empty state below */ }
      if (alive) setLoading(false);
    })();
    return () => { alive = false; };
  }, [listId]);

  const base = entry?.id && entry.id !== "default" ? `/${entry.id}` : "";

  const rows = useMemo(() => {
    let out = [];
    for (const a of apps) {
      if (appFilter !== "all" && a.appId !== appFilter) continue;
      for (const r of a.reviews || []) out.push({ app: a, review: r });
    }
    if (scoreFilter === "low") out = out.filter((x) => (x.review.score || 5) <= 2);
    else if (scoreFilter !== "all") out = out.filter((x) => x.review.score === Number(scoreFilter));
    const q = query.trim().toLowerCase();
    if (q) {
      out = out.filter(({ app, review }) =>
        (review.text || "").toLowerCase().includes(q) ||
        (review.userName || "").toLowerCase().includes(q) ||
        (app.name || "").toLowerCase().includes(q) ||
        (app.appId || "").toLowerCase().includes(q));
    }
    const byDate = (x, y) => String(y.review.date || "").localeCompare(String(x.review.date || ""));
    switch (sort) {
      case "oldest": out.sort((x, y) => -byDate(x, y)); break;
      case "lowest": out.sort((x, y) => (x.review.score || 9) - (y.review.score || 9) || byDate(x, y)); break;
      case "highest": out.sort((x, y) => (y.review.score || 0) - (x.review.score || 0) || byDate(x, y)); break;
      case "longest": out.sort((x, y) => (y.review.text || "").length - (x.review.text || "").length); break;
      default: out.sort(byDate);
    }
    return out;
  }, [apps, appFilter, scoreFilter, query, sort]);

  const setAppFilter = (v) => {
    const next = new URLSearchParams(searchParams);
    if (v === "all") next.delete("app"); else next.set("app", v);
    setSearchParams(next);
    setShown(PAGE);
  };

  if (loading) {
    return (
      <main className="min-h-screen flex items-center justify-center" style={{ background: theme.bg, color: theme.muted }}>
        <div className="animate-pulse flex items-center gap-3 text-lg">Loading reviews...</div>
      </main>
    );
  }

  const scoreChips = [
    ["all", "All scores"], ["low", "1–2★"], ["1", "1★"], ["2", "2★"],
    ["3", "3★"], ["4", "4★"], ["5", "5★"],
  ];

  return (
    <main className="min-h-screen" style={{ background: theme.bg, color: theme.fg }}>
      <div className="max-w-6xl mx-auto px-4 py-6">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <Link to={`${base}/dashboard`} className="hover:underline" style={{ color: theme.muted }}>← {entry?.title || APP_TITLE} apps</Link>
          <Link to={`${base}/watch${appFilter !== "all" ? `?app=${appFilter}` : ""}`} className="hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.accent, border: "1px solid rgba(255,255,255,0.06)" }}>▶ Watch (TV)</Link>
          <Link to="/lists" className="hover:underline" style={{ color: theme.muted }}>All lists</Link>
        </div>

        <h1 className="mt-4 text-2xl font-bold tracking-tight">
          {entry?.title ? `${entry.title} — reviews` : "Reviews"}
        </h1>
        <p className="mt-1 text-xs" style={{ color: theme.muted }}>
          {rows.length.toLocaleString()} of {apps.reduce((s, a) => s + (a.reviews?.length || 0), 0).toLocaleString()} fetched reviews in this list
          {appFilter !== "all" && <> · filtered to one app</>}
        </p>

        <div className="mt-4 flex flex-wrap gap-3 items-center">
          <div className="relative flex-1 min-w-[220px] max-w-md">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: theme.muted }} />
            <input type="text" placeholder="Search review text, reviewer, app..." value={query}
              onChange={(e) => { setQuery(e.target.value); setShown(PAGE); }}
              className="w-full pl-9 pr-3 py-2 rounded-lg text-sm outline-none border"
              style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }} />
          </div>
          <select value={appFilter} onChange={(e) => setAppFilter(e.target.value)}
            className="px-3 py-2 rounded-lg text-sm outline-none border"
            style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }}>
            <option value="all">All apps</option>
            {apps.map((a) => <option key={a.appId} value={a.appId}>{a.name || a.appId}</option>)}
          </select>
          <select value={sort} onChange={(e) => setSort(e.target.value)}
            className="px-3 py-2 rounded-lg text-sm outline-none border"
            style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }}>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
            <option value="lowest">Lowest score</option>
            <option value="highest">Highest score</option>
            <option value="longest">Longest reviews</option>
          </select>
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {scoreChips.map(([v, label]) => (
            <button key={v} onClick={() => { setScoreFilter(v); setShown(PAGE); }}
              className="px-3 py-1.5 rounded-lg text-xs font-medium transition-all"
              style={{
                background: scoreFilter === v ? theme.accent : theme.card,
                color: scoreFilter === v ? "#10100f" : theme.muted,
                border: "1px solid rgba(255,255,255,0.06)",
              }}>
              {label}
            </button>
          ))}
        </div>

        <div className="mt-5 rounded-xl border overflow-hidden" style={{ borderColor: "rgba(255,255,255,0.06)" }}>
          {rows.slice(0, shown).map(({ app, review }, i) => (
            <div key={`${app.appId}-${review.id || i}`} className="px-4 py-3 border-t first:border-t-0" style={{ borderColor: "rgba(255,255,255,0.04)", background: theme.card }}>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: theme.muted }}>
                <Stars score={review.score} />
                <Link to={`${base}/dashboard?app=${app.appId}`} className="font-medium hover:underline" style={{ color: theme.fg }}>
                  {app.name || app.appId}
                </Link>
                <span>{review.userName || "Anonymous"}</span>
                <span>{prettyDate(review.date)}</span>
                <Link to={`${base}/watch?app=${app.appId}`} className="hover:underline" style={{ color: theme.accent }}>▶ watch this app</Link>
              </div>
              <p className="mt-1.5 text-sm leading-relaxed">{review.text}</p>
            </div>
          ))}
          {rows.length === 0 && (
            <div className="text-center py-16" style={{ color: theme.muted }}>
              <p className="text-lg">No reviews match these filters.</p>
            </div>
          )}
        </div>

        {shown < rows.length && (
          <div className="mt-5 text-center">
            <button onClick={() => setShown((s) => s + PAGE)}
              className="px-4 py-2 rounded-full text-sm font-medium hover:opacity-90"
              style={{ background: theme.accent, color: "#10100f" }}>
              Show more ({Math.min(shown, rows.length).toLocaleString()} of {rows.length.toLocaleString()})
            </button>
          </div>
        )}
      </div>
    </main>
  );
}
