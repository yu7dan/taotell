import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { familyKey, nameOf, type Ladder, type RoundView, type Source, type SubnetRow } from "../lib/data";
import { FAMILIES, FAMILY, RUNG_MULTIPLES, signed, val, when } from "../lib/format";
import { clamp, CopyButton, Scale, Seg, useTweens } from "../ui/feedback";
import { BrandIcon } from "../ui/brandIcons";
import { Icon } from "../ui/icons";

/** What the console is pointed at. */
export interface AskSelection {
  netuid: number;
  family: string;
  /** 0..4, the level along the ladder */
  rung: number;
}

type Tab = "curl" | "js" | "mcp";

const published = (ladder: Ladder, index: number) => ladder.rungs[index].oracle_bp ?? ladder.rungs[index].reference_bp;
const percent = (bp: number, digits = 1) => (bp / 100).toFixed(digits);

/** Subnets of a round, largest emission first, each with its ladders by family. */
export function subnetsOf(round: RoundView): { netuid: number; ladders: Record<string, Ladder> }[] {
  const byNetuid = new Map<number, Record<string, Ladder>>();
  for (const ladder of round.ladders) {
    const slot = byNetuid.get(ladder.netuid) ?? {};
    slot[familyKey(ladder.metric, ladder.horizon)] = ladder;
    byNetuid.set(ladder.netuid, slot);
  }
  const emission = (ladders: Record<string, Ladder>) => Number(ladders["tao_in_emission:86400"]?.base_value ?? ladders["tao_in_emission:21600"]?.base_value ?? 0);
  return [...byNetuid.entries()].map(([netuid, ladders]) => ({ netuid, ladders })).sort((a, b) => emission(b.ladders) - emission(a.ladders));
}

export function defaultSelection(round: RoundView): AskSelection {
  // open on the ladder where the miners moved the oracle furthest from the base rate
  let best: AskSelection = { netuid: round.ladders[0]?.netuid ?? 0, family: FAMILIES[0].key, rung: 2 };
  let gap = -1;
  for (const ladder of round.ladders) {
    if (ladder.metric !== "moving_price") continue;
    ladder.rungs.forEach((rung, index) => {
      const distance = Math.abs((rung.oracle_bp ?? rung.reference_bp) - rung.reference_bp);
      if (distance > gap) {
        gap = distance;
        best = { netuid: ladder.netuid, family: familyKey(ladder.metric, ladder.horizon), rung: index };
      }
    });
  }
  return best;
}

