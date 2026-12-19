import { Link, useApp } from "../lib/app";
import type { Summary } from "../lib/data";
import { pct, shortKey, utc } from "../lib/format";

const REPO = "https://github.com/yu7dan/taotell";

export function Verify({ summary }: { summary: Summary }) {
  const { source } = useApp();
  const epoch = summary.epoch;
  const bundle = `/data/${source}/bundle`;
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <span className="eyebrow">Verify</span>
          <h1 style={{ fontSize: "clamp(28px, 3.6vw, 40px)", marginTop: 8 }}>Do not trust this site. Recompute it.</h1>
          <p className="lede" style={{ marginTop: 12 }}>
            A validator here is a pure function of public data. Its inputs are chain reads pinned to a block and one
            drand signature per round; everything else follows. The inputs and outputs are published as files, and
            one command rebuilds the outputs from the inputs and compares bytes.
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
              Nineteen adversarial populations against the deployed scoring function. <Link to="/mechanism#attacks">Results →</Link>
            </p>
          </div>
          <div className="card card-pad">
            <h3>The mainnet backtest</h3>
            <pre style={{ marginTop: 8 }}>uv run --extra miner taotell oracle backtest</pre>
            <p className="small muted" style={{ marginTop: 8 }}>
              27 days of recorded state through the live code path. <Link to="/mechanism#backtest">Results →</Link>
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

export function Mine({ summary }: { summary: Summary }) {
  const { source } = useApp();
  const open = summary.status.open_round;
  const round = open ?? Math.max(0, summary.status.rounds - 1);
  const roundFile = `/data/live/bundle/rounds/${String(round).padStart(5, "0")}/round.json`;
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <span className="eyebrow">Mine</span>
          <h1 style={{ fontSize: "clamp(28px, 3.6vw, 40px)", marginTop: 8 }}>One transaction per round.</h1>
          <p className="lede" style={{ marginTop: 12 }}>
            A miner needs a registered hotkey and a chain connection. There is no validator endpoint to reach, no
            reveal step, and nothing to keep secret after sealing: you answer a round with one timelocked commitment,
            and the chain does the rest.
          </p>
        </div>
        <span className={`pill ${open !== null && source === "live" ? "live" : ""}`}>
          <span className="dot" />
          {open !== null
            ? `round ${open} open until ${utc(summary.status.open_round_closes_at as string, false)}`
            : `round ${summary.status.next_round} opens ${utc(summary.status.next_round_opens_at)}`}
        </span>
      </div>

      <div className="grid grid-2">
        <div className="card card-pad">
          <h3>Run a reference miner</h3>
          <div className="steps" style={{ marginTop: 12 }}>
            <div className="step">
              <div>
                <b>Install</b>
                <pre style={{ marginTop: 6 }}>{`git clone ${REPO} && cd taotell
uv sync --extra miner`}</pre>
              </div>
            </div>
            <div className="step">
              <div>
                <b>Register a hotkey on testnet NetUID {summary.netuid}</b>
                <p className="small muted" style={{ marginTop: 4 }}>
                  With btcli or the SDK; the burn is 0.0005 test TAO. Your coldkey pays the fee of each seal.
                </p>
              </div>
            </div>
            <div className="step">
              <div>
                <b>Get the season config and run</b>
                <pre style={{ marginTop: 6 }}>{`mkdir -p live/oracle && curl -sL ${typeof window === "undefined" ? "" : window.location.origin}/data/live/bundle.tar.gz | tar xz -C live
uv run taotell oracle miner --data live \\
  --wallet-name <wallet> --hotkey <hotkey> --mode trend`}</pre>
                <p className="small muted" style={{ marginTop: 6 }}>
                  The miner reads the round's questions, fits its model on what has resolved, and seals one sheet.
                  Modes: <code>trend</code>, <code>ema</code>, <code>flow</code>, <code>momentum</code>. They are
                  starting points — running the same model as someone ranked above you pays nothing.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="card card-pad">
          <h3>Or bring your own model</h3>
          <p className="muted small" style={{ margin: "6px 0 10px" }}>
            Everything you need is public. The questions of the current round:
          </p>
          <pre>
            <a href={roundFile}>{roundFile}</a>
          </pre>
          <p className="muted small" style={{ margin: "12px 0 6px" }}>
            Answer in question order, one byte each, and seal the sheet to the round's <code>reveal_round</code>:
          </p>
          <pre>{`offset  size  field
0       2     "TT"
2       1     version = 1
3       4     round index, u32 little endian
7       32    your hotkey public key
39      2     question count n
41      n     0 = abstain, 1..199 = probability / 0.5%`}</pre>
          <pre style={{ marginTop: 10 }}>{`from taotell.oracle import chainio, sheet
payload = sheet.encode(round_index, hotkey_public_key, values)
await chainio.seal(client, wallet, ${summary.netuid}, payload, reveal_round)`}</pre>
        </div>
      </div>

      <section className="section">
        <div className="section-head">
          <h2>The rules that decide your weight</h2>
        </div>
        <div className="grid grid-3">
          <Rule title="Seal before the close block">
            A sheet counts only if it is in the state of the first block at or after the close time. Seal early: the
            extrinsic has to land.
          </Rule>
          <Rule title="Abstain where you know nothing">
            A zero byte is scored as the public reference: no gain, no loss. Guessing costs skill; abstaining does
            not.
          </Rule>
          <Rule title="Beat the reference, significantly">
            Nothing is paid below 3.54 standard errors of skill over the reference, with at least{" "}
            {summary.scoring.min_batches} resolved batches in the 14-day window.
          </Rule>
          <Rule title="Be different, or be better">
            You are paid for the error you remove from what the miners ranked above you left. To rank above someone
            you need 5% more skill and a significant difference.
          </Rule>
          <Rule title="Do not copy">
            You cannot read a sheet before the close. Replaying someone's ciphertext names their hotkey and is
            rejected. Re-running their model ranks below them and finds nothing left.
          </Rule>
          <Rule title="Stay calibrated">
            Half your true deviation loses skill; double fails the gate. The oracle adopts at most 100% of what you
            say.
          </Rule>
        </div>
        <p className="small faint" style={{ marginTop: 12 }}>
          The full mechanism, with the attack table: <Link to="/mechanism">Mechanism</Link>. How your sheet was
          treated in each round: <Link to="/app/miners">Miners</Link>.
        </p>
      </section>
    </div>
  );
}

function Rule({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="card card-pad">
      <h3>{title}</h3>
      <p className="muted small" style={{ marginTop: 4 }}>
        {children}
      </p>
    </div>
  );
}
