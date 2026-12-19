import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { AppShell, Loading, SiteShell, Unavailable } from "./components/shell";
import { AppProvider, TipProvider, useApp } from "./lib/app";
import { useNow, useSummary } from "./lib/data";
import { Docs } from "./pages/docs";
import { Landing } from "./pages/landing";
import { Miner, Miners } from "./pages/miners";
import { Overview } from "./pages/overview";
import { Round, Rounds } from "./pages/rounds";
import { Simulator } from "./pages/simulator";
import { Ask, Subnet, Subnets } from "./pages/subnets";
import { VerifyLive } from "./pages/verify";
import "./styles.css";

function Routes() {
  const { location, source } = useApp();
  const summary = useSummary(source);
  const now = useNow(summary.data?.replay ? summary.data.updated_at : undefined);
  const path = location.path;
  const data = summary.data;
  const waiting = summary.error ? <Unavailable what="The oracle read model" error={summary.error} /> : <Loading lines={6} />;

  if (path === "/app" || path.startsWith("/app/")) {
    const sub = path.slice(4) || "/";
    const roundMatch = sub.match(/^\/round\/(\d+)$/);
    const minerMatch = sub.match(/^\/miner\/(.+)$/);
    const subnetMatch = sub.match(/^\/subnet\/(\d+)$/);
    let page;
    if (sub === "/simulator") page = <Simulator />;
    else if (!data) page = waiting;
    else if (sub === "/subnets") page = <Subnets summary={data} />;
    else if (subnetMatch) page = <Subnet netuid={Number(subnetMatch[1])} />;
    else if (sub === "/ask") page = <Ask summary={data} />;
    else if (sub === "/") page = <Overview summary={data} now={now} />;
    else if (sub === "/rounds") page = <Rounds summary={data} />;
    else if (roundMatch) page = <Round summary={data} index={Number(roundMatch[1])} />;
    else if (sub === "/miners") page = <Miners summary={data} />;
    else if (minerMatch) page = <Miner summary={data} hotkey={decodeURIComponent(minerMatch[1])} />;
    else if (sub === "/verify") page = <VerifyLive summary={data} />;
    else page = <NotFound path={path} />;
    return (
      <AppShell summary={data} now={now}>
        {page}
      </AppShell>
    );
  }

  const moved: Record<string, string> = { "/mechanism": "/docs/scoring", "/mine": "/docs/mine", "/developers": "/docs/api", "/verify": "/app/verify" };
  const docsMatch = path.match(/^\/docs(?:\/([a-z-]+))?$/);
  let page;
  if (docsMatch || moved[path]) page = <Docs slug={docsMatch ? (docsMatch[1] ?? "") : moved[path].replace("/docs/", "")} summary={data} />;
  else if (!data) page = <div className="wrap" style={{ marginTop: 40 }}>{waiting}</div>;
  else if (path === "/") page = <Landing summary={data} now={now} />;
  else page = <NotFound path={path} />;
  return (
    <SiteShell summary={data} now={now}>
      {page}
    </SiteShell>
  );
}

function NotFound({ path }: { path: string }) {
  return (
    <div className="wrap">
      <div className="card empty" style={{ marginTop: 40 }}>
        <b>Nothing at {path}</b>
        <a href="/">Back to TaoTell</a>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root") as HTMLElement).render(
  <StrictMode>
    <AppProvider>
      <TipProvider>
        <Routes />
      </TipProvider>
    </AppProvider>
  </StrictMode>,
);
