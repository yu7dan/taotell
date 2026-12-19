import { useState } from "react";

import { Icon } from "../components/shell";
import { verifyEpoch, type Outcome, type Progress } from "../engine/verify";
import type { Params } from "../engine/contribution";
import { useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { pct, shortKey, utc } from "../lib/format";
import { Verify as VerifyGuide } from "./guides";

const STEPS: [Progress["step"], string][] = [
  ["epoch", "Read the published epoch"],
  ["files", "Fetch every input file and check its sha256"],
  ["inputs", "Rebuild questions, sheets and seniority"],
  ["score", "Run the scoring function"],
  ["compare", "Compare with the published weights"],
];

export function VerifyLive({ summary }: { summary: Summary }) {
  const { source } = useApp();
  const [progress, setProgress] = useState<Progress | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const epoch = summary.epoch;
  const batchTime = epoch ? Math.floor(Date.parse(epoch.batch) / 1000) : 0;

  const run = async () => {
    if (!epoch) return;
    setRunning(true);
    setOutcome(null);
    setError(null);
    try {
      const rounds = summary.rounds.map((row) => row.index).reverse();
      const result = await verifyEpoch(`/data/${source}/bundle`, batchTime, summary.scoring as unknown as Params, rounds, setProgress);
      setOutcome(result);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    } finally {
      setRunning(false);
    }
  };

  const reached = progress ? STEPS.findIndex(([step]) => step === progress.step) : -1;
  return (
    <>
      <div className="page-head">
        <div>
          <h2>Verify</h2>
          <p>
            Recompute the current weights here, in this tab. Your browser downloads the files the validator says it
            used, checks each one against the digest the epoch recorded, runs the scoring function, and compares the
            result with what was published. Nothing is taken on trust, including this page: the scoring code is the
            same TypeScript that CI checks bit for bit against the validator.
          </p>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 0.9fr) minmax(0, 1.1fr)", alignItems: "start" }}>
        <div className="card">
          <div className="card-head">
            <span className="eyebrow">{epoch ? `Epoch ${utc(epoch.batch)}` : "No epoch yet"}</span>
            {outcome && <span className={`pill ${outcome.ok ? "good" : "bad"}`}>{outcome.ok ? "✓ identical" : "✕ mismatch"}</span>}
          </div>
          <div className="card-pad">
            {!epoch ? (
              <p className="muted">
                The first epoch is written when the first batch resolves, six hours after the first round closes.
                Until then there is nothing to recompute — switch to the mainnet replay to try it on 14 days of
                history.
              </p>
            ) : (
              <>
                <dl className="kv">
                  <dt>Scoring window</dt>
                  <dd className="num">
                    {epoch.questions.toLocaleString()} questions · {epoch.batches} batches
                  </dd>
                  <dt>Published burn</dt>
                  <dd className="num">{pct(epoch.burn_bp, 2)}</dd>
                  <dt>Inputs digest</dt>
                  <dd className="mono small" style={{ overflowWrap: "anywhere" }}>
                    {epoch.inputs_digest.slice(0, 24)}…
                  </dd>
                </dl>
                <button type="button" className="btn btn-primary" style={{ marginTop: 18, width: "100%" }} onClick={run} disabled={running}>
                  <Icon name="verify" /> {running ? "Recomputing…" : outcome ? "Recompute again" : "Recompute in this browser"}
                </button>
                <ol style={{ listStyle: "none", padding: 0, margin: "18px 0 0", display: "grid", gap: 10 }}>
                  {STEPS.map(([step, label], index) => {
                    const state = outcome ? "done" : index < reached ? "done" : index === reached ? "now" : "todo";
                    return (
                      <li key={step} style={{ display: "grid", gridTemplateColumns: "22px 1fr", gap: 10, alignItems: "start", opacity: state === "todo" ? 0.45 : 1 }}>
                        <span
                          style={{
                            width: 18,
                            height: 18,
                            borderRadius: "50%",
                            marginTop: 1,
                            display: "grid",
                            placeItems: "center",
                            fontSize: 11,
                            border: `1.5px solid ${state === "done" ? "var(--good)" : state === "now" ? "var(--brand)" : "var(--line-2)"}`,
                            color: state === "done" ? "var(--good)" : "var(--brand)",
                          }}
                        >
                          {state === "done" ? "✓" : ""}
                        </span>
                        <span>
                          {label}
                          {state === "now" && progress && (
                            <span className="small faint mono" style={{ display: "block" }}>
                              {progress.total > 1 ? `${progress.done} / ${progress.total} · ` : ""}
                              {progress.note}
                            </span>
                          )}
                          {step === "files" && state === "now" && progress && progress.total > 1 && (
                            <span className="meter" style={{ display: "block", marginTop: 6, height: 4 }}>
                              <span style={{ width: `${(progress.done / progress.total) * 100}%`, background: "var(--brand)" }} />
                            </span>
                          )}
                        </span>
                      </li>
                    );
                  })}
                </ol>
                {error && (
                  <p className="small" style={{ color: "var(--critical)", marginTop: 14 }}>
                    Could not finish: {error}
                  </p>
                )}
              </>
            )}
          </div>
        </div>

        <div className="card">
          <div className="card-head">
            <span className="eyebrow">Result</span>
            {outcome && <span className="mono small faint">{(outcome.milliseconds / 1000).toFixed(1)} s in this tab</span>}
          </div>
          {!outcome ? (
            <div className="empty">
              <b>Nothing recomputed yet</b>
              Press the button. It downloads{" "}
              {source === "replay" ? "about 14 MB — fourteen days of rounds" : "the files of the current scoring window"}.
            </div>
          ) : (
            <>
              <div className="card-pad" style={{ display: "grid", gap: 10 }}>
                <Check ok={outcome.digestMismatches.length === 0} text={`${outcome.files} files (${(outcome.bytes / 1e6).toFixed(1)} MB): every sha256 matches the digest the epoch recorded`} bad={`${outcome.digestMismatches.length} files differ from the recorded digest`} />
                <Check ok={outcome.inputsDigestOk} text="The list of inputs hashes to the published inputs digest" bad="The inputs digest does not match" />
                <Check ok={outcome.questions === outcome.epoch.questions} text={`${outcome.questions.toLocaleString()} resolved questions and ${outcome.sheets} miners' sheets rebuilt`} bad="A different number of questions than published" />
                <Check ok={outcome.reportMismatches.length === 0} text="Every miner's gate result, rank and coefficient is identical" bad={`${outcome.reportMismatches.length} miner reports differ`} />
                <Check ok={outcome.weightMismatches.length === 0} text="Every weight, the oracle's skill and the burn are identical" bad={`Weights differ for ${outcome.weightMismatches.join(", ")}`} />
              </div>
              <div className="table-wrap" style={{ borderTop: "1px solid var(--line)" }}>
                <table>
                  <thead>
                    <tr>
                      <th>Rank</th>
                      <th>Hotkey</th>
                      <th className="r">Recomputed here</th>
                      <th className="r">Published</th>
                      <th className="r">u16 on chain</th>
                    </tr>
                  </thead>
                  <tbody>
                    {outcome.result.ranking
                      .filter((hotkey) => (outcome.result.weights_bp[hotkey] ?? 0) > 0 || (outcome.epoch.weights_bp[hotkey] ?? 0) > 0)
                      .map((hotkey) => (
                        <tr key={hotkey}>
                          <td className="num faint">{outcome.result.miners[hotkey].rank}</td>
                          <td className="mono">{shortKey(hotkey)}</td>
                          <td className="r num" style={{ fontWeight: 600 }}>
                            {pct(outcome.result.weights_bp[hotkey] ?? 0, 2)}
                          </td>
                          <td className="r num">{pct(outcome.epoch.weights_bp[hotkey] ?? 0, 2)}</td>
                          <td className="r num mono">{outcome.u16[hotkey] ?? 0}</td>
                        </tr>
                      ))}
                    <tr>
                      <td />
                      <td className="muted">burned{outcome.epoch.burn_hotkey ? ` → ${shortKey(outcome.epoch.burn_hotkey)}` : ""}</td>
                      <td className="r num" style={{ fontWeight: 600 }}>
                        {pct(outcome.result.burn_bp, 2)}
                      </td>
                      <td className="r num">{pct(outcome.epoch.burn_bp, 2)}</td>
                      <td className="r num mono">{outcome.epoch.burn_hotkey ? (outcome.u16[outcome.epoch.burn_hotkey] ?? 0) : "–"}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>

      <div style={{ marginTop: 48 }}>
        <VerifyGuide summary={summary} embedded />
      </div>
    </>
  );
}

function Check({ ok, text, bad }: { ok: boolean; text: string; bad: string }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: "20px 1fr", gap: 10, alignItems: "start" }}>
      <span style={{ color: ok ? "var(--good)" : "var(--critical)", fontWeight: 700 }}>{ok ? "✓" : "✕"}</span>
      <span style={{ color: ok ? "var(--ink)" : "var(--critical)" }}>{ok ? text : bad}</span>
    </div>
  );
}
