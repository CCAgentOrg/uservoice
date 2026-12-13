// Single place for site-wide configuration. Everything app-specific is
// data (public/apps.json / config/apps.json) — see GOALS.md G3.

// Product name by default; demo instances override via VITE_APP_TITLE.
// Demo names live in config/env, never in src/ code.
export const APP_TITLE =
  import.meta.env.VITE_APP_TITLE || "UserVoice";

// BASE_URL ends with '/', and already includes any VITE_BASE sub-path.
export const DATA_URL =
  import.meta.env.VITE_DATA_URL || `${import.meta.env.BASE_URL}apps.json`;

export const BASE_URL = import.meta.env.BASE_URL;

// Multi-dashboard instances (config/instance.json built by
// scripts/fetch_reviews.py --instance) publish a manifest at
// dashboards.json listing each dashboard's data file. Single-file
// deploys have no manifest and fall back to DATA_URL above.
export const MANIFEST_URL =
  import.meta.env.VITE_DASHBOARD_MANIFEST || `${BASE_URL}dashboards.json`;

export const theme = {
  bg: "#10100f",
  fg: "#f5f1e8",
  card: "rgba(28, 26, 22, 0.82)",
  muted: "#aaa39a",
  accent: "#d8a657",
};

// Category colours are assigned by position in this palette (stable per
// category within a render via categoryColor()). To pin a specific colour
// or label for a category, add it here, e.g.:
//   "utilities": { text: "#93c5fd", label: "Utilities" }
export const CATEGORY_OVERRIDES = {};

const PALETTE = [
  { bg: "rgba(59,130,246,0.15)", text: "#93c5fd" },
  { bg: "rgba(168,85,247,0.15)", text: "#c4a4f7" },
  { bg: "rgba(34,197,94,0.15)", text: "#86efac" },
  { bg: "rgba(249,115,22,0.15)", text: "#fdba74" },
  { bg: "rgba(234,179,8,0.15)", text: "#fde68a" },
  { bg: "rgba(236,72,153,0.15)", text: "#f9a8d4" },
  { bg: "rgba(20,184,166,0.15)", text: "#5eead4" },
  { bg: "rgba(129,140,248,0.15)", text: "#a5b4fc" },
];

export function prettifyCategory(category) {
  if (!category) return "?";
  return category
    .split(/[-_]/)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

export function categoryColor(category, index = 0) {
  const override = CATEGORY_OVERRIDES[category];
  const p = PALETTE[Math.abs(index) % PALETTE.length];
  return {
    bg: override?.bg || p.bg,
    text: override?.text || p.text,
    label: override?.label || prettifyCategory(category),
  };
}
