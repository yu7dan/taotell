import { useEffect, useRef, useState } from "react";

import { Link, REPO, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { countdown } from "../lib/format";
import { ThemeToggle } from "../lib/theme";
import { BrandIcon } from "../ui/brandIcons";
import { HalftoneDots } from "../ui/HalftoneDots";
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

export function Nav({ active, live, now }: { active: "product" | "app" | "docs"; live: Summary | null; now: number }) {
  const { location } = useApp();
  const [stuck, setStuck] = useState(false);
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onScroll = () => setStuck(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  useEffect(() => {
    if (!open) return;
    const close = (event: Event) => {
      if (event instanceof KeyboardEvent ? event.key === "Escape" : !menu.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("click", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("click", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);
  useEffect(() => setOpen(false), [location.path]);

  const clock = roundClock(live, now);
  return (
    <header className={`nav${stuck || active !== "product" ? " is-stuck" : ""}`}>
      <div className="wrap-wide nav-in">
        <Link className="brand" to="/">
          <img className="brand-logo" src="/logo-white.png" alt="" width={44} height={32} />
          taotell
        </Link>
        <nav className="nav-links" aria-label="Site">
          <Link className={`nav-link${active === "product" ? " is-on" : ""}`} to="/">
            Product
          </Link>
          <Link className="nav-link" to="/#round">
            How it works
          </Link>
          <Link className={`nav-link${active === "docs" ? " is-on" : ""}`} to="/docs">
            Docs
          </Link>
          <a className="nav-link" href={REPO} target="_blank" rel="noreferrer">
            <Icon name="github" />
            GitHub
          </a>
        </nav>
        <div className="nav-right">
          {clock && (
            <Link
              className="ticker"
              to="/app/forecasts"
              data-tip="<b>The live season on testnet NetUID 674.</b><br>A round opens every six hours. Miners have one hour to seal their sheets."
            >
              <span className="dot live" />
              <span>{clock.label}</span>
              <span className="bar hide-s">
                <i style={{ width: `${(clock.fraction * 100).toFixed(1)}%`, background: clock.sealing ? "var(--warn)" : "var(--good)" }} />
              </span>
              <b className="num">{clock.left}</b>
            </Link>
          )}
          <div className={`menu${open ? " is-open" : ""}`} ref={menu}>
            <button type="button" className="btn btn-sm" aria-haspopup="true" aria-expanded={open} onClick={() => setOpen((value) => !value)}>
              Try <Icon name="chevron" />
            </button>
            <div className="menu-pop" role="menu">
              <MenuItem to="/app/radar" icon="radar" title="dTAO risk radar" text="Deregistration risk, yield shifts and reserve flows." />
              <MenuItem to="/app/ask" icon="ask" title="Ask a question" text="Pick a subnet and a level. Get a probability." />
              <MenuItem to="/app/simulator" icon="swords" title="Attack the mechanism" text="Bring 60 identities. See what they earn." />
              <MenuItem to="/app/verify" icon="shield" title="Verify an epoch" text="Recompute the weights in your browser." />
            </div>
          </div>
          <Link className="btn btn-sm btn-ghost nav-docs" to="/docs">
            Docs
          </Link>
          <Link className={`btn btn-sm${active === "app" ? "" : " btn-accent"}`} to="/app">
            {active === "app" ? "App" : "Launch app"} <Icon name="arrow" />
          </Link>
        </div>
      </div>
    </header>
  );
}

function MenuItem({ to, icon, title, text }: { to: string; icon: "radar" | "ask" | "swords" | "shield"; title: string; text: string }) {
  return (
    <Link className="menu-item" to={to} role="menuitem">
      <span className="ic">
        <Icon name={icon} />
      </span>
      <span>
        <b>{title}</b>
        <span>{text}</span>
      </span>
    </Link>
  );
}

/** Frosted-glass footer panel floating over the living halftone dot field. */
export function FooterPanel({ updated }: { updated?: string }) {
  return (
    <footer className="sf-foot">
      <div>
        <Link className="sf-brand" to="/" aria-label="TaoTell">
          <img src="/logo-white.png" alt="" width={44} height={32} />
          taotell
        </Link>
        <p className="sf-tag">A probability oracle for Bittensor. Sealed forecasts, resolved by the chain, paid by error removed.</p>
        <div className="sf-status">
          <span className="sf-pill">
            <span className="live-dot" />
            <BrandIcon name="bittensor" size={12} />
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
          <a className="is-tg" href="https://t.me/taotell_radar_bot" target="_blank" rel="noreferrer" aria-label="Telegram Bot" title="Telegram @taotell_radar_bot">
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
            <h3>Product</h3>
            <ul>
              <li><Link to="/app/forecasts">Forecasts</Link></li>
              <li><Link to="/app/radar">dTAO Radar</Link></li>
              <li><Link to="/app/ask">Ask</Link></li>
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
              <li><Link to="/docs/mcp-server">MCP server</Link></li>
            </ul>
          </div>
          <div>
            <h3>Project</h3>
            <ul>
              <li><a href={REPO} target="_blank" rel="noreferrer">GitHub</a></li>
              <li><a href="https://t.me/taotell_radar_bot" target="_blank" rel="noreferrer">Telegram Bot</a></li>
              <li><a href={`${REPO}/blob/main/contracts/deployment-chain945.json`} target="_blank" rel="noreferrer">Chain 945 Contract</a></li>
              <li><a href={`${REPO}/blob/main/docs/TaoTell-Pitch-Deck.pdf`} target="_blank" rel="noreferrer">Pitch Deck (PDF)</a></li>
              <li><Link to="/docs/limits">Limits</Link></li>
              <li><Link to="/docs/attacks">Attack table</Link></li>
            </ul>
          </div>
        </div>
        <div className="sf-theme-slot">
          <span className="sf-theme-lbl">Theme</span>
          <ThemeToggle />
        </div>
      </div>
    </footer>
  );
}

/** Standalone halftone footer used on /app/* and /docs/* routes. */
export function Footer({ updated }: { updated?: string }) {
  return (
    <div className="sf-stage sf-stage-compact">
      <HalftoneDots compact />
      <div className="sf-content sf-content-compact">
        <FooterPanel updated={updated} />
      </div>
    </div>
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
