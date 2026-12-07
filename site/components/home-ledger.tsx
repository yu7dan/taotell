"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import styles from "./home-ledger.module.css";

/** One line of the frozen record (Question, Source, Threshold, Window). */
export type LedgerField = { label: string; value: string };

export type LedgerProps = {
  record: {
    number: string;
    wave: string;
    title: string;
    statusLabel: string;
    href: string;
    closes: string;
    fields: LedgerField[];
    /** sha-256 of the record payload shown on screen, 64 hex characters */
    hash: string;
    /** how many forecasts the store holds for this question today */
    forecasts: string;
  };
  stats: { questions: string; settled: string; netuid: string };
  /** the pre-open sentence, the same event the rest of the site names */
  next: string;
  /** build stamp, printed in the closing frame (the site shows it on every page) */
  buildStamp: string;
  repoUrl: string;
};

const SCENES = 6;
const SCENE_IDS = ["s-hero", "s-claim", "s-commit", "s-reveal", "s-score", "s-end"];
const N_DOTS = 130;
/* the animation resolves at 76% of the sticky travel, leaving a beat where the
   finished frame is held before the stage scrolls away */
const FILL = 0.76;
const HASH_HEX = 64;

const clamp01 = (v: number) => (v < 0 ? 0 : v > 1 ? 1 : v);
const inv = (p: number, a: number, b: number) => clamp01((p - a) / (b - a));
const quant = (v: number, n: number) => Math.round(v * n) / n;
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const easeOutCubic = (v: number) => 1 - Math.pow(1 - v, 3);
const easeInOutCubic = (v: number) =>
  v < 0.5 ? 4 * v * v * v : 1 - Math.pow(-2 * v + 2, 3) / 2;
const px = (v: number) => v.toFixed(2) + "px";
const tr = (v: number) => v.toFixed(3).replace(/0+$/, "").replace(/\.$/, "") || "0";

/** One scroll-scrubbed page: six scenes, each a pure function of its progress.
 *
 * The prototype's script is kept as one effect with refs, because every value
 * it writes is a transform or an opacity derived from scroll position. Nothing
 * here fetches, and nothing runs outside this route.
 */