export function Ask({
  round,
  source,
  names,
  skill,
  selection,
  onSelect,
}: {
  round: RoundView;
  source: Source;
  names: Record<string, string>;
  /** per-subnet track record, for "error removed on this subnet" */
  skill?: SubnetRow[];
  selection: AskSelection;
  onSelect: (next: AskSelection) => void;
}) {
  const subnets = useMemo(() => subnetsOf(round), [round]);
  const [filter, setFilter] = useState("");
  const [tab, setTab] = useState<Tab>("curl");
  const root = useRef<HTMLDivElement>(null);
  const filterInput = useRef<HTMLInputElement>(null);

  const subnet = subnets.find((item) => item.netuid === selection.netuid) ?? subnets[0];
  const family = subnet?.ladders[selection.family] ? selection.family : Object.keys(subnet?.ladders ?? {})[0];
  const ladder = subnet?.ladders[family];
  const rung = clamp(selection.rung, 0, 4);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      const node = root.current;
      if (event.key !== "/" || !node || /INPUT|TEXTAREA|SELECT/.test((document.activeElement as HTMLElement | null)?.tagName ?? "")) return;
      const box = node.getBoundingClientRect();
      if (box.top < window.innerHeight && box.bottom > 0) {
        event.preventDefault();
        filterInput.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const target = useMemo(() => (ladder ? [...ladder.rungs.map((_, index) => published(ladder, index)), ...ladder.rungs.map((r) => r.reference_bp)] : []), [ladder]);
  const shown = useTweens(target);

  if (!subnet || !ladder) return <div className="empty" style={{ margin: 18 }}><b>This round has no ladders yet</b>Questions appear when the round opens.</div>;

  const meta = FAMILY[family];
  const oracle = shown.slice(0, 5);
  const reference = shown.slice(5);
  const sealed = ladder.rungs[rung].oracle_bp === null;
  const base = Number(ladder.base_value);
  const level = Number(ladder.rungs[rung].threshold);
  const move = ((level - base) / base) * 100;
  const oraclePct = published(ladder, rung) / 100;
  const referencePct = ladder.rungs[rung].reference_bp / 100;
  const record = skill?.find((row) => row.netuid === subnet.netuid);
  const removed = record?.oracle_brier && record.reference_brier ? (1 - record.oracle_brier / record.reference_brier) * 100 : null;

  const visible = subnets.filter((item) => {
    const query = filter.trim().toLowerCase();
    return !query || nameOf(names, item.netuid).toLowerCase().includes(query) || String(item.netuid).includes(query);
  });
  const pick = (netuid: number) => onSelect({ netuid, family, rung });
  const onListKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const at = visible.findIndex((item) => item.netuid === subnet.netuid);
    const next = visible[clamp(at + (event.key === "ArrowDown" ? 1 : -1), 0, visible.length - 1)];
    if (!next) return;
    pick(next.netuid);
    requestAnimationFrame(() => root.current?.querySelector<HTMLButtonElement>(`[data-netuid="${next.netuid}"]`)?.focus());
  };
  const onMainKey = (event: KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    onSelect({ netuid: subnet.netuid, family, rung: clamp(rung + (event.key === "ArrowRight" ? 1 : -1), 0, 4) });
  };

  const request = requestOf({ netuid: subnet.netuid, family, level, ladder, rung, round: round.index, source, tab, sealed });

  return (
    <div className="ask" ref={root}>
      <div className="ask-col">
        <div className="ask-step">
          <span className="n">1</span>
          <span>Subnet</span>
          <span className="sp" />
          <span className="micro">by emission</span>
        </div>
        <label className="field">
          <Icon name="search" />
          <input ref={filterInput} placeholder="Filter" aria-label="Filter subnets" value={filter} onChange={(event) => setFilter(event.target.value)} />
          <span className="kbd">/</span>
        </label>
        <div className="sn-list" role="listbox" aria-label="Subnets" onKeyDown={onListKey}>
          {visible.map((item) => {
            const own = item.ladders[family];
            return (
              <button key={item.netuid} type="button" className="sn" role="option" aria-selected={item.netuid === subnet.netuid} data-netuid={item.netuid} onClick={() => pick(item.netuid)}>
                <span className="id">{item.netuid}</span>
                <span className="nm">{nameOf(names, item.netuid)}</span>
                <span className="pv num">{own ? `${percent(published(own, 2), 0)}%` : "–"}</span>
              </button>
            );
          })}
          {visible.length === 0 && (
            <div className="small faint" style={{ padding: "18px 10px" }}>
              No subnet matches “{filter}”. Rounds cover the 16 subnets with the most emission.
            </div>
          )}
        </div>
      </div>

      <div className="ask-col" tabIndex={0} onKeyDown={onMainKey} aria-label="Question and answer. Use left and right arrows to move the level.">
        <div className="ask-step">
          <span className="n">2</span>
          <span>Question</span>
          <span className="sp" />
          <span className="micro">
            round {round.index} · {meta.hz}
          </span>
        </div>
        <Seg
          label="Metric"
          value={family}
          options={FAMILIES.filter((item) => subnet.ladders[item.key]).map((item) => ({ value: item.key, label: item.short }))}
          onChange={(next) => onSelect({ netuid: subnet.netuid, family: next, rung })}
        />
        <p className="ask-q">
          Will <b>{nameOf(names, subnet.netuid)}</b>’s {meta.noun} be at or above <span className="thr">{val(level, family)}</span> on <b>{when(ladder.resolves_at)}</b>?
        </p>
        <div className="ask-meta">
          SN {subnet.netuid} · at the open {val(base, family)} · this level is {move === 0 ? "unchanged" : `${signed(move, 2)}%`} · resolves by one storage read
        </div>
        <div className="ask-answer">
          <div>
            <div className="micro" style={{ marginBottom: 12 }}>
              {sealed ? "Public reference" : "Oracle"}
            </div>
            <div className="ask-big num">
              <span>{percent(oracle[rung] ?? published(ladder, rung))}</span>
              <sup>%</sup>
            </div>
          </div>
          <div className="ask-side num">
            <div>
              <b>{referencePct.toFixed(1)}%</b>public reference
            </div>
            {sealed ? (
              <div>
                <b style={{ color: "var(--warn)" }}>sealed</b>miners’ sheets are not scored yet
              </div>
            ) : (
              <div>
                <b style={{ color: Math.abs(oraclePct - referencePct) < 0.05 ? "var(--ink-3)" : "var(--accent-ink)" }}>{signed(oraclePct - referencePct)} pts</b>the miners moved it
              </div>
            )}
            {removed !== null && (
              <div>
                <b>{signed(removed)}%</b>error removed on this subnet
              </div>
            )}
          </div>
        </div>
        <Scale oracle={oraclePct} reference={referencePct} labels tipHtml="<b>The probability scale.</b><br>Needle: the oracle. Ring: the public reference every miner has to beat." />
        <div className="ladder">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", margin: "26px 0 8px", gap: 12, flexWrap: "wrap" }}>
            <span className="micro">Five levels, one distribution</span>
            <span className="legend">
              <span>
                <i />
                oracle
              </span>
              <span>
                <i className="ref" />
                reference
              </span>
            </span>
          </div>
          <LadderChart ladder={ladder} family={family} oracle={oracle} reference={reference} rung={rung} onRung={(next) => onSelect({ netuid: subnet.netuid, family, rung: next })} />
        </div>
      </div>

      <div className="ask-col ask-use">
        <div className="ask-step">
          <span className="n">3</span>
          <span>Use it</span>
          <span className="sp" />
          <span className="tag is-good">no key</span>
        </div>
        <Seg
          mono
          label="Client"
          value={tab}
          options={[
            { value: "curl", label: <><BrandIcon name="curl" size={13} />curl</> },
            { value: "js", label: <><BrandIcon name="javascript" size={13} />fetch</> },
            { value: "mcp", label: <><BrandIcon name="mcp" size={13} />MCP</> },
          ]}
          onChange={setTab}
        />
        <div className="code">
          <CopyButton text={request.text} />
          <pre>{request.node}</pre>
        </div>
      </div>
    </div>
  );
}

