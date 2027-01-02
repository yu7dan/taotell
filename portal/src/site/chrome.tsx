import { useEffect, useState, type ReactNode } from "react";

import { Link, REPO, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { countdown } from "../lib/format";
import { BrandIcon } from "../ui/brandIcons";
import { Icon } from "../ui/icons";

/** Where the live season is right now: sealing a round, or waiting for the next one. */
export function roundClock(live: Summary | null, now: number): { label: string; left: string; fraction: number; sealing: boolean } | null {
  if (!live) return null;
  const { status, schedule } = live;
  const period = schedule.period_hours * 3600e3;
  const window = schedule.commit_window_minutes * 60e3;
  if (status.open_round !== null && status.open_round_closes_at) {
    const closes = Date.parse(status.open_round_closes_at);
    if (closes > now) return { label: `Round ${status.open_round} sealing`, left: countdown(closes - now), fraction: 1 - (closes - now) / window, sealing: true };
  }
  const genesis = Date.parse(schedule.genesis);
  const since = now - genesis;
  if (since < 0) return { label: "Round 0 opens in", left: countdown(-since), fraction: 0, sealing: false };
  const index = Math.floor(since / period);
  const into = since - index * period;
  if (into < window) return { label: `Round ${index} sealing`, left: countdown(window - into), fraction: into / window, sealing: true };
  return { label: `Round ${index + 1} opens in`, left: countdown(period - into), fraction: into / period, sealing: false };
}

export function Nav({
  active,
  live,
  now,
  actions,
}: {
  active: "product" | "evidence" | "app" | "docs" | "deck";
  live: Summary | null;
  now: number;
  actions?: ReactNode;
}) {
  const { location } = useApp();
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => setDrawerOpen(false), [location.path]);
  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const clock = roundClock(live, now);
  return (
    <>
      <header className="nav snav is-stuck">
        <div className="wrap-wide nav-in">
          <Link className="brand" to="/">
            <img className="brand-logo" src="/logo-ink.png" alt="TaoTell" />
            taotell
          </Link>
          <nav className="nav-links" aria-label="Site">
            <Link className={`nav-link${active === "product" ? " is-on" : ""}`} to="/">
              Home
            </Link>
            <Link className={`nav-link${active === "app" ? " is-on" : ""}`} to="/app/forecasts">
              Platform
            </Link>
            <Link className={`nav-link${active === "evidence" ? " is-on" : ""}`} to="/evidence">
              Evidence
            </Link>
            <Link className={`nav-link${active === "deck" ? " is-on" : ""}`} to="/deck">
              Deck
            </Link>
            <Link className={`nav-link${active === "docs" ? " is-on" : ""}`} to="/docs">
              Docs
            </Link>
          </nav>

          <div className="nav-right">
            {clock && (
              <Link
                className="ticker"
                to="/app/forecasts"
                data-tip="<b>The live season on testnet NetUID 674.</b><br>A round opens every six hours. Miners have one hour to seal their sheets."
              >
                <span className="dot live" />
                <span className="hide-s">{clock.label}</span>
                <b className="num">{clock.left}</b>
              </Link>
            )}

            {actions ?? (
              <>
                <a className="snav-ico" href={REPO} target="_blank" rel="noreferrer" aria-label="GitHub" title="GitHub Repository">
                  <BrandIcon name="github" size={16} />
                </a>
                {active !== "app" && (
                  <Link className="snav-cta" to="/app/forecasts">
                    Launch Platform <Icon name="arrow" />
                  </Link>
                )}
              </>
            )}

            <button
              type="button"
              className="snav-menu-btn"
              aria-label={drawerOpen ? "Close menu" : "Open menu"}
              aria-expanded={drawerOpen}
              onClick={() => setDrawerOpen((v) => !v)}
            >
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" aria-hidden="true">
                <path d={drawerOpen ? "M6 6l12 12M18 6L6 18" : "M4 6h16M4 12h16M4 18h16"} />
              </svg>
              <span>{drawerOpen ? "Close" : "Menu"}</span>
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Navigation Drawer */}
      <div className={`snav-mm${drawerOpen ? " open" : ""}`} aria-hidden={!drawerOpen}>
        <div className="snav-mm-bd" onClick={() => setDrawerOpen(false)} />
        <div className="snav-mm-sheet" role="dialog" aria-label="Navigation menu">
          <div className="snav-mm-top">
            <span className="snav-mm-pill mono">
              <span className="dot live" />
              NetUID {live?.netuid ?? 674} {clock ? `· ${clock.left}` : ""}
            </span>
            <button type="button" className="snav-mm-close" onClick={() => setDrawerOpen(false)} aria-label="Close">
              ×
            </button>
          </div>
          <Link className="snav-mm-link" to="/" onClick={() => setDrawerOpen(false)}>
            Home
          </Link>
          <Link className="snav-mm-link" to="/app/forecasts" onClick={() => setDrawerOpen(false)}>
            Platform (Forecasts · Ask · Radar)
          </Link>
          <Link className="snav-mm-link" to="/evidence" onClick={() => setDrawerOpen(false)}>
            Evidence Room
          </Link>
          <Link className="snav-mm-link" to="/deck" onClick={() => setDrawerOpen(false)}>
            Pitch Deck (10 Slides)
          </Link>
          <Link className="snav-mm-link" to="/docs" onClick={() => setDrawerOpen(false)}>
            Documentation
          </Link>
          <a className="snav-mm-link" href={REPO} target="_blank" rel="noreferrer" onClick={() => setDrawerOpen(false)}>
            GitHub Repository
          </a>
        </div>
      </div>
    </>
  );
}

