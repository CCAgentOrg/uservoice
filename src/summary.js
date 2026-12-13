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

export function normalizeDist(dist) {
  const out = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
  for (const s of [1, 2, 3, 4, 5]) out[s] = dist?.[s] ?? dist?.[String(s)] ?? 0;
  return out;
}

// Precomputed summaries (fetcher embeds them in apps metadata / manifest
// when reviews live in Parquet): normalise and return as-is.
export function normalizeSummary(s) {
  return s ? { ...s, dist: normalizeDist(s.dist) } : null;
}

export function summarizeApps(apps) {
  const reviews = (apps || []).flatMap((a) => a.reviews || []);
  if (!reviews.length && (apps || []).every((a) => a.summary)) {
    // Metadata-only apps (Parquet reviews): aggregate per-app summaries.
    const dist = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
    const themeMap = new Map();
    let newest = null, oldest = null, reviewCount = 0;
    for (const a of apps) {
      const s = normalizeSummary(a.summary);
      reviewCount += s.reviewCount || 0;
      for (const k of [1, 2, 3, 4, 5]) dist[k] += s.dist[k] || 0;
      for (const t of s.themes || []) themeMap.set(t.label, (themeMap.get(t.label) || 0) + t.count);
      if (s.newest && (!newest || s.newest > newest)) newest = s.newest;
      if (s.oldest && (!oldest || s.oldest < oldest)) oldest = s.oldest;
    }
    const totalRatings = apps.reduce((sum, a) => sum + (a.ratingsCount || 0), 0);
    const weighted = apps.reduce((sum, a) => sum + (a.score || 0) * (a.ratingsCount || 0), 0);
    return {
      appCount: apps.length, reviewCount, totalRatings,
      weightedScore: totalRatings ? weighted / totalRatings : null,
      dist,
      themes: [...themeMap.entries()].map(([label, count]) => ({ label, count }))
        .sort((x, y) => y.count - x.count).slice(0, 5),
      newest, oldest,
    };
  }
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
  if (app?.summary) return normalizeSummary(app.summary);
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
