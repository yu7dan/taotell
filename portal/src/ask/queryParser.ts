import type { AskSelection } from "./Ask.tsx";
import type { Ladder, RoundView } from "../lib/data.ts";
import { FAMILIES, FAMILY, signed, val, when } from "../lib/format.ts";

const nameOf = (names: Record<string, string>, netuid: number) => names[String(netuid)] || `Subnet ${netuid}`;

function subnetsOf(round: RoundView): { netuid: number; ladders: Record<string, Ladder> }[] {
  const byNetuid = new Map<number, Record<string, Ladder>>();
  for (const ladder of round.ladders) {
    const slot = byNetuid.get(ladder.netuid) ?? {};
    slot[`${ladder.metric}:${ladder.horizon}`] = ladder;
    byNetuid.set(ladder.netuid, slot);
  }
  const emission = (ladders: Record<string, Ladder>) =>
    Number(ladders["tao_in_emission:86400"]?.base_value ?? ladders["tao_in_emission:21600"]?.base_value ?? 0);
  return [...byNetuid.entries()]
    .map(([netuid, ladders]) => ({ netuid, ladders }))
    .sort((a, b) => emission(b.ladders) - emission(a.ladders));
}

export interface ForecastAnswer {
  kind: "forecast";
  query: string;
  netuid: number;
  subnetName: string;
  family: string;
  rung: number;
  direction: "above" | "below";
  thresholdRaw: number;
  interpolated: boolean;
  oraclePct: number;
  refPct: number;
  edgePts: number;
  resolvesAt: string;
  sealed: boolean;
  selection: AskSelection;
}

export interface RankedItem {
  netuid: number;
  subnetName: string;
  family: string;
  rung: number;
  headline: string;
  metricValue: string;
  subValue: string;
  tone: "good" | "warn" | "bad" | "acc";
  selection: AskSelection;
}

export interface RankedAnswer {
  kind: "risks" | "edge";
  query: string;
  title: string;
  subtitle: string;
  items: RankedItem[];
}

export interface CompareSide {
  netuid: number;
  subnetName: string;
  priceAbovePct: number | null;
  priceEdgePts: number | null;
  emissionAbovePct: number | null;
  reserveAbovePct: number | null;
  selection: AskSelection;
}

export interface CompareAnswer {
  kind: "compare";
  query: string;
  sides: [CompareSide, CompareSide];
}

export interface UnknownAnswer {
  kind: "unknown";
  query: string;
  hint: string;
}

export type OracleAnswer = ForecastAnswer | RankedAnswer | CompareAnswer | UnknownAnswer;

const publishedBp = (ladder: Ladder, index: number) => ladder.rungs[index].oracle_bp ?? ladder.rungs[index].reference_bp;

/** Linearly interpolate oracle & reference probability along the 5-rung ladder for any threshold (in raw 1e-9 units). */
export function interpolateLadder(ladder: Ladder, thresholdRaw: number): { oraclePct: number; refPct: number; nearestRung: number; interpolated: boolean } {
  const rungs = ladder.rungs.map((r, i) => ({
    index: i,
    thr: Number(r.threshold),
    oracle: publishedBp(ladder, i) / 100,
    ref: r.reference_bp / 100,
  }));

  let nearest = 0;
  let bestDist = Infinity;
  for (const r of rungs) {
    const d = Math.abs(r.thr - thresholdRaw);
    if (d < bestDist) {
      bestDist = d;
      nearest = r.index;
    }
  }
  const exactTol = Math.max(1, Number(ladder.base_value) * 1e-4);
  if (bestDist <= exactTol) {
    return { oraclePct: rungs[nearest].oracle, refPct: rungs[nearest].ref, nearestRung: nearest, interpolated: false };
  }
  if (thresholdRaw <= rungs[0].thr) {
    return { oraclePct: rungs[0].oracle, refPct: rungs[0].ref, nearestRung: 0, interpolated: true };
  }
  const last = rungs[rungs.length - 1];
  if (thresholdRaw >= last.thr) {
    return { oraclePct: last.oracle, refPct: last.ref, nearestRung: rungs.length - 1, interpolated: true };
  }
  for (let i = 0; i < rungs.length - 1; i++) {
    const a = rungs[i];
    const b = rungs[i + 1];
    if (thresholdRaw >= a.thr && thresholdRaw <= b.thr) {
      const span = b.thr - a.thr;
      const t = span > 0 ? (thresholdRaw - a.thr) / span : 0;
      return {
        oraclePct: a.oracle + (b.oracle - a.oracle) * t,
        refPct: a.ref + (b.ref - a.ref) * t,
        nearestRung: nearest,
        interpolated: true,
      };
    }
  }
  return { oraclePct: rungs[nearest].oracle, refPct: rungs[nearest].ref, nearestRung: nearest, interpolated: false };
}

