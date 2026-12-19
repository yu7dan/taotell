import { Fragment, memo, useEffect, useMemo, useRef, useState } from "react";

import { minerName, useJson, useRound, type Loaded, type RoundView, type Source, type Summary } from "../../lib/data";
import { thousands } from "../../lib/format";
import { escapeHtml, useInView } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { hex, isAdversary, isValidator, littleEndian, ss58PublicKey } from "./shared";

/* Stages 02 and 03 of the round: what was sealed on chain, and what the beacon let in.
   Both describe the live season's latest sealed round, read from the raw bundle. */

interface SealedDoc {
  sealed: Record<string, { ciphertext?: string; commit_block?: number | string }>;
}
interface SheetsDoc {
  sheets: Record<string, number[]>;
}

type Status = "admitted" | "rejected" | "not read" | "sealed";

export interface SealRow {
  hotkey: string;
  uid: number | null;
  name: string;
  role: string;
  adversary: boolean;
  /** block of the commitment, when the bundle records one */
  block: number | null;
  /** on chain at the close block */
  sealed: boolean;
  status: Status;
  reason: string | null;
}

export interface SealData {
  source: Source;
  netuid: number | null;
  round: RoundView | null;
  rows: SealRow[];
  /** nothing to show yet, but it is on its way */
  loading: boolean;
  plain: { name: string; publicKey: number[] | null; answers: number[]; bytes: number } | null;
  cipher: { bytes: string[]; length: number } | null;
}

function latestSealed(summary: Summary | null): number | null {
  if (!summary) return null;
  for (let index = summary.rounds.length - 1; index >= 0; index -= 1) if (summary.rounds[index].sealed !== null) return summary.rounds[index].index;
  return null;
}

const HEADER_BYTES = 2 + 1 + 4 + 32 + 2;
export const sheetBytes = (answers: number): number => HEADER_BYTES + answers;

export function useSealData(live: Summary | null, replay: Summary | null, liveLatest: Loaded<RoundView>): SealData {
  const liveIndex = latestSealed(live);
  const liveLatestIndex = live && live.rounds.length ? live.rounds[live.rounds.length - 1].index : null;
  const reuse = liveIndex !== null && liveIndex === liveLatestIndex;
  const own = useRound("live", reuse ? null : liveIndex);
  const liveRound = reuse ? liveLatest : own;
  // the live season is the subject; the replay stands in only when the live round cannot be read
  const useLive = liveIndex !== null && !(liveRound.error && !liveRound.data);
  const replayIndex = useLive ? null : latestSealed(replay);
  const replayRound = useRound("replay", replayIndex);

  const source: Source = useLive ? "live" : "replay";
  const summary = useLive ? live : replay;
  const round = useLive ? liveRound.data : replayRound.data;
  const index = useLive ? liveIndex : replayIndex;
  const base = index === null ? null : `/data/${source}/bundle/rounds/${String(index).padStart(5, "0")}`;
  const sealedDoc = useJson<SealedDoc>(base && `${base}/sealed.json`, false);
  const sheetsDoc = useJson<SheetsDoc>(base && `${base}/sheets.json`, false);

  return useMemo<SealData>(() => {
    const miners = summary ? summary.miners.filter((miner) => !isValidator(miner)).sort((a, b) => (a.uid ?? 1e9) - (b.uid ?? 1e9)) : [];
    const sealed = round?.sealed ? new Set(round.sealed) : null;
    const admitted = round?.admitted ? new Set(round.admitted) : null;
    const rows: SealRow[] = round
      ? miners.map((miner) => {
          const onChain = sealed ? sealed.has(miner.hotkey) : false;
          const rejection = round.rejected?.[miner.hotkey] ?? null;
          const block = Number(sealedDoc.data?.sealed[miner.hotkey]?.commit_block ?? 0);
          let status: Status = "sealed";
          let reason: string | null = null;
          if (sealed && !onChain) {
            status = "not read";
            reason = "not in the close block’s state";
          } else if (rejection) {
            status = "rejected";
            reason = rejection;
          } else if (admitted?.has(miner.hotkey)) status = "admitted";
          return {
            hotkey: miner.hotkey,
            uid: miner.uid,
            name: minerName(miner),
            role: miner.role ?? "",
            adversary: isAdversary(miner),
            block: onChain && block > 0 ? block : null,
            sealed: onChain,
            status,
            reason,
          };
        })
      : [];

    // the sheet shown in the clear: an admitted, honest miner with the most answers on it
    let plain: SealData["plain"] = null;
    let cipher: SealData["cipher"] = null;
    const sheets = sheetsDoc.data?.sheets;
    if (sheets) {
      let best: { row: SealRow; filled: number } | null = null;
      for (const row of rows) {
        if (row.status !== "admitted" || row.adversary) continue;
        const filled = (sheets[row.hotkey] ?? []).filter((answer) => answer !== 0).length;
        if (filled > 0 && (!best || filled > best.filled)) best = { row, filled };
      }
      if (best) {
        const answers = sheets[best.row.hotkey];
        plain = { name: best.row.name, publicKey: ss58PublicKey(best.row.hotkey), answers, bytes: sheetBytes(answers.length) };
        const text = sealedDoc.data?.sealed[best.row.hotkey]?.ciphertext ?? "";
        if (text.length >= 2) cipher = { bytes: text.match(/../g) ?? [], length: Math.floor(text.length / 2) };
      }
    }
    return {
      source,
      netuid: summary?.netuid ?? null,
      round: round ?? null,
      rows,
      loading: !round && !(useLive ? liveRound.error : replayRound.error),
      plain,
      cipher,
    };
  }, [source, summary, round, sealedDoc.data, sheetsDoc.data, useLive, liveRound.error, replayRound.error]);
}