function LadderChart({
  ladder,
  family,
  oracle,
  reference,
  rung,
  onRung,
}: {
  ladder: Ladder;
  family: string;
  oracle: number[];
  reference: number[];
  rung: number;
  onRung: (rung: number) => void;
}) {
  const W = 620, H = 210, L = 34, R = 12, T = 12, B = 44;
  const x = (index: number) => L + ((RUNG_MULTIPLES[index] + 2.5) / 5) * (W - L - R);
  const y = (bp: number) => T + (1 - bp / 10000) * (H - T - B);
  const line = (values: number[]) => values.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join(" ");
  const base = Number(ladder.base_value);
  const move = (index: number) => {
    const change = ((Number(ladder.rungs[index].threshold) - base) / base) * 100;
    return `${change > 0 ? "+" : change < 0 ? "−" : ""}${Math.abs(change).toFixed(Math.abs(change) < 10 ? 1 : 0)}%`;
  };
  if (oracle.length < 5) return null;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Probability that the value ends at or above each of five levels">
      <defs>
        <linearGradient id="ladder-area" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2563eb" stopOpacity=".20" />
          <stop offset="1" stopColor="#2563eb" stopOpacity="0" />
        </linearGradient>
      </defs>
      {[0, 5000, 10000].map((grid) => (
        <g key={grid}>
          <line x1={L} x2={W - R} y1={y(grid)} y2={y(grid)} stroke="var(--line)" />
          <text x={L - 8} y={y(grid) + 3.5} textAnchor="end" fontSize="10" fill="var(--ink-3)">
            {grid / 100}
          </text>
        </g>
      ))}
      <line x1={x(rung)} x2={x(rung)} y1={T} y2={H - B} stroke="var(--accent-line)" strokeDasharray="2 3" />
      <path d={`${line(oracle)} L${x(4)} ${y(0)} L${x(0)} ${y(0)} Z`} fill="url(#ladder-area)" />
      <path d={line(reference)} fill="none" stroke="var(--ref)" strokeWidth="1.5" strokeDasharray="4 4" />
      <path d={line(oracle)} fill="none" stroke="var(--oracle)" strokeWidth="2.2" strokeLinejoin="round" />
      {reference.map((value, index) => (
        <circle key={`r${index}`} cx={x(index)} cy={y(value)} r="3" fill="var(--s1)" stroke="var(--ref)" strokeWidth="1.5" />
      ))}
      {oracle.map((value, index) => (
        <circle key={`o${index}`} cx={x(index)} cy={y(value)} r={index === rung ? 6 : 4.5} fill="var(--oracle)" stroke="var(--s1)" strokeWidth="2" />
      ))}
      <text x={x(rung) + (rung === 4 ? -10 : 11)} y={clamp(y(oracle[rung]) - 11, 12, H - B - 6)} textAnchor={rung === 4 ? "end" : "start"} fontSize="11.5" fill="var(--ink)" fontWeight="600">
        {percent(oracle[rung])}%
      </text>
      {RUNG_MULTIPLES.map((_, index) => (
        <g key={index} className="hit" onClick={() => onRung(index)}>
          <rect x={x(index) - 50} y="0" width="100" height={H} fill="transparent" />
          <text x={x(index)} y={H - 24} textAnchor="middle" fontSize="11" fill={index === rung ? "var(--accent-ink)" : "var(--ink-3)"}>
            {move(index)}
          </text>
          <text x={x(index)} y={H - 9} textAnchor="middle" fontSize="9.5" fill={index === rung ? "var(--ink)" : "var(--ink-4)"}>
            {val(ladder.rungs[index].threshold, family, false)}
          </text>
        </g>
      ))}
    </svg>
  );
}

