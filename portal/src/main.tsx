import { lazy, StrictMode, Suspense, useEffect, useMemo } from "react";
import { createRoot } from "react-dom/client";

import { AppProvider, useApp } from "./lib/app";
import { DataContext, useNames, useNow, useSummary, type Data, type Source } from "./lib/data";
import { ThemeProvider } from "./lib/theme";
import { Landing } from "./pages/landing";
import { Loading, Nav, Unavailable } from "./site/chrome";
import { installFeedback } from "./ui/feedback";
import "./styles/base.css";
import "./styles/landing.css";
import "./styles/app.css";
import "./styles/docs.css";
import "./styles/evidence.css";
import "./styles/smoked-glass.css";
import "./styles/home-fluted.css";
import "./styles/deck.css";
import "./styles/studio-theme.css";

const AppPage = lazy(() => import("./pages/app").then((m) => ({ default: m.AppPage })));
const Docs = lazy(() => import("./pages/docs").then((m) => ({ default: m.Docs })));
const EvidencePage = lazy(() => import("./pages/evidence").then((m) => ({ default: m.EvidencePage })));
const DeckPage = lazy(() => import("./pages/deck").then((m) => ({ default: m.DeckPage })));

/** Addresses from earlier versions of the site keep working. */
const MOVED: Record<string, string> = {
  "/mechanism": "/docs/scoring",
  "/mine": "/docs/quickstart-mine",
  "/developers": "/docs/http-api",
  "/verify": "/app/verify",
  "/app/subnets": "/app/forecasts",
  "/app/rounds": "/app/forecasts",
  "/docs/api": "/docs/http-api",
  "/docs/mcp": "/docs/mcp-server",
  "/docs/mine": "/docs/quickstart-mine",
  "/docs/sheets": "/docs/sealed-sheets",
  "/docs/questions": "/docs/rounds",
};

function Root() {
  const { location, navigate, sourceParam, setSourceParam } = useApp();
  const live = useSummary("live");
  const replay = useSummary("replay");
  const names = useNames();
  const now = useNow();
  const path = location.path;

  useEffect(() => {
    if (MOVED[path]) navigate(MOVED[path] + window.location.search, { replace: true });
  }, [path, navigate]);

  // The live season is shown once it has a scored epoch. Until then the replay
  // of mainnet history is the fuller picture, and the visitor can switch.
  const source: Source = sourceParam ?? (live.data?.epoch ? "live" : "replay");
  const selected = source === "live" ? live : replay;
  const section =
    path === "/app" || path.startsWith("/app/")
      ? "app"
      : path === "/docs" || path.startsWith("/docs/")
        ? "docs"
        : path === "/evidence" || path.startsWith("/evidence/")
          ? "evidence"
          : "product";

  const data = useMemo<Data | null>(
    () =>
      selected.data
        ? { source, setSource: setSourceParam, summary: selected.data, live: live.data, replay: replay.data, names, now }
        : null,
    [selected.data, source, setSourceParam, live.data, replay.data, names, now],
  );

  const isDeck = path === "/deck" || path === "/deck/";

  let page;
  if (isDeck) page = <DeckPage live={live.data} now={now} />;
  else if (!data) page = selected.error ? <Unavailable what="The oracle read model" error={selected.error} /> : <Loading lines={6} />;
  else if (section === "app") page = <AppPage view={path.split("/")[2] ?? "forecasts"} />;
  else if (section === "docs") page = <Docs slug={path.split("/")[2] ?? "what-is-taotell"} />;
  else if (section === "evidence") page = <EvidencePage />;
  else if (path === "/") page = <Landing />;
  else
    page = (
      <div className="wrap" style={{ paddingTop: "calc(var(--nav-h) + 80px)", paddingBottom: 160 }}>
        <div className="empty">
          <b>Nothing lives at {path}</b>
          The site has three places: the product page, the app and the docs.
        </div>
      </div>
    );

  return (
    <>
      {path !== "/" && !isDeck && <Nav active={section} live={live.data} now={now} />}
      {isDeck ? (
        <Suspense fallback={<Loading lines={6} />}>{page}</Suspense>
      ) : data ? (
        <DataContext.Provider value={data}>
          <Suspense fallback={<Loading lines={6} />}>{page}</Suspense>
        </DataContext.Provider>
      ) : (
        page
      )}
    </>
  );
}

installFeedback();
createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <ThemeProvider>
      <AppProvider>
        <Root />
      </AppProvider>
    </ThemeProvider>
  </StrictMode>,
);
