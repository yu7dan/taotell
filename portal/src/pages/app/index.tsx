import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { defaultSelection, type AskSelection } from "../../ask/Ask";
import { useApp } from "../../lib/app";
import { dataUrl, latestReadable, useData, useJson, useRound, useSubnets, type RoundView, type Source, type Summary } from "../../lib/data";
import { countdown, FAMILIES, thousands, when } from "../../lib/format";
import { escapeHtml } from "../../ui/feedback";
import { Icon, type IconName } from "../../ui/icons";
import { AskView } from "./ask";
import { Forecasts } from "./forecasts";
import { Miners } from "./miners";
import { Radar } from "./radar";
import { plural, unscored, useLateSeals, type Season, type Shared } from "./shared";
import { Simulator } from "./simulator";
import { Verify } from "./verify";

/* The app: one page, five tools. Each tool keeps its state while another is open. */

const TABS: { key: string; label: string; icon: IconName }[] = [
  { key: "forecasts", label: "Forecasts", icon: "chart" },
  { key: "radar", label: "Radar", icon: "radar" },
  { key: "ask", label: "Ask", icon: "ask" },
  { key: "miners", label: "Miners", icon: "users" },
  { key: "simulator", label: "Simulator", icon: "swords" },
  { key: "verify", label: "Verify", icon: "shield" },
];

const pad = (index: number) => String(index).padStart(5, "0");

/** One line about the latest live round, and the sentence behind it. */
function liveStatus(live: Summary, now: number): { text: ReactNode; tipHtml: string } | null {
  const row = live.rounds[live.rounds.length - 1];
  if (!row) return null;
  const head = `<b>Round ${row.index}${row.index === 0 ? ", the first of the live season" : " of the live season"}.</b><br>`;
  if (row.phase === "scheduled")
    return { text: <>round {row.index} · opens {when(row.opens_at)}</>, tipHtml: `${head}It opens at ${escapeHtml(when(row.opens_at))}.` };
  if (row.phase === "open") {
    const left = Date.parse(row.closes_at) - now;
    return {
      text: (
        <>
          round {row.index} · <b>sealing</b>
          {left > 0 && <> · {countdown(left)}</>}
        </>
      ),
      tipHtml: `${head}Miners are sealing their sheets. Only sheets in the state of the close block are read; sealing closes at ${escapeHtml(when(row.closes_at))}.`,
    };
  }
  const sealed = row.sealed ?? 0;
  const sheets = `${sealed} ${plural(sealed, "sheet was", "sheets were")} on chain at the close block.`;
  if (row.phase === "sealed")
    return {
      text: (
        <>
          round {row.index} · <b>sealed</b> · {sealed} {plural(sealed, "sheet", "sheets")}
        </>
      ),
      tipHtml: `${head}${sheets} The beacon unlocks them at ${escapeHtml(when(row.reveals_at))}.`,
    };
  const admitted = row.admitted ?? 0;
  const reasons = Object.values(row.rejected ?? {});
  const unique = [...new Set(reasons)];
  const rejectedText = reasons.length
    ? `, ${reasons.length} ${plural(reasons.length, "was", "were")} rejected${unique.length === 1 ? ` (${escapeHtml(unique[0])})` : ""}`
    : "";
  return {
    text: (
      <>
        round {row.index} · <b>{admitted} admitted</b> · {reasons.length} rejected
      </>
    ),
    tipHtml: `${head}${sheets} ${admitted} opened and ${plural(admitted, "was", "were")} admitted${rejectedText}.`,
  };
}

/** Days of mainnet state behind the replay: from the first history block of round 0 to the last close. */
function useReplayDays(replay: Summary | null): number | null {
  const config = useJson<{ factory?: { lookback_rounds?: number } }>("/data/replay/bundle/config.json", false).data;
  if (!replay || !replay.rounds.length) return null;
  const lookback = config?.factory?.lookback_rounds;
  if (lookback === undefined) return null;
  const from = Date.parse(replay.schedule.genesis) - lookback * replay.schedule.period_hours * 3600e3;
  const to = Date.parse(replay.rounds[replay.rounds.length - 1].closes_at);
  const days = Math.floor((to - from) / 86400e3);
  return days > 0 ? days : null;
}

