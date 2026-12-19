import type { ReactNode } from "react";

import { Link, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { ago, utc } from "../lib/format";

const NAV: [string, string][] = [
  ["/", "Oracle"],
  ["/rounds", "Rounds"],
  ["/miners", "Miners"],
  ["/mechanism", "Mechanism"],
  ["/verify", "Verify"],
  ["/mine", "Mine"],
];

export function Shell({ summary, now, children }: { summary: Summary | null; now: number; children: ReactNode }) {
  const { location, source, setSource, toggleTheme } = useApp();
  const active = (path: string) => (path === "/" ? location.path === "/" : location.path.startsWith(path.replace(/s$/, "")));
  return (
    <>
      <a className="sr-only" href="#main">
        Skip to content
      </a>
      <header className="top">
        <div className="wrap top-row">
          <Link to="/" className="brand">
            <img src="/logo.svg" alt="" />
            TaoTell
          </Link>
          <nav className="nav" aria-label="Sections">
            {NAV.map(([path, label]) => (
              <Link key={path} to={path} current={active(path)}>
                {label}
              </Link>
            ))}
          </nav>
          <div className="top-tools">
            <div className="seg" role="group" aria-label="Data source">
              <button type="button" aria-pressed={source === "live"} onClick={() => setSource("live")}>
                Live testnet
              </button>
              <button type="button" aria-pressed={source === "replay"} onClick={() => setSource("replay")}>
                Mainnet replay
              </button>
            </div>
            <button type="button" className="icon-btn" onClick={toggleTheme} aria-label="Switch between light and dark">
              <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
                <path d="M8 1a7 7 0 1 0 0 14A7 7 0 0 0 8 1Zm0 12.5v-11a5.5 5.5 0 0 1 0 11Z" fill="currentColor" />
              </svg>
            </button>
          </div>
        </div>
      </header>
      {source === "replay" && (
        <div className="banner">
          <div className="wrap">
            <strong>Mainnet replay.</strong> 27 days of recorded mainnet state run through the live engine with the
            reference miners. Questions, outcomes, scores and weights are computed exactly as on the testnet; the
            sheets were not sealed on chain. <Link to="/mechanism#backtest">How it is built</Link>
          </div>
        </div>
      )}
      <main id="main">{children}</main>
      <footer className="foot">
        <div className="wrap foot-row">
          <div>
            TaoTell · Bittensor testnet NetUID 674 · Apache-2.0
            {summary && (
              <>
                {" "}
                · data {source === "live" ? ago(summary.updated_at, now) : `as of ${utc(summary.updated_at)}`}
              </>
            )}
          </div>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
            <a href="https://github.com/yu7dan/taotell">GitHub</a>
            <a href="https://github.com/yu7dan/taotell/blob/main/docs/oracle.md">Mechanism paper</a>
            <a href={`/data/${source}/summary.json`}>summary.json</a>
            <Link to="/verify">Recompute it</Link>
          </div>
        </div>
        <div className="wrap" style={{ marginTop: 10 }}>
          No funds, no betting, no tokens for outcomes. Every number on this site is computed from public chain state
          and can be recomputed from the published bundle.
        </div>
      </footer>
    </>
  );
}

export function Loading({ lines = 3 }: { lines?: number }) {
  return (
    <div className="card card-pad" aria-busy="true">
      {Array.from({ length: lines }, (_, index) => (
        <div key={index} className="skeleton" style={{ height: 16, marginTop: index ? 12 : 0, width: `${90 - index * 18}%` }} />
      ))}
    </div>
  );
}

export function Unavailable({ what, error }: { what: string; error: string }) {
  return (
    <div className="card empty">
      <b>{what} is not available</b>
      {error}. The validator publishes the read model after each round event; try again in a minute.
    </div>
  );
}
