// Per-list / per-app summaries, computed client-side from that list's own
// fetched data (apps.json schema). No backend, no cross-list mixing:
// callers pass exactly one list's apps (or one app) at a time.

export const THEMES = [
  { label: "Blocked / locked wallet", keys: ["blocked", "lock"] },
  { label: "Money stuck", keys: ["stuck"] },
  { label: "Support unresponsive", keys: ["support", "no response", "no reply", "customer care"] },
  { label: "Debited, not credited", keys: ["debited", "not credited", "not received"] },
  { label: "Worst / terrible", keys: ["worst", "terrible", "pathetic"] },
  { label: "Uninstalled", keys: ["uninstall"] },
  { label: "Slow / glitchy", keys: ["slow", "glitch", "bug", "crash"] },
  { label: "Location / privacy", keys: ["location permission", "privacy"] },
];

export function scoreDist(reviews) {
  const dist = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
  for (const r of reviews || []) {
    const s = Math.round(r.score || 0);
    if (dist[s] !== undefined) dist[s] += 1;
  }
  return dist;
}

export function themeCounts(reviews, limit = 5) {
  const low = (reviews || []).filter((r) => (r.score || 5) <= 2);
  return THEMES
    .map((t) => ({
      label: t.label,
      count: low.filter((r) => {
        const text = (r.text || "").toLowerCase();
        return t.keys.some((k) => text.includes(k));
      }).length,
    }))
    .filter((t) => t.count > 0)
    .sort((a, b) => b.count - a.count)
    .slice(0, limit);
}

function dateRange(reviews) {
  let newest = null, oldest = null;
  for (const r of reviews || []) {
    if (!r.date) continue;
    if (!newest || r.date > newest) newest = r.date;
    if (!oldest || r.date < oldest) oldest = r.date;
  }
  return { newest, oldest };
}

export function summarizeApps(apps) {
  const reviews = (apps || []).flatMap((a) => a.reviews || []);
  const totalRatings = (apps || []).reduce((s, a) => s + (a.ratingsCount || 0), 0);
  const weighted = (apps || []).reduce(
    (s, a) => s + (a.score || 0) * (a.ratingsCount || 0), 0);
  return {
    appCount: (apps || []).length,
    reviewCount: reviews.length,
    totalRatings,
    weightedScore: totalRatings ? weighted / totalRatings : null,
    dist: scoreDist(reviews),
    themes: themeCounts(reviews),
    ...dateRange(reviews),
  };
}

export function summarizeApp(app) {
  const reviews = app?.reviews || [];
  const avg = reviews.length
    ? reviews.reduce((s, r) => s + (r.score || 0), 0) / reviews.length
    : null;
  return {
    reviewCount: reviews.length,
    avgScore: avg,
    dist: scoreDist(reviews),
    themes: themeCounts(reviews, 3),
    ...dateRange(reviews),
  };
}

export function prettyDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d) ? "—" : d.toLocaleDateString("en-IN", { year: "numeric", month: "short", day: "numeric" });
}
