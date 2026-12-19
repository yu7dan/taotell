import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { Loading, Shell, Unavailable } from "./components/shell";
import { AppProvider, TipProvider, useApp } from "./lib/app";
import { useNow, useSummary } from "./lib/data";
import { Mine, Verify } from "./pages/guides";
import { Home } from "./pages/home";
import { Mechanism } from "./pages/mechanism";
import { Miner, Miners } from "./pages/miners";
import { Round, Rounds } from "./pages/rounds";
import "./styles.css";

function Routes() {
  const { location, source } = useApp();
  const summary = useSummary(source);
  const now = useNow(summary.data?.replay ? summary.data.updated_at : undefined);
  const path = location.path;

  let page;
  const roundMatch = path.match(/^\/round\/(\d+)$/);
  const minerMatch = path.match(/^\/miner\/(.+)$/);
  if (path === "/mechanism") {
    page = <Mechanism />;
  } else if (!summary.data) {
    page = (
      <div className="wrap" style={{ marginTop: 24 }}>
        {summary.error ? <Unavailable what="The oracle read model" error={summary.error} /> : <Loading lines={6} />}
      </div>
    );
  } else if (path === "/") {
    page = <Home summary={summary.data} now={now} />;
  } else if (path === "/rounds") {
    page = <Rounds summary={summary.data} />;
  } else if (roundMatch) {
    page = <Round summary={summary.data} index={Number(roundMatch[1])} />;
  } else if (path === "/miners") {
    page = <Miners summary={summary.data} />;
  } else if (minerMatch) {
    page = <Miner summary={summary.data} hotkey={decodeURIComponent(minerMatch[1])} />;
  } else if (path === "/verify") {
    page = <Verify summary={summary.data} />;
  } else if (path === "/mine") {
    page = <Mine summary={summary.data} />;
  } else {
    page = (
      <div className="wrap">
        <div className="card empty" style={{ marginTop: 24 }}>
          <b>Nothing at {path}</b>
          <a href="/">Back to the oracle</a>
        </div>
      </div>
    );
  }
  return (
    <Shell summary={summary.data} now={now}>
      {page}
    </Shell>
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
