import { memo, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { nameOf, type Ladder, type RoundView } from "../../lib/data";

interface SubnetModel {
  uid: number;
  name: string;
  open: number;
  rungs: { code: string; lvl: number; o: number; r: number; z?: boolean }[];
  defaultQ: string;
}

const RAO = 1e9;
const RUNG_ZS = [-2.5, -0.8, 0.0, 0.8, 2.5];
const RUNG_CODES = ["-2.5σ", "-0.8σ", "0.0σ", "+0.8σ", "+2.5σ"];
const PREFERRED_UIDS = [64, 8, 51, 120];
const REF_DIST = { mu: -0.25, sd: 1.05 };
const PERIOD_MS = 6500;

const FALLBACK_SUBNETS: SubnetModel[] = [
  {
    uid: 64,
    name: "Chutes",
    open: 0.05663,
    rungs: [
      { code: "-2.5σ", lvl: 0.05519, o: 99.0, r: 90.4 },
      { code: "-0.8σ", lvl: 0.05617, o: 88.4, r: 67.3 },
      { code: "0.0σ", lvl: 0.05663, o: 55.0, r: 40.2, z: true },
      { code: "+0.8σ", lvl: 0.0571, o: 25.3, r: 23.3 },
      { code: "+2.5σ", lvl: 0.05808, o: 7.9, r: 9.0 },
    ],
    defaultQ: "Will SN64 stay above 0.0560 τ in 24h?",
  },
  {
    uid: 8,
    name: "Vanta",
    open: 0.03905,
    rungs: [
      { code: "-2.5σ", lvl: 0.03855, o: 99.0, r: 90.4 },
      { code: "-0.8σ", lvl: 0.03889, o: 99.0, r: 67.3 },
      { code: "0.0σ", lvl: 0.03905, o: 99.0, r: 40.2, z: true },
      { code: "+0.8σ", lvl: 0.03921, o: 80.4, r: 23.3 },
      { code: "+2.5σ", lvl: 0.03955, o: 45.2, r: 9.0 },
    ],
    defaultQ: "Will SN8 climb above 0.0392 τ in 24h?",
  },
  {
    uid: 51,
    name: "lium.io",
    open: 0.12042,
    rungs: [
      { code: "-2.5σ", lvl: 0.11335, o: 97.0, r: 90.4 },
      { code: "-0.8σ", lvl: 0.11816, o: 81.0, r: 67.3 },
      { code: "0.0σ", lvl: 0.12042, o: 42.5, r: 40.2, z: true },
      { code: "+0.8σ", lvl: 0.12268, o: 16.6, r: 23.3 },
      { code: "+2.5σ", lvl: 0.12749, o: 4.8, r: 9.0 },
    ],
    defaultQ: "Will SN51 hold above 0.1180 τ in 24h?",
  },
  {
    uid: 120,
    name: "Affine",
    open: 0.03379,
    rungs: [
      { code: "-2.5σ", lvl: 0.03199, o: 85.9, r: 90.4 },
      { code: "-0.8σ", lvl: 0.03322, o: 46.7, r: 67.3 },
      { code: "0.0σ", lvl: 0.03379, o: 13.2, r: 40.2, z: true },
      { code: "+0.8σ", lvl: 0.03437, o: 3.1, r: 23.3 },
      { code: "+2.5σ", lvl: 0.03559, o: 1.0, r: 9.0 },
    ],
    defaultQ: "Will SN120 stay above 0.0332 τ in 24h?",
  },
];

function ladderToModel(ladder: Ladder, names: Record<string, string>): SubnetModel | null {
  const order: ("m25" | "m08" | "z00" | "p08" | "p25")[] = ["m25", "m08", "z00", "p08", "p25"];
  const rungs = order.map((key, idx) => {
    const r = ladder.rungs.find((item) => item.rung === key) ?? ladder.rungs[idx];
    if (!r) return null;
    return {
      code: RUNG_CODES[idx],
      lvl: Number(r.threshold) / RAO,
      o: (r.oracle_bp ?? r.reference_bp) / 100,
      r: r.reference_bp / 100,
      z: key === "z00",
    };
  });
  if (rungs.some((r) => r === null)) return null;
  const clean = rungs as SubnetModel["rungs"];
  const open = Number(ladder.base_value) / RAO;
  const sampleLvl = clean[1].lvl;
  return {
    uid: ladder.netuid,
    name: nameOf(names, ladder.netuid),
    open,
    rungs: clean,
    defaultQ: `Will SN${ladder.netuid} stay above ${sampleLvl.toFixed(4)} τ in 24h?`,
  };
}

function fitDistParams(d: SubnetModel) {
  const invNorm = (p: number) => {
    const q = Math.min(0.992, Math.max(0.008, p / 100));
    const sign = q < 0.5 ? -1 : 1;
    const t = Math.sqrt(-2 * Math.log(q < 0.5 ? q : 1 - q));
    const z = t - (2.515517 + 0.802853 * t + 0.010328 * t * t) / (1 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t * t * t);
    return sign * z;
  };
  const zNeg = invNorm(d.rungs[1].o);
  const z0 = invNorm(d.rungs[2].o);
  const zPos = invNorm(d.rungs[3].o);
  const slope = Math.max(0.45, Math.min(1.85, (zNeg - zPos) / 1.6));
  const sd = Math.max(0.62, Math.min(1.42, 1 / slope));
  const mu = Math.max(-1.65, Math.min(2.15, z0 * sd));
  return { mu, sd };
}

function zToPrice(d: SubnetModel, z: number) {
  const sigma = (d.rungs[4].lvl - d.rungs[0].lvl) / 5.0;
  return d.open + z * sigma;
}

function priceToZ(d: SubnetModel, price: number) {
  const sigma = Math.max(1e-9, (d.rungs[4].lvl - d.rungs[0].lvl) / 5.0);
  return Math.max(-3.0, Math.min(3.0, (price - d.open) / sigma));
}

function interpAtZ(d: SubnetModel, z: number, field: "o" | "r") {
  const r = d.rungs;
  if (z <= RUNG_ZS[0]) return field === "o" ? Math.min(99.5, r[0].o + 0.3) : r[0].r;
  if (z >= RUNG_ZS[4]) return field === "o" ? Math.max(0.5, r[4].o * 0.7) : r[4].r;
  for (let i = 0; i < 4; i += 1) {
    if (z >= RUNG_ZS[i] && z <= RUNG_ZS[i + 1]) {
      const t = (z - RUNG_ZS[i]) / (RUNG_ZS[i + 1] - RUNG_ZS[i]);
      return r[i][field] + t * (r[i + 1][field] - r[i][field]);
    }
  }
  return r[2][field];
}

function pdfVal(z: number, mu: number, sd: number) {
  const u = (z - mu) / sd;
  return Math.exp(-0.5 * u * u) / (sd * 2.506628);
}

export const ProbabilityExplorer = memo(function ProbabilityExplorer({
  round,
  names,
}: {
  round: RoundView | null;
  names: Record<string, string>;
}) {
  const models = useMemo(() => {
    const mp = (round?.ladders ?? []).filter((l) => l.metric === "moving_price");
    if (!mp.length) return FALLBACK_SUBNETS;
    const picked: SubnetModel[] = [];
    for (const pref of PREFERRED_UIDS) {
      const found = mp.find((l) => l.netuid === pref);
      const m = found ? ladderToModel(found, names) : null;
      if (m) picked.push(m);
    }
    for (const l of mp) {
      if (picked.length >= 4) break;
      if (picked.some((p) => p.uid === l.netuid)) continue;
      const m = ladderToModel(l, names);
      if (m) picked.push(m);
    }
    return picked.length ? picked : FALLBACK_SUBNETS;
  }, [round, names]);

  const [selectedIdx, setSelectedIdx] = useState(0);
  const [subnetLocked, setSubnetLocked] = useState(false);
  const [thresholdLocked, setThresholdLocked] = useState(false);
  const [scrubZ, setScrubZ] = useState(0.0);
  const [askInput, setAskInput] = useState(models[0].defaultQ);
  const [askAnswer, setAskAnswer] = useState<{ o: number; r: number }>(() => ({
    o: models[0].rungs[1].o,
    r: models[0].rungs[1].r,
  }));

  const current = models[selectedIdx % models.length] ?? models[0];

  // Keep refs synced for 60fps canvas animation without tearing down RAF
  const stateRef = useRef({
    current,
    modelsLen: models.length,
    subnetLocked: false,
    thresholdLocked: false,
    isHovering: false,
    targetZ: 0.0,
    dispZ: 0.0,
    curMu: fitDistParams(current).mu,
    curSd: fitDistParams(current).sd,
    goalMu: fitDistParams(current).mu,
    goalSd: fitDistParams(current).sd,
    elapsed: 0,
  });

  useEffect(() => {
    const p = fitDistParams(current);
    stateRef.current.current = current;
    stateRef.current.modelsLen = models.length;
    stateRef.current.goalMu = p.mu;
    stateRef.current.goalSd = p.sd;
    setAskInput(current.defaultQ);
    setAskAnswer({ o: current.rungs[1].o, r: current.rungs[1].r });
  }, [current, models.length]);

  useEffect(() => {
    stateRef.current.subnetLocked = subnetLocked;
  }, [subnetLocked]);

  useEffect(() => {
    stateRef.current.thresholdLocked = thresholdLocked;
  }, [thresholdLocked]);

  useEffect(() => {
    stateRef.current.targetZ = scrubZ;
  }, [scrubZ]);

  const wrapRef = useRef<HTMLDivElement>(null);
  const cvRef = useRef<HTMLCanvasElement>(null);
  const progRef = useRef<HTMLElement>(null);
  const hintRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const wrap = wrapRef.current;
    const cv = cvRef.current;
    if (!wrap || !cv) return;
    const ctx = cv.getContext("2d");
    if (!ctx) return;

    let raf = 0;
    let lastT = performance.now();

    const draw = (now: number) => {
      raf = requestAnimationFrame(draw);
      const dt = Math.min(0.05, Math.max(0.001, (now - lastT) / 1000));
      lastT = now;

      const s = stateRef.current;
      const k = Math.min(1, dt * 11);
      s.curMu += (s.goalMu - s.curMu) * k;
      s.curSd += (s.goalSd - s.curSd) * k;
      s.dispZ += (s.targetZ - s.dispZ) * Math.min(1, dt * 16);

      // Auto-cycle subnets when idle
      if (!s.subnetLocked && !s.isHovering && !s.thresholdLocked) {
        s.elapsed += dt * 1000;
        if (s.elapsed >= PERIOD_MS) {
          s.elapsed = 0;
          setSelectedIdx((idx) => (idx + 1) % s.modelsLen);
          setScrubZ(0.0);
        }
        if (progRef.current) progRef.current.style.width = `${Math.min(100, (s.elapsed / PERIOD_MS) * 100)}%`;
      } else if (progRef.current) {
        progRef.current.style.width = "100%";
      }

      const rect = wrap.getBoundingClientRect();
      const W = Math.max(1, rect.width);
      const H = Math.max(1, rect.height);
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) {
        cv.width = Math.round(W * dpr);
        cv.height = Math.round(H * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);

      const d = s.current;
      const padL = 22;
      const padR = 22;
      const padT = 36;
      const padB = 28;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;
      const zMin = -3.3;
      const zMax = 3.3;
      const toX = (z: number) => padL + ((z - zMin) / (zMax - zMin)) * plotW;

      const peakMax = Math.max(pdfVal(s.curMu, s.curMu, s.curSd), pdfVal(REF_DIST.mu, REF_DIST.mu, REF_DIST.sd)) * 1.12;
      const baseY = padT + plotH;
      const toY = (dens: number) => baseY - (dens / peakMax) * plotH;

      // Subtle architectural grid
      ctx.strokeStyle = "rgba(11,13,18,0.06)";
      ctx.lineWidth = 1;
      for (let i = 1; i <= 3; i += 1) {
        const y = padT + (i / 4) * plotH;
        ctx.beginPath();
        ctx.moveTo(padL, y);
        ctx.lineTo(W - padR, y);
        ctx.stroke();
      }
      ctx.strokeStyle = "rgba(11,13,18,0.16)";
      ctx.beginPath();
      ctx.moveTo(padL, baseY);
      ctx.lineTo(W - padR, baseY);
      ctx.stroke();

      const xOpen = toX(0);
      ctx.save();
      ctx.setLineDash([2, 4]);
      ctx.strokeStyle = "rgba(11,13,18,0.18)";
      ctx.beginPath();
      ctx.moveTo(xOpen, padT + 4);
      ctx.lineTo(xOpen, baseY);
      ctx.stroke();
      ctx.restore();

      ctx.font = '500 9.5px "Geist Mono Variable", "Geist Mono", monospace';
      ctx.textAlign = "center";
      RUNG_ZS.forEach((rz, idx) => {
        ctx.fillStyle = idx === 2 ? "#0b0d12" : "#64748b";
        ctx.fillText(idx === 2 ? "OPEN (0σ)" : d.rungs[idx].code, toX(rz), H - 9);
      });

      const N = 160;
      const ptsOracle: [number, number][] = [];
      const ptsRef: [number, number][] = [];
      for (let i = 0; i <= N; i += 1) {
        const z = zMin + (i / N) * (zMax - zMin);
        ptsOracle.push([toX(z), toY(pdfVal(z, s.curMu, s.curSd))]);
        ptsRef.push([toX(z), toY(pdfVal(z, REF_DIST.mu, REF_DIST.sd))]);
      }

      // Dashed public reference distribution
      ctx.save();
      ctx.setLineDash([4, 4]);
      ctx.strokeStyle = "rgba(100,116,139,0.52)";
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      ptsRef.forEach(([x, y], i) => {
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();

      const tx = toX(s.dispZ);
      const ty = toY(pdfVal(s.dispZ, s.curMu, s.curSd));

      // Left-of-threshold muted slate fill
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL, padT - 10, Math.max(0, tx - padL), plotH + 12);
      ctx.clip();
      const leftGrad = ctx.createLinearGradient(0, padT, 0, baseY);
      leftGrad.addColorStop(0, "rgba(15,23,42,0.08)");
      leftGrad.addColorStop(1, "rgba(15,23,42,0.01)");
      ctx.fillStyle = leftGrad;
      ctx.beginPath();
      ctx.moveTo(ptsOracle[0][0], baseY);
      ptsOracle.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.lineTo(ptsOracle[N][0], baseY);
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      // Right-of-threshold luminous cobalt probability mass P(>= threshold)
      ctx.save();
      ctx.beginPath();
      ctx.rect(tx, padT - 10, Math.max(0, W - padR - tx), plotH + 12);
      ctx.clip();
      const rightGrad = ctx.createLinearGradient(0, padT, 0, baseY);
      rightGrad.addColorStop(0, "rgba(37,99,235,0.28)");
      rightGrad.addColorStop(0.55, "rgba(37,99,235,0.11)");
      rightGrad.addColorStop(1, "rgba(37,99,235,0.01)");
      ctx.fillStyle = rightGrad;
      ctx.beginPath();
      ctx.moveTo(ptsOracle[0][0], baseY);
      ptsOracle.forEach(([x, y]) => ctx.lineTo(x, y));
      ctx.lineTo(ptsOracle[N][0], baseY);
      ctx.closePath();
      ctx.fill();
      ctx.restore();

      // Curve stroke (left slate, right crisp cobalt)
      ctx.save();
      ctx.beginPath();
      ctx.rect(padL, 0, Math.max(0, tx - padL), H);
      ctx.clip();
      ctx.strokeStyle = "rgba(100,116,139,0.58)";
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      ptsOracle.forEach(([x, y], i) => {
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();

      ctx.save();
      ctx.beginPath();
      ctx.rect(tx, 0, Math.max(0, W - padR - tx), H);
      ctx.clip();
      ctx.shadowColor = "rgba(37,99,235,0.34)";
      ctx.shadowBlur = 8;
      ctx.strokeStyle = "#2563eb";
      ctx.lineWidth = 2.3;
      ctx.beginPath();
      ptsOracle.forEach(([x, y], i) => {
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      ctx.restore();

      // Vertical threshold scrubber + intersection pearl + crisp white price pill
      const lineGrad = ctx.createLinearGradient(0, padT - 12, 0, baseY);
      lineGrad.addColorStop(0, "rgba(11,13,18,0.82)");
      lineGrad.addColorStop(1, "rgba(37,99,235,0.35)");
      ctx.strokeStyle = lineGrad;
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.moveTo(tx, padT - 8);
      ctx.lineTo(tx, baseY);
      ctx.stroke();

      ctx.fillStyle = "rgba(37,99,235,0.22)";
      ctx.beginPath();
      ctx.arc(tx, ty, 8.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(tx, ty, 5.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#2563eb";
      ctx.beginPath();
      ctx.arc(tx, ty, 3.2, 0, Math.PI * 2);
      ctx.fill();

      const lbl = `≥ ${zToPrice(d, s.dispZ).toFixed(5)} τ`;
      ctx.font = '600 10.5px "Geist Mono Variable", "Geist Mono", monospace';
      const tw = ctx.measureText(lbl).width + 14;
      const bx = Math.max(padL, Math.min(W - padR - tw, tx - tw * 0.5));
      const by = 8;

      if (hintRef.current) hintRef.current.style.opacity = bx < 210 ? "0" : "1";

      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = "rgba(11,13,18,0.18)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.roundRect(bx, by, tw, 20, 5);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#0b0d12";
      ctx.textAlign = "center";
      ctx.fillText(lbl, bx + tw * 0.5, by + 13.5);
    };

    raf = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(raf);
  }, []);

  const oProb = interpAtZ(current, scrubZ, "o");
  const rProb = interpAtZ(current, scrubZ, "r");
  const diffPts = oProb - rProb;
  const activePrice = zToPrice(current, scrubZ);

  let activeRungIdx = -1;
  let bestDist = 99;
  RUNG_ZS.forEach((rz, idx) => {
    const dist = Math.abs(scrubZ - rz);
    if (dist < bestDist) {
      bestDist = dist;
      activeRungIdx = dist < 0.42 ? idx : -1;
    }
  });

  const pointerToZ = (clientX: number) => {
    const r = wrapRef.current?.getBoundingClientRect();
    if (!r) return 0;
    const frac = Math.max(0, Math.min(1, (clientX - r.left - 22) / Math.max(1, r.width - 44)));
    return Math.max(-2.7, Math.min(2.7, -3.3 + frac * 6.6));
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const match = askInput.match(/(\d+\.\d+)/);
    if (!match) return;
    const price = parseFloat(match[1]);
    const z = priceToZ(current, price);
    setThresholdLocked(true);
    setScrubZ(z);
    setAskAnswer({ o: interpAtZ(current, z, "o"), r: interpAtZ(current, z, "r") });
  };

  const roundIndex = round?.index ?? 49;

  return (
    <div className="studio-shell">
      <div className="obsidian-win">
        <div className="sc-head">
          <div className="sc-title-row">
            <span className="sc-title">
              SN{current.uid} {current.name} · 24h Moving Price
            </span>
            <div className="sc-sub-tabs">
              {models.map((m, idx) => (
                <button
                  key={m.uid}
                  type="button"
                  className="sc-sub"
                  aria-pressed={idx === selectedIdx % models.length}
                  onClick={() => {
                    setSelectedIdx(idx);
                    setSubnetLocked(true);
                    setThresholdLocked(false);
                    setScrubZ(0.0);
                    stateRef.current.elapsed = 0;
                  }}
                >
                  SN{m.uid}
                </button>
              ))}
            </div>
          </div>
          <span className="sc-status">
            <span className="sc-dot" />
            <span>R{roundIndex} · LIVE</span>
            {subnetLocked && (
              <button
                type="button"
                style={{ color: "#2563eb", fontSize: 11, fontWeight: 600 }}
                onClick={() => {
                  setSubnetLocked(false);
                  setThresholdLocked(false);
                  stateRef.current.elapsed = 0;
                }}
              >
                ▶ Auto
              </button>
            )}
          </span>
        </div>

        <div className="sc-hero-metrics">
          <div className="sc-big-read">
            <strong>{oProb.toFixed(1)}%</strong>
            <span className="open-lbl">P(≥ {activePrice.toFixed(5)} τ)</span>
            <span className={`sc-edge-pill${diffPts < 0 ? " neg" : ""}`}>
              {diffPts >= 0 ? "+" : ""}
              {diffPts.toFixed(1)} pts vs ref
            </span>
          </div>
          <div className="sc-legend">
            <span>
              <i className="lg-solid" />
              Oracle
            </span>
            <span>
              <i className="lg-dash" />
              Public ref
            </span>
          </div>
        </div>
        <div className="sc-cycle-bar">
          <i ref={progRef} />
        </div>

        <div
          className="pdf-plot-wrap"
          ref={wrapRef}
          onPointerMove={(e) => {
            stateRef.current.isHovering = true;
            if (!thresholdLocked) setScrubZ(pointerToZ(e.clientX));
          }}
          onPointerLeave={() => {
            stateRef.current.isHovering = false;
            if (!thresholdLocked) setScrubZ(0.0);
          }}
          onClick={(e) => {
            if (thresholdLocked) {
              setThresholdLocked(false);
              setScrubZ(0.0);
            } else {
              setThresholdLocked(true);
              setScrubZ(pointerToZ(e.clientX));
            }
          }}
        >
          <canvas ref={cvRef} />
          <span className="pdf-hint" ref={hintRef}>
            {thresholdLocked ? "Threshold locked · click curve to release" : "Hover to scrub · click to lock"}
          </span>
        </div>

        <div className="rung-strip">
          {current.rungs.map((r, idx) => {
            const col = r.z ? "#2563eb" : r.o >= 70 ? "#059669" : r.o <= 25 ? "#d97706" : "#2563eb";
            return (
              <button
                key={r.code}
                type="button"
                className={`rs-cell${idx === activeRungIdx ? " is-active" : ""}`}
                onPointerEnter={() => {
                  if (!thresholdLocked) setScrubZ(RUNG_ZS[idx]);
                }}
                onClick={() => {
                  setThresholdLocked(true);
                  setScrubZ(RUNG_ZS[idx]);
                }}
              >
                <div className="rs-c-top">
                  <span>{r.code}</span>
                  <span>ref {r.r.toFixed(0)}%</span>
                </div>
                <div className="rs-c-val">{r.o.toFixed(1)}%</div>
                <div className="rs-c-lvl">{r.lvl.toFixed(4)} τ</div>
                <div className="rs-c-bar">
                  <i style={{ width: `${r.o.toFixed(1)}%`, background: col }} />
                  <em style={{ left: `${r.r}%` }} />
                </div>
              </button>
            );
          })}
        </div>

        <form className="sc-ask" onSubmit={handleSubmit}>
          <input
            type="text"
            value={askInput}
            onChange={(e) => setAskInput(e.target.value)}
            placeholder={`Ask e.g. Will SN${current.uid} stay above ${current.rungs[1].lvl.toFixed(4)} τ? and press Enter…`}
          />
          <span className="sc-ans">
            Oracle <b>{askAnswer.o.toFixed(1)}%</b> · ref {askAnswer.r.toFixed(1)}%
          </span>
        </form>
      </div>
    </div>
  );
});
