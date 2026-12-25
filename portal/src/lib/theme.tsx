import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

export type Theme = "cobalt" | "silver";

interface ThemeCtx {
  theme: Theme;
  setTheme: (next: Theme) => void;
  toggle: () => void;
}

const Ctx = createContext<ThemeCtx>({
  theme: "cobalt",
  setTheme: () => {},
  toggle: () => {},
});

const STORAGE_KEY = "taotell-theme";

function readInitial(): Theme {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "silver" || saved === "cobalt") return saved;
  } catch {
    // ignore storage errors
  }
  return "cobalt";
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(readInitial);

  useEffect(() => {
    if (theme === "silver") document.documentElement.setAttribute("data-theme", "silver");
    else document.documentElement.removeAttribute("data-theme");
    try {
      window.localStorage.setItem(STORAGE_KEY, theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const setTheme = useCallback((next: Theme) => setThemeState(next), []);
  const toggle = useCallback(() => setThemeState((t) => (t === "cobalt" ? "silver" : "cobalt")), []);

  return <Ctx.Provider value={{ theme, setTheme, toggle }}>{children}</Ctx.Provider>;
}

export function useTheme() {
  return useContext(Ctx);
}

export function ThemeToggle() {
  const { theme, setTheme } = useTheme();
  return (
    <div className="theme-toggle" role="group" aria-label="Surface theme">
      <button
        type="button"
        aria-pressed={theme === "cobalt"}
        onClick={() => setTheme("cobalt")}
        data-tip="<b>Oracle Cobalt</b><br>Default TaoTell cobalt accent and halftone glow."
      >
        <span className="theme-dot is-cobalt" aria-hidden="true" />
        <span className="theme-lbl">Cobalt</span>
      </button>
      <button
        type="button"
        aria-pressed={theme === "silver"}
        onClick={() => setTheme("silver")}
        data-tip="<b>Moonlight Silver</b><br>Cool monochrome night-ink &amp; silver surface."
      >
        <span className="theme-dot is-silver" aria-hidden="true" />
        <span className="theme-lbl">Silver</span>
      </button>
    </div>
  );
}
