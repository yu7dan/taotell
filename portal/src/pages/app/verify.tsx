import { memo, useEffect, useRef, useState } from "react";

import type { Params } from "../../engine/contribution";
import { verifyEpoch, type Outcome, type Progress } from "../../engine/verify";
import { useCommissions } from "../../lib/commissions";
import { dataUrl, minerName } from "../../lib/data";
import { shortKey, thousands, when } from "../../lib/format";
import { BrandIcon } from "../../ui/brandIcons";
import { copyText } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { Hints, plural, words, type Shared } from "./shared";

/* Verify: fetch the files an epoch says it was computed from, check each
   against the digest the epoch recorded, run the scoring core, compare. */

const STEPS: { label: string; events: Progress["step"][] }[] = [
  { label: "Read the published epoch", events: ["epoch"] },
  { label: "Fetch and hash every input", events: ["files"] },
  { label: "Re-score the epoch", events: ["inputs", "score"] },
  { label: "Compare with the published weights", events: ["compare"] },
];
/** How many of the latest epochs the select offers. */
const OFFERED = 6;

interface Run {
  id: number;
  batch: string;
  state: "running" | "done" | "failed";
  step: number;
  files: string[];
  total: number;
  notes: string[];
  outcome: Outcome | null;
  error: string | null;
}

const megabytes = (bytes: number): string => (bytes / 1e6).toFixed(1);

