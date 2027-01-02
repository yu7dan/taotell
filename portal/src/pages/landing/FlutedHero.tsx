import { memo, useEffect, useRef, useState } from "react";

import { Link, REPO } from "../../lib/app";
import type { Summary } from "../../lib/data";
import { roundClock } from "../../site/chrome";
import { BrandIcon } from "../../ui/brandIcons";

export function TaoTellMark() {
  return (
    <svg viewBox="0 0 64 46" fill="none" aria-hidden="true">
      <path d="M8 6V38H56" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" />
      <path d="M12 10C26 12 34 22 52 23" stroke="currentColor" strokeWidth="2.4" strokeDasharray="4 4" opacity=".55" />
      <path d="M12 34C26 31 36 25 52 23" stroke="currentColor" strokeWidth="2.4" strokeDasharray="4 4" opacity=".55" />
      <path d="M11 30C16 28 19 16 26 17C32 18 33 25 40 23.5C44 22.8 48 23 52 23" stroke="#ffffff" strokeWidth="3.2" strokeLinecap="round" />
      <circle cx="53" cy="23" r="4.2" fill="#60a5fa" />
    </svg>
  );
}

export function ArrowIcon({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12h14M12 5l7 7-7 7" />
    </svg>
  );
}

export function RollButton({
  to,
  label,
  variant = "cobalt",
  large = false,
}: {
  to: string;
  label: string;
  variant?: "cobalt" | "dark" | "outline";
  large?: boolean;
}) {
  return (
    <Link className={`fh-btn ${variant}${large ? " lg" : ""}`} to={to}>
      <span className="fh-roll">
        <span>
          <span>{label}</span>
          <span>{label}</span>
        </span>
      </span>
      <span className="fh-circ">
        <ArrowIcon size={large ? 14 : 13} />
      </span>
    </Link>
  );
}

interface HeroProps {
  live: Summary | null;
  summary: Summary;
  liveBlock: number | null;
  now: number;
}

