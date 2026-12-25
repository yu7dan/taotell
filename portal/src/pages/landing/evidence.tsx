import { memo, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { Params } from "../../engine/contribution";
import { verifyEpoch, type Outcome, type Progress } from "../../engine/verify";
import { Link, REPO } from "../../lib/app";
import { minerName, type Summary } from "../../lib/data";
import { thousands } from "../../lib/format";
import { copyText, useInView } from "../../ui/feedback";
import { BrandIcon } from "../../ui/brandIcons";
import { Icon } from "../../ui/icons";
import { delay, SecHead } from "./shared";

/* 05 · Evidence. A terminal that types the recompute, a card that actually runs
   it in this tab, and three extrinsics from the testnet dry run. */

type Line = { kind: "cmd" | "out" | "ok"; text: string };

function termLines(scored: Summary | null): Line[] {
  const lines: Line[] = [
    { kind: "cmd", text: `git clone ${REPO} && cd taotell` },
    { kind: "cmd", text: "taotell oracle recompute --data ./data" },
  ];
  const epoch = scored?.epoch;
  if (!scored || !epoch) return [...lines, { kind: "out", text: "  no epoch has been published yet" }];
  const name = (hotkey: string) => minerName(scored.miners.find((miner) => miner.hotkey === hotkey) ?? { hotkey });
  const weights = Object.entries(epoch.weights_bp)
    .filter(([, bp]) => bp > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([hotkey, bp]) => `${name(hotkey)} ${(bp / 100).toFixed(2)}%`);
  return [
    ...lines,
    { kind: "out", text: `  inputs     ${thousands(epoch.inputs)} files · sha256 ${epoch.inputs_digest.slice(0, 8)}…${epoch.inputs_digest.slice(-4)}` },
    { kind: "out", text: `  questions  ${thousands(epoch.questions)} resolved in the window` },
    { kind: "out", text: `  weights    ${weights.length ? weights.join("  ") : "none"}` },
    { kind: "out", text: `  burned     ${(epoch.burn_bp / 100).toFixed(2)}%` },
    { kind: "ok", text: "  ✓ identical, byte for byte" },
  ];
}

const wait = (milliseconds: number) => new Promise((resolve) => window.setTimeout(resolve, milliseconds));

/** Types the commands and prints the output, once, when the terminal scrolls into view. */
function Terminal({ lines }: { lines: Line[] }) {
  const root = useRef<HTMLDivElement>(null);
  const seen = useInView(root, 0.5);
  // `line` lines are fully printed; `chars` is how much of the next command is typed (null: not typing)
  const [at, setAt] = useState<{ line: number; chars: number | null; done: boolean }>({ line: 0, chars: null, done: false });
  const latest = useRef(lines);
  latest.current = lines;

  useEffect(() => {
    if (!seen) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setAt({ line: latest.current.length, chars: null, done: true });
      return;
    }
    let cancelled = false;
    void (async () => {
      for (let index = 0; index < latest.current.length; index += 1) {
        const line = latest.current[index];
        if (line.kind === "cmd") {
          for (let chars = 0; chars <= line.text.length; chars += 2) {
            if (cancelled) return;
            setAt({ line: index, chars, done: false });
            await wait(16);
          }
          if (cancelled) return;
          setAt({ line: index + 1, chars: null, done: false });
          await wait(380);
        } else {
          if (cancelled) return;
          setAt({ line: index + 1, chars: null, done: false });
          if (line.kind !== "ok") await wait(230);
        }
      }
      if (!cancelled) setAt({ line: latest.current.length, chars: null, done: true });
    })();
    return () => {
      cancelled = true;
    };
  }, [seen]);

  const printed = at.done ? lines : lines.slice(0, at.line);
  const typing = !at.done && at.chars !== null ? lines[at.line] : undefined;
  return (
    <div className="term" ref={root} aria-label="Recomputing an epoch from a clone of the repository">
      {printed.map((line, index) =>
        line.kind === "cmd" ? (
          <span key={index}>
            <span className="ps">$ </span>
            <span className="cmd">{line.text}</span>
            {"\n"}
          </span>
        ) : (
          <span key={index} className={line.kind === "ok" ? "ok" : undefined}>
            {line.text}
            {"\n"}
          </span>
        ),
      )}
      {typing && (
        <>
          <span className="ps">$ </span>
          <span className="cmd">{typing.text.slice(0, at.chars ?? 0)}</span>
          <span className="cur" />
        </>
      )}
      {at.done && (
        <>
          <span className="ps">$ </span>
          <span className="cur" />
        </>
      )}
    </div>
  );
}