export const Verify = memo(function Verify({ app }: { app: Shared }) {
  const { source, summary } = app;
  const epochs = summary.history.slice(-OFFERED).reverse();
  const [chosen, setChosen] = useState<string | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const runs = useRef(0);
  const log = useRef<HTMLDivElement>(null);
  const batch = epochs.some((epoch) => epoch.batch === chosen) ? (chosen as string) : (epochs[0]?.batch ?? null);

  // another source or another epoch: back to standby, and a run in flight no longer reports here
  const scope = `${source}|${batch}`;
  useEffect(() => {
    runs.current += 1;
    setRun(null);
  }, [scope]);

  const lines = (run?.files.length ?? 0) + (run?.notes.length ?? 0);
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [lines, run?.state]);

  const start = async () => {
    if (!batch) return;
    const id = (runs.current += 1);
    const mine = () => id === runs.current;
    setRun({ id, batch, state: "running", step: 0, files: [], total: 0, notes: [], outcome: null, error: null });
    const onProgress = (progress: Progress) => {
      if (!mine()) return;
      setRun((current) => {
        if (!current || current.id !== id) return current;
        const step = Math.max(
          current.step,
          STEPS.findIndex((item) => item.events.includes(progress.step)),
        );
        if (progress.step === "files") return { ...current, step, total: progress.total, files: [...current.files, progress.note] };
        if (progress.step === "epoch") return { ...current, step };
        return { ...current, step, notes: [...current.notes, progress.note] };
      });
    };
    try {
      const outcome = await verifyEpoch(
        dataUrl(source, "bundle"),
        Math.floor(Date.parse(batch) / 1000),
        summary.scoring as unknown as Params,
        summary.rounds.map((row) => row.index).reverse(),
        onProgress,
      );
      if (mine()) setRun((current) => (current && current.id === id ? { ...current, state: "done", step: STEPS.length, total: outcome.files, outcome } : current));
    } catch (problem) {
      if (mine()) setRun((current) => (current && current.id === id ? { ...current, state: "failed", error: problem instanceof Error ? problem.message : String(problem) } : current));
    }
  };

  const running = run?.state === "running";
  const outcome = run?.outcome ?? null;
  const state = !run
    ? { tone: "", text: "standby" }
    : running
      ? { tone: "is-acc", text: "running" }
      : run.state === "failed"
        ? { tone: "is-bad", text: "failed" }
        : outcome?.ok
          ? { tone: "is-good", text: "verified" }
          : { tone: "is-bad", text: "differs" };
  const bar = !run ? 0 : run.state === "done" ? 100 : [2, 2 + (run.total ? (run.files.length / run.total) * 68 : 0), 86, 96][Math.min(run.step, 3)];
  const batchTime = run ? Math.floor(Date.parse(run.batch) / 1000) : 0;

  const nameOf = (hotkey: string) => {
    const miner = summary.miners.find((item) => item.hotkey === hotkey);
    return miner ? minerName(miner) : shortKey(hotkey);
  };

  /* the source has no epoch yet */
  const first = summary.rounds[0];
  const shortest = Math.min(...summary.schedule.horizons_hours);
  const firstEpochAt = first && Number.isFinite(shortest) ? Date.parse(first.closes_at) + shortest * 3600e3 : null;
  const published = summary.history.length;

  return (
    <>
      <header className="vh">
        <div>
          <h1>Verify</h1>
          <p>Recompute an epoch from its raw files, in this tab, and compare every weight with what the validator published.</p>
        </div>
        <div className="vh-r">
          <span className="chip" data-tip="<b>Bit-exact dual engine.</b><br>CI verifies the TypeScript port against the Python validator on every commit.">
            <BrandIcon name="python" size={13} />
            <b>Python</b>
            <span className="mono faint">↔</span>
            <BrandIcon name="typescript" size={13} />
            <b>TypeScript</b>
          </span>
          <span className={`tag ${state.tone}`}>{state.text}</span>
        </div>
      </header>
      <div className="vgrid">
        <div className="panel tool">
          <Hints steps={["Choose an epoch", "Run", "Read the diff"]} style={{ marginBottom: 16 }} />
          <label className="micro" htmlFor="vf-epoch" style={{ display: "block", marginBottom: 8 }}>
            Epoch
          </label>
          <select className="select" id="vf-epoch" value={batch ?? ""} disabled={!batch || running} onChange={(event) => setChosen(event.target.value)}>
            {epochs.length === 0 && <option value="">no epoch yet</option>}
            {epochs.map((epoch, position) => (
              <option key={epoch.batch} value={epoch.batch}>
                {when(epoch.batch)}
                {position === 0 ? " · latest" : ""}
              </option>
            ))}
          </select>
          <div className="vsteps2" style={{ margin: "16px 0 0" }}>
            {STEPS.map((step, position) => {
              const at = run ? run.step : -1;
              const done = position < at;
              const current = position === at;
              const failed = current && run?.state === "failed";
              return (
                <div key={step.label} className={`vstep${done ? " is-done" : failed ? " is-bad" : current ? " is-run" : ""}`}>
                  <span className="pt">{done ? <Icon name="check" /> : failed ? <Icon name="x" /> : null}</span>
                  <span>{step.label}</span>
                </div>
              );
            })}
          </div>
          <div className="pbar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(bar)}>
            <i style={{ width: `${bar}%` }} />
          </div>
          <button type="button" className="btn btn-primary" style={{ width: "100%", marginTop: 16 }} disabled={!batch || running} onClick={() => void start()}>
            {running ? (
              <>
                <span className="spin" />
                Verifying…
              </>
            ) : (
              <>
                <Icon name="play" />
                {run ? (run.state === "failed" ? "Try again" : "Run it again") : "Verify this epoch"}
              </>
            )}
          </button>
          <p className="small faint" style={{ marginTop: 12 }}>
            Runs a TypeScript port of the scoring core. CI checks it against the Python validator on every commit, bit for bit.
          </p>
        </div>

        <div>
          {!batch ? (
            <div className="empty" style={{ padding: "110px 24px" }}>
              <b>{source === "live" ? "The live season has no epoch to verify yet" : "This source has no epoch to verify yet"}</b>
              The first epoch is written when the first batch resolves
              {firstEpochAt !== null && first ? `, ${words(shortest)} hours after round ${first.index} closes: ${when(firstEpochAt)}` : ""}.
              {source === "live" && (
                <>
                  {" "}
                  The mainnet replay has scored epochs you can recompute now.{" "}
                  <button type="button" className="acc" style={{ borderBottom: "1px solid var(--accent-line)" }} onClick={app.toReplay}>
                    Show the replay
                  </button>
                </>
              )}
            </div>
          ) : !run ? (
            <div className="empty" style={{ padding: "110px 24px" }}>
              <b>Nothing has been verified yet</b>
              Choose an epoch and run the check. It reads only the raw files: rounds, sealed sheets, opened sheets and resolutions
              {published > OFFERED ? `. ${thousands(published)} epochs are published; the latest ${OFFERED} are offered here.` : "."}
            </div>
          ) : (
            <>
              {outcome && (
                <div className={`verdict${outcome.ok ? " is-pass" : ""}`} style={{ margin: "0 0 12px" }}>
                  <span className={`tag ${outcome.ok ? "is-good" : "is-bad"}`}>{outcome.ok ? "identical" : "differs"}</span>
                  <span>
                    {outcome.ok ? (
                      <>
                        <b>This tab reached the same weights as the validator.</b> {thousands(outcome.files)} files, {megabytes(outcome.bytes)} MB, {thousands(outcome.questions)} questions,{" "}
                        {(outcome.milliseconds / 1000).toFixed(1)} s.
                      </>
                    ) : (
                      <>
                        <b>This tab did not reach what the validator published.</b> {differences(outcome, nameOf).join(" ")}
                      </>
                    )}
                  </span>
                </div>
              )}
              {run.state === "failed" && (
                <div className="verdict" style={{ margin: "0 0 12px" }}>
                  <span className="tag is-bad">failed</span>
                  <span style={{ flex: 1 }}>
                    <b>The check could not finish.</b> {run.error}. Nothing was compared.
                  </span>
                  <button type="button" className="btn btn-sm" onClick={() => void start()}>
                    Retry
                  </button>
                </div>
              )}
              <div className="panel">
                <div className="panel-bar">
                  <span className="lights">
                    <i />
                    <i />
                    <i />
                  </span>
                  <span className="path">
                    verify / <b>{batchTime}</b>
                  </span>
                  <span className="sp" />
                  <span className="mono small faint">
                    {run.files.length} / {run.total || "…"} files
                  </span>
                </div>
                <div className="vlog" ref={log}>
                  <div>
                    <span className="hd">GET bundle/epochs/{batchTime}.json</span>
                  </div>
                  {run.files.map((path) => {
                    const bad = outcome?.digestMismatches.includes(path);
                    return (
                      <div key={path}>
                        {outcome ? bad ? <span className="bad">✕</span> : <span className="ok">✓</span> : <span className="faint">·</span>} {path}
                        {bad && <span className="bad"> sha256 differs from the recorded digest</span>}
                      </div>
                    );
                  })}
                  {outcome && (
                    <div>
                      <span className="hd">inputs digest</span> {outcome.epoch.inputs_digest.slice(0, 24)}… {outcome.inputsDigestOk ? <span className="ok">✓</span> : <span className="bad">✕ differs</span>}
                    </div>
                  )}
                  {run.notes.map((note) => (
                    <div key={note}>
                      <span className="hd">{note}</span>
                    </div>
                  ))}
                  {outcome && (
                    <div>
                      {outcome.ok ? (
                        <span className="ok">✓ identical: every weight, the burn and the error removed</span>
                      ) : (
                        <span className="bad">✕ differs from the published epoch</span>
                      )}
                    </div>
                  )}
                  {run.state === "failed" && (
                    <div>
                      <span className="bad">✕ {run.error}</span>
                    </div>
                  )}
                </div>
              </div>
              {outcome && <Comparison outcome={outcome} nameOf={nameOf} burnUid={summary.miners.find((miner) => miner.hotkey === outcome.epoch.burn_hotkey)?.uid ?? null} />}
            </>
          )}
        </div>
      </div>

      <Chain945CommissionHub currentRound={summary.rounds[summary.rounds.length - 1]?.index ?? null} />
    </>
  );
});

