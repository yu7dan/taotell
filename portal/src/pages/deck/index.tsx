import { memo, useCallback, useEffect, useRef, useState } from "react";

import { Link } from "../../lib/app";
import { DECK_SLIDES, type DeckSlide } from "./slidesData";

const ScaledSlide = memo(function ScaledSlide({ slide }: { slide: DeckSlide }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(0.78);

  useEffect(() => {
    const el = hostRef.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth;
      if (w > 0) setScale(w / 1280);
    };
    update();
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(update);
      ro.observe(el);
      return () => ro.disconnect();
    }
    globalThis.addEventListener("resize", update);
    return () => globalThis.removeEventListener("resize", update);
  }, []);

  return (
    <div className="deck-frame" ref={hostRef} style={{ height: Math.round(720 * scale) }}>
      <div className="deck-frame-inner" style={{ transform: `scale(${scale})` }}>
        <article className={`dk-slide ${slide.kind}`} dangerouslySetInnerHTML={{ __html: slide.html }} />
      </div>
    </div>
  );
});

export function DeckPage() {
  const [activeIdx, setActiveIdx] = useState(0);
  const [presentIdx, setPresentIdx] = useState<number | null>(null);
  const [presentScale, setPresentScale] = useState(0.85);
  const touchStartX = useRef<number | null>(null);

  // Seamless alabaster studio backdrop matching homepage (zero dark flash)
  useEffect(() => {
    document.documentElement.classList.add("is-deck-page");
    const prevTitle = document.title;
    document.title = "TaoTell — 10-Slide Pitch Deck";
    return () => {
      document.documentElement.classList.remove("is-deck-page");
      document.title = prevTitle;
    };
  }, []);

  // Track active slide smoothly via IntersectionObserver while scrolling the monograph
  useEffect(() => {
    const nodes = DECK_SLIDES.map((s) => document.getElementById(s.id)).filter(Boolean) as HTMLElement[];
    if (!nodes.length || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio);
        if (visible[0]) {
          const idx = DECK_SLIDES.findIndex((s) => s.id === visible[0].target.id);
          if (idx >= 0) setActiveIdx(idx);
        }
      },
      { rootMargin: "-18% 0px -45% 0px", threshold: [0.15, 0.4, 0.7] },
    );
    nodes.forEach((n) => observer.observe(n));
    return () => observer.disconnect();
  }, []);

  // Fullscreen presenter scaling + keyboard controls
  const computePresentScale = useCallback(() => {
    const sx = (window.innerWidth - 48) / 1280;
    const sy = (window.innerHeight - 104) / 720;
    setPresentScale(Math.max(0.24, Math.min(sx, sy, 1.35)));
  }, []);

  useEffect(() => {
    if (presentIdx === null) return;
    computePresentScale();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPresentIdx(null);
      else if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") {
        e.preventDefault();
        setPresentIdx((i) => (i === null ? null : (i + 1) % DECK_SLIDES.length));
      } else if (e.key === "ArrowLeft" || e.key === "PageUp") {
        e.preventDefault();
        setPresentIdx((i) => (i === null ? null : (i + DECK_SLIDES.length - 1) % DECK_SLIDES.length));
      } else if (e.key >= "1" && e.key <= "9") {
        setPresentIdx(parseInt(e.key, 10) - 1);
      } else if (e.key === "0") {
        setPresentIdx(9);
      }
    };
    window.addEventListener("resize", computePresentScale);
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("resize", computePresentScale);
      window.removeEventListener("keydown", onKey);
    };
  }, [presentIdx, computePresentScale]);

  const jumpTo = (idx: number) => {
    setActiveIdx(idx);
    const el = document.getElementById(DECK_SLIDES[idx].id);
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const activePresent = presentIdx !== null ? DECK_SLIDES[presentIdx] : null;

  return (
    <div className="deck-page">
      {/* Unified Sticky Studio Top Bar */}
      <header className="deck-nav">
        <div className="deck-nav-in">
          <div className="deck-nav-left">
            <Link className="deck-brand" to="/">
              <img src="/logo-ink.png" alt="TaoTell" />
              <span>taotell</span>
            </Link>
            <nav className="deck-links" aria-label="Deck navigation">
              <Link to="/">Home</Link>
              <Link to="/app/forecasts">Forecasts</Link>
              <Link to="/evidence">Evidence</Link>
              <Link to="/deck" className="is-on">
                Deck
              </Link>
              <Link to="/docs">Docs</Link>
            </nav>
          </div>

          <div className="deck-nav-right">
            <button type="button" className="deck-btn hide-m" onClick={() => setPresentIdx(activeIdx)}>
              ▶ Present
            </button>
            <a className="deck-btn primary" href="/TaoTell-Pitch-Deck.pdf" download="TaoTell-Pitch-Deck.pdf">
              ↓ Download PDF
            </a>
          </div>
        </div>
      </header>

      {/* Compact Editorial Intro Header */}
      <div className="deck-head">
        <div>
          <div className="deck-head-eyebrow">BITTENSOR GLOBAL HACKATHON · TRACK 1 · NETUID 674</div>
          <h1>
            TaoTell <em>Pitch Deck</em>
          </h1>
          <p>10-slide interactive monograph — scroll continuously, launch fullscreen presentation, or download the matching vector PDF.</p>
        </div>
        <div className="deck-meta-pill">
          <span className="deck-meta-dot" />
          <span>53 Live Rounds · 19,740 Resolved Qs · 446/446 Parity</span>
        </div>
      </div>

      {/* Mobile Horizontal Chapter Pill Strip */}
      <div className="deck-mob-toc" aria-label="Slide chapters">
        {DECK_SLIDES.map((s, idx) => (
          <button
            key={s.id}
            type="button"
            className={`deck-mob-pill${idx === activeIdx ? " is-active" : ""}`}
            onClick={() => jumpTo(idx)}
          >
            {s.num} · {s.title}
          </button>
        ))}
      </div>

      {/* Main 2-Column Monograph Layout */}
      <main className="deck-shell">
        <aside className="deck-rail" aria-label="Deck chapters">
          <div className="deck-rail-label">10 Slides · Contents</div>
          {DECK_SLIDES.map((s, idx) => (
            <button
              key={s.id}
              type="button"
              className={`deck-toc-item${idx === activeIdx ? " is-active" : ""}`}
              onClick={() => jumpTo(idx)}
            >
              <span className="deck-toc-num">{s.num}</span>
              <span className="deck-toc-txt">
                <strong>{s.title}</strong>
                <span>{s.subtitle}</span>
              </span>
            </button>
          ))}
          <div className="deck-rail-foot">
            Same source renders both this live page and <strong>TaoTell-Pitch-Deck.pdf</strong> (16:9 vector).
          </div>
        </aside>

        <div className="deck-stream">
          {DECK_SLIDES.map((s, idx) => (
            <section key={s.id} id={s.id} className="deck-card-wrap">
              <div className="deck-card-meta">
                <span className="deck-card-title">
                  <span>{s.num} / 10</span>
                  <b>{s.title}</b>
                  <span>· {s.subtitle}</span>
                </span>
                <button type="button" className="deck-present-chip" onClick={() => setPresentIdx(idx)}>
                  ▶ Present slide {s.num}
                </button>
              </div>
              <ScaledSlide slide={s} />
            </section>
          ))}

          {/* End-of-Deck Action Strip */}
          <div className="deck-end-bar">
            <div>
              <h3>Verify every claim live in your browser</h3>
              <p>Explore the 5-stage live Evidence Room, scrub real-time dTAO probabilities, or download the offline PDF.</p>
            </div>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <Link className="deck-btn" to="/evidence">
                Open Evidence Room →
              </Link>
              <Link className="deck-btn" to="/app/forecasts">
                Launch Platform →
              </Link>
              <a className="deck-btn primary" href="/TaoTell-Pitch-Deck.pdf" download="TaoTell-Pitch-Deck.pdf">
                ↓ Download PDF
              </a>
            </div>
          </div>
        </div>
      </main>

      {/* Fullscreen Presenter Modal */}
      {activePresent && presentIdx !== null && (
        <div
          className="deck-present-modal"
          role="dialog"
          aria-modal="true"
          aria-label="Fullscreen Pitch Deck Presenter"
          onTouchStart={(e) => {
            touchStartX.current = e.touches[0]?.clientX ?? null;
          }}
          onTouchEnd={(e) => {
            if (touchStartX.current === null) return;
            const dx = (e.changedTouches[0]?.clientX ?? touchStartX.current) - touchStartX.current;
            if (Math.abs(dx) > 48) {
              setPresentIdx((i) => (i === null ? null : dx < 0 ? (i + 1) % DECK_SLIDES.length : (i + DECK_SLIDES.length - 1) % DECK_SLIDES.length));
            }
            touchStartX.current = null;
          }}
        >
          <div
            className="deck-present-stage"
            style={{ width: Math.round(1280 * presentScale), height: Math.round(720 * presentScale) }}
          >
            <div className="deck-frame-inner" style={{ transform: `scale(${presentScale})` }}>
              <article className={`dk-slide ${activePresent.kind}`} dangerouslySetInnerHTML={{ __html: activePresent.html }} />
            </div>
          </div>

          <div className="deck-present-hud">
            <button type="button" onClick={() => setPresentIdx(null)}>
              ✕ Exit (Esc)
            </button>
            <button type="button" onClick={() => setPresentIdx((presentIdx + DECK_SLIDES.length - 1) % DECK_SLIDES.length)}>
              ←
            </button>
            <span style={{ minWidth: 58, textAlign: "center" }}>
              {String(presentIdx + 1).padStart(2, "0")} / {DECK_SLIDES.length}
            </span>
            <button type="button" onClick={() => setPresentIdx((presentIdx + 1) % DECK_SLIDES.length)}>
              →
            </button>
            <a className="dl" href="/TaoTell-Pitch-Deck.pdf" download="TaoTell-Pitch-Deck.pdf">
              ↓ PDF
            </a>
          </div>
        </div>
      )}
    </div>
  );
}
