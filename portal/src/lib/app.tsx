import { createContext, useCallback, useContext, useEffect, useMemo, useState, type MouseEvent, type ReactNode } from "react";

import type { Source } from "./data";

/* A very small router: paths only, no library. The host rewrites every path
   to index.html. The data source travels in the query string so a link keeps
   showing what its sender saw. */

interface Location {
  path: string;
  query: URLSearchParams;
  hash: string;
}

function readLocation(): Location {
  return {
    path: window.location.pathname.replace(/\/+$/, "") || "/",
    query: new URLSearchParams(window.location.search),
    hash: window.location.hash.slice(1),
  };
}

interface AppState {
  location: Location;
  navigate: (to: string, options?: { replace?: boolean; keepScroll?: boolean }) => void;
  /** What the visitor asked for with ?source=, or null to let the site decide. */
  sourceParam: Source | null;
  setSourceParam: (source: Source) => void;
}

const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const value = useContext(AppContext);
  if (!value) throw new Error("useApp outside AppProvider");
  return value;
}

function withSource(to: string, source: Source | null): string {
  if (!source || /^https?:/.test(to)) return to;
  const url = new URL(to, window.location.origin);
  url.searchParams.set("source", source);
  return url.pathname + url.search + url.hash;
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [location, setLocation] = useState<Location>(readLocation);

  useEffect(() => {
    const onChange = () => setLocation(readLocation());
    window.addEventListener("popstate", onChange);
    window.addEventListener("hashchange", onChange);
    return () => {
      window.removeEventListener("popstate", onChange);
      window.removeEventListener("hashchange", onChange);
    };
  }, []);

  const raw = location.query.get("source");
  const sourceParam: Source | null = raw === "replay" || raw === "live" ? raw : null;

  const navigate = useCallback((to: string, options?: { replace?: boolean; keepScroll?: boolean }) => {
    if (options?.replace) window.history.replaceState(null, "", to);
    else window.history.pushState(null, "", to);
    setLocation(readLocation());
    const hash = to.includes("#") ? to.slice(to.indexOf("#") + 1) : "";
    if (hash) requestAnimationFrame(() => document.getElementById(hash)?.scrollIntoView({ behavior: "smooth", block: "start" }));
    else if (!options?.keepScroll) window.scrollTo({ top: 0 });
  }, []);

  const setSourceParam = useCallback(
    (next: Source) => {
      const url = new URL(window.location.href);
      url.searchParams.set("source", next);
      navigate(url.pathname + url.search + url.hash, { replace: true, keepScroll: true });
    },
    [navigate],
  );

  const value = useMemo(() => ({ location, navigate, sourceParam, setSourceParam }), [location, navigate, sourceParam, setSourceParam]);
  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

/** An in-app link. External URLs fall through to a normal anchor. */
export function Link({
  to,
  children,
  className,
  current,
  ...rest
}: {
  to: string;
  children: ReactNode;
  className?: string;
  current?: boolean;
} & Omit<React.AnchorHTMLAttributes<HTMLAnchorElement>, "href">) {
  const { navigate, sourceParam } = useApp();
  if (/^https?:/.test(to))
    return (
      <a href={to} className={className} target="_blank" rel="noreferrer" {...rest}>
        {children}
      </a>
    );
  const href = withSource(to, sourceParam);
  const onClick = (event: MouseEvent<HTMLAnchorElement>) => {
    rest.onClick?.(event);
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey) return;
    event.preventDefault();
    navigate(href);
  };
  return (
    <a {...rest} href={href} onClick={onClick} className={className} aria-current={current ? "page" : undefined}>
      {children}
    </a>
  );
}

export const REPO = "https://github.com/yu7dan/taotell";