function Chain945CommissionHub({ currentRound }: { currentRound: number | null }) {
  const { data, loading, refresh } = useCommissions(currentRound);
  const burnPct = (data.fee_split_bp.burn / 100).toFixed(0);
  const minerPct = (data.fee_split_bp.miner / 100).toFixed(0);
  const treasuryPct = (data.fee_split_bp.treasury / 100).toFixed(0);
  const shortAddr = `${data.contract.address.slice(0, 10)}…${data.contract.address.slice(-6)}`;
  const curlCheck = `curl -s "https://taotell-site.vercel.app/api/commissions${currentRound !== null ? `?round=${currentRound}` : ""}"`;

  return (
    <section id="chain945" className="panel" style={{ marginTop: 20, padding: "20px 22px" }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 14 }}>
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
            <BrandIcon name="solidity" size={14} />
            <BrandIcon name="ethereum" size={14} />
            <span className="micro">Subtensor EVM · Chain {data.network.chain_id}</span>
            <span className={`tag ${data.live_rpc ? "is-good" : ""}`}>
              {data.live_rpc ? `live rpc · block #${thousands(data.block_number)}` : "verified snapshot"}
            </span>
          </div>
          <h2 style={{ fontSize: 18, margin: 0 }}>TaoTellCommissionHub · On-Chain Question Commissioning</h2>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8 }}>
          <button
            type="button"
            className="chip mono"
            style={{ cursor: "pointer" }}
            onClick={() => void copyText(data.contract.address)}
            title="Copy Chain 945 contract address"
          >
            <span>{shortAddr}</span>
            <Icon name="copy" />
          </button>
          <button type="button" className="btn btn-sm" disabled={loading} onClick={() => void refresh()}>
            {loading ? <span className="spin" /> : <Icon name="play" />}
            {loading ? "Reading RPC…" : "Refresh Chain 945"}
          </button>
        </div>
      </div>

      <p className="small dim" style={{ margin: "0 0 16px", maxWidth: "78ch" }}>
        Permissionless commercial primitive deployed on Bittensor Subtensor EVM Testnet (Chain 945). Sponsors fund custom probability
        question families in native TAO; fees split atomically on-chain ({burnPct}% burn vault · {minerPct}% miner pool · {treasuryPct}% treasury)
        while validators read active commissions directly from chain state.
      </p>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(175px, 1fr))", gap: 10, marginBottom: 14 }}>
        <div className="card" style={{ padding: "12px 14px" }}>
          <div className="micro" style={{ color: "var(--good)" }}>Alpha Burn Vault ({burnPct}%)</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 600, marginTop: 4 }}>{data.routed_tao.burn.toFixed(4)} TAO</div>
          <div className="small faint mono" style={{ marginTop: 2 }}>{data.vaults.burn.slice(0, 8)}…{data.vaults.burn.slice(-4)}</div>
        </div>
        <div className="card" style={{ padding: "12px 14px" }}>
          <div className="micro" style={{ color: "var(--accent)" }}>Miner Bounty Pool ({minerPct}%)</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 600, marginTop: 4 }}>{data.routed_tao.miner.toFixed(4)} TAO</div>
          <div className="small faint mono" style={{ marginTop: 2 }}>{data.vaults.miner_pool.slice(0, 8)}…{data.vaults.miner_pool.slice(-4)}</div>
        </div>
        <div className="card" style={{ padding: "12px 14px" }}>
          <div className="micro" style={{ color: "var(--warn)" }}>Ops Treasury ({treasuryPct}%)</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 600, marginTop: 4 }}>{data.routed_tao.treasury.toFixed(4)} TAO</div>
          <div className="small faint mono" style={{ marginTop: 2 }}>{data.vaults.treasury.slice(0, 8)}…{data.vaults.treasury.slice(-4)}</div>
        </div>
        <div className="card" style={{ padding: "12px 14px" }}>
          <div className="micro">On-Chain Commissions</div>
          <div className="mono" style={{ fontSize: 18, fontWeight: 600, marginTop: 4 }}>
            {data.commissions_active} active <span className="faint" style={{ fontSize: 13 }}>/ {data.commissions_total} total</span>
          </div>
          <div className="small faint mono" style={{ marginTop: 2 }}>
            {data.fee_per_round_tao.toFixed(3)} TAO / round · {data.routed_tao.total.toFixed(4)} TAO routed
          </div>
        </div>
      </div>

      <div style={{ display: "flex", height: 5, borderRadius: 99, overflow: "hidden", gap: 2, marginBottom: 16 }} title={`${burnPct}% burn · ${minerPct}% miner pool · ${treasuryPct}% treasury`}>
        <span style={{ width: `${burnPct}%`, background: "var(--good)" }} />
        <span style={{ width: `${minerPct}%`, background: "var(--accent)" }} />
        <span style={{ width: `${treasuryPct}%`, background: "var(--warn)" }} />
      </div>

      <div style={{ overflowX: "auto" }}>
        <table className="cmp">
          <thead>
            <tr>
              <th>ID</th>
              <th>Subnet</th>
              <th>Question Family</th>
              <th>Threshold</th>
              <th>Rounds</th>
              <th>Paid</th>
              <th>Sponsor</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {data.commissions.map((item) => (
              <tr key={item.id}>
                <td className="mono">#{item.id}</td>
                <td className="mono">SN{item.netuid}</td>
                <td className="mono">
                  {item.metric} · {item.horizon_hours}h
                </td>
                <td className="mono">≥ {item.threshold_tao.toFixed(4)} TAO</td>
                <td className="mono">
                  {item.start_round}–{item.end_round} ({item.duration_rounds})
                </td>
                <td className="mono">{item.total_paid_tao.toFixed(4)} TAO</td>
                <td className="mono faint">
                  {item.sponsor.slice(0, 8)}…{item.sponsor.slice(-4)}
                </td>
                <td>
                  <span className={`tag ${item.active_at_current_round ? "is-good" : ""}`}>
                    {item.active_at_current_round ? "active" : item.active ? "scheduled" : "ended"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="cmp-foot" style={{ display: "flex", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
        <span className="mono">
          API: <span style={{ color: "var(--ink-2)" }}>{curlCheck}</span>
        </span>
        <button type="button" className="btn btn-sm" onClick={() => void copyText(curlCheck)}>
          <Icon name="copy" /> Copy curl
        </button>
      </div>
    </section>
  );
}

/** Exactly what differs, one sentence each. */
function differences(outcome: Outcome, nameOf: (hotkey: string) => string): string[] {
  const out: string[] = [];
  const files = outcome.digestMismatches.length;
  if (files) out.push(`${files} input ${plural(files, "file differs", "files differ")} from the sha256 the epoch recorded: ${outcome.digestMismatches.slice(0, 3).join(", ")}${files > 3 ? "…" : ""}.`);
  if (!outcome.inputsDigestOk) out.push("The list of inputs does not hash to the published inputs digest.");
  const weights = outcome.weightMismatches.filter((hotkey) => hotkey !== "(totals)");
  if (weights.length) out.push(`The weight differs for ${weights.map(nameOf).join(", ")}.`);
  if (outcome.weightMismatches.includes("(totals)")) out.push("The burn, the error removed or the number of questions differs.");
  if (outcome.reportMismatches.length) out.push(`The gate result, rank or coefficient differs for ${outcome.reportMismatches.map(nameOf).join(", ")}.`);
  return out;
}

function Comparison({ outcome, nameOf, burnUid }: { outcome: Outcome; nameOf: (hotkey: string) => string; burnUid: number | null }) {
  const { epoch, result } = outcome;
  const hotkeys = [...new Set([...Object.keys(epoch.weights_bp), ...Object.keys(result.weights_bp)])]
    .filter((hotkey) => (epoch.weights_bp[hotkey] ?? 0) > 0 || (result.weights_bp[hotkey] ?? 0) > 0)
    .sort((a, b) => (epoch.weights_bp[b] ?? 0) - (epoch.weights_bp[a] ?? 0) || a.localeCompare(b));
  const reports = Object.keys(epoch.miners).length;
  const filesOk = outcome.files - outcome.digestMismatches.length;
  const digest = `${epoch.inputs_digest.slice(0, 16)}…`;
  const rows: { label: string; published: string; mine: string; same: boolean; tipHtml?: string }[] = [
    ...hotkeys.map((hotkey) => ({
      label: `weight · ${nameOf(hotkey)}`,
      published: `${epoch.weights_bp[hotkey] ?? 0} bp`,
      mine: `${result.weights_bp[hotkey] ?? 0} bp`,
      same: (epoch.weights_bp[hotkey] ?? 0) === (result.weights_bp[hotkey] ?? 0),
      tipHtml: `As a u16 on chain: ${outcome.u16[hotkey] ?? 0}`,
    })),
    {
      label: burnUid === 0 ? "burned to UID 0" : epoch.burn_hotkey ? `burned to ${nameOf(epoch.burn_hotkey)}` : "burned",
      published: `${epoch.burn_bp} bp`,
      mine: `${result.burn_bp} bp`,
      same: epoch.burn_bp === result.burn_bp,
    },
    { label: "error removed", published: `${epoch.skill_bp} bp`, mine: `${result.skill_bp} bp`, same: epoch.skill_bp === result.skill_bp },
    { label: "questions scored", published: thousands(epoch.questions), mine: thousands(result.questions), same: epoch.questions === result.questions },
    {
      label: "gate, rank and coefficient",
      published: `${reports} ${plural(reports, "miner", "miners")}`,
      mine: outcome.reportMismatches.length ? `${outcome.reportMismatches.length} differ` : `${reports} identical`,
      same: outcome.reportMismatches.length === 0,
    },
    {
      label: "input files",
      published: `${thousands(outcome.files)} sha256`,
      mine: `${thousands(filesOk)} equal`,
      same: outcome.digestMismatches.length === 0,
    },
    { label: "inputs digest", published: digest, mine: outcome.inputsDigestOk ? digest : "another digest", same: outcome.inputsDigestOk, tipHtml: `sha256 of the sorted list of inputs:<br>${epoch.inputs_digest}` },
  ];
  return (
    <div className="panel" style={{ marginTop: 12 }}>
      <table className="cmp">
        <thead>
          <tr>
            <th>Output</th>
            <th>Published</th>
            <th>Recomputed here</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label} data-tip={row.tipHtml}>
              <td>{row.label}</td>
              <td>{row.published}</td>
              <td>{row.mine}</td>
              <td className={row.same ? "good" : "bad"}>{row.same ? "match" : "differs"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="cmp-foot">
        {thousands(outcome.files)} files · {thousands(outcome.bytes)} bytes · {thousands(outcome.questions)} questions · {outcome.sheets} miners’ sheets · {thousands(outcome.milliseconds)} ms
      </div>
    </div>
  );
}
