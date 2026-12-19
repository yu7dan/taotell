import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";

import type { Source } from "./data";

/* --- a very small router ---------------------------------------------------
   Paths only, no library. The host rewrites every path to index.html. */

interface Location {
  path: string;
  query: URLSearchParams;
}

function readLocation(): Location {
  return { path: window.location.pathname.replace(/\/+$/, "") || "/", query: new URLSearchParams(window.location.search) };
}

interface AppState {
  location: Location;
  navigate: (to: string) => void;
  source: Source;
  setSource: (source: Source) => void;
  theme: "light" | "dark" | null;
  toggleTheme: () => void;
}

const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp outside AppProvider");
  return value;
}

function withSource(to: string, source: Source): string {
  if (source === "live") return to;
  const url = new URL(to, window.location.origin);
  url.searchParams.set("source", source);
  return url.pathname + url.search + url.hash;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState<Location>(readLocation);
  const [theme, setTheme] = useState<"light" | "dark" | null>(() => {
    const stored = document.documentElement.dataset.theme;
    return stored === "light" || stored === "dark" ? stored : null;
  });

  useEffect(() => {
    const onPop = () => setLocation(readLocation());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const source: Source = location.query.get("source") === "replay" ? "replay" : "live";

  const navigate = useCallback((to: string) => {
    window.history.pushState(null, "", to);
    setLocation(readLocation());
    if (!to.includes("#")) window.scrollTo({ top: 0 });
  }, []);

  const setSource = useCallback(
    (next: Source) => {
      const url = new URL(window.location.href);
      if (next === "live") url.searchParams.delete("source");
      else url.searchParams.set("source", next);
      navigate(url.pathname + url.search);
    },
    [navigate],
  );

  const toggleTheme = useCallback(() => {
    setTheme((current) => {
      const dark = current ? current === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
      const next = dark ? "light" : "dark";
      document.documentElement.dataset.theme = next;
      try {
        localStorage.setItem("taotell-theme", next);
      } catch {
        // storage can be unavailable; the toggle still works for this visit
      }
      return next;
    });
  }, []);

  const value = useMemo(
    () => ({ location, navigate, source, setSource, theme, toggleTheme }),
    [location, navigate, source, setSource, theme, toggleTheme],
  );
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function Link({
  to,
  children,
  className,
  current,
}: {
  to: string;
  children: ReactNode;
  className?: string;
  current?: boolean;
}) {
  const { navigate, source } = useApp();
  const href = withSource(to, source);
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    navigate(href);
  };
  return (
    <a href={href} onClick={onClick} className={className} aria-current={current ? "page" : undefined}>
      {children}
    </a>
  );
}

/* --- one tooltip for every chart ------------------------------------------- */

interface Tip {
  x: number;
  y: number;
  content: ReactNode;
}

const TipContext = createContext<{ show: (event: { clientX: number; clientY: number }, content: ReactNode) => void; hide: () => void } | null>(null);

export function TipProvider({ children }: { children: ReactNode }) {
  const [tip, setTip] = useState<Tip | null>(null);
  const api = useMemo(
    () => ({
      show: (event: { clientX: number; clientY: number }, content: ReactNode) =>
        setTip({ x: event.clientX, y: event.clientY, content }),
      hide: () => setTip(null),
    }),
    [],
  );
  const left = tip ? Math.min(tip.x + 14, window.innerWidth - 296) : 0;
  const top = tip ? Math.min(tip.y + 14, window.innerHeight - 120) : 0;
  return (
    <TipContext.Provider value={api}>
      {children}
      {tip && (
        <div className="tip" role="status" style={{ left, top }}>
          {tip.content}
        </div>
      )}
    </TipContext.Provider>
  );
}

export function useTip() {
  const value = useContext(TipContext);
  if (!value) throw new Error("useTip outside TipProvider");
  return value;
}