export function HomeLedger({ record, stats, next, buildStamp, repoUrl }: LedgerProps) {
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // the wrapper only exists after mount; the guard keeps a stray cleanup safe
    if (!rootRef.current) return;
    const root = rootRef.current as HTMLDivElement;

    const $ = (selector: string) => root.querySelector(selector) as HTMLElement;
    const $$ = (selector: string) =>
      Array.from(root.querySelectorAll(selector)) as HTMLElement[];

    const scenes = $$("[data-scene]");
    const M = scenes.map(() => ({ top: 0, h: 0, range: 1 }));

    const recCard = $("[data-ref='recCard']");
    const recFields = Array.from(recCard.querySelectorAll("[data-field]")).map((node) => ({
      el: node as HTMLElement,
      tick: node.querySelector("[data-tick-mark]") as HTMLElement,
    }));

    const el = {
      heroCopy: $("[data-ref='heroCopy']"),
      heroCard: $("[data-ref='heroCard']"),
      claimNote: $("[data-ref='claimNote']"),
      strikes: $$("[data-strike]"),
      pillDraft: $("[data-ref='pillDraft']"),
      pillReady: $("[data-ref='pillReady']"),
      recFoot: $("[data-ref='recFoot']"),
      hashOut: $("[data-ref='hashOut']"),
      hashCaret: $("[data-ref='hashCaret']"),
      stampCommitted: $("[data-ref='stampCommitted']"),
      commitTicks: $$("[data-commit-tick]"),
      flipInner: $("[data-ref='flipInner']"),
      pctNum: $("[data-ref='pctNum']"),
      brierHint: $("[data-ref='brierHint']"),
      stampRevealed: $("[data-ref='stampRevealed']"),
      brierNum: $("[data-ref='brierNum']"),
      scoreCaption: $("[data-ref='scoreCaption']"),
      canvas: $("[data-ref='dotfield']") as HTMLCanvasElement,
      railItems: $$("[data-rail]"),
      railFill: $("[data-ref='railFill']"),
      count: $("[data-ref='count']"),
      btnReplay: $("[data-ref='btnReplay']"),
      btnMotion: $("[data-ref='btnMotion']"),
      btnSound: $("[data-ref='btnSound']"),
      btnPrev: $("[data-ref='btnPrev']"),
      btnNext: $("[data-ref='btnNext']"),
    };

    const recEdges = [
      { el: $("[data-edge='t']"), axis: "x" as const, a: 0.08, b: 0.19 },
      { el: $("[data-edge='b']"), axis: "x" as const, a: 0.56, b: 0.66 },
      { el: $("[data-edge='l']"), axis: "y" as const, a: 0.08, b: 0.2 },
      { el: $("[data-edge='r']"), axis: "y" as const, a: 0.11, b: 0.23 },
    ];

    const gridLines = $$("[data-grid]").map((node) => {
      const axis = node.dataset.grid === "x" ? ("x" as const) : ("y" as const);
      const i = Number(node.dataset.i ?? "1");
      const t0 = axis === "y" ? 0.02 + (i - 1) * 0.026 : 0.05 + (i - 1) * 0.04;
      return { el: node, axis, t0 };
    });

    /* ── dot field (one small canvas) ─────────────────────────── */
    const canvas = el.canvas;
    const ctx = canvas ? canvas.getContext("2d") : null;
    let cvW = 0;
    let cvH = 0;
    let dpr = 1;

    let seed = 0x5eed1234;
    function rnd() {
      seed = (seed + 0x6d2b79f5) >>> 0;
      let t = seed;
      t = Math.imul(t ^ (t >>> 15), 1 | t);
      t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    const gauss = () => (rnd() + rnd() + rnd() + rnd() - 2) * 0.5;

    const dots: { sx: number; sy: number; tx: number; ty: number; t0: number; dur: number }[] = [];
    for (let i = 0; i < N_DOTS; i++) {
      const fx = 0.02 + rnd() * 0.96;
      dots.push({
        sx: rnd(),
        sy: rnd(),
        tx: fx,
        ty: clamp01(fx + gauss() * 0.17),
        t0: 0.1 + rnd() * 0.5,
        dur: 0.14 + rnd() * 0.16,
      });
    }

    function sizeCanvas() {
      if (!canvas) return;
      const r = canvas.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      cvW = Math.round(r.width);
      cvH = Math.round(r.height);
      dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(cvW * dpr);
      canvas.height = Math.round(cvH * dpr);
    }

    function drawDots(p: number) {
      if (!ctx || !cvW || !cvH) return;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, cvW, cvH);

      const padX = 6;
      const padY = 8;
      const iw = cvW - padX * 2;
      const ih = cvH - padY * 2;

      /* perfect-calibration diagonal */
      ctx.save();
      ctx.strokeStyle = "rgba(17,17,17,0.30)";
      ctx.lineWidth = 1;
      ctx.setLineDash([2, 3]);
      ctx.globalAlpha = clamp01(p * 1.6);
      ctx.beginPath();
      ctx.moveTo(padX, cvH - padY);
      ctx.lineTo(cvW - padX, padY);
      ctx.stroke();
      ctx.restore();

      for (const d of dots) {
        const s = easeOutCubic(quant(inv(p, d.t0, d.t0 + d.dur), 10));
        const x = padX + lerp(d.sx, d.tx, s) * iw;
        const y = cvH - padY - lerp(d.sy, d.ty, s) * ih;
        ctx.fillStyle = s >= 0.9 ? "rgba(11,110,79,0.88)" : "rgba(17,17,17,0.20)";
        ctx.fillRect(x - 1.4, y - 1.4, 2.8, 2.8);
      }
    }

    /* ── sound: off by default, created only after the toggle ── */
    const sound = { on: false, ctx: null as AudioContext | null };
    const blip = (kind: "stamp" | "key") => {
      if (!sound.on || !sound.ctx) return;
      const ac = sound.ctx;
      const t = ac.currentTime;
      const osc = ac.createOscillator();
      const gain = ac.createGain();
      osc.type = kind === "stamp" ? "triangle" : "square";
      osc.frequency.setValueAtTime(kind === "stamp" ? 196 : 880, t);
      osc.frequency.exponentialRampToValueAtTime(kind === "stamp" ? 98 : 660, t + 0.09);
      const peak = kind === "stamp" ? 0.05 : 0.018;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(peak, t + 0.006);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + (kind === "stamp" ? 0.18 : 0.05));
      osc.connect(gain);
      gain.connect(ac.destination);
      osc.start(t);
      osc.stop(t + 0.22);
    };

    /* ── motion state ─────────────────────────────────────────── */
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    let reduced = mq.matches;
    let override: boolean | null = null;
    let vh = 800;

    const T = { sy: 0, intro: reduced ? 1 : 0, active: -1 };
    let lastHashLen = -1;
    let lastPct = -1;
    let lastBrier = "";
    let stampOn = false;

    function measure() {
      vh = window.innerHeight;
      const sy = window.scrollY || 0;
      for (let i = 0; i < SCENES; i++) {
        const r = scenes[i].getBoundingClientRect();
        M[i].top = r.top + sy;
        M[i].h = r.height;
        M[i].range = Math.max(1, r.height - vh);
      }
      sizeCanvas();
      T.sy = sy;
      T.active = -1;
    }

    function currentIndex() {
      const y = window.scrollY || 0;
      let a = 0;
      for (let i = 0; i < SCENES; i++) if (y >= M[i].top - 4) a = i;
      return a;
    }

    function render(y: number, sy: number, intro: number) {
      /* normalized progress per scene */
      const P = new Array<number>(SCENES);
      for (let i = 0; i < SCENES; i++) {
        P[i] = reduced ? 1 : clamp01((sy - M[i].top) / (M[i].range * FILL));
      }

      /* ── 01 hero ─────────────────────────────────────────── */
      const heroOut = clamp01(y / (vh * 0.85));
      const in1 = easeOutCubic(clamp01(intro));
      const in2 = easeOutCubic(clamp01((intro - 0.16) / 0.84));

      el.heroCopy.style.opacity = tr(in1 * (1 - heroOut * 0.95));
      el.heroCopy.style.transform =
        "translate3d(0," + px((1 - in1) * 16 - heroOut * 28) + ",0)";
      el.heroCard.style.opacity = tr(in2 * (1 - heroOut * 0.9));
      el.heroCard.style.transform =
        "translate3d(0," + px((1 - in2) * 22 - heroOut * 14) + ",0)";

      /* ── 02 claim → record ───────────────────────────────── */
      const p2 = P[1];

      for (const g of gridLines) {
        const v = quant(inv(p2, g.t0, g.t0 + 0.18), 10);
        g.el.style.transform =
          g.axis === "x" ? "scaleX(" + v + ")" : "scaleY(" + v + ")";
      }

      el.strikes[0].style.transform = "scaleX(" + quant(inv(p2, 0.07, 0.2), 14) + ")";
      el.strikes[1].style.transform = "scaleX(" + quant(inv(p2, 0.14, 0.27), 14) + ")";

      const nn = quant(inv(p2, 0.32, 0.42), 4);
      el.claimNote.style.opacity = tr(nn);
      el.claimNote.style.transform = "translate3d(0," + px((1 - nn) * 8) + ",0)";

      for (const e of recEdges) {
        const v = quant(inv(p2, e.a, e.b), 12);
        e.el.style.transform = e.axis === "x" ? "scaleX(" + v + ")" : "scaleY(" + v + ")";
      }

      for (let i = 0; i < recFields.length; i++) {
        const f = recFields[i];
        const t0 = 0.26 + i * 0.1;
        const e = quant(inv(p2, t0, t0 + 0.09), 5);
        f.el.style.opacity = tr(e);
        f.el.style.transform = "translate3d(0," + px((1 - e) * 9) + ",0)";
        f.tick.style.transform = "scale(" + (e >= 0.8 ? 1 : 0) + ")";
      }

      const fv = quant(inv(p2, 0.62, 0.72), 4);
      el.recFoot.style.opacity = tr(fv);

      const ready = p2 >= 0.7;
      el.pillDraft.style.opacity = ready ? "0" : "1";
      el.pillReady.style.opacity = ready ? "1" : "0";

      /* ── 03 commit ───────────────────────────────────────── */
      const p3 = P[2];

      const hp = reduced ? 1 : inv(p3, 0.18, 0.74);
      const nChars = Math.floor(hp * HASH_HEX);
      if (nChars !== lastHashLen) {
        if (nChars === HASH_HEX && lastHashLen >= 0 && lastHashLen < HASH_HEX) blip("key");
        el.hashOut.textContent = record.hash.slice(0, nChars);
        lastHashLen = nChars;
      }
      el.hashCaret.style.opacity = nChars >= HASH_HEX ? "0" : "1";

      const sc = quant(inv(p3, 0.82, 0.9), 6);
      el.stampCommitted.style.opacity = sc > 0 ? "1" : "0";
      el.stampCommitted.style.transform =
        "rotate(" +
        (-17 + 10 * sc).toFixed(1) +
        "deg) scale(" +
        (1.42 - 0.42 * sc).toFixed(3) +
        ")";
      if (sc > 0 && !stampOn) blip("stamp");
      stampOn = sc > 0;

      for (let i = 0; i < el.commitTicks.length; i++) {
        const e = quant(inv(p3, 0.06 + i * 0.05, 0.14 + i * 0.05), 3);
        el.commitTicks[i].style.opacity = tr(e);
        el.commitTicks[i].style.transform = "translate3d(" + px((1 - e) * -10) + ",0,0)";
      }

      /* ── 04 reveal ───────────────────────────────────────── */
      const p4 = P[3];
      const flip = easeInOutCubic(inv(p4, 0.08, 0.44));
      el.flipInner.style.transform = "rotateY(" + (flip * 180).toFixed(2) + "deg)";

      const pct = Math.round(72 * easeOutCubic(inv(p4, 0.26, 0.46)));
      if (pct !== lastPct) {
        el.pctNum.textContent = String(pct);
        lastPct = pct;
      }

      el.brierHint.style.opacity = tr(quant(inv(p4, 0.44, 0.54), 3));

      const sr = quant(inv(p4, 0.64, 0.73), 6);
      el.stampRevealed.style.opacity = sr > 0 ? "1" : "0";
      el.stampRevealed.style.transform =
        "rotate(" +
        (-16 + 9 * sr).toFixed(1) +
        "deg) scale(" +
        (1.44 - 0.44 * sr).toFixed(3) +
        ")";

      /* ── 05 score ────────────────────────────────────────── */
      const p5 = P[4];
      const q = quant(easeOutCubic(inv(p5, 0.04, 0.6)), 68);
      const brier = (0.0676 * q).toFixed(4);
      if (brier !== lastBrier) {
        el.brierNum.textContent = brier;
        lastBrier = brier;
      }
      el.scoreCaption.style.opacity = tr(quant(inv(p5, 0.3, 0.52), 4));

      const sm = M[4];
      const scoreVisible = y + vh > sm.top + 1 && y < sm.top + sm.h - 1;
      if (scoreVisible) drawDots(inv(p5, 0.04, 0.88));

      /* ── chrome ──────────────────────────────────────────── */
      let active = 0;
      for (let i = 0; i < SCENES; i++) if (y >= M[i].top - 4) active = i;

      if (active !== T.active) {
        T.active = active;
        for (let i = 0; i < el.railItems.length; i++) {
          const it = el.railItems[i];
          it.classList.toggle(styles.isActive, i === active);
          it.classList.toggle(styles.isPast, i < active);
          if (i === active) it.setAttribute("aria-current", "step");
          else it.removeAttribute("aria-current");
        }
        el.count.textContent =
          String(active + 1).padStart(2, "0") +
          "/" +
          String(SCENES).padStart(2, "0");
      }

      const span = Math.max(1, M[SCENES - 1].top - M[0].top);
      const gp = clamp01((y - M[0].top) / span);
      el.railFill.style.transform = "scaleY(" + gp.toFixed(4) + ")";
      el.railFill.style.opacity = gp > 0.004 ? "1" : "0";
    }

    /* ── loop ─────────────────────────────────────────────────── */
    let raf = 0;
    let last = 0;

    function frame(now: number) {
      raf = window.requestAnimationFrame(frame);

      const t = now || 0;
      const dt = last ? Math.min(48, t - last) : 16;
      last = t;

      const y = window.scrollY || 0;

      if (reduced) {
        T.sy = y;
      } else {
        const d = y - T.sy;
        if (Math.abs(d) < 0.35) T.sy = y;
        else T.sy += d * (1 - Math.exp(-dt / 62)); // gentle, Lenis-like
      }

      if (T.intro < 1) T.intro = reduced ? 1 : Math.min(1, T.intro + dt / 540);

      render(y, T.sy, T.intro);
    }

    /* ── control actions ──────────────────────────────────────── */
    let jumpIdx: number | null = null;
    let jumpTimer = 0;

    function scrollToY(top: number, smooth: boolean) {
      const html = document.documentElement;
      const previous = html.style.scrollBehavior;
      if (!smooth) html.style.scrollBehavior = "auto";
      window.scrollTo({ top, behavior: smooth ? "smooth" : "auto" });
      html.style.scrollBehavior = previous;
    }

    function jump(i: number) {
      i = Math.max(0, Math.min(SCENES - 1, i));
      const top = Math.round(M[i].top);
      scrollToY(top, !reduced);
      if (reduced) T.sy = top;
      jumpIdx = i;
      window.clearTimeout(jumpTimer);
      jumpTimer = window.setTimeout(() => {
        jumpIdx = null;
      }, 900);
    }

    function stepScene(dir: number) {
      const base = jumpIdx !== null ? jumpIdx : currentIndex();
      jump(base + dir);
    }

    function replay() {
      scrollToY(0, !reduced);
      if (reduced) T.sy = 0;
      T.intro = 0;
      jumpIdx = 0;
      window.clearTimeout(jumpTimer);
      jumpTimer = window.setTimeout(() => {
        jumpIdx = null;
      }, 900);
    }

    function setReduced(v: boolean, fromUser: boolean) {
      if (fromUser) override = v;
      const keep = currentIndex();

      reduced = v;
      root.setAttribute("data-reduced", v ? "true" : "false");
      el.btnMotion.setAttribute("aria-pressed", v ? "true" : "false");
      el.btnMotion.title = v ? "Reduced motion is on" : "Reduced motion is off";

      measure();
      lastHashLen = -1;
      lastPct = -1;
      lastBrier = "";
      stampOn = false;

      /* scene heights changed: land cleanly on the same scene */
      const top = Math.round(M[keep].top);
      scrollToY(top, false);
      T.sy = top;
      T.intro = v ? 1 : 0;
      T.active = -1;
    }

    function toggleSound() {
      sound.on = !sound.on;
      el.btnSound.setAttribute("aria-pressed", sound.on ? "true" : "false");
      el.btnSound.title = sound.on ? "Sound is on" : "Sound is off";
      if (sound.on) {
        if (!sound.ctx) {
          const Ctor =
            window.AudioContext ??
            (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
          if (Ctor) sound.ctx = new Ctor();
        }
        void sound.ctx?.resume();
        blip("key");
      } else {
        void sound.ctx?.suspend();
      }
    }

    /* ── wiring ───────────────────────────────────────────────── */
    const onReplay = () => replay();
    const onPrev = () => stepScene(-1);
    const onNext = () => stepScene(1);
    const onMotion = () => setReduced(!reduced, true);
    const onSound = () => toggleSound();

    const railHandlers = el.railItems.map((item, i) => {
      const handler = (ev: Event) => {
        ev.preventDefault();
        jump(i);
      };
      item.addEventListener("click", handler);
      return handler;
    });

    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key;
      if (k === "ArrowRight") {
        e.preventDefault();
        stepScene(1);
      } else if (k === "ArrowLeft") {
        e.preventDefault();
        stepScene(-1);
      } else if (k === "r" || k === "R") {
        e.preventDefault();
        replay();
      } else if (k === "m" || k === "M") {
        e.preventDefault();
        setReduced(!reduced, true);
      }
    };

    el.btnReplay.addEventListener("click", onReplay);
    el.btnPrev.addEventListener("click", onPrev);
    el.btnNext.addEventListener("click", onNext);
    el.btnMotion.addEventListener("click", onMotion);
    el.btnSound.addEventListener("click", onSound);
    document.addEventListener("keydown", onKey);

    const onMq = () => {
      if (override === null) setReduced(mq.matches, false);
    };
    mq.addEventListener("change", onMq);

    let rzTimer = 0;
    const onResize = () => {
      window.clearTimeout(rzTimer);
      rzTimer = window.setTimeout(measure, 90);
    };
    window.addEventListener("resize", onResize, { passive: true });
    window.addEventListener("orientationchange", onResize, { passive: true });

    const ro =
      canvas && "ResizeObserver" in window ? new ResizeObserver(() => sizeCanvas()) : null;
    ro?.observe(canvas);

    // The scene height (and so every scroll range) depends on the stylesheet and
    // on the viewport. Re-measure whenever the ledger's own box changes: a
    // stylesheet that lands after hydration, a font swap, a mobile URL bar.
    const rootRo =
      "ResizeObserver" in window ? new ResizeObserver(() => onResize()) : null;
    rootRo?.observe(root);
    const onLoad = () => measure();
    window.addEventListener("load", onLoad);

    /* ── boot ─────────────────────────────────────────────────── */
    root.setAttribute("data-reduced", reduced ? "true" : "false");
    el.btnMotion.setAttribute("aria-pressed", reduced ? "true" : "false");
    el.btnSound.setAttribute("aria-pressed", "false");
    T.intro = reduced ? 1 : 0;

    measure();
    render(window.scrollY || 0, T.sy, T.intro);
    raf = window.requestAnimationFrame(frame);

    return () => {
      window.cancelAnimationFrame(raf);
      window.clearTimeout(jumpTimer);
      window.clearTimeout(rzTimer);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onResize);
      window.removeEventListener("orientationchange", onResize);
      mq.removeEventListener("change", onMq);
      el.btnReplay.removeEventListener("click", onReplay);
      el.btnPrev.removeEventListener("click", onPrev);
      el.btnNext.removeEventListener("click", onNext);
      el.btnMotion.removeEventListener("click", onMotion);
      el.btnSound.removeEventListener("click", onSound);
      el.railItems.forEach((item, i) => item.removeEventListener("click", railHandlers[i]));
      ro?.disconnect();
      rootRo?.disconnect();
      window.removeEventListener("load", onLoad);
      if (sound.ctx) void sound.ctx.close();
      sound.ctx = null;
    };
  }, [record.hash]);

  const labels = record.fields.map((field) => field.label);
  const [, sourceValue, thresholdValue, windowValue] = record.fields.map(
    (field) => field.value,
  );

  return (
    <div className={styles.ledger} ref={rootRef} data-ledger data-reduced="false">
      {/* ── top bar: brand, the testnet and pre-open line, three quiet routes */}
      <div className={styles.topbar}>
        <div className={styles.topMeta}>
          <span className={styles.brand}>TaoTell</span>
          <span className={styles.dash} aria-hidden="true">
            —
          </span>
          <span className={styles.note}>testnet · NetUID {stats.netuid}</span>
        </div>
        <div className={styles.topRight}>
          <span className={styles.preopen}>{next}</span>
          <nav className={styles.topLinks} aria-label="Site">
            <Link href="/board">Board</Link>
            <Link href="/docs">Docs</Link>
            <a href={repoUrl} rel="noreferrer">
              GitHub
            </a>
          </nav>
        </div>
      </div>

      {/* ── left progress rail */}
      <nav className={styles.rail} aria-label="Scenes">
        <div className={styles.railTrack} aria-hidden="true">
          <div className={styles.railFill} data-ref="railFill" />
        </div>
        <ul className={styles.railList}>
          {["Start", "Record", "Commit", "Reveal", "Score", "Board"].map((label, i) => (
            <li key={label}>
              <a
                className={`${styles.railItem}${i === 0 ? ` ${styles.isActive}` : ""}`}
                href={`#${SCENE_IDS[i]}`}
                data-rail
                aria-current={i === 0 ? "step" : undefined}
              >
                <span className={styles.dot}>
                  <i className={styles.dotI} aria-hidden="true" />
                </span>
                <span className={styles.num}>{String(i + 1).padStart(2, "0")}</span>
                <span className={styles.lbl}>{label}</span>
              </a>
            </li>
          ))}
        </ul>
      </nav>

      {/* ── bottom-right controls */}
      <div className={styles.controls} role="group" aria-label="Reading controls">
        <button className={styles.ctl} type="button" data-ref="btnReplay">
          Replay
        </button>
        <button className={styles.ctl} type="button" data-ref="btnSound" aria-pressed="false">
          <span className={styles.led} aria-hidden="true" />
          Sound
        </button>
        <button
          className={styles.ctl}
          type="button"
          data-ref="btnMotion"
          aria-pressed="false"
          aria-label="Reduced motion"
          title="Reduced motion is off"
        >
          <span className={styles.led} aria-hidden="true" />
          <span className={styles.ctlWide}>Reduced motion</span>
          <span className={styles.ctlNarrow}>Motion</span>
        </button>
        <span className={styles.count} data-ref="count" aria-hidden="true">
          01/06
        </span>
        <button
          className={`${styles.ctl} ${styles.ctlArrow}`}
          type="button"
          data-ref="btnPrev"
          aria-label="Previous scene"
        >
          ←
        </button>
        <button
          className={`${styles.ctl} ${styles.ctlArrow}`}
          type="button"
          data-ref="btnNext"
          aria-label="Next scene"
        >
          →
        </button>
      </div>

      <div className={styles.scenes}>
        {/* ── 01 hero */}
        <section
          className={`${styles.scene} ${styles.sceneHero}`}
          id="s-hero"
          data-scene
          aria-label="Introduction"
        >
          <div className={styles.stage}>
            <div className={`${styles.col} ${styles.hero}`}>
              <div className={styles.heroCopy} data-ref="heroCopy">
                <p className={styles.kicker}>
                  <span className={styles.sq} aria-hidden="true" />
                  Prediction ledger
                </p>
                <h1 className={styles.heroTitle}>
                  Every forecast,
                  <br />
                  on the record.
                </h1>
                <p className={styles.heroSub}>
                  TaoTell is a ledger for predictions: every claim is hashed before the fact and
                  scored after it.
                </p>

                <div className={styles.stats}>
                  <div className={styles.stat}>
                    <span className={styles.statNum}>{stats.questions}</span>
                    <span className={styles.statLbl}>questions</span>
                  </div>
                  <div className={styles.stat}>
                    <span className={styles.statNum}>{stats.settled}</span>
                    <span className={styles.statLbl}>settled</span>
                  </div>
                  <div className={styles.stat}>
                    <span className={styles.statNum}>{stats.netuid}</span>
                    <span className={styles.statLbl}>testnet NetUID</span>
                  </div>
                </div>

                <p className={styles.preopenHero}>{next}</p>

                <p className={styles.scrollhint} aria-hidden="true">
                  scroll ↓
                </p>
              </div>

              <article
                className={`${styles.card} ${styles.cardHero}`}
                data-ref="heroCard"
                aria-label={`Scheduled question ${record.number}`}
              >
                <div className={styles.cardTop}>
                  <span className={`${styles.pill} ${styles.pillLive}`}>
                    <span className={styles.pdot} aria-hidden="true" />
                    {record.statusLabel}
                  </span>
                  <span className={styles.monoId}>
                    No. {record.number} · {record.wave}
                  </span>
                </div>
                <h2 className={styles.q}>{record.title}</h2>
                <dl className={styles.kv}>
                  <div>
                    <dt>{labels[1]}</dt>
                    <dd>{sourceValue}</dd>
                  </div>
                  <div>
                    <dt>{labels[2]}</dt>
                    <dd>{thresholdValue}</dd>
                  </div>
                  <div>
                    <dt>{labels[3]}</dt>
                    <dd>{windowValue}</dd>
                  </div>
                </dl>
                <div className={styles.cardFoot}>
                  <span className={styles.hashMini}>closes {record.closes}</span>
                  <span className={styles.footNote}>
                    {record.forecasts} forecast{record.forecasts === "1" ? "" : "s"}
                  </span>
                </div>
                <Link href={record.href} className={styles.cardLink}>
                  Read the question record →
                </Link>
              </article>
            </div>
          </div>
        </section>

        {/* ── 02 a claim is not a record */}
        <section
          className={`${styles.scene} ${styles.sceneClaim}`}
          id="s-claim"
          data-scene
          aria-label="A claim is not a record"
        >
          <div className={styles.stage}>
            <div className={styles.grid} aria-hidden="true">
              {Array.from({ length: 7 }, (_, i) => (
                <i
                  key={`v${i}`}
                  className={`${styles.gline} ${styles.glineV}`}
                  data-grid="y"
                  data-i={i + 1}
                  style={{ left: `${(((i + 1) / 8) * 100).toFixed(3)}%` }}
                />
              ))}
              {Array.from({ length: 4 }, (_, i) => (
                <i
                  key={`h${i}`}
                  className={`${styles.gline} ${styles.glineH}`}
                  data-grid="x"
                  data-i={i + 1}
                  style={{ top: `${(((i + 1) / 5) * 100).toFixed(3)}%` }}
                />
              ))}
            </div>
            <div className={`${styles.col} ${styles.stageInner}`}>
              <header className={styles.sceneHead}>
                <span className={styles.sceneIdx}>02</span>
                <h2 className={styles.sceneTitle}>A claim is not a record</h2>
              </header>

              <div className={`${styles.split} ${styles.splitClaim}`}>
                <div className={styles.claimCol}>
                  <p className={styles.micro}>the claim</p>
                  <p className={styles.claim}>
                    <span className={styles.cl}>
                      <span className={styles.clt}>
                        “btc&apos;ll be above 45k on christmas eve,
                      </span>
                      <i className={styles.strike} aria-hidden="true" data-strike />
                    </span>
                    <span className={styles.cl}>
                      <span className={styles.clt}>easy — calling it now, trust me”</span>
                      <i className={styles.strike} aria-hidden="true" data-strike />
                    </span>
                  </p>
                  <p className={styles.claimNote} data-ref="claimNote">
                    No source, no threshold, no window. Nothing to check against later.
                  </p>
                </div>

                <div className={styles.recordCol}>
                  <p className={styles.micro}>the record</p>
                  <article
                    className={`${styles.card} ${styles.recCard}`}
                    data-ref="recCard"
                  >
                    <span className={`${styles.edge} ${styles.edgeT}`} aria-hidden="true" data-edge="t" />
                    <span className={`${styles.edge} ${styles.edgeB}`} aria-hidden="true" data-edge="b" />
                    <span className={`${styles.edge} ${styles.edgeL}`} aria-hidden="true" data-edge="l" />
                    <span className={`${styles.edge} ${styles.edgeR}`} aria-hidden="true" data-edge="r" />

                    <div className={styles.cardTop}>
                      <span className={styles.monoId}>Record · {record.number}</span>
                      <span className={styles.status}>
                        <span
                          className={`${styles.pill} ${styles.pillDraft}`}
                          data-ref="pillDraft"
                        >
                          Draft
                        </span>
                        <span
                          className={`${styles.pill} ${styles.pillReady}`}
                          data-ref="pillReady"
                        >
                          Ready
                        </span>
                      </span>
                    </div>

                    <div className={styles.fields}>
                      {record.fields.map((field) => (
                        <div className={styles.field} key={field.label} data-field>
                          <span className={styles.fieldK}>{field.label}</span>
                          <span className={styles.fieldV}>{field.value}</span>
                          <i className={styles.tick} aria-hidden="true" data-tick-mark />
                        </div>
                      ))}
                    </div>

                    <p className={`${styles.cardFoot} ${styles.cardFootMono}`} data-ref="recFoot">
                      Fields are fixed before the window closes.
                    </p>
                  </article>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── 03 commit */}
        <section
          className={`${styles.scene} ${styles.sceneCommit}`}
          id="s-commit"
          data-scene
          aria-label="Commit the payload"
        >
          <div className={styles.stage}>
            <div className={`${styles.col} ${styles.stageInner}`}>
              <header className={styles.sceneHead}>
                <span className={styles.sceneIdx}>03</span>
                <h2 className={styles.sceneTitle}>Commit the payload</h2>
              </header>

              <div className={`${styles.split} ${styles.splitCommit}`}>
                <div className={styles.cardwrap}>
                  <article className={`${styles.card} ${styles.cardCommit}`}>
                    <div className={styles.cardTop}>
                      <span className={styles.monoId}>Record · {record.number}</span>
                      <span className={`${styles.pill} ${styles.pillSealed}`}>Sealed</span>
                    </div>

                    <div className={`${styles.fields} ${styles.dense}`}>
                      {record.fields.map((field) => (
                        <div className={styles.field} key={field.label}>
                          <span className={styles.fieldK}>{field.label}</span>
                          <span className={styles.fieldV}>{field.value}</span>
                          <i className={`${styles.tick}`} aria-hidden="true" data-tick-mark />
                        </div>
                      ))}
                    </div>

                    <div className={styles.hashbox}>
                      <div className={styles.hashboxTop}>
                        <span>payload hash</span>
                        <span>sha-256 · 64 hex</span>
                      </div>
                      <code className={styles.hash}>
                        <span className={styles.hashPrefix}>0x</span>
                        <span data-ref="hashOut" />
                        <span className={styles.caret} data-ref="hashCaret" aria-hidden="true" />
                      </code>
                    </div>

                    <span
                      className={styles.stamp}
                      data-ref="stampCommitted"
                      aria-hidden="true"
                    >
                      Committed
                    </span>
                  </article>
                </div>

                <div className={styles.copyCol}>
                  <p className={styles.micro}>sealed before close</p>
                  <p className={styles.copyLead}>Before close, only the hash is public.</p>
                  <p className={styles.copy}>
                    The payload is written once and then hidden. The hash proves it will not
                    change.
                  </p>
                  <ul className={styles.ticks}>
                    <li data-commit-tick>
                      <i aria-hidden="true" />payload written once
                    </li>
                    <li data-commit-tick>
                      <i aria-hidden="true" />hash published
                    </li>
                    <li data-commit-tick>
                      <i aria-hidden="true" />no edits after close
                    </li>
                  </ul>
                  <p className={styles.copyNote}>
                    Illustration: the store holds no committed forecast yet. The hash is
                    sha-256 of the lines on the card.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── 04 reveal */}
        <section
          className={`${styles.scene} ${styles.sceneReveal}`}
          id="s-reveal"
          data-scene
          aria-label="Reveal the number"
        >
          <div className={styles.stage}>
            <div className={`${styles.col} ${styles.stageInner}`}>
              <header className={styles.sceneHead}>
                <span className={styles.sceneIdx}>04</span>
                <h2 className={styles.sceneTitle}>Reveal the number</h2>
              </header>

              <div className={`${styles.split} ${styles.splitReveal}`}>
                <div className={styles.copyCol}>
                  <p className={styles.micro}>after close</p>
                  <p className={styles.copyLead}>
                    After close, the number is public and cannot change.
                  </p>
                  <p className={styles.copy}>
                    The hash still matches the payload, so anyone can check that the revealed
                    number is the committed one.
                  </p>
                </div>

                <div className={styles.flipwrap}>
                  <div className={styles.flip}>
                    <div className={styles.flipInner} data-ref="flipInner">
                      <div className={styles.face}>
                        <div className={styles.cardTop}>
                          <span className={styles.monoId}>Record · {record.number}</span>
                          <span className={`${styles.pill} ${styles.pillSealed}`}>Sealed</span>
                        </div>
                        <div className={styles.faceMid}>
                          <p className={styles.faceLabel}>payload hash</p>
                          <p className={styles.faceHash}>
                            0x{record.hash.slice(0, 16)}
                            <br />… {record.hash.slice(-8)}
                          </p>
                        </div>
                        <p className={styles.faceNote}>
                          The number is written. It is not readable yet.
                        </p>
                      </div>

                      <div className={`${styles.face} ${styles.faceBack}`}>
                        <div className={styles.cardTop}>
                          <span className={styles.monoId}>Record · {record.number}</span>
                          <span className={`${styles.pill} ${styles.pillOpen}`}>Revealed</span>
                        </div>
                        <div className={styles.faceMid}>
                          <p className={styles.pct}>
                            <span data-ref="pctNum">0</span>
                            <span className={styles.pctsign}>%</span>
                          </p>
                          <p className={styles.pctsub}>
                            P({thresholdValue}) · sample
                          </p>
                        </div>
                        <p className={styles.brierHint} data-ref="brierHint">
                          Brier 0.0784 if YES · sample
                        </p>
                      </div>
                    </div>
                  </div>
                  <span
                    className={`${styles.stamp} ${styles.stampRevealed}`}
                    data-ref="stampRevealed"
                    aria-hidden="true"
                  >
                    Revealed
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* ── 05 score */}
        <section
          className={`${styles.scene} ${styles.sceneScore}`}
          id="s-score"
          data-scene
          aria-label="Score it"
        >
          <div className={styles.stage}>
            <div className={`${styles.col} ${styles.stageInner}`}>
              <header className={styles.sceneHead}>
                <span className={styles.sceneIdx}>05</span>
                <h2 className={styles.sceneTitle}>Score it</h2>
              </header>

              <div className={styles.score}>
                <div className={styles.scoreLeft}>
                  <p className={styles.micro}>Brier score · sample</p>
                  <p className={styles.bignum}>
                    <span data-ref="brierNum">0.0000</span>
                  </p>
                  <p className={styles.scoreNote}>
                    Mean over a sample of settled questions.
                    <br />
                    Lower is better; 0.0000 is perfect.
                  </p>
                </div>

                <div className={styles.plot}>
                  <canvas
                    data-ref="dotfield"
                    role="img"
                    aria-label="Sample calibration plot: forecast probability on the horizontal axis, observed frequency on the vertical axis, points scattered along the diagonal."
                  />
                  <div className={styles.axis}>
                    <span>0%</span>
                    <span>forecast probability</span>
                    <span>100%</span>
                  </div>
                  <p className={styles.plotNote}>
                    <span className={styles.dashLine} aria-hidden="true" />
                    dashed line = perfect calibration · each dot is a sample question
                  </p>
                </div>

                <p className={styles.scoreCaption} data-ref="scoreCaption">
                  Calibration is the point: of all the questions called at 70%, about 70% should
                  come true.
                </p>
              </div>
            </div>
          </div>
        </section>

        {/* ── 06 open record */}
        <section
          className={`${styles.scene} ${styles.sceneEnd}`}
          id="s-end"
          data-scene
          aria-label="The board"
        >
          <div className={styles.stage}>
            <div className={`${styles.col} ${styles.stageInner} ${styles.end}`}>
              <header className={styles.sceneHead}>
                <span className={styles.sceneIdx}>06</span>
                <h2 className={styles.sceneTitle}>Open record</h2>
              </header>

              <h2 className={styles.endTitle}>The record is public.</h2>
              <p className={`${styles.copy} ${styles.endCopy}`}>
                Every claim, hash, reveal and score in one place — readable by anyone, editable by
                no one.
              </p>
              <p className={styles.endNote}>
                {stats.questions} questions scheduled · {stats.settled} settled. The committed,
                revealed and scored frames above show the mechanism; the 72% and 0.0676 numbers
                are samples.
              </p>
              <div className={styles.btns}>
                <Link className={`${styles.btn} ${styles.btnPrimary}`} href="/board">
                  Open the board
                </Link>
                <Link className={styles.btn} href="/mine">
                  Run a miner
                </Link>
              </div>
              <p className={styles.endFoot}>
                Testnet, no funds · Apache-2.0 ·{" "}
                <a href={repoUrl} rel="noreferrer">
                  Repository
                </a>{" "}
                · built from the signed record store; build {buildStamp}
              </p>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}

