import { useEffect, useState, type ReactNode } from "react";

import { Link, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { ago, countdown, utc } from "../lib/format";

export const REPO = "https://github.com/yu7dan/taotell";

/* --- icons: 16px, 1.5 stroke, drawn for this product ---------------------- */

const paths: Record<string, ReactNode> = {
  overview: (
    <>
      <rect x="2" y="2" width="5" height="5" rx="1.2" />
      <rect x="9" y="2" width="5" height="5" rx="1.2" />
      <rect x="2" y="9" width="5" height="5" rx="1.2" />
      <rect x="9" y="9" width="5" height="5" rx="1.2" />
    </>
  ),
  subnets: (
    <>
      <path d="M8 2 14 5 8 8 2 5Z" />
      <path d="M2 8.2 8 11.2l6-3" />
      <path d="M2 11.2 8 14.2l6-3" />
    </>
  ),
  rounds: (
    <>
      <circle cx="8" cy="8" r="6" />
      <path d="M8 4.6V8l2.4 1.6" />
    </>
  ),
  miners: (
    <>
      <circle cx="6" cy="6" r="2.4" />
      <path d="M1.8 13.4c.5-2.2 2.2-3.4 4.2-3.4s3.7 1.2 4.2 3.4" />
      <path d="M10.6 3.9a2.3 2.3 0 0 1 0 4.4M12 10.4c1.2.5 2 1.5 2.3 3" />
    </>
  ),
  ask: (
    <>
      <circle cx="7" cy="7" r="4.6" />
      <path d="m10.5 10.5 3.3 3.3" />
    </>
  ),
  simulator: (
    <>
      <path d="M2 4.5h7M12 4.5h2M2 11.5h2M7 11.5h7" />
      <circle cx="10.5" cy="4.5" r="1.6" />
      <circle cx="5.5" cy="11.5" r="1.6" />
    </>
  ),
  verify: (
    <>
      <path d="M8 1.8 13.2 4v3.7c0 3.1-2.1 5.5-5.2 6.5-3.1-1-5.2-3.4-5.2-6.5V4Z" />
      <path d="m5.6 8 1.7 1.7 3.2-3.4" />
    </>
  ),
  docs: (
    <>
      <path d="M3 2.5h7.5a2.5 2.5 0 0 1 2.5 2.5v8.5H5.2A2.2 2.2 0 0 1 3 11.3Z" />
      <path d="M3 11.3A2.2 2.2 0 0 1 5.2 9.2H13" />
    </>
  ),
  arrow: <path d="M3 8h10M9 4l4 4-4 4" />,
  github: (
    <path
      fill="currentColor"
      stroke="none"
      d="M8 1.3a6.7 6.7 0 0 0-2.1 13.1c.3 0 .5-.2.5-.4v-1.2c-1.9.4-2.3-.8-2.3-.8-.3-.8-.8-1-.8-1-.6-.4 0-.4 0-.4.7 0 1.1.7 1.1.7.6 1.1 1.6.8 2 .6 0-.5.3-.8.5-1-1.5-.2-3-.7-3-3.300 0-.7.2-1.300.7-1.800-.1-.2-.3-.9 0-1.800 0 0 .6-.2 1.900.7a6.300 6.300 0 0 1 3.400 0c1.300-.9 1.900-.7 1.900-.7.300.9.100 1.600 0 1.800.4.500.7 1.100.7 1.800 0 2.600-1.600 3.100-3 3.300.2.200.5.600.5 1.300v1.900c0 .2.100.4.500.4A6.700 6.700 0 0 0 8 1.300Z"
    />
  ),
  sun: (
    <>
      <circle cx="8" cy="8" r="3" />
      <path d="M8 1.5v1.6M8 12.900v1.600M1.500 8h1.600M12.900 8h1.600M3.400 3.400l1.100 1.100M11.500 11.500l1.100 1.100M3.400 12.600l1.100-1.100M11.500 4.500l1.100-1.100" />
    </>
  ),
};

export function Icon({ name, size = 16 }: { name: keyof typeof paths | string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {paths[name]}
    </svg>
  );
}

function ThemeButton() {
  const { toggleTheme } = useApp();
  return (
    <button type="button" className="icon-btn" onClick={toggleTheme} aria-label="Switch between dark and light">
      <Icon name="sun" />
    </button>
  );
}

function SourceSwitch() {
  const { source, setSource } = useApp();
  return (
    <div className="seg" role="group" aria-label="Data source">
      <button type="button" aria-pressed={source === "live"} onClick={() => setSource("live")}>
        Live testnet
      </button>
      <button type="button" aria-pressed={source === "replay"} onClick={() => setSource("replay")}>
        Mainnet replay
      </button>
    </div>
  );
}

function ReplayBanner() {
  const { source } = useApp();
  if (source !== "replay") return null;
  return (
    <div className="banner">
      <div className="wrap inner">
        <strong>Mainnet replay.</strong> 27 days of recorded mainnet state run through the live engine with the
        reference miners. Questions, outcomes, scores and weights are computed exactly as on the testnet; the sheets
        were not sealed on chain.
      </div>
    </div>
  );
}

/* --- the marketing shell --------------------------------------------------- */

const SITE_NAV: [string, string][] = [
  ["/", "Product"],
  ["/docs", "Docs"],
  ["/app/simulator", "Simulator"],
];

export function SiteShell({ summary, now, children }: { summary: Summary | null; now: number; children: ReactNode }) {
  const { location, source } = useApp();
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);
  return (
    <>
      <a className="sr-only" href="#main">
        Skip to content
      </a>
      <div className="atmos" aria-hidden="true" />
      <div className="page">
        <header className={`top ${scrolled ? "scrolled" : ""}`}>
          <div className="wrap top-row">
            <Link to="/" className="brand">
              <img src="/logo.svg" alt="" />
              TaoTell
            </Link>
            <nav className="nav" aria-label="Site">
              {SITE_NAV.map(([path, label]) => (
                <Link key={path} to={path} current={path === "/" ? location.path === "/" : location.path.startsWith(path)}>
                  {label}
                </Link>
              ))}
              <a href={REPO}>GitHub</a>
            </nav>
            <div className="top-tools">
              <ThemeButton />
              <Link to="/app" className="btn btn-primary btn-sm">
                Launch app <Icon name="arrow" size={14} />
              </Link>
            </div>
          </div>
        </header>
        <ReplayBanner />
        <main id="main">{children}</main>
        <footer className="foot">
          <div className="wrap foot-grid">
            <div>
              <div className="brand" style={{ color: "var(--ink)" }}>
                <img src="/logo.svg" alt="" />
                TaoTell
              </div>
              <p style={{ marginTop: 12, maxWidth: "36ch" }}>
                A forecast oracle for Bittensor's own economy. Testnet NetUID 674. No funds, no betting, no outcome
                tokens.
              </p>
              {summary && (
                <p style={{ marginTop: 10 }} className="mono">
                  data {source === "live" ? ago(summary.updated_at, now) : `as of ${utc(summary.updated_at)}`}
                </p>
              )}
            </div>
            <div>
              <h4>Product</h4>
              <Link to="/app">Overview</Link>
              <Link to="/app/subnets">Subnets</Link>
              <Link to="/app/ask">Ask the oracle</Link>
              <Link to="/app/simulator">Simulator</Link>
            </div>
            <div>
              <h4>Trust</h4>
              <Link to="/docs/scoring">How miners are paid</Link>
              <Link to="/docs/attacks">Attacks</Link>
              <Link to="/docs/limits">What is not solved</Link>
              <Link to="/app/verify">Verify in your browser</Link>
              <a href={`${REPO}/blob/main/docs/oracle.md`}>Mechanism paper</a>
            </div>
            <div>
              <h4>Build</h4>
              <Link to="/docs/mine">Mine</Link>
              <Link to="/docs/api">HTTP API</Link>
              <Link to="/docs/mcp">MCP server</Link>
              <a href={REPO}>GitHub</a>
              <a href={`/data/${source}/summary.json`}>summary.json</a>
            </div>
          </div>
        </footer>
      </div>
    </>
  );
}