/* --- the check that runs here ------------------------------------------------ */

type Phase = "idle" | "running" | "ok" | "mismatch" | "failed";
type RowState = "todo" | "run" | "done" | "fail";
const ORDER: Progress["step"][] = ["epoch", "files", "inputs", "score", "compare"];

const megabytes = (bytes: number) => `${(bytes / 1e6).toFixed(1)} MB`;

function VerifyCard({ scored }: { scored: Summary | null }) {
  const [phase, setPhase] = useState<Phase>("idle");
  const [progress, setProgress] = useState<Progress | null>(null);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const epoch = scored?.epoch ?? null;
  const run = async () => {
    if (!scored || !epoch || phase === "running") return;
    setPhase("running");
    setProgress(null);
    setOutcome(null);
    setError(null);
    try {
      const result = await verifyEpoch(
        `/data/${scored.replay ? "replay" : "live"}/bundle`,
        Math.floor(Date.parse(epoch.batch) / 1000),
        scored.scoring as unknown as Params,
        scored.rounds.map((row) => row.index).reverse(),
        (next) => mounted.current && setProgress(next),
      );
      if (!mounted.current) return;
      setOutcome(result);
      setPhase(result.ok ? "ok" : "mismatch");
    } catch (problem) {
      if (!mounted.current) return;
      setError(problem instanceof Error ? problem.message : String(problem));
      setPhase("failed");
    }
  };

  const reached = progress ? ORDER.indexOf(progress.step) : -1;
  // a row covers a span of the engine's own steps: [first, last]
  const span = (first: number, last: number, broken: boolean): RowState => {
    if (phase === "idle") return "todo";
    if (outcome) return broken ? "fail" : "done";
    if (reached > last) return "done";
    if (reached >= first || (first === 0 && phase === "running")) return phase === "failed" ? "fail" : "run";
    return "todo";
  };
  const counting = !outcome && progress?.step === "files" ? `${progress.done} / ${progress.total}` : "";
  const hashesBroken = outcome ? outcome.digestMismatches.length > 0 || !outcome.inputsDigestOk : false;
  const resultBroken = outcome ? outcome.weightMismatches.length > 0 || outcome.reportMismatches.length > 0 : false;
  const rows: { label: string; state: RowState; meta: string }[] = [
    { label: "Fetch the evidence bundle", state: span(0, 1, false), meta: outcome ? `${thousands(outcome.files)} files · ${megabytes(outcome.bytes)}` : counting },
    {
      label: "Hash every input",
      state: span(1, 1, hashesBroken),
      meta: outcome ? (hashesBroken ? (outcome.digestMismatches.length ? `${outcome.digestMismatches.length} differ` : "digest differs") :`sha256 ${outcome.epoch.inputs_digest.slice(0, 8)}…`) : counting,
    },
    { label: "Re-score the epoch", state: span(2, 3, outcome ? outcome.questions !== outcome.epoch.questions : false), meta: outcome ? `${thousands(outcome.questions)} questions` : "" },
    {
      label: "Compare with the published weights",
      state: span(4, 4, resultBroken),
      meta: outcome ? (resultBroken ? `${new Set([...outcome.weightMismatches, ...outcome.reportMismatches]).size} differ` : "byte for byte") : "",
    },
  ];

  const name = (hotkey: string) => (hotkey === "(totals)" ? "the totals" : minerName(scored?.miners.find((miner) => miner.hotkey === hotkey) ?? { hotkey }));
  let result: ReactNode;
  if (!epoch) result = scored ? "No epoch has been published yet, so there is nothing to recompute. The first one is written when the first batch of questions resolves." : "Waiting for the published epoch.";
  else if (phase === "idle") result = "Nothing has run yet. The check downloads the evidence bundle and re-scores the epoch with a TypeScript port of the validator.";
  else if (phase === "running") result = "Recomputing from the raw files. Nothing is taken from the validator’s outputs.";
  else if (phase === "failed")
    result = (
      <>
        <b style={{ fontWeight: 500 }}>Could not finish.</b> {error}. Nothing was compared, so this says nothing about the epoch either way.
      </>
    );
  else if (outcome && phase === "ok")
    result = (
      <>
        <b style={{ fontWeight: 500 }}>Identical.</b> The weights this tab computed from {thousands(outcome.files)} files and {thousands(outcome.questions)} questions match the published epoch, byte for
        byte, in {(outcome.milliseconds / 1000).toFixed(1)} s.{" "}
        <Link className="acc" to="/app/verify">
          See every file →
        </Link>
      </>
    );
  else if (outcome) {
    const parts: string[] = [];
    if (outcome.digestMismatches.length) parts.push(`${outcome.digestMismatches.length} of ${thousands(outcome.files)} files differ from the sha256 the epoch recorded`);
    if (!outcome.inputsDigestOk) parts.push("the list of inputs does not hash to the published digest");
    if (outcome.questions !== outcome.epoch.questions) parts.push(`${thousands(outcome.questions)} questions rebuilt, ${thousands(outcome.epoch.questions)} published`);
    if (outcome.weightMismatches.length) parts.push(`weights differ for ${outcome.weightMismatches.map(name).join(", ")}`);
    if (outcome.reportMismatches.length) parts.push(`gate, rank or coefficient differ for ${outcome.reportMismatches.map(name).join(", ")}`);
    result = (
      <>
        <b style={{ fontWeight: 500 }}>Mismatch.</b> {parts.join("; ")}. Checked {megabytes(outcome.bytes)} in {(outcome.milliseconds / 1000).toFixed(1)} s.{" "}
        <Link className="acc" to="/app/verify">
          See every file →
        </Link>
      </>
    );
  }

  const tag: Record<Phase, [string, string]> = {
    idle: ["tag", "standby"],
    running: ["tag is-acc", "running"],
    ok: ["tag is-good", "verified"],
    mismatch: ["tag is-bad", "mismatch"],
    failed: ["tag is-bad", "failed"],
  };
  return (
    <div className="panel rv" style={{ ...delay(100), padding: 20 }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <span className="micro" style={{ display: "inline-flex", alignItems: "center", gap: 7 }}>
          <span>Or right here, in this tab</span>
          <BrandIcon name="python" size={12} />
          <span className="faint">↔</span>
          <BrandIcon name="typescript" size={12} />
        </span>
        <span className={tag[phase][0]}>{tag[phase][1]}</span>
      </div>
      <div className="vsteps">
        {rows.map((row) => (
          <div key={row.label} className={`vstep${row.state === "run" ? " is-run" : row.state === "done" ? " is-done" : row.state === "fail" ? " is-fail" : ""}`}>
            <span className="ic">
              <Icon name={row.state === "fail" ? "x" : "check"} />
            </span>
            <span>{row.label}</span>
            <span className="m">{row.meta}</span>
          </div>
        ))}
      </div>
      <div className={`vres${phase === "ok" ? " is-ok" : phase === "mismatch" || phase === "failed" ? " is-bad" : ""}`} role="status">
        {result}
      </div>
      <button type="button" className="btn btn-primary" style={{ width: "100%", marginTop: 14 }} disabled={!epoch || phase === "running"} onClick={() => void run()}>
        {phase === "running" ? (
          <>
            <span className="spin" />
            Verifying…
          </>
        ) : (
          <>
            <Icon name="play" />
            {phase === "idle" ? "Verify the latest epoch" : "Run it again"}
          </>
        )}
      </button>
    </div>
  );
}

const SHEET_PROOFS: { tag: string; label: string; id: string; text: string }[] = [
  { tag: "tag is-good", label: "admitted", id: "8696680-0006", text: "A sealed sheet, committed on testnet with a hotkey signature and read back out of chain state." },
  { tag: "tag is-bad", label: "rejected", id: "8696684-0006", text: "The same ciphertext, replayed by another hotkey. The sheet names its owner, so it opens and fails." },
  { tag: "tag is-bad", label: "not read", id: "8696688-0006", text: "A seal that landed two blocks after the close block 8,696,686. It is not in that block’s state." },
];

export const EvidenceSection = memo(function EvidenceSection({ scored }: { scored: Summary | null }) {
  const lines = useMemo(() => termLines(scored), [scored]);
  const weightsId = scored?.weights_on_chain?.extrinsic ?? "8733886-0006";
  const weightsText =
    scored && !scored.replay && scored.epoch && scored.epoch.miners_total_bp > 0
      ? `Live post-gate weights on testnet NetUID ${scored.netuid}: ${(scored.epoch.skill_bp / 100).toFixed(2)}% error removed, ${(scored.epoch.burn_bp / 100).toFixed(1)}% burned.`
      : "Live post-gate weights on testnet NetUID 674: non-zero weights set after 20 batches, jittered copy weighted 0%.";
  const proofs: { tag: string; label: string; id: string; text: string; chain?: "bittensor" | "evm" }[] = [
    { tag: "tag is-acc", label: "weights", id: weightsId, text: weightsText, chain: "bittensor" },
    ...SHEET_PROOFS.map((p) => ({ ...p, chain: "bittensor" as const })),
    {
      tag: "tag is-good",
      label: "chain 945",
      id: "0xfd4841fd5CF17335Fd939bC829158999b22C6ae8",
      text: "Live Subtensor EVM TaoTellCommissionHub contract: verified commissionFamily tx 0xaddfd6… routing 50% burn / 30% miner / 20% treasury.",
      chain: "evm",
    },
  ];
  return (
    <section className="sec" id="evidence">
      <div className="wrap">
        <SecHead
          index="05"
          label="Evidence"
          title={
            <>
              Don’t trust the validator.
              <br />
              <span className="tone">
                <em>Recompute</em> it.
              </span>
            </>
          }
        >
          Every weight is a pure function of files anyone can download. The scoring core is integer arithmetic, so two machines cannot disagree by a rounding error.
        </SecHead>
        <div className="evidence">
          <div className="panel rv">
            <div className="panel-bar">
              <span className="lights">
                <i />
                <i />
                <i />
              </span>
              <span className="path">
                zsh / <b>taotell</b>
              </span>
            </div>
            <Terminal lines={lines} />
          </div>
          <VerifyCard scored={scored} />
        </div>
        <div className="proofs" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))" }}>
          {proofs.map((proof, index) => (
            <div className="card proof rv" style={delay(index * 70)} key={proof.id}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
                <span className={proof.tag}>{proof.label}</span>
                {proof.chain === "evm" ? (
                  <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                    <BrandIcon name="solidity" size={13} />
                    <BrandIcon name="ethereum" size={13} />
                  </span>
                ) : (
                  <BrandIcon name="bittensor" size={12} color="var(--ink-4)" />
                )}
              </div>
              <div className="id" style={{ wordBreak: "break-all" }}>
                {proof.chain === "evm" ? "0xfd4841…C6ae8" : proof.id}{" "}
                <button type="button" aria-label="Copy id" onClick={() => void copyText(proof.id)}>
                  <Icon name="copy" />
                </button>
              </div>
              <p>{proof.text}</p>
              {proof.chain === "evm" && (
                <div style={{ display: "flex", height: 3, borderRadius: 99, overflow: "hidden", gap: 2, marginTop: 10 }} title="50% Alpha burn · 30% miner pool · 20% treasury">
                  <span style={{ width: "50%", background: "var(--good)" }} />
                  <span style={{ width: "30%", background: "var(--accent)" }} />
                  <span style={{ width: "20%", background: "var(--warn)" }} />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
});
