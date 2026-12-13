import { useState, useEffect, useMemo } from "react";
import { Search, ArrowUpDown, Star, Smartphone, Download, MessageSquare, ExternalLink, Copy, Check } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import React from "react";
import { APP_TITLE, categoryColor, prettifyCategory } from "../config";
import { fetchApps, fetchManifest, iconUrl, pickDashboard } from "../data";
import { normalizeSummary, prettyDate, summarizeApp, summarizeApps } from "../summary";
import ThemeCustomizer from "../components/ThemeCustomizer";
// Demo instances are data (config/demo-prompts.json): title, blurb and the
// 1-click agent prompt that recreates the demo from this generic engine.
import demoPrompts from "../../config/demo-prompts.json";

function formatInstalls(n) {
  if (!n || n === 0) return "—";
  if (n >= 10000000) return (n/10000000).toFixed(1) + " Cr";
  if (n >= 100000) return (n/100000).toFixed(1) + " L";
  if (n >= 1000) return (n/1000).toFixed(0) + "K";
  return n.toString();
}

function ScoreBar({ score }) {
  const s = score || 0;
  return (
    <div className="flex items-center gap-2">
      <div className="flex gap-0.5">
        {[1,2,3,4,5].map(v => (
          <Star key={v} size={12} className={v <= Math.round(s) ? "fill-yellow-400 text-yellow-400" : "text-zinc-600"} />
        ))}
      </div>
      <span className="text-xs font-mono tabular-nums">{s.toFixed(1)}</span>
    </div>
  );
}

import { useTheme } from "../theme";

