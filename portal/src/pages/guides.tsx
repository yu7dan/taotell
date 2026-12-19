import { Link, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { pct, shortKey, utc } from "../lib/format";

const REPO = "https://github.com/yu7dan/taotell";

export function Verify({ summary, embedded = false }: { summary: Summary; embedded?: boolean }) {
  const { source } = useApp();
  const epoch = summary.epoch;
  const bundle = `/data/${source}/bundle`;
  return (
    <div className={embedded ? "" : "wrap"}>
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <h2>Or do it offline, from the repository</h2>
          <p>
            A validator here is a pure function of public data. Its inputs are chain reads pinned to a block and one
            drand signature per round; everything else follows.
          </p>
        </div>
      </div>

      <div className="grid grid-2">
        <div className="card card-pad">
          <h3>1 · Recompute the bundle, offline</h3>
          <p className="muted small" style={{ margin: "6px 0 12px" }}>
            Rebuilds every question, opened sheet, outcome, score and weight from the stored sections, ciphertexts and
            drand signatures. No chain, no network.
          </p>
          <pre>{`git clone ${REPO} && cd taotell
uv sync --extra miner
# fetch the published bundle next to the code
mkdir -p live && curl -sL ${typeof window === "undefined" ? "" : window.location.origin}${bundle}.tar.gz | tar xz -C live
uv run taotell oracle recompute --data live`}</pre>
          <p className="small faint" style={{ marginTop: 8 }}>
            Expected: <code>"ok": true</code>, and the same <code>inputs_digest</code> and <code>weights_u16</code> as
            below.
          </p>
        </div>
        <div className="card card-pad">
          <h3>2 · The numbers to compare</h3>
          {epoch ? (
            <dl className="kv" style={{ marginTop: 10 }}>
              <dt>Epoch</dt>
              <dd className="num">{utc(epoch.batch)}</dd>
              <dt>Window</dt>
              <dd className="num">
                {epoch.questions.toLocaleString()} questions · {epoch.batches} batches
              </dd>
              <dt>Inputs digest</dt>
              <dd className="mono small" style={{ overflowWrap: "anywhere" }}>
                {epoch.inputs_digest}
              </dd>
              <dt>Weights (u16)</dt>
              <dd className="mono small" style={{ overflowWrap: "anywhere" }}>
                {Object.entries(epoch.weights_u16)
                  .map(([hotkey, weight]) => `${shortKey(hotkey)}: ${weight}`)
                  .join("  ·  ") || "none"}
              </dd>
              <dt>Burned</dt>
              <dd className="num">{pct(epoch.burn_bp, 2)}</dd>
              <dt>On chain</dt>
              <dd className="num">
                {summary.weights_on_chain
                  ? `set at block ${summary.weights_on_chain.block.toLocaleString()} (${summary.weights_on_chain.extrinsic ?? "no id"})`
                  : source === "replay"
                    ? "a replay sets no weights"
                    : "not set by this validator yet"}
              </dd>
            </dl>
          ) : (
            <p className="muted small" style={{ marginTop: 8 }}>
              The first epoch is written when the first batch resolves, six hours after the first round closes.
            </p>
          )}
        </div>
      </div>

      <section className="section">
        <div className="section-head">
          <div>
            <h2>What is in the bundle</h2>
            <p>
              Canonical JSON: sorted keys, no whitespace, no wall-clock time of the machine that wrote it. Two
              validators that read the same chain write the same bytes.
            </p>
          </div>
          {source === "live" && (
            <a className="small" href={`${bundle}/config.json`}>
              config.json →
            </a>
          )}
        </div>
        <div className="card table-wrap">
          <table>
            <thead>
              <tr>
                <th>File</th>
                <th>Holds</th>
                <th>Comes from</th>
              </tr>
            </thead>
            <tbody>
              {[
                ["config.json", "schedule, networks, every parameter", "written once per season"],
                ["sections/<unix>.json", "mainnet storage values at a schedule time", "input: chain read at a pinned block"],
                ["rounds/<k>/round.json", "open anchor, base rates, 400 questions", "derived from sections"],
                ["rounds/<k>/sealed.json", "close anchor, registered hotkeys, ciphertexts", "input: chain read at the close block"],
                ["rounds/<k>/sheets.json", "drand signature, opened sheets, rejections", "input: one drand signature; the rest derived"],
                ["rounds/<k>/resolution-<h>.json", "resolve anchor, outcomes", "derived from sections"],
                ["epochs/<unix>.json", "ranking, coefficients, pays, weights, inputs digest", "derived from all of the above"],
              ].map(([file, holds, from]) => (
                <tr key={file}>
                  <td className="mono">{file}</td>
                  <td>{holds}</td>
                  <td className="muted">{from}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <div>
            <h2>Check an input against the chain</h2>
            <p>
              The inputs themselves are public. Any section can be read again from an archive node, and any sealed
              sheet from the state of its close block.
            </p>
          </div>
        </div>
        <div className="grid grid-2">
          <div className="card card-pad">
            <h3>An outcome</h3>
            <p className="muted small" style={{ margin: "6px 0 10px" }}>
              A question says “pool price of subnet N at or above X at the first block at or after T”. Open the{" "}
              <Link to="/app/rounds">round</Link>, take the resolve block, and read two storage values at it:
            </p>
            <pre>{`SubtensorModule.SubnetTAO[N]      # rao
SubtensorModule.SubnetAlphaIn[N]  # rao
price = SubnetTAO * 10^9 // SubnetAlphaIn
outcome = price >= X`}</pre>
          </div>
          <div className="card card-pad">
            <h3>A sheet</h3>
            <p className="muted small" style={{ margin: "6px 0 10px" }}>
              Read the commitments of NetUID {summary.netuid} at the close block. A sheet is admitted only if a
              timelocked commitment for the round's drand round is in that state, and the plaintext names the hotkey
              that committed it.
            </p>
            <pre>{`Commitments at block <close>  →  ciphertext, reveal_round
drand quicknet signature of reveal_round  →  plaintext
plaintext = "TT" | version | round | hotkey | n | n answers`}</pre>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Other checks the repository runs</h2>
        </div>
        <div className="grid grid-3">
          <div className="card card-pad">
            <h3>The attack lab</h3>
            <pre style={{ marginTop: 8 }}>uv run taotell prove-mechanism --compare</pre>
            <p className="small muted" style={{ marginTop: 8 }}>
              Nineteen adversarial populations against the deployed scoring function. <Link to="/docs/attacks">Results →</Link>
            </p>
          </div>
          <div className="card card-pad">
            <h3>The mainnet backtest</h3>
            <pre style={{ marginTop: 8 }}>uv run --extra miner taotell oracle backtest</pre>
            <p className="small muted" style={{ marginTop: 8 }}>
              27 days of recorded state through the live code path. <Link to="/docs/questions">Results →</Link>
            </p>
          </div>
          <div className="card card-pad">
            <h3>The test suite</h3>
            <pre style={{ marginTop: 8 }}>uv run pytest -q</pre>
            <p className="small muted" style={{ marginTop: 8 }}>
              Runs on every push, with the lab and the backtest. <a href={`${REPO}/actions`}>CI →</a>
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