/* --- the app shell --------------------------------------------------------- */

const APP_NAV: [string, string, string][] = [
  ["/app", "Overview", "overview"],
  ["/app/subnets", "Subnets", "subnets"],
  ["/app/rounds", "Rounds", "rounds"],
  ["/app/miners", "Miners", "miners"],
];
const APP_TOOLS: [string, string, string][] = [
  ["/app/ask", "Ask the oracle", "ask"],
  ["/app/simulator", "Simulator", "simulator"],
  ["/app/verify", "Verify", "verify"],
];

function isActive(current: string, path: string): boolean {
  if (path === "/app") return current === "/app";
  const stem = path.replace(/s$/, "");
  return current === path || current.startsWith(`${stem}/`) || current.startsWith(`${path}/`);
}

export function AppShell({ summary, now, children }: { summary: Summary | null; now: number; children: ReactNode }) {
  const { location } = useApp();
  const status = summary?.status;
  const open = status && status.open_round !== null && status.open_round_closes_at;
  const target = status ? Date.parse(open ? (status.open_round_closes_at as string) : status.next_round_opens_at) : 0;
  return (
    <div className="app">
      <aside className="side">
        <Link to="/" className="brand">
          <img src="/logo.svg" alt="" />
          TaoTell
        </Link>
        <div className="side-label">Oracle</div>
        {APP_NAV.map(([path, label, icon]) => (
          <Link key={path} to={path} className="item" current={isActive(location.path, path)}>
            <Icon name={icon} />
            {label}
          </Link>
        ))}
        <div className="side-label">Tools</div>
        {APP_TOOLS.map(([path, label, icon]) => (
          <Link key={path} to={path} className="item" current={isActive(location.path, path)}>
            <Icon name={icon} />
            {label}
          </Link>
        ))}
        <div className="side-label">Read</div>
        <Link to="/docs" className="item">
          <Icon name="docs" />
          Documentation
        </Link>
        <div className="side-foot">
          Testnet NetUID {summary?.netuid ?? 674}
          <br />
          <a href={REPO}>github.com/yu7dan/taotell</a>
        </div>
      </aside>
      <div style={{ minWidth: 0 }}>
        <div className="appbar">
          {status ? (
            <>
              <span className={`pill ${summary?.replay ? "" : open ? "live good" : ""}`}>
                <span className="dot" />
                {open ? `round ${status.open_round} open` : `round ${status.next_round} next`}
              </span>
              <span className="mono small muted num">
                {open ? "closes in " : "opens in "}
                <b style={{ color: "var(--ink)" }}>{countdown(target - now)}</b>
              </span>
            </>
          ) : (
            <span className="skeleton" style={{ width: 180, height: 18 }} />
          )}
          <span className="spacer" />
          <SourceSwitch />
          <ThemeButton />
        </div>
        <ReplayBanner />
        <main id="main" className="appbody">
          {children}
        </main>
      </div>
    </div>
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

/** A code block with a copy button. */
export function Code({ children, text }: { children?: ReactNode; text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="copy">
      <pre>{children ?? text}</pre>
      <button
        type="button"
        onClick={() => {
          void navigator.clipboard?.writeText(text).then(() => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), 1400);
          });
        }}
      >
        {copied ? "copied" : "copy"}
      </button>
    </div>
  );
}

/** Fade and rise when scrolled into view. */
export function Reveal({ children, delay = 0, className = "" }: { children: ReactNode; delay?: number; className?: string }) {
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (!node) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setSeen(true);
          observer.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);
  return (
    <div ref={setNode} className={`reveal ${seen ? "in" : ""} ${className}`} style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </div>
  );
}