/** False for the one render in which `key` has just changed, before the hooks that fetch by it have let go of what they held. */
function useSettled(key: string): boolean {
  const [seen, setSeen] = useState(key);
  useEffect(() => setSeen(key), [key]);
  return seen === key;
}

export function AppPage({ view }: { view: string }) {
  const { location, navigate } = useApp();
  const { source, setSource, summary, live, replay, names, now } = useData();
  const active = TABS.some((tab) => tab.key === view) ? view : "forecasts";

  // a view is mounted the first time it is opened and then kept, so a result survives a tab switch
  const [seen, setSeen] = useState<string[]>([active]);
  useEffect(() => setSeen((previous) => (previous.includes(active) ? previous : [...previous, active])), [active]);

  const query = location.query.toString();
  const go = useCallback((key: string) => navigate(`/app/${key}${query ? `?${query}` : ""}`), [navigate, query]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = document.activeElement as HTMLElement | null;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      if (target && (/INPUT|TEXTAREA|SELECT/.test(target.tagName) || target.isContentEditable)) return;
      const tab = TABS[Number(event.key) - 1];
      if (tab) go(tab.key);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [go]);

  /* the round in view: the latest readable one unless the visitor stepped to another */
  const readable = useMemo(() => summary.rounds.filter((row) => row.phase === "revealed" || row.phase === "resolved").map((row) => row.index), [summary.rounds]);
  const latest = latestReadable(summary);
  const [picked, setPicked] = useState<{ source: Source; index: number } | null>(null);
  const index = picked && picked.source === source && readable.includes(picked.index) ? picked.index : latest;
  const fetched = useRound(source, index);
  // a hook that changes address still holds the previous file for one render; never show that as this one
  const settled = useSettled(`${source}:${index}`);
  const loaded = settled ? fetched : { data: null, error: null };
  // the previous round stays on screen while another one of the same source loads
  const [held, setHeld] = useState<{ source: Source; round: RoundView } | null>(null);
  useEffect(() => {
    if (loaded.data) setHeld({ source, round: loaded.data });
  }, [loaded.data, source]);
  const round = loaded.data ?? (held?.source === source ? held.round : null);
  const subnetsFile = useSubnets(source);
  const sameSource = useSettled(source);
  const subnets = sameSource ? subnetsFile.data : null;

  /* the live season before its first scored epoch */
  const waiting = source === "live" && unscored(summary);
  const firstIndex = summary.rounds[0]?.index ?? null;
  const firstView = useRound(source, waiting && firstIndex !== null && firstIndex !== index ? firstIndex : null);
  const latestView = waiting && loaded.data && loaded.data.index === index ? loaded.data : null;
  const sealedDoc = useJson<{ sealed?: Record<string, { commit_block?: number }> }>(waiting && index !== null ? dataUrl(source, `bundle/rounds/${pad(index)}/sealed.json`) : null, false);
  const late = useLateSeals(source, latestView, summary.miners);
  const season = useMemo<Season | null>(() => {
    if (!waiting) return null;
    const commits: Record<string, number> = {};
    for (const [hotkey, seal] of Object.entries((sameSource && sealedDoc.data?.sealed) || {})) if (seal.commit_block) commits[hotkey] = seal.commit_block;
    return { first: firstIndex === index ? latestView : sameSource ? firstView.data : null, latest: latestView, late, commits };
  }, [waiting, firstIndex, index, latestView, sameSource, firstView.data, late, sealedDoc.data]);

  /* what the Ask console is pointed at; Forecasts can set it */
  const [selection, setSelection] = useState<AskSelection | null>(null);
  const fallback = useMemo(() => (round ? defaultSelection(round) : null), [round]);
  const ask = useCallback(
    (target: Partial<AskSelection> & { netuid: number }) => {
      setSelection((current) => ({ family: FAMILIES[0].key, rung: 2, ...(current ?? fallback ?? {}), ...target }));
      go("ask");
    },
    [go, fallback],
  );

  const replayDays = useReplayDays(replay);
  const setRound = useCallback((next: number) => setPicked({ source, index: next }), [source]);
  const toReplay = useCallback(() => setSource("replay"), [setSource]);
  const roundError = loaded.error;
  const pending = !loaded.data && !loaded.error && round !== null;
  const subnetRows = subnets?.subnets ?? null;
  // the clock is not part of this: the views are memoised and only the ones that show a countdown take `now`
  const shared = useMemo<Shared>(
    () => ({ source, summary, names, index, latest, readable, round, roundError, pending, subnets: subnetRows, season, replayDays, setRound, ask, toReplay }),
    [source, summary, names, index, latest, readable, round, roundError, pending, subnetRows, season, replayDays, setRound, ask, toReplay],
  );
  const clock = season ? now : 0;
  const hour = Math.floor(now / 3600e3) * 3600e3;

  const status = live ? liveStatus(live, now) : null;
  const started = live ? new Date(live.schedule.genesis).toLocaleString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" }) : null;
  const sourceTip =
    "<b>Which data the app shows.</b><br>" +
    `Replay: ${replayDays ? `${replayDays} days of ` : ""}mainnet state through the deployed engine` +
    (replay ? ` (${thousands(replay.rounds.length)} rounds).` : ".") +
    (live && started ? ` Live: the ${live.scoring_network === "test" ? "testnet" : escapeHtml(live.scoring_network)} season, which started on ${started}.` : " Live: the testnet season.");

  const on = (key: string) => seen.includes(key) || key === active;
  return (
    <>
      <div className="app-bar">
        <div className="wrap-wide app-bar-in">
          <div className="tabs" role="tablist" aria-label="Tools">
            {TABS.map((tab, position) => (
              <button key={tab.key} type="button" className="tab" role="tab" aria-selected={tab.key === active} onClick={() => go(tab.key)}>
                <Icon name={tab.icon} />
                {tab.label}
                <span className="kbd">{position + 1}</span>
              </button>
            ))}
          </div>
          <div className="app-status">
            {status && (
              <span className="chip" data-tip={status.tipHtml}>
                <span className="dot live" />
                {status.text}
              </span>
            )}
            <div className="seg seg-mono" role="group" aria-label="Data source" data-tip={sourceTip}>
              <button type="button" aria-pressed={source === "replay"} onClick={() => setSource("replay")}>
                mainnet replay
              </button>
              <button type="button" aria-pressed={source === "live"} onClick={() => setSource("live")}>
                live season
              </button>
            </div>
          </div>
        </div>
      </div>

      <main className="wrap-wide app-main">
        <section className={`view${active === "forecasts" ? " is-on" : ""}`} data-view="forecasts">
          {on("forecasts") && <Forecasts app={shared} now={clock} />}
        </section>
        <section className={`view${active === "radar" ? " is-on" : ""}`} data-view="radar">
          {on("radar") && <Radar app={shared} />}
        </section>
        <section className={`view${active === "ask" ? " is-on" : ""}`} data-view="ask">
          {on("ask") && <AskView app={shared} hour={hour} selection={selection ?? fallback} onSelect={setSelection} />}
        </section>
        <section className={`view${active === "miners" ? " is-on" : ""}`} data-view="miners">
          {on("miners") && <Miners app={shared} now={clock} />}
        </section>
        <section className={`view${active === "simulator" ? " is-on" : ""}`} data-view="simulator">
          {on("simulator") && <Simulator />}
        </section>
        <section className={`view${active === "verify" ? " is-on" : ""}`} data-view="verify">
          {on("verify") && <Verify app={shared} />}
        </section>
      </main>
    </>
  );
}