export default function Dashboard() {
  const theme = useTheme();
  const [apps, setApps] = useState([]);
  // Which dashboard's data is currently loaded (derived loading state:
  // while switching dashboards the previously loaded data is stale).
  const [loadedFor, setLoadedFor] = useState(null);
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState("installs");
  const [sortDir, setSortDir] = useState("desc");
  const [catFilter, setCatFilter] = useState("all");
  const [searchParams] = useSearchParams();
  const { listId: routeListId } = useParams();
  // Deep link /<list>/dashboard?app=<appId> opens that app's summary.
  const [expandedRows, setExpandedRows] = useState(() => {
    const a = searchParams.get("app");
    return a ? new Set([a]) : new Set();
  });
  const [copiedId, setCopiedId] = useState(null);

  const copyPrompt = async (entry) => {
    try {
      await navigator.clipboard.writeText(entry.prompt);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = entry.prompt;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    setCopiedId(entry.id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  // Multi-dashboard instances: dashboards.json lists the available
  // dashboards; /<listId>/dashboard (or legacy ?list=<id>) selects one
  // (see src/data.js). No manifest (legacy single-file deploy) falls
  // back to apps.json via a synthetic default entry.
  // Per-list route (/<listId>/dashboard) wins; ?list= is the legacy form.
  const listId = routeListId || searchParams.get("list");
  // Manifest first, THEN the selected list's apps file — fetching a
  // synthetic legacy entry before the manifest arrives would download
  // the wrong (large) file and then the right one (profiling caught
  // this double-download). manifestEntries: null=pending, []=none.
  const [manifestEntries, setManifestEntries] = useState(null);
  useEffect(() => {
    let alive = true;
    fetchManifest().then((m) => { if (alive) setManifestEntries(m?.entries || []); });
    return () => { alive = false; };
  }, []);
  const dashboards = manifestEntries?.length ? manifestEntries : [];
  const activeEntry = useMemo(
    () => (manifestEntries === null ? null : pickDashboard(manifestEntries, listId)),
    [manifestEntries, listId]);
  const activeKey = activeEntry
    ? `${activeEntry.id}:${activeEntry.appsData || activeEntry.data || ""}`
    : null;
  useEffect(() => {
    if (!activeEntry) return;
    let alive = true;
    fetchApps(activeEntry)
      .then((d) => { if (alive) { setApps(d); setLoadedFor(activeKey); } })
      .catch(() => { if (alive) setLoadedFor(activeKey); });
    return () => { alive = false; };
  }, [activeEntry, activeKey]);
  const loading = !activeEntry || loadedFor !== activeKey;

  // Apps/reviews are per list: data loads only for the active entry
  // (activeEntry/listId above), never merged across lists.

  const toggleSort = (key) => {
    if (sortKey === key) setSortDir(d => d === "asc" ? "desc" : "asc");
    else { setSortKey(key); setSortDir("desc"); }
  };

  const filtered = useMemo(() => {
    let f = [...apps];
    if (search) {
      const q = search.toLowerCase();
      f = f.filter(a =>
        a.name?.toLowerCase().includes(q) ||
        a.state?.toLowerCase().includes(q) ||
        a.appId?.toLowerCase().includes(q)
      );
    }
    if (catFilter !== "all") f = f.filter(a => a.category === catFilter);
    f.sort((a, b) => {
      const getVal = (a) => {
        switch (sortKey) {
          case "name": return a.name || "";
          case "installs": return a.maxInstalls || a.minInstalls || 0;
          case "score": return a.score || 0;
          case "reviews": return a.summary?.reviewCount ?? a.reviews?.length ?? 0;
          case "state": return a.state || "";
          default: return 0;
        }
      };
      const va = getVal(a), vb = getVal(b);
      if (typeof va === "string") return sortDir === "asc" ? va.localeCompare(vb) : vb.localeCompare(va);
      return sortDir === "asc" ? va - vb : vb - va;
    });
    return f;
  }, [apps, search, sortKey, sortDir, catFilter]);

  const categories = useMemo(() => {
    const c = new Set(apps.map(a => a.category).filter(Boolean));
    return ["all", ...c];
  }, [apps]);

  const toggleRow = (id) => {
    setExpandedRows(prev => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  };

  const totalInstalls = useMemo(
    () => apps.reduce((s, a) => s + (a.maxInstalls || a.minInstalls || 0), 0), [apps]);
  const totalReviews = useMemo(
    () => apps.reduce((s, a) => s + (a.summary?.reviewCount ?? a.reviews?.length ?? 0), 0), [apps]);

  // List-level summary for the active list only (never merged across lists).
  // Prefer the manifest's precomputed summary (reviews are in Parquet and
  // the dashboard must not download them); fall back to computing from
  // loaded reviews / per-app summaries for legacy JSON deploys.
  const listSummary = useMemo(
    () => normalizeSummary(activeEntry?.summary) ?? summarizeApps(apps),
    [activeEntry, apps]);
  const newestReviewDate = listSummary?.newest ? prettyDate(listSummary.newest) : null;
  const listBase = activeEntry?.id && activeEntry.id !== "default" ? `/${activeEntry.id}` : "";

  if (loading) return (
    <main className="min-h-screen flex items-center justify-center" style={{ background: theme.bg, color: theme.fg }}>
      <div className="animate-pulse flex items-center gap-3 text-lg">Loading...</div>
    </main>
  );

  return (
    <main className="min-h-screen" style={{ background: theme.bg, color: theme.fg }}>
      <div className="max-w-7xl mx-auto px-4 py-6">
        <div className="mb-6">
          <h1 className="text-3xl font-bold tracking-tight flex items-center gap-3">
            <Smartphone className="inline" size={28} style={{ color: theme.accent }} />
            {APP_TITLE}
          </h1>
          <p className="mt-1 flex items-center gap-3" style={{ color: theme.muted }}>
            <span>{apps.length} apps · {totalInstalls >= 10000000 ? (totalInstalls/10000000).toFixed(1) + " Cr+" : (totalInstalls/100000).toFixed(1) + " L+"} combined installs · {totalReviews.toLocaleString()} play store reviews</span>
            <Link to={listBase ? `${listBase}/reviews` : "/reviews-list"} className="text-xs hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.accent, border: "1px solid rgba(255,255,255,0.06)" }}>
              Browse reviews →
            </Link>
            <Link to={`${listBase}/watch`} className="text-xs hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>
              ▶ Watch (TV)
            </Link>
            {dashboards.length > 1 && (
              <>
                <Link to="/lists" className="text-xs hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>
                  All lists
                </Link>
                <Link to="/" className="text-xs hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>
                  Overall dashboard
                </Link>
              </>
            )}
            <Link to={listBase ? `/search?list=${activeEntry.id}` : "/search"} className="text-xs hover:underline px-3 py-1 rounded-full" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>
              Search
            </Link>
            <ThemeCustomizer />
          </p>
          <p className="mt-2 text-[11px]" style={{ color: theme.muted }}>
            Reviews as posted on Google Play, fetched into a static snapshot
            {newestReviewDate && <> · newest review {newestReviewDate}</>}
            {" "}· counts above are the fetched sample; per-app rating totals are in the table.
          </p>
          {activeEntry?.subtitle && (
            <p className="mt-1 text-sm" style={{ color: theme.fg }}>
              <span className="font-semibold">{activeEntry.title}</span>
              <span style={{ color: theme.muted }}> — {activeEntry.subtitle}</span>
            </p>
          )}
          {dashboards.length > 1 && (
            <div className="mt-4 flex flex-wrap gap-1.5" role="tablist" aria-label="Dashboards">
              {dashboards.map((d) => (
                <Link key={d.id} to={`/${d.id}/dashboard`} role="tab" aria-selected={d.id === activeEntry?.id}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium transition-all"
                  style={{
                    background: d.id === activeEntry?.id ? theme.accent : theme.card,
                    color: d.id === activeEntry?.id ? "#10100f" : theme.muted,
                    border: "1px solid rgba(255,255,255,0.06)",
                  }}>
                  {d.title}
                </Link>
              ))}
            </div>
          )}
        </div>

        <section className="rounded-xl border px-4 py-4 mb-5" style={{ borderColor: "rgba(255,255,255,0.06)", background: theme.card }} aria-label="List summary">
          <div className="flex flex-wrap gap-x-10 gap-y-3 items-end">
            <div>
              <div className="text-2xl font-bold" style={{ color: theme.accent }}>{listSummary.weightedScore ? listSummary.weightedScore.toFixed(2) + "★" : "—"}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>weighted rating (by rating totals)</div>
            </div>
            <div>
              <div className="text-2xl font-bold">{listSummary.reviewCount.toLocaleString()}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>fetched reviews in this list</div>
            </div>
            <div>
              <div className="text-sm">{prettyDate(listSummary.oldest)} → {prettyDate(listSummary.newest)}</div>
              <div className="text-[11px]" style={{ color: theme.muted }}>fetched review date range</div>
            </div>
          </div>
          <div className="mt-4 flex flex-wrap gap-x-8 gap-y-2 items-center">
            {[5, 4, 3, 2, 1].map((s) => {
              const n = listSummary.dist[s] || 0;
              const pct = listSummary.reviewCount ? Math.round((n / listSummary.reviewCount) * 100) : 0;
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
            {listSummary.themes.length > 0 && (
              <span className="text-[11px]" style={{ color: theme.muted }}>
                Top 1–2★ themes: {listSummary.themes.map((t) => `${t.label} (${t.count})`).join(" · ")}
              </span>
            )}
          </div>
        </section>

        <div className="flex flex-wrap gap-3 mb-4 items-center">
          <div className="relative flex-1 min-w-[200px] max-w-md">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2" style={{ color: theme.muted }} />
            <input type="text" placeholder="Search apps, regions..." value={search} onChange={e => setSearch(e.target.value)}
              className="w-full pl-9 pr-3 py-2 rounded-lg text-sm outline-none border"
              style={{ background: theme.card, borderColor: "rgba(255,255,255,0.08)", color: theme.fg }} />
          </div>
          <div className="flex gap-1.5 flex-wrap">
            {categories.map(c => (
              <button key={c} onClick={() => setCatFilter(c)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium transition-all"
                style={{ background: c === catFilter ? theme.accent : theme.card, color: c === catFilter ? "#10100f" : theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>
                {c === "all" ? "All" : prettifyCategory(c)}
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-xl overflow-hidden border" style={{ borderColor: "rgba(255,255,255,0.06)" }}>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr style={{ background: "rgba(255,255,255,0.03)" }}>
                  {[
                    { key: "name", label: "App" },
                    { key: "state", label: "Region" },
                    { key: null, label: "Category" },
                    { key: "installs", label: "Installs", icon: Download },
                    { key: "score", label: "Rating" },
                    { key: "reviews", label: "Reviews", icon: MessageSquare },
                    { key: null, label: "Encrypted" },
                  ].map(col => (
                    <th key={col.label}
                      className={`${col.key ? "cursor-pointer select-none" : ""} text-left px-3 py-3 font-medium`}
                      onClick={() => col.key && toggleSort(col.key)}>
                      <span className="flex items-center gap-1 text-xs uppercase tracking-wider" style={{ color: theme.muted }}>
                        {col.icon && <col.icon size={12} />} {col.label} {col.key && <ArrowUpDown size={12} />}
                      </span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {filtered.map((app) => {
                  const catColor = categoryColor(app.category, categories.indexOf(app.category));
                  const reviewCount = app.summary?.reviewCount ?? app.reviews?.length ?? 0;
                  const appSummary = summarizeApp(app);
                  const encLabel = app.dataEncrypted === false ? "❌" : app.dataEncrypted === true ? "✅" : "—";
                  return (
                    <React.Fragment key={app.appId}>
                      <tr onClick={() => toggleRow(app.appId)}
                        className="cursor-pointer transition-all hover:opacity-90 border-t"
                        style={{ borderColor: "rgba(255,255,255,0.04)" }}>
                        <td className="px-3 py-3">
                          <div className="flex items-center gap-2">
                            {app.icon && <img src={iconUrl(app.icon)} alt="" loading="lazy" decoding="async" className="w-8 h-8 rounded-lg" onError={e => e.target.style.display = "none"} />}
                            <div>
                              <div className="font-medium text-sm">{app.name || app.appId?.split(".").pop()}</div>
                              <div className="text-xs font-mono" style={{ color: theme.muted }}>{app.appId}</div>
                            </div>
                          </div>
                        </td>
                        <td className="px-3 py-3 text-xs">{app.state || "—"}</td>
                        <td className="px-3 py-3">
                          <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium"
                            style={{ background: catColor.bg, color: catColor.text }}>{catColor.label}</span>
                        </td>
                        <td className="px-3 py-3 font-mono tabular-nums text-xs">{formatInstalls(app.maxInstalls || app.minInstalls)}</td>
                        <td className="px-3 py-3"><ScoreBar score={app.score} /></td>
                        <td className="px-3 py-3 font-mono tabular-nums text-xs">{reviewCount.toLocaleString()}</td>
                        <td className="px-3 py-3 text-xs text-center">{encLabel}</td>
                      </tr>
                      {expandedRows.has(app.appId) && (
                        <tr>
                          <td colSpan={7} className="px-6 py-4" style={{ background: "rgba(255,255,255,0.02)" }}>
                            <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
                              <div>
                                <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>Developer</span>
                                <span>{app.developerEmail || app.developerName || "—"}</span>
                              </div>
                              <div>
                                <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>Updated</span>
                                <span>{app.updated ? new Date(app.updated).toLocaleDateString("en-IN") : "—"}</span>
                              </div>
                              <div>
                                <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>Version</span>
                                <span>{app.version || "—"}</span>
                              </div>
                              <div>
                                <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>Content Rating</span>
                                <span>{app.contentRating || "—"}</span>
                              </div>
                              <div className="col-span-2 md:col-span-2">
                                {app.aiSummary && (
                                  <span className="block mb-3">
                                    <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>
                                      AI summary{app.aiSummaryProvider ? ` · ${app.aiSummaryProvider}` : ""}{app.aiSummaryReviews ? ` · from ${app.aiSummaryReviews} sampled reviews` : ""}
                                    </span>
                                    <span className="text-sm leading-relaxed" style={{ color: theme.fg }}>{app.aiSummary}</span>
                                  </span>
                                )}
                                <span className="block uppercase tracking-wider text-[10px] mb-1" style={{ color: theme.muted }}>Fetched reviews summary</span>
                                <span>
                                  {appSummary.reviewCount.toLocaleString()} reviews · avg {appSummary.avgScore ? appSummary.avgScore.toFixed(1) + "★" : "—"}
                                  {" · "}{prettyDate(appSummary.oldest)} → {prettyDate(appSummary.newest)}
                                </span>
                                <span className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                                  {[5, 4, 3, 2, 1].map((s) => {
                                    const n = appSummary.dist[s] || 0;
                                    const pct = appSummary.reviewCount ? Math.round((n / appSummary.reviewCount) * 100) : 0;
                                    return (
                                      <span key={s} className="flex items-center gap-1.5" style={{ color: theme.muted }}>
                                        {s}★
                                        <span className="inline-block h-1.5 rounded-full overflow-hidden" style={{ width: 56, background: "rgba(255,255,255,0.08)" }}>
                                          <span className="block h-full" style={{ width: `${pct}%`, background: theme.accent }} />
                                        </span>
                                        {pct}%
                                      </span>
                                    );
                                  })}
                                </span>
                                {appSummary.themes.length > 0 && (
                                  <span className="mt-1 block" style={{ color: theme.muted }}>
                                    Top 1–2★ themes: {appSummary.themes.map((t) => `${t.label} (${t.count})`).join(" · ")}
                                  </span>
                                )}
                              </div>
                              <div className="col-span-2 md:col-span-4 flex gap-4">
                                {app.url && (
                                  <a href={app.url} target="_blank" rel="noopener noreferrer"
                                    className="flex items-center gap-1 hover:underline" style={{ color: theme.accent }}>
                                    <ExternalLink size={12} /> Play Store
                                  </a>
                                )}
                                {app.privacyPolicy && (
                                  <a href={app.privacyPolicy} target="_blank" rel="noopener noreferrer"
                                    className="flex items-center gap-1 hover:underline" style={{ color: theme.accent }}>
                                    <ExternalLink size={12} /> Privacy Policy
                                  </a>
                                )}
                                <Link to={`${listBase ? `${listBase}/reviews` : "/reviews-list"}?app=${app.appId}`}
                                  className="flex items-center gap-1 hover:underline" style={{ color: theme.accent }}>
                                  Reviews list for this app →
                                </Link>
                                <Link to={`${listBase}/watch?app=${app.appId}`}
                                  className="flex items-center gap-1 hover:underline" style={{ color: theme.accent }}>
                                  ▶ Watch this app
                                </Link>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
          {filtered.length === 0 && (
            <div className="text-center py-16" style={{ color: theme.muted }}>
              <p className="text-lg">No apps match your search.</p>
            </div>
          )}
        </div>

        {demoPrompts?.length > 0 && (
          <section className="mt-10">
            <h2 className="text-lg font-semibold">Demo instances</h2>
            <p className="mt-1 text-xs" style={{ color: theme.muted }}>
              This dashboard is the generic UserVoice engine; demos are presets (config only).
              Copy a prompt and paste it into your agent to recreate that demo.
            </p>
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              {demoPrompts.map((d) => (
                <div key={d.id} className="rounded-xl border p-4" style={{ borderColor: "rgba(255,255,255,0.06)", background: theme.card }}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-semibold">{d.title}</h3>
                      <p className="mt-0.5 text-[11px]" style={{ color: theme.muted }}>{d.meta}</p>
                    </div>
                    <button
                      onClick={() => copyPrompt(d)}
                      className="flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-transform hover:scale-105"
                      style={{ background: copiedId === d.id ? "#4ade80" : theme.accent, color: "#10100f" }}
                    >
                      {copiedId === d.id ? <Check size={13} /> : <Copy size={13} />}
                      {copiedId === d.id ? "Copied" : "Copy prompt"}
                    </button>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed" style={{ color: theme.muted }}>{d.blurb}</p>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