function findMentionedSubnets(q: string, round: RoundView, names: Record<string, string>): number[] {
  const subnets = subnetsOf(round);
  const avail = new Set(subnets.map((s) => s.netuid));
  const lower = q.toLowerCase();
  const hits: { netuid: number; pos: number }[] = [];

  // 1. Match explicit "sn 64", "sn64", "subnet 64", "#64"
  const idRe = /\b(?:sn|subnet)\s*#?\s*(\d{1,3})\b|#(\d{1,3})\b/gi;
  let m: RegExpExecArray | null;
  while ((m = idRe.exec(lower)) !== null) {
    const id = Number(m[1] ?? m[2]);
    if (avail.has(id) && !hits.some((h) => h.netuid === id)) {
      hits.push({ netuid: id, pos: m.index });
    }
  }

  // 2. Match subnet names (longest first to avoid partial collisions)
  const named = subnets
    .map((s) => ({ netuid: s.netuid, name: nameOf(names, s.netuid).toLowerCase() }))
    .filter((item) => item.name.length >= 2 && !/^sn\s*\d+$/.test(item.name))
    .sort((a, b) => b.name.length - a.name.length);

  for (const item of named) {
    const idx = lower.indexOf(item.name);
    if (idx !== -1 && !hits.some((h) => h.netuid === item.netuid)) {
      hits.push({ netuid: item.netuid, pos: idx });
      continue;
    }
    // Also match first token of multi-word names like "layer 1" or "lium.io" -> "lium"
    const stem = item.name.split(/[\s.]+/)[0];
    if (stem.length >= 3) {
      const stemRe = new RegExp(`\\b${stem.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i");
      const sm = stemRe.exec(lower);
      if (sm && !hits.some((h) => h.netuid === item.netuid)) {
        hits.push({ netuid: item.netuid, pos: sm.index });
      }
    }
  }

  hits.sort((a, b) => a.pos - b.pos);
  return hits.map((h) => h.netuid);
}

function detectFamily(q: string): string {
  const lower = q.toLowerCase();
  const is6h = /\b6\s*h(?:our)?s?\b|6小时/.test(lower);
  if (/spot|现货/.test(lower)) return "pool_price:86400";
  if (/emission|yield|排放|收益/.test(lower)) return is6h ? "tao_in_emission:21600" : "tao_in_emission:86400";
  if (/reserve|liquidity|pool|depth|储备|流动性|池/.test(lower)) return "tao_reserve:86400";
  return "moving_price:86400";
}

function detectDirection(q: string): "above" | "below" {
  const lower = q.toLowerCase();
  if (/(?:drop|fall|below|under|down|decline|lose|crash|dereg|跌|下跌|低于|破)/.test(lower)) return "below";
  return "above";
}

function parseExplicitThreshold(q: string, ladder: Ladder): number | null {
  // 1. Relative percentage like "-8%", "drop 5%", "up 10%", "跌5%"
  const pctMatch = q.match(/([+-])\s*(\d+(?:\.\d+)?)\s*%|(?:drop|fall|down|below|跌|下跌)\s*(\d+(?:\.\d+)?)\s*%|(?:up|rise|gain|above|涨|上涨)\s*(\d+(?:\.\d+)?)\s*%/i);
  if (pctMatch) {
    const base = Number(ladder.base_value);
    if (pctMatch[1] && pctMatch[2]) {
      const sign = pctMatch[1] === "-" ? -1 : 1;
      return base * (1 + (sign * Number(pctMatch[2])) / 100);
    }
    if (pctMatch[3]) return base * (1 - Number(pctMatch[3]) / 100);
    if (pctMatch[4]) return base * (1 + Number(pctMatch[4]) / 100);
  }

  // 2. Explicit level like ">= 0.085", "above 0.04", "0.045 τ", "25000 tao"
  const stripped = q
    .replace(/\b(?:sn|subnet)\s*#?\s*\d{1,3}\b/gi, " ")
    .replace(/#\d{1,3}\b/g, " ")
    .replace(/\b(?:6|24)\s*h(?:our)?s?\b/gi, " ")
    .replace(/(?:6|24)小时/g, " ");
  const numMatch = stripped.match(/(?:>=|<=|>|<|above|below|at|reach|hit|到|超过|高于|低于)?\s*(\d+(?:\.\d+)?)\s*(?:τ|tao)?/i);
  if (numMatch) {
    const rawVal = Number(numMatch[1]);
    if (Number.isFinite(rawVal) && rawVal > 0) {
      const scaled = rawVal * 1e9;
      const base = Number(ladder.base_value);
      // Only treat as threshold if within a plausible 0.1x..10x band of base_value
      if (base > 0 && scaled >= base * 0.1 && scaled <= base * 10) {
        return scaled;
      }
    }
  }
  return null;
}

export function buildSuggestions(round: RoundView, names: Record<string, string>): string[] {
  const subnets = subnetsOf(round);
  if (subnets.length === 0) return [];
  const first = nameOf(names, subnets[0].netuid);
  const second = subnets[1] ? nameOf(names, subnets[1].netuid) : null;

  // Pick the subnet with biggest moving_price gap for the first suggestion
  let moverName = first;
  let maxGap = -1;
  for (const s of subnets) {
    const l = s.ladders["moving_price:86400"];
    if (!l) continue;
    const gap = Math.abs(publishedBp(l, 2) - l.rungs[2].reference_bp);
    if (gap > maxGap) {
      maxGap = gap;
      moverName = nameOf(names, s.netuid);
    }
  }

  return [
    `Will ${moverName} stay above open in 24h?`,
    "Highest deregistration risk subnets",
    ...(second ? [`Compare ${first} vs ${second}`] : []),
    "Where do miners disagree most?",
  ];
}

export function answerOracleQuery(rawQuery: string, round: RoundView, names: Record<string, string>): OracleAnswer {
  const query = rawQuery.trim();
  const lower = query.toLowerCase();
  const subnets = subnetsOf(round);
  const mentioned = findMentionedSubnets(query, round, names);

  // Intent 1: Compare two subnets
  if (mentioned.length >= 2 && (/\b(?:vs|versus|compare|or|between)\b|对比|比较|和/.test(lower) || mentioned.length === 2)) {
    const buildSide = (netuid: number): CompareSide => {
      const sub = subnets.find((s) => s.netuid === netuid)!;
      const mp = sub.ladders["moving_price:86400"];
      const em = sub.ladders["tao_in_emission:21600"] ?? sub.ladders["tao_in_emission:86400"];
      const res = sub.ladders["tao_reserve:86400"];
      const priceAbovePct = mp ? publishedBp(mp, 2) / 100 : null;
      const priceEdgePts = mp ? (publishedBp(mp, 2) - mp.rungs[2].reference_bp) / 100 : null;
      return {
        netuid,
        subnetName: nameOf(names, netuid),
        priceAbovePct,
        priceEdgePts,
        emissionAbovePct: em ? publishedBp(em, 2) / 100 : null,
        reserveAbovePct: res ? publishedBp(res, 2) / 100 : null,
        selection: { netuid, family: mp ? "moving_price:86400" : Object.keys(sub.ladders)[0], rung: 2 },
      };
    };
    return {
      kind: "compare",
      query,
      sides: [buildSide(mentioned[0]), buildSide(mentioned[1])],
    };
  }

  // Intent 2: Top deregistration / downside risk ranking (when no single subnet named)
  if (mentioned.length === 0 && /(?:dereg|risk|safest|drop|downside|worst|crash|danger|风险|下跌|注销|最危险|最安全)/.test(lower)) {
    const safest = /safest|safe|最安全|最稳/.test(lower);
    const items: RankedItem[] = subnets
      .map((s) => {
        const l = s.ladders["moving_price:86400"];
        if (!l) return null;
        const pDrop08 = 100 - publishedBp(l, 1) / 100;
        const pBelowOpen = 100 - publishedBp(l, 2) / 100;
        return {
          netuid: s.netuid,
          subnetName: nameOf(names, s.netuid),
          family: "moving_price:86400",
          rung: 1,
          headline: `SN ${s.netuid} · ${nameOf(names, s.netuid)}`,
          metricValue: `${pDrop08.toFixed(1)}% drop risk`,
          subValue: `${pBelowOpen.toFixed(1)}% P(below open) · 24h`,
          tone: pDrop08 >= 35 ? "bad" : pDrop08 >= 20 ? "warn" : "good",
          selection: { netuid: s.netuid, family: "moving_price:86400", rung: 1 },
          sortKey: pDrop08,
        };
      })
      .filter((x): x is RankedItem & { sortKey: number } => x !== null)
      .sort((a, b) => (safest ? a.sortKey - b.sortKey : b.sortKey - a.sortKey))
      .slice(0, 4);

    return {
      kind: "risks",
      query,
      title: safest ? "Lowest 24h moving-price downside risk" : "Highest 24h moving-price downside risk",
      subtitle: `Ranked across all ${subnets.length} subnets in round ${round.index} by P(moving price drops >0.8σ). Click any card to inspect.`,
      items,
    };
  }

  // Intent 3: Biggest miner edge / disagreement / emission movers
  if (mentioned.length === 0 && /(?:disagree|edge|mover|shift|alpha|strongest|biggest|best|top|emission|reserve|分歧|异动|排放|机会|最强)/.test(lower)) {
    const onlyEmission = /emission|yield|排放|收益/.test(lower);
    const onlyReserve = /reserve|liquidity|储备|流动性/.test(lower);
    const candidates: (RankedItem & { gap: number })[] = [];
    for (const s of subnets) {
      for (const fam of FAMILIES) {
        if (onlyEmission && fam.metric !== "tao_in_emission") continue;
        if (onlyReserve && fam.metric !== "tao_reserve") continue;
        const l = s.ladders[fam.key];
        if (!l) continue;
        const oraclePct = publishedBp(l, 2) / 100;
        const refPct = l.rungs[2].reference_bp / 100;
        const delta = oraclePct - refPct;
        candidates.push({
          netuid: s.netuid,
          subnetName: nameOf(names, s.netuid),
          family: fam.key,
          rung: 2,
          headline: `SN ${s.netuid} · ${nameOf(names, s.netuid)}`,
          metricValue: `${signed(delta)} pts`,
          subValue: `${fam.short} · ${oraclePct.toFixed(1)}% vs ${refPct.toFixed(1)}% ref`,
          tone: delta >= 0 ? "good" : "warn",
          selection: { netuid: s.netuid, family: fam.key, rung: 2 },
          gap: Math.abs(delta),
        });
      }
    }
    candidates.sort((a, b) => b.gap - a.gap);
    const picked: RankedItem[] = [];
    for (const c of candidates) {
      if (picked.length >= 4) break;
      if (picked.some((p) => p.netuid === c.netuid)) continue;
      picked.push(c);
    }
    return {
      kind: "edge",
      query,
      title: onlyEmission ? "Strongest emission shifts vs baseline" : onlyReserve ? "Strongest TAO reserve flows vs baseline" : "Largest oracle edge vs public baseline",
      subtitle: `Subnets in round ${round.index} where miners moved the calibrated probability furthest from the reference. Click to load.`,
      items: picked,
    };
  }

  // Intent 4: Specific subnet forecast (direct sync to dashboard!)
  if (mentioned.length >= 1) {
    const netuid = mentioned[0];
    const sub = subnets.find((s) => s.netuid === netuid)!;
    const desiredFamily = detectFamily(query);
    const family = sub.ladders[desiredFamily] ? desiredFamily : Object.keys(sub.ladders)[0];
    const ladder = sub.ladders[family];
    const direction = detectDirection(query);
    const explicit = parseExplicitThreshold(query, ladder);
    const defaultRung = direction === "below" && /(?:tail|crash|severe|big|暴跌|大跌)/.test(lower) ? 1 : 2;
    const thresholdRaw = explicit ?? Number(ladder.rungs[defaultRung].threshold);
    const interp = interpolateLadder(ladder, thresholdRaw);
    const oraclePct = direction === "below" ? 100 - interp.oraclePct : interp.oraclePct;
    const refPct = direction === "below" ? 100 - interp.refPct : interp.refPct;

    return {
      kind: "forecast",
      query,
      netuid,
      subnetName: nameOf(names, netuid),
      family,
      rung: interp.nearestRung,
      direction,
      thresholdRaw,
      interpolated: interp.interpolated,
      oraclePct,
      refPct,
      edgePts: oraclePct - refPct,
      resolvesAt: ladder.resolves_at,
      sealed: ladder.rungs[interp.nearestRung].oracle_bp === null,
      selection: { netuid, family, rung: interp.nearestRung },
    };
  }

  return {
    kind: "unknown",
    query,
    hint: `Try naming one of the ${subnets.length} covered subnets (e.g. "${nameOf(names, subnets[0]?.netuid ?? 64)} 24h moving price", "Compare SN ${subnets[0]?.netuid ?? 64} vs SN ${subnets[1]?.netuid ?? 51}"), or ask for "highest deregistration risk" / "biggest miner edge".`,
  };
}

export function formatForecastSentence(ans: ForecastAnswer): string {
  const meta = FAMILY[ans.family];
  const dirText = ans.direction === "below" ? "fall below" : "be at or above";
  return `TaoTell estimates a ${ans.oraclePct.toFixed(1)}% probability that SN ${ans.netuid} (${ans.subnetName}) ${meta.noun} will ${dirText} ${val(ans.thresholdRaw, ans.family)} by ${when(ans.resolvesAt)} (${signed(ans.edgePts)} pts vs ${ans.refPct.toFixed(1)}% public baseline).`;
}