/** The request that produces the number on screen, as plain text (for the clipboard) and as highlighted markup. */
function requestOf(input: {
  netuid: number;
  family: string;
  level: number;
  ladder: Ladder;
  rung: number;
  round: number;
  source: Source;
  tab: Tab;
  sealed: boolean;
}): { text: string; node: ReactNode } {
  const meta = FAMILY[input.family];
  const host = `${window.location.origin}/api`;
  const level = meta.digits === 0 ? (input.level / 1e9).toFixed(0) : (input.level / 1e9).toFixed(9).replace(/0+$/, "").replace(/\.$/, "");
  const extra = input.source === "replay" ? "&source=replay" : "";
  const probability = ((input.ladder.rungs[input.rung].oracle_bp ?? input.ladder.rungs[input.rung].reference_bp) / 10000).toFixed(3);
  const reference = (input.ladder.rungs[input.rung].reference_bp / 10000).toFixed(3);
  const K = ({ children }: { children: ReactNode }) => <span className="k">{children}</span>;
  const S = ({ children }: { children: ReactNode }) => <span className="s">{children}</span>;
  const N = ({ children }: { children: ReactNode }) => <span className="n">{children}</span>;
  const C = ({ children }: { children: ReactNode }) => <span className="c">{children}</span>;

  const body = (
    <>
      <span className="p">{"{"}</span>
      {"\n  "}
      <K>"probability"</K>: <N>{probability}</N>,{"\n  "}
      <K>"reference"</K>: <N>{reference}</N>,{"\n  "}
      <K>"sealed"</K>: <N>{String(input.sealed)}</N>,{"\n  "}
      <K>"round"</K>: <N>{input.round}</N>,{"\n  "}
      <K>"resolves_at"</K>: <S>"{input.ladder.resolves_at}"</S>,{"\n  "}
      <K>"ladder"</K>: <span className="p">[</span>
      {input.ladder.rungs.map((item, index) => (
        <span key={item.id} className={index === input.rung ? "hl" : "c"}>
          {"\n    "}
          {`{ "at_or_above": ${(Number(item.threshold) / 1e9).toFixed(meta.digits === 0 ? 0 : 6)},`}
          {"\n      "}
          {`"probability": ${item.oracle_bp === null ? "null" : (item.oracle_bp / 10000).toFixed(2)} }${index < 4 ? "," : ""}`}
        </span>
      ))}
      {"\n  "}
      <span className="p">]</span>
      {"\n"}
      <span className="p">{"}"}</span>
    </>
  );

  if (input.tab === "curl") {
    const text = `curl "${host}/forecast?netuid=${input.netuid}&metric=${meta.metric}&horizon=${meta.hz}&at_or_above=${level}${extra}"`;
    return {
      text,
      node: (
        <>
          <C># no key, no wallet</C>
          {"\n"}API=<S>{host}</S>
          {"\n"}
          <span className="hl">curl</span>{" "}
          <S>
            "$API/forecast?netuid={input.netuid}\{"\n"}&metric={meta.metric}&horizon={meta.hz}\{"\n"}&at_or_above={level}
            {extra}"
          </S>
          {"\n\n"}
          {body}
        </>
      ),
    };
  }
  if (input.tab === "js") {
    const text = `const r = await fetch("${host}/forecast?netuid=${input.netuid}&metric=${meta.metric}&horizon=${meta.hz}&at_or_above=${level}${extra}");\nconst { probability } = await r.json();`;
    return {
      text,
      node: (
        <>
          <K>const</K> api = <S>"{host}"</S>;{"\n"}
          <K>const</K> r = <K>await</K> fetch(api +{"\n  "}
          <S>"/forecast?netuid={input.netuid}"</S> +{"\n  "}
          <S>"&metric={meta.metric}"</S> +{"\n  "}
          <S>"&horizon={meta.hz}"</S> +{"\n  "}
          <S>
            "&at_or_above={level}
            {extra}"
          </S>
          );{"\n"}
          <K>const</K> {"{ probability }"} = <K>await</K> r.json();{"\n"}
          <C>// {probability}</C>
          {"\n\n"}
          {body}
        </>
      ),
    };
  }
  return {
    text: `claude mcp add --transport http taotell ${host}/mcp`,
    node: (
      <>
        <C># give any agent the oracle as a tool</C>
        {"\n"}
        <span className="hl">claude mcp add</span> --transport http \{"\n  "}taotell \{"\n  "}
        {host}/mcp{"\n\n"}
        <C># tools/call</C>
        {"\n"}
        <span className="p">{"{"}</span>
        {"\n  "}
        <K>"name"</K>: <S>"get_forecast"</S>,{"\n  "}
        <K>"arguments"</K>: <span className="p">{"{"}</span>
        {"\n    "}
        <K>"netuid"</K>: <N>{input.netuid}</N>,{"\n    "}
        <K>"metric"</K>: <S>"{meta.metric}"</S>,{"\n    "}
        <K>"horizon"</K>: <S>"{meta.hz}"</S>,{"\n    "}
        <K>"at_or_above"</K>: <N>{level}</N>
        {input.source === "replay" && (
          <>
            ,{"\n    "}
            <K>"source"</K>: <S>"replay"</S>
          </>
        )}
        {"\n  "}
        <span className="p">{"}"}</span>
        {"\n"}
        <span className="p">{"}"}</span>
        {"\n\n"}
        <C>
          # 6 tools: get_forecast, get_dtao_signals,{"\n"}# list_subnets, get_round, track_record, explain_weight
        </C>
      </>
    ),
  };
}