/** Studio footer panel shared across inner pages. */
export function FooterPanel({ updated }: { updated?: string }) {
  return (
    <footer className="sf-foot">
      <div>
        <Link className="sf-brand" to="/" aria-label="TaoTell">
          <img src="/logo-ink.png" alt="TaoTell" />
          taotell
        </Link>
        <p className="sf-tag">Chain-native probability oracle infrastructure for Bittensor dTAO markets. Sealed forecasts, resolved by Subtensor, paid strictly for marginal error removed.</p>
        <div className="sf-status">
          <span className="sf-pill">
            <span className="live-dot" />
            <BrandIcon name="bittensor" size={12} color="#2563eb" />
            testnet <b>NetUID 674</b>
          </span>
          <a className="sf-pill" href={`${REPO}/blob/main/contracts/deployment-chain945.json`} target="_blank" rel="noreferrer">
            <BrandIcon name="ethereum" size={12} />
            Chain 945 <b>0xfd48…6ae8</b>
          </a>
          <span className="sf-pill">Apache-2.0</span>
        </div>
        <nav className="sf-social" aria-label="Channels">
          <a href={REPO} target="_blank" rel="noreferrer" aria-label="GitHub" title="GitHub">
            <BrandIcon name="github" size={16} />
          </a>
          <a className="is-tg" href="https://t.me/taotell_live" target="_blank" rel="noreferrer" aria-label="Telegram Live Channel" title="Telegram @taotell_live">
            <BrandIcon name="telegram" size={16} />
          </a>
          <Link className="is-dc" to="/app/radar" aria-label="Discord Webhook" title="Discord Alerts">
            <BrandIcon name="discord" size={16} />
          </Link>
          <Link className="is-mcp" to="/docs/mcp-server" aria-label="MCP Server" title="MCP Server (6 tools)">
            <BrandIcon name="mcp" size={16} />
          </Link>
        </nav>
        <div className="sf-foot-meta">
          <p className="sf-copy">
            Built for the Bittensor Global Hackathon · Track 1
            {updated ? ` · Read model published ${updated.slice(0, 16).replace("T", " ")} UTC` : " · Open source · Apache-2.0"}
          </p>
        </div>
      </div>
      <div className="sf-right">
        <div className="sf-links">
          <div>
            <h3>Platform</h3>
            <ul>
              <li><Link to="/app/forecasts">Forecasts</Link></li>
              <li><Link to="/app/radar">dTAO Radar</Link></li>
              <li><Link to="/app/ask">Ask Workbench</Link></li>
              <li><Link to="/app/miners">Miners</Link></li>
              <li><Link to="/app/simulator">Simulator</Link></li>
              <li><Link to="/app/verify">Verify</Link></li>
            </ul>
          </div>
          <div>
            <h3>Docs</h3>
            <ul>
              <li><Link to="/docs">What is TaoTell</Link></li>
              <li><Link to="/docs/quickstart-ask">Quickstart</Link></li>
              <li><Link to="/docs/scoring">Scoring</Link></li>
              <li><Link to="/docs/http-api">HTTP API</Link></li>
              <li><Link to="/docs/mcp-server">MCP Server</Link></li>
            </ul>
          </div>
          <div>
            <h3>Proofs &amp; Links</h3>
            <ul>
              <li><Link to="/evidence">Live Evidence Room</Link></li>
              <li><Link to="/deck">Pitch Deck (10 Slides)</Link></li>
              <li><a href="https://t.me/taotell_live" target="_blank" rel="noreferrer">@taotell_live Channel</a></li>
              <li><a href={`${REPO}/blob/main/contracts/deployment-chain945.json`} target="_blank" rel="noreferrer">Chain 945 Contract</a></li>
              <li><Link to="/docs/limits">Limits</Link></li>
              <li><a href={REPO} target="_blank" rel="noreferrer">GitHub</a></li>
            </ul>
          </div>
        </div>
      </div>
    </footer>
  );
}

/** Shown while the read model loads: the page's shape, not a spinner. */
export function Loading({ lines = 5 }: { lines?: number }) {
  return (
    <div className="wrap" style={{ paddingTop: "calc(var(--nav-h) + 80px)", paddingBottom: 160 }} aria-busy="true" aria-label="Loading">
      {Array.from({ length: lines }, (_, index) => (
        <div key={index} className="skel" style={{ width: `${[38, 72, 64, 80, 52, 68][index % 6]}%`, height: index === 0 ? 44 : 18 }} />
      ))}
    </div>
  );
}

export function Unavailable({ what, error }: { what: string; error: string }) {
  return (
    <div className="wrap" style={{ paddingTop: "calc(var(--nav-h) + 80px)", paddingBottom: 160 }}>
      <div className="empty">
        <b>{what} is not available right now</b>
        {error}. The page retries on its own every 30 seconds.
      </div>
    </div>
  );
}
