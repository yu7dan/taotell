import { memo, useEffect, useRef } from "react";

import { useTheme, type Theme } from "../lib/theme";

const PALETTES: Record<Theme, { C0: [number, number, number]; C1: [number, number, number]; C2: [number, number, number] }> = {
  cobalt: { C0: [24, 96, 224], C1: [79, 157, 255], C2: [204, 229, 255] },
  silver: { C0: [94, 114, 140], C1: [158, 176, 198], C2: [226, 236, 248] },
};

const hash = (i: number, j: number) => {
  const h = Math.sin(i * 127.1 + j * 311.7) * 43758.5453;
  return h - Math.floor(h);
};

const mix = (a: [number, number, number], b: [number, number, number], t: number): [number, number, number] => [
  Math.round(a[0] + (b[0] - a[0]) * t),
  Math.round(a[1] + (b[1] - a[1]) * t),
  Math.round(a[2] + (b[2] - a[2]) * t),
];

/**
 * Halftone breathing dot field for the bottom FAQ + Footer stage.
 * Thin and ragged at the top, dense and luminous toward the bottom,
 * reacting smoothly to pointer proximity.
 */
export const HalftoneDots = memo(function HalftoneDots({ compact = false }: { compact?: boolean }) {
  const { theme } = useTheme();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const themeRef = useRef<Theme>(theme);
  themeRef.current = theme;

  useEffect(() => {
    const cv = canvasRef.current;
    if (!cv) return;
    const ctx = cv.getContext("2d");
    if (!ctx) return;

    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W = 0;
    let H = 0;
    let dpr = 1;
    let step = 20;
    let cols = 0;
    let rows = 0;
    let seed: [number, number, number][] = [];
    let mx = -9999;
    let my = -9999;
    let tmx = -9999;
    let tmy = -9999;
    let lastT = performance.now() / 1000;
    let raf = 0;

    const draw = (t: number) => {
      lastT = t;
      if (!W || !H) return;
      ctx.clearRect(0, 0, W, H);
      mx += (tmx - mx) * 0.12;
      my += (tmy - my) * 0.12;

      const { C0, C1, C2 } = PALETTES[themeRef.current];
      const refH = Math.max(window.innerHeight || 900, 680);
      const top = refH * (compact ? 0.04 : 0.165);
      const full = refH * (compact ? 0.34 : 0.42);
      const R = step * 0.37;

      for (let j = 0; j < rows; j++) {
        const y = j * step + step * 0.5;
        if (y < top - step * 2) continue;
        const v = Math.min(1, Math.max(0, (y - top) / Math.max(1, full - top)));
        const col =
          v < 0.55
            ? mix(C0, C1, v / 0.55)
            : mix(C1, C2, ((v - 0.55) / 0.45) * 0.85 + Math.max(0, (y - H * 0.9) / Math.max(1, H * 0.1)) * 0.15);
        ctx.fillStyle = `rgb(${col[0]},${col[1]},${col[2]})`;

        for (let i = 0; i < cols; i++) {
          const x = i * step + step * 0.5;
          const [a, b, c] = seed[j * cols + i];
          const wave = calm ? 0.7 : 0.5 + 0.5 * Math.sin(t * (1.6 + b * 2.6) + a * 6.283 + Math.sin(t * 0.7 + i * 0.21 + j * 0.13) * 1.4);
          const keep = Math.min(1, v * 1.6 + 0.12) - a * 0.6;
          if (keep <= 0 && c > 0.08) continue;
          let s = (0.42 + 0.58 * Math.pow(wave, 1.3)) * Math.min(1, 0.5 + v * 0.6) * (keep > 0 ? 1 : 0.8);
          const dx = x - mx;
          const dy = y - my;
          const d2 = dx * dx + dy * dy;
          const hov = Math.exp(-d2 / (step * step * 22));
          s = Math.min(1.05, s + hov * 0.7);
          const r = R * s;
          if (r < 0.6) continue;
          ctx.beginPath();
          ctx.arc(x, y, r, 0, 6.2832);
          ctx.fill();
        }
      }
    };

    const size = () => {
      const nextDpr = Math.min(window.devicePixelRatio || 1, 2);
      const nextW = cv.clientWidth;
      const nextH = cv.clientHeight;
      if (!nextW || !nextH) return;
      if (nextW === W && nextH === H && nextDpr === dpr) return;

      dpr = nextDpr;
      W = nextW;
      H = nextH;
      cv.width = Math.round(W * dpr);
      cv.height = Math.round(H * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // Anchor dot pitch to viewport so FAQ accordion height changes never rescale the grid
      const nextStep = Math.max(14, Math.min(W / 1600, Math.max(window.innerHeight || 900, 680) / 940) * 20.5);
      const nextCols = Math.ceil(W / nextStep) + 1;
      const nextRows = Math.ceil(H / nextStep) + 1;
      if (nextStep !== step || nextCols !== cols || nextRows > rows) {
        step = nextStep;
        cols = nextCols;
        rows = Math.max(rows, nextRows);
        seed = [];
        for (let j = 0; j < rows; j++) {
          for (let i = 0; i < cols; i++) {
            seed.push([hash(i, j), hash(i + 71, j + 13), hash(i + 9, j + 97)]);
          }
        }
      }
      // Redraw synchronously right after canvas resize so the browser never composites a blank frame
      draw(lastT);
    };

    const ro = new ResizeObserver(size);
    ro.observe(cv);
    size();

    const onMove = (e: PointerEvent) => {
      const r = cv.getBoundingClientRect();
      if (e.clientY < r.top - 120 || e.clientY > r.bottom + 120) {
        tmx = tmy = -9999;
        return;
      }
      tmx = e.clientX - r.left;
      tmy = e.clientY - r.top;
    };
    const onLeave = () => {
      tmx = tmy = -9999;
    };

    window.addEventListener("pointermove", onMove, { passive: true });
    document.addEventListener("pointerleave", onLeave);

    const loop = (ms: number) => {
      draw(ms / 1000);
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      window.removeEventListener("pointermove", onMove);
      document.removeEventListener("pointerleave", onLeave);
    };
  }, [compact]);

  return <canvas ref={canvasRef} className="sf-dots" aria-hidden="true" />;
});
