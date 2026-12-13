import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { APP_TITLE } from "../config";
import ThemeCustomizer from "../components/ThemeCustomizer";
import { fetchManifest } from "../data";

// Instance landing page: one card per list (dashboard). Apps and reviews
// stay per-list — this page reads only the manifest counts, never mixes
// data files. Each card links to that list's own dashboard + rotator.
function prettyDate(iso) {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d) ? null : d.toLocaleDateString("en-IN", { year: "numeric", month: "short", day: "numeric" });
}

import { useTheme } from "../theme";

export default function Lists() {
  const theme = useTheme();
  const [entries, setEntries] = useState(null); // null = loading

  useEffect(() => {
    let alive = true;
    fetchManifest().then((m) => { if (alive) setEntries(m?.entries || []); });
    return () => { alive = false; };
  }, []);

  if (entries === null) {
    return (
      <main className="min-h-screen flex items-center justify-center" style={{ background: theme.bg, color: theme.muted }}>
        <div className="animate-pulse flex items-center gap-3 text-lg">Loading lists...</div>
      </main>
    );
  }

  const lists = entries.length ? entries : [
    { id: "default", title: APP_TITLE, subtitle: "Single-list deployment", source: null },
  ];

  return (
    <main className="min-h-screen" style={{ background: theme.bg, color: theme.fg }}>
      <div className="max-w-7xl mx-auto px-4 py-10">
        <div className="flex items-start justify-between gap-3">
          <h1 className="text-3xl font-bold tracking-tight" style={{ color: theme.fg }}>{APP_TITLE}</h1>
          <span className="flex gap-2 shrink-0">
            <Link to="/search" className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90" style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}>Search</Link>
            <ThemeCustomizer />
          </span>
        </div>
        <p className="mt-2 text-sm" style={{ color: theme.muted }}>
          Choose a list — apps and reviews are kept per list, in users&apos; own words.{" "}
          <Link to="/" className="hover:underline" style={{ color: theme.accent }}>Overall dashboard →</Link>
        </p>

        <div className="mt-8 grid gap-4 md:grid-cols-2">
          {lists.map((d) => {
            const base = d.id === "default" ? "" : `/${d.id}`;
            const newest = prettyDate(d.newestReviewDate);
            const source = d.source === "gplayapi" ? "gplayapi" : d.source === "scraper" ? "google-play-scraper" : null;
            return (
              <div key={d.id} className="rounded-xl border p-5" style={{ borderColor: "rgba(255,255,255,0.06)", background: theme.card }}>
                <h2 className="text-xl font-semibold">{d.title}</h2>
                {d.subtitle && <p className="mt-1 text-sm" style={{ color: theme.muted }}>{d.subtitle}</p>}
                <p className="mt-3 text-xs" style={{ color: theme.muted }}>
                  {[
                    d.appCount ? `${d.appCount} apps` : null,
                    d.reviewCount ? `${d.reviewCount.toLocaleString()} reviews` : null,
                    newest ? `newest review ${newest}` : null,
                    source ? `data via ${source}` : null,
                  ].filter(Boolean).join(" · ")}
                </p>
                <div className="mt-4 flex gap-2">
                  <Link to={`${base}/dashboard`}
                    className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90"
                    style={{ background: theme.accent, color: "#10100f" }}>
                    View apps →
                  </Link>
                  <Link to={base ? `${base}/reviews` : "/reviews-list"}
                    className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90"
                    style={{ background: "rgba(255,255,255,0.06)", color: theme.fg }}>
                    Reviews list →
                  </Link>
                  <Link to={`${base}/watch`}
                    className="px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90"
                    style={{ background: "rgba(255,255,255,0.06)", color: theme.fg }}>
                    ▶ Watch
                  </Link>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </main>
  );
}