const where = (data: SealData): string => (data.source === "live" ? `testnet${data.netuid !== null ? ` ${data.netuid}` : ""}` : "mainnet replay");

function SkeletonRows({ count, columns }: { count: number; columns?: string }) {
  return (
    <>
      {Array.from({ length: count }, (_, index) => (
        <div key={index} className="rowx skel land-row-skel" style={columns ? { gridTemplateColumns: columns } : undefined} aria-hidden="true" />
      ))}
    </>
  );
}

/** The on-chain bytes. While the stage is active a few of them flicker, then settle back on the real value. */
const Cipher = memo(function Cipher({ bytes, active }: { bytes: string[]; active: boolean }) {
  const root = useRef<HTMLDivElement>(null);
  const shown = useMemo(() => bytes.slice(0, 86), [bytes]);
  useEffect(() => {
    const node = root.current;
    if (!active || !node || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const spans = node.querySelectorAll<HTMLSpanElement>("span");
    const settle = new Set<number>();
    const restore = (span: HTMLSpanElement, index: number) => {
      if (span.firstChild) span.firstChild.nodeValue = shown[index];
      span.style.color = "";
    };
    const timer = window.setInterval(() => {
      for (let k = 0; k < 7; k += 1) {
        const index = Math.floor(Math.random() * spans.length);
        const span = spans[index];
        if (!span?.firstChild) continue;
        span.firstChild.nodeValue = hex(Math.floor(Math.random() * 256));
        span.style.color = "var(--ink)";
        const handle = window.setTimeout(() => {
          settle.delete(handle);
          restore(span, index);
        }, 240);
        settle.add(handle);
      }
    }, 110);
    return () => {
      window.clearInterval(timer);
      settle.forEach((handle) => window.clearTimeout(handle));
      spans.forEach(restore);
    };
  }, [active, shown]);
  return (
    <div className="bytes" ref={root}>
      {shown.map((byte, index) => (
        <Fragment key={index}>
          <span>{byte}</span>{" "}
        </Fragment>
      ))}
      {bytes.length > shown.length ? "…" : ""}
    </div>
  );
});

export const SealStage = memo(function SealStage({ data, on, active }: { data: SealData; on: boolean; active: boolean }) {
  const { round, plain, cipher, rows } = data;
  const count = plain?.answers.length ?? round?.questions ?? null;
  const about = count !== null ? Math.round(sheetBytes(count) / 10) * 10 : null;
  const key = plain?.publicKey?.map(hex) ?? null;
  return (
    <article className={`stage${on ? " is-on" : ""}`}>
      <div>
        <div className="stage-n">
          02<small>/ 04</small>
        </div>
        <h3>One transaction. Nobody can read it.</h3>
        <p>
          A miner packs all {count !== null ? `${thousands(count)} ` : ""}answers into {about !== null ? `about ${thousands(about)} bytes` : "a few hundred bytes"}, timelocks them to a future drand
          round and commits the ciphertext with its own hotkey. Not even the validator can open it early.
        </p>
        <div className="facts">
          <div>
            <span>extrinsic</span>
            <b>Commitments.set_commitment</b>
          </div>
          <div>
            <span>cost on testnet</span>
            <b>τ 0</b>
          </div>
          <div>
            <span>validator inbox</span>
            <b>none — it reads chain state</b>
          </div>
        </div>
      </div>
      <div className="stage-v panel">
        <div className="panel-bar">
          <span className="path">
            {where(data)} / <b>sealed sheets</b>
          </span>
          <span className="sp" />
          <span className="chip is-warn">
            <span className="dot" />
            <span>locked until the beacon</span>
          </span>
        </div>
        <div className="pair">
          <div className="card" data-tip={plain && round ? `<b>${escapeHtml(plain.name)}’s sheet, round ${round.index}</b><br>The bytes a miner encrypts: a fixed header, its own hotkey, then one byte per question.` : undefined}>
            <div className="card-h">
              <span className="micro">Sheet · plaintext</span>
              <span style={{ flex: 1 }} />
              <span className="mono small faint">{plain ? `${thousands(plain.bytes)} bytes` : ""}</span>
            </div>
            <div className="bytes">
              {plain && round ? (
                <>
                  <span className="a">54 54 01 {littleEndian(round.index, 4).map(hex).join(" ")}</span>{" "}
                  <span className="b">{key ? `${key.slice(0, 12).join(" ")} … ${key.slice(-3).join(" ")}` : "32-byte public key"}</span>{" "}
                  <span className="c">{littleEndian(plain.answers.length, 2).map(hex).join(" ")}</span>{" "}
                  <span className="d">
                    {plain.answers.slice(0, 40).map(hex).join(" ")}
                    {plain.answers.length > 40 ? " …" : ""}
                  </span>
                </>
              ) : data.loading ? (
                <span className="skel land-skel-bytes" aria-hidden="true" />
              ) : (
                <span className="faint">The opened sheets of this round are not published yet.</span>
              )}
            </div>
            <div className="bytes-key">
              <span className="a">magic · version · round</span>
              <span className="b">hotkey</span>
              <span className="c">count</span>
              <span style={{ color: "var(--ink)" }}>{plain ? `${thousands(plain.answers.length)} answers, 0.5% steps` : "answers, 0.5% steps"}</span>
            </div>
          </div>
          <div className="via">
            <Icon name="lock" />
          </div>
          <div className="card">
            <div className="card-h">
              <span className="micro">On chain · ciphertext</span>
              <span style={{ flex: 1 }} />
              <span className="mono small faint">{cipher ? `${thousands(cipher.length)} bytes` : ""}</span>
            </div>
            {cipher ? (
              <Cipher bytes={cipher.bytes} active={active} />
            ) : (
              <div className="bytes">
                {data.loading ? (
                  <span className="skel land-skel-bytes" aria-hidden="true" />
                ) : (
                  <span className="faint">{data.source === "replay" ? "The replay’s bundle carries no ciphertext for this round." : "The ciphertext of this round is not published yet."}</span>
                )}
              </div>
            )}
            <div className="bytes-key">
              <span>
                drand quicknet round <b style={{ color: "var(--ink-2)", fontWeight: 450 }}>{round ? thousands(round.reveal_round) : "–"}</b>
              </span>
            </div>
          </div>
        </div>
        <div className="rows" style={{ gridTemplateColumns: "1fr 1fr" }}>
          {rows.length === 0 && data.loading && <SkeletonRows count={10} columns="34px minmax(0,1fr) auto" />}
          {rows.length === 0 && !data.loading && (
            <div className="small faint" style={{ gridColumn: "1 / -1", padding: "10px 2px" }}>
              No sealed round has been published yet.
            </div>
          )}
          {rows.map((row) => (
            <div
              key={row.hotkey}
              className={`rowx${row.adversary ? " is-adv" : ""}`}
              style={{ gridTemplateColumns: "34px minmax(0,1fr) auto" }}
              data-tip={`<b>${escapeHtml(row.name)}</b>${row.role ? `<br>${escapeHtml(row.role)}` : ""}<br><span style='font-family:var(--mono);font-size:11px'>${escapeHtml(shorten(row.hotkey))}</span>`}
            >
              <span className="u">{row.uid ?? "–"}</span>
              <span className="nm">{row.name}</span>
              {row.block !== null ? <span className="tag is-warn">#{thousands(row.block)}</span> : row.sealed ? <span className="tag is-warn">sealed</span> : <span className="tag">after the close</span>}
            </div>
          ))}
        </div>
      </div>
    </article>
  );
});

const shorten = (hotkey: string): string => (hotkey.length > 15 ? `${hotkey.slice(0, 8)}…${hotkey.slice(-6)}` : hotkey);

export const UnlockStage = memo(function UnlockStage({ data, on, entered, pinned }: { data: SealData; on: boolean; entered: boolean; pinned: boolean }) {
  const { rows, round } = data;
  const list = useRef<HTMLDivElement>(null);
  const seen = useInView(list, 0.01);
  const go = entered || (!pinned && seen);
  const [opened, setOpened] = useState(0);
  const total = rows.length;
  useEffect(() => {
    if (!go || total === 0) return;
    const timers = Array.from({ length: total }, (_, index) => window.setTimeout(() => setOpened((count) => Math.max(count, index + 1)), 260 + index * 110));
    return () => timers.forEach((timer) => window.clearTimeout(timer));
  }, [go, total]);

  const admitted = rows.filter((row) => row.status === "admitted").length;
  const isOpen = round?.admitted != null;
  return (
    <article className={`stage${on ? " is-on" : ""}`}>
      <div>
        <div className="stage-n">
          03<small>/ 04</small>
        </div>
        <h3>The beacon opens every sheet at once.</h3>
        <p>
          Sixty seconds after the close, drand publishes one signature. It decrypts every sheet that was on chain at the close block. Copied ciphertext and late seals fall out here, with the reason
          on record.
        </p>
        <div className="facts">
          <div>
            <span>admitted</span>
            <b>{total === 0 ? "–" : isOpen ? `${admitted} of ${total}` : "not opened yet"}</b>
          </div>
          <div>
            <span>replayed ciphertext</span>
            <b className="bad">rejected</b>
          </div>
          <div>
            <span>sealed after the close block</span>
            <b className="bad">not read</b>
          </div>
        </div>
      </div>
      <div className="stage-v panel">
        <div className="panel-bar">
          <span className="path">
            {round ? `round ${round.index}` : where(data)} / <b>admission</b>
          </span>
          <span className="sp" />
          <span className="chip is-good">
            <span className="dot" />
            opened offline, by anyone
          </span>
        </div>
        <div className="rows" ref={list} style={{ paddingTop: 18 }}>
          {total === 0 && data.loading && <SkeletonRows count={10} />}
          {total === 0 && !data.loading && (
            <div className="small faint" style={{ padding: "10px 2px" }}>
              No sealed round has been published yet.
            </div>
          )}
          {rows.map((row, index) => {
            const open = index < opened && row.status !== "sealed";
            const bad = open && row.status !== "admitted";
            return (
              <div key={row.hotkey} className={`rowx${row.adversary ? " is-adv" : ""}${bad ? " is-bad" : ""}`}>
                <span className="u">{row.uid ?? "–"}</span>
                <span className="nm">{row.name}</span>
                <span className="ro">{open && row.reason ? row.reason : row.role}</span>
                {!open ? <span className="tag is-warn">sealed</span> : row.status === "admitted" ? <span className="tag is-good">admitted</span> : <span className="tag is-bad">{row.status}</span>}
              </div>
            );
          })}
        </div>
      </div>
    </article>
  );
});