export const FlutedHero = memo(function FlutedHero({ live, summary, liveBlock, now }: HeroProps) {
  const heroRef = useRef<HTMLElement>(null);
  const cvRef = useRef<HTMLCanvasElement>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  useEffect(() => {
    const heroEl = heroRef.current;
    const cv = cvRef.current;
    if (!heroEl || !cv) return;
    const cx = cv.getContext("2d");
    if (!cx) return;

    let W = 0;
    let H = 0;
    let pts: { x: number; y: number; a: number }[] = [];
    let visible = true;
    let raf = 0;

    let observer: IntersectionObserver | null = null;
    if ("IntersectionObserver" in window) {
      observer = new IntersectionObserver(
        (entries) => {
          visible = entries[0]?.isIntersecting ?? true;
        },
        { threshold: 0.01 },
      );
      observer.observe(heroEl);
    }

    const resize = () => {
      const d = Math.min(window.devicePixelRatio || 1, 1.5);
      W = cv.width = Math.max(1, Math.round(cv.clientWidth * d * 0.5));
      H = cv.height = Math.max(1, Math.round(cv.clientHeight * d * 0.5));
    };
    resize();
    window.addEventListener("resize", resize, { passive: true });

    const onMove = (e: PointerEvent) => {
      const r = heroEl.getBoundingClientRect();
      if (e.clientY > r.bottom + 60) return;
      const mx = (e.clientX - r.left) / Math.max(1, r.width);
      const my = (e.clientY - r.top) / Math.max(1, r.height);
      pts.push({ x: mx, y: my, a: 1.0 });
      if (pts.length > 44) pts.shift();
    };
    window.addEventListener("pointermove", onMove, { passive: true });

    const t0 = performance.now();
    const orbs = [
      { bx: 0.62, by: 0.3, ax: 0.16, ay: 0.1, sx: 0.22, sy: 0.17, r: 0.44, col: "37, 99, 235", op: 0.36 },
      { bx: 0.4, by: 0.24, ax: 0.14, ay: 0.08, sx: -0.18, sy: 0.21, r: 0.38, col: "59, 130, 246", op: 0.28 },
      { bx: 0.78, by: 0.48, ax: 0.1, ay: 0.12, sx: 0.15, sy: -0.19, r: 0.34, col: "14, 165, 233", op: 0.22 },
      { bx: 0.22, by: 0.36, ax: 0.12, ay: 0.09, sx: 0.14, sy: 0.13, r: 0.3, col: "99, 102, 241", op: 0.14 },
    ];

    const frame = (ts: number) => {
      raf = requestAnimationFrame(frame);
      if (!visible) return;
      const t = (ts - t0) / 1000;

      const g = cx.createLinearGradient(0, 0, W, H);
      g.addColorStop(0, "#ffffff");
      g.addColorStop(0.52, "#edf1f8");
      g.addColorStop(1, "#f7f9fc");
      cx.fillStyle = g;
      cx.fillRect(0, 0, W, H);

      const maxDim = Math.max(W, H);
      for (let i = 0; i < orbs.length; i += 1) {
        const o = orbs[i];
        const ox = W * (o.bx + o.ax * Math.sin(t * o.sx + i * 1.7));
        const oy = H * (o.by + o.ay * Math.cos(t * o.sy + i * 2.1));
        const rad = maxDim * o.r;
        const rg = cx.createRadialGradient(ox, oy, 0, ox, oy, rad);
        rg.addColorStop(0, `rgba(${o.col}, ${o.op})`);
        rg.addColorStop(0.55, `rgba(${o.col}, ${(o.op * 0.38).toFixed(3)})`);
        rg.addColorStop(1, `rgba(${o.col}, 0)`);
        cx.fillStyle = rg;
        cx.fillRect(0, 0, W, H);
      }

      const veil = cx.createRadialGradient(W * 0.24, H * 0.78, 0, W * 0.24, H * 0.78, maxDim * 0.48);
      veil.addColorStop(0, "rgba(255,255,255,0.68)");
      veil.addColorStop(1, "rgba(255,255,255,0)");
      cx.fillStyle = veil;
      cx.fillRect(0, 0, W, H);

      for (let j = 0; j < pts.length; j += 1) {
        const p = pts[j];
        p.a *= 0.974;
        const px = p.x * W;
        const py = p.y * H;
        const rr = maxDim * 0.14 * (1 + (1 - p.a) * 0.9);
        const og = cx.createRadialGradient(px, py, 0, px, py, rr);
        og.addColorStop(0, `rgba(37, 99, 235, ${(p.a * 0.3).toFixed(3)})`);
        og.addColorStop(0.5, `rgba(56, 189, 248, ${(p.a * 0.14).toFixed(3)})`);
        og.addColorStop(1, "rgba(37, 99, 235, 0)");
        cx.fillStyle = og;
        cx.fillRect(0, 0, W, H);
      }
      pts = pts.filter((p) => p.a > 0.025);
    };

    raf = requestAnimationFrame(frame);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("pointermove", onMove);
      observer?.disconnect();
    };
  }, []);

  const netuid = (live ?? summary).netuid;
  const latestRound = live?.status.open_round ?? live?.rounds[live.rounds.length - 1]?.index ?? summary.rounds[summary.rounds.length - 1]?.index ?? 0;
  const resolvedCount = (live ?? summary).status.resolved;
  const clock = roundClock(live, now);
  const utcStr = new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(now));

  return (
    <section className="fh-hero" id="top" ref={heroRef}>
      <div className="fh-fx" aria-hidden="true">
        <canvas ref={cvRef} />
        <div className="glass2" />
        <div className="glass" />
        <div className="grain" />
      </div>

      <nav className="fh-top" aria-label="Primary">
        <div className="fh-nav-in">
          <div className="fh-pill">
            <div className="fh-nav-left">
              <Link className="fh-brand-pill" to="/">
                <span className="fh-logo-circle">
                  <TaoTellMark />
                </span>
                <span className="fh-brand-name">taotell</span>
              </Link>
              <div className="fh-links">
                <a href="#intro">Oracle</a>
                <a href="#surfaces">Products</a>
                <Link to="/docs">Docs</Link>
                <Link to="/evidence">Evidence</Link>
                <Link to="/deck">Deck</Link>
                <a href={REPO} target="_blank" rel="noreferrer">
                  <BrandIcon name="github" size={14} />
                  GitHub
                </a>
              </div>
            </div>

            <div className="fh-nav-right">
              <Link className="fh-live-status" to="/app/forecasts">
                <span className="fh-live-dot" />
                NetUID {netuid} · Round {latestRound} Live
              </Link>
              <span className="fh-clock mono">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M12 6v6l4 2" />
                </svg>
                {clock ? `${clock.left}` : `${utcStr} UTC`}
              </span>
              <RollButton to="/app/forecasts" label="Launch Platform" variant="dark" />
              <button
                type="button"
                className="fh-menu-btn"
                aria-label={menuOpen ? "Close menu" : "Open menu"}
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((v) => !v)}
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" aria-hidden="true">
                  <path d={menuOpen ? "M6 6l12 12M18 6L6 18" : "M4 6h16M4 12h16M4 18h16"} />
                </svg>
                <span>{menuOpen ? "Close" : "Menu"}</span>
              </button>
            </div>
          </div>
        </div>
      </nav>

      {/* Mobile Bottom Sheet Menu Drawer (≤768px) */}
      <div className={`fh-mm${menuOpen ? " open" : ""}`} aria-hidden={!menuOpen}>
        <div className="fh-mm-bd" onClick={() => setMenuOpen(false)} />
        <div className="fh-mm-sheet" role="dialog" aria-label="Navigation menu">
          <div className="fh-mm-top">
            <span className="fh-mm-pill mono">
              <span className="fh-live-dot" />
              NetUID {netuid} · R{latestRound} {clock ? `· ${clock.left}` : ""}
            </span>
            <button type="button" className="fh-mm-close" onClick={() => setMenuOpen(false)} aria-label="Close">
              ×
            </button>
          </div>
          <a className="fh-mm-link" href="#intro" onClick={() => setMenuOpen(false)}>
            Oracle
          </a>
          <a className="fh-mm-link" href="#surfaces" onClick={() => setMenuOpen(false)}>
            Products
          </a>
          <Link className="fh-mm-link" to="/evidence" onClick={() => setMenuOpen(false)}>
            Evidence Room
          </Link>
          <Link className="fh-mm-link" to="/deck" onClick={() => setMenuOpen(false)}>
            Pitch Deck (10 Slides)
          </Link>
          <Link className="fh-mm-link" to="/docs" onClick={() => setMenuOpen(false)}>
            Documentation
          </Link>
          <a className="fh-mm-link" href={REPO} target="_blank" rel="noreferrer" onClick={() => setMenuOpen(false)}>
            GitHub
          </a>
          <div style={{ marginTop: 18 }}>
            <RollButton to="/app/forecasts" label="Launch Platform" variant="cobalt" large />
          </div>
        </div>
      </div>

      <div className="fh-hero-c">
        <div className="fh-hero-in">
          <div className="fh-hero-main">
            <p className="fh-hero-label">
              <BrandIcon name="bittensor" size={14} color="#2563eb" />
              <span>TaoTell</span>
              <span className="sep" />
              <span className="mono" style={{ fontSize: 12.5, color: "#4b5563" }}>
                Bittensor Probability Infrastructure
              </span>
            </p>
            <h1>
              Calibrated probabilities
              <br />
              for <span className="hl">Bittensor</span> markets,
              <br />
              verifiable in every browser.
            </h1>
            <div className="fh-cta-row">
              <RollButton to="/app/forecasts" label="Launch Platform" variant="cobalt" large />
              <Link className="fh-proof-badge" to="/evidence">
                <BrandIcon name="bittensor" size={16} color="#2563eb" />
                <span>{liveBlock ? `Mainnet #${liveBlock.toLocaleString("en-US")}` : "Bittensor Finney"}</span>
                <em>{resolvedCount.toLocaleString("en-US")}+ Qs</em>
              </Link>
              <Link className="fh-proof-badge" to="/docs/mcp-server">
                <BrandIcon name="mcp" size={16} color="#0d1117" />
                <span>6 AI Agent Tools</span>
                <em className="co">Zero Key</em>
              </Link>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
});
