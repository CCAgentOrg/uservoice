import { useState } from "react";
import { Palette } from "lucide-react";
import { THEME_PRESETS, applyTheme, resetTheme, useTheme } from "../theme";

// Theme customizer: preset palettes + custom accent/background/text
// colours, persisted in localStorage (see src/theme.js). Mounted in page
// headers; deliberately not on the TV Watch view (ambient display).
export default function ThemeCustomizer() {
  const theme = useTheme();
  const [open, setOpen] = useState(false);
  const presets = Object.entries(THEME_PRESETS);

  return (
    <div className="relative inline-block">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium hover:opacity-90"
        style={{ background: theme.card, color: theme.muted, border: "1px solid rgba(255,255,255,0.06)" }}
        aria-expanded={open}>
        <Palette size={13} /> Theme
      </button>
      {open && (
        <div className="absolute right-0 top-full mt-2 z-50 w-64 rounded-xl border p-3 shadow-xl"
          style={{ background: theme.card, borderColor: "rgba(255,255,255,0.10)", color: theme.fg }}>
          <div className="text-[11px] uppercase tracking-wider mb-2" style={{ color: theme.muted }}>Presets</div>
          <div className="flex flex-wrap gap-2">
            {presets.map(([id, p]) => (
              <button key={id} title={p.label}
                onClick={() => applyTheme({ ...p })}
                className="flex items-center gap-1.5 px-2 py-1 rounded-full text-[11px] border hover:opacity-80"
                style={{
                  background: p.bg, color: p.fg,
                  borderColor: theme.accent === p.accent && theme.bg === p.bg ? theme.accent : "rgba(255,255,255,0.15)",
                }}>
                <span className="inline-block w-3 h-3 rounded-full" style={{ background: p.accent }} />
                {p.label}
              </button>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2 text-center">
            {[["Accent", "accent"], ["Background", "bg"], ["Text", "fg"]].map(([label, key]) => (
              <label key={key} className="text-[11px]" style={{ color: theme.muted }}>
                <input type="color" value={theme[key]}
                  onChange={(e) => applyTheme({ [key]: e.target.value })}
                  className="block w-full h-8 rounded cursor-pointer bg-transparent" />
                {label}
              </label>
            ))}
          </div>
          <button onClick={() => { resetTheme(); }}
            className="mt-3 w-full px-2 py-1.5 rounded-lg text-[11px] border hover:opacity-80"
            style={{ borderColor: "rgba(255,255,255,0.15)", color: theme.muted }}>
            Reset to Cashless Dark
          </button>
          <p className="mt-2 text-[10px]" style={{ color: theme.muted }}>
            Saved in your browser; applies to every page and list.
          </p>
        </div>
      )}
    </div>
  );
}
