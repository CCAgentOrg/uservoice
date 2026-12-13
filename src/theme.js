import { useSyncExternalStore } from "react";

// Runtime theming: presets + custom colours, persisted in localStorage.
// Components read via useTheme(); applyTheme() updates + notifies.
// The default is the original CashlessConsumer dark/amber theme, so
// no-customisation visits look exactly as before.
export const DEFAULT_THEME = {
  bg: "#10100f",
  fg: "#f5f1e8",
  card: "rgba(28, 26, 22, 0.82)",
  muted: "#aaa39a",
  accent: "#d8a657",
};

export const THEME_PRESETS = {
  cashless: { label: "Cashless Dark", ...DEFAULT_THEME },
  midnight: {
    label: "Midnight",
    bg: "#0b1220", fg: "#e8eefc", card: "rgba(21, 32, 54, 0.85)",
    muted: "#93a5c4", accent: "#6ab0ff",
  },
  paper: {
    label: "Light Paper",
    bg: "#f7f3ea", fg: "#1d1a14", card: "rgba(255, 255, 255, 0.85)",
    muted: "#6f675a", accent: "#b07a1e",
  },
  forest: {
    label: "Forest",
    bg: "#0e1a14", fg: "#e9f2e7", card: "rgba(24, 40, 30, 0.85)",
    muted: "#9db8a4", accent: "#7bc47f",
  },
  rose: {
    label: "Rose",
    bg: "#1c1014", fg: "#f7e8ee", card: "rgba(44, 24, 32, 0.85)",
    muted: "#c4a0ae", accent: "#ff8fb3",
  },
};

const KEY = "uservoice-theme";
let current = { ...DEFAULT_THEME };
try {
  const saved = JSON.parse(localStorage.getItem(KEY) || "null");
  if (saved && typeof saved === "object") current = { ...DEFAULT_THEME, ...saved };
} catch { /* private mode / corrupt: defaults */ }

// Shareable one-off overrides via hash query (?theme=midnight&accent=#ff8800);
// these do not persist (the customizer persists via applyTheme).
try {
  const hashQuery = window.location.hash.split("?")[1] || "";
  const sp = new URLSearchParams(hashQuery);
  const preset = sp.get("theme");
  if (preset && THEME_PRESETS[preset]) current = { ...THEME_PRESETS[preset] };
  const accent = sp.get("accent");
  if (accent && /^#[0-9a-f]{6}$/i.test(accent)) current = { ...current, accent };
} catch { /* no window.location.hash in some contexts */ }

const listeners = new Set();
function subscribe(fn) {
  listeners.add(fn);
  window.addEventListener("storage", fn);
  return () => { listeners.delete(fn); window.removeEventListener("storage", fn); };
}
function getSnapshot() { return current; }

export function useTheme() {
  return useSyncExternalStore(subscribe, getSnapshot, getSnapshot);
}

export function applyTheme(patch) {
  current = { ...current, ...patch };
  try { localStorage.setItem(KEY, JSON.stringify(current)); } catch { /* ignore */ }
  listeners.forEach((fn) => fn());
}

export function resetTheme() {
  applyTheme({ ...DEFAULT_THEME });
}
