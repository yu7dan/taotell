import { useEffect, useState, type ReactNode } from "react";

import { Code, Loading, REPO } from "../components/shell";
import { Link } from "../lib/app";
import { useJson, type Summary } from "../lib/data";
import { utc } from "../lib/format";
import { Attacks, Backtest, type Evidence } from "./mechanism";

/* One documentation section: every page has the same frame — a group, a title,
   a lede, numbered h2 sections, and previous/next at the foot. */

interface Page {
  slug: string;
  group: string;
  title: string;
  lede: string;
  body: (props: { summary: Summary | null; evidence: Evidence | null }) => ReactNode;
}

const origin = typeof window === "undefined" ? "" : window.location.origin;

function Note({ children }: { children: ReactNode }) {
  return (
    <div className="note">
      <p>{children}</p>
    </div>
  );
}

function H2({ id, children }: { id: string; children: ReactNode }) {
  return <h2 id={id}>{children}</h2>;
}

const PAGES: Page[] = [
  {
    slug: "",
    group: "Start",
    title: "What TaoTell is",
    lede: "A forecast oracle for Bittensor's own economy: where each subnet's moving price, emission and pool depth will be, as probabilities with a public track record.",
    body: () => (
      <>
        <H2 id="one-paragraph">In one paragraph</H2>
        <p>
          Every six hours TaoTell asks 400 questions about the 16 subnets that receive the most emission. Each question
          is of the form <em>"will this metric be at or above this level at that block?"</em> Miners answer all of them
          with one transaction, sealed on chain so nobody can read or copy it. When the time comes, the outcome is read
          from chain state. Miners are paid for the error they remove from a public reference forecast, and whatever
          nobody earns is burned.
        </p>
        <H2 id="who">Who it is for</H2>
        <div className="grid grid-3">
          <div className="card card-pad flat">
            <h4>Stakers and delegators</h4>
            <p>The moving price decides deregistration, emission is yield, pool depth is slippage. See them a day ahead.</p>
          </div>
          <div className="card card-pad flat">
            <h4>Subnet teams</h4>
            <p>An outside, scored view of where your subnet is heading, and a badge that shows it.</p>
          </div>
          <div className="card card-pad flat">
            <h4>Agents and analysts</h4>
            <p>One HTTP call or one MCP server for any probability, with the files that prove it.</p>
          </div>
        </div>
        <H2 id="three-ideas">Three ideas the design rests on</H2>
        <ol>
          <li>
            <strong>The chain is the only channel.</strong> Questions come from chain state, forecasts are timelocked
            commitments in chain state, outcomes are storage reads at a pinned block. A validator is a pure function of
            public data.
          </li>
          <li>
            <strong>Pay for added information, not for accuracy.</strong> A second copy of a good model adds nothing and
            earns nothing.
          </li>
          <li>
            <strong>Every claim is a command.</strong> The attack table, the backtest and the recomputation all run from
            the repository, in CI.
          </li>
        </ol>
        <H2 id="status">Where it stands</H2>
        <p>
          TaoTell runs on Bittensor testnet, NetUID 674. Questions are about mainnet. All miners and the validator are
          run by the author today; the design does not need them to be. There are no funds, no betting and no outcome
          tokens. What is not solved is listed on <Link to="/docs/limits">its own page</Link>.
        </p>
      </>
    ),
  },
  {
    slug: "rounds",
    group: "How it works",
    title: "A round",
    lede: "A round is 400 questions that open, close and unlock together. Four pinned blocks define it.",
    body: ({ summary }) => (
      <>
        <H2 id="timeline">Timeline</H2>
        <pre>{`opens_at            closes_at   +60 s        closes_at + 6 h     closes_at + 24 h
   |---- commit window ----|------|----------------|--------------------|
   |  questions are fixed  |      drand unlocks    resolve batch 1      resolve batch 2
   |  miners seal sheets   |      the sheets
open anchor            close anchor             resolve anchor       resolve anchor
(mainnet)              (subnet's chain)         (mainnet)            (mainnet)`}</pre>
        <p>
          Rounds open every {summary?.schedule.period_hours ?? 6} hours and stay open for{" "}
          {summary?.schedule.commit_window_minutes ?? 60} minutes.
          {summary && <> The current season started {utc(summary.schedule.genesis)}.</>}
        </p>
        <H2 id="anchors">Anchors</H2>
        <p>
          An <strong>anchor</strong> is the first block whose timestamp is at or after a schedule time. It is found by
          search and accepted only after reading that the block's timestamp is at or after the time and the previous
          block's is before it. Every participant finds the same block.
        </p>
        <table>
          <thead>
            <tr>
              <th>Anchor</th>
              <th>Chain</th>
              <th>What is read there</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>open</td>
              <td>mainnet</td>
              <td>the state the questions and thresholds are computed from</td>
            </tr>
            <tr>
              <td>close</td>
              <td>the subnet's chain</td>
              <td>the sealed sheets that count, and the registered hotkeys</td>
            </tr>
            <tr>
              <td>resolve</td>
              <td>mainnet</td>
              <td>the outcomes, one batch per horizon</td>
            </tr>
          </tbody>
        </table>
        <H2 id="phases">Phases</H2>
        <ul>
          <li>
            <strong>Open.</strong> Questions are public. Miners seal sheets.
          </li>
          <li>
            <strong>Sealed.</strong> The window has closed; the sheets are on chain and unreadable.
          </li>
          <li>
            <strong>Revealed.</strong> The drand round has been published; anyone can open the sheets. The oracle's
            forecast for the round exists from here on.
          </li>
          <li>
            <strong>Resolved.</strong> Outcomes are read, the scoring window moves, weights are set.
          </li>
        </ul>
        <Note>Times are integer Unix seconds and the drand round is computed from public parameters, so a miner needs no validator to know what to seal to.</Note>
      </>
    ),
  },
  {
    slug: "questions",
    group: "How it works",
    title: "Questions",
    lede: "Nobody writes questions. They are generated from chain state, and each one resolves with a storage read and one integer comparison.",
    body: ({ evidence }) => (
      <>
        <H2 id="families">Four metrics, five families</H2>
        <table>
          <thead>
            <tr>
              <th>Family</th>
              <th>Metric, from storage at one block</th>
              <th>Horizon</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Moving price</td>
              <td>
                <code>SubnetMovingPrice</code> — the on-chain price EMA
              </td>
              <td>24 h</td>
            </tr>
            <tr>
              <td>Emission</td>
              <td>
                <code>SubnetTaoInEmission</code> — TAO per block into the pool
              </td>
              <td>6 h, 24 h</td>
            </tr>
            <tr>
              <td>Pool depth</td>
              <td>
                <code>SubnetTAO</code> — TAO held in the pool
              </td>
              <td>24 h</td>
            </tr>
            <tr>
              <td>Spot price</td>
              <td>
                <code>SubnetTAO × 10⁹ ÷ SubnetAlphaIn</code>
              </td>
              <td>24 h</td>
            </tr>
          </tbody>
        </table>
        <p>
          The moving price matters because the lowest moving price among non-immune subnets is the next subnet to be
          deregistered. Emission is a staker's yield. Pool depth is their slippage.
        </p>
        <H2 id="ladder">The ladder</H2>
        <p>
          For each of the 16 subnets and each family, five questions share one shape:{" "}
          <em>"at or above X?"</em> for five values of X. The thresholds sit at −2.5, −0.8, 0, +0.8 and +2.5 times the
          metric's own recent volatility on that subnet, so the ladder is narrow for a quiet subnet and wide for a
          volatile one. No question is trivially yes or no.
        </p>
        <p>Five rungs cut the future into six intervals; together they trace the forecast distribution.</p>
        <H2 id="reference">The public reference</H2>
        <p>
          Every question carries a reference forecast: the base rate of its rung — how often questions of that family on
          that rung have resolved yes so far. It is calibrated and knows nothing about any particular subnet. That is
          exactly what a miner has to add, and everything is scored against it.
        </p>
        <H2 id="forecastable">What can be forecast</H2>
        <p>
          Before choosing the families we replayed 27 days of mainnet state through the factory and asked whether a
          model fitted only on the past beats the base rate.
        </p>
        {evidence ? <Backtest evidence={evidence} /> : <Loading />}
        <H2 id="void">Void questions</H2>
        <p>
          A question is void, and not scored, when the netuid is gone, was re-registered to another subnet, or the
          metric is undefined at the resolve block.
        </p>
      </>
    ),
  },
  {
    slug: "sheets",
    group: "How it works",
    title: "Sealed sheets",
    lede: "A miner answers a whole round with one transaction: a timelocked commitment that the chain itself holds until the round has closed.",
    body: () => (
      <>
        <H2 id="format">The sheet</H2>
        <p>The plaintext a miner seals is 41 header bytes and one byte per question:</p>
        <pre>{`offset  size  field
0       2     "TT"
2       1     version (1)
3       4     round index, u32 little endian
7       32    the miner's hotkey public key
39      2     question count n
41      n     0 = abstain, 1..199 = probability in 0.5% steps`}</pre>
        <p>
          It is submitted as <code>Commitments.set_commitment</code>, signed by the hotkey and timelock-encrypted to the
          round's drand round.
        </p>
        <H2 id="admission">Which sheets count</H2>
        <Note>
          A sheet counts for a round if and only if a timelocked commitment by a registered hotkey is present in the
          state of the round's close block, sealed to the round's drand round.
        </Note>
        <p>
          The validator opens it with the public drand signature of that round. The signature is stored with the
          evidence, so the sheets reopen offline.
        </p>
        <H2 id="removes">What this removes</H2>
        <ul>
          <li>
            <strong>No validator endpoint.</strong> A miner needs a wallet and a chain connection. Nothing has to be
            reachable, and a second validator needs no cooperation from the first.
          </li>
          <li>
            <strong>No reveal step.</strong> Nobody can decline to reveal a bad sheet.
          </li>
          <li>
            <strong>No backdating.</strong> A commitment made after the close block is not in its state.
          </li>
          <li>
            <strong>No copying.</strong> A sheet is unreadable until after the close.
          </li>
        </ul>
        <H2 id="replay">Why the hotkey is inside</H2>
        <p>
          A timelock ciphertext is not bound to its sender, and the chain does accept a replayed ciphertext from another
          hotkey. Without the key in the plaintext, a miner could own an identical sheet without being able to read it.
          A sheet that names a different hotkey is void.
        </p>
        <p>
          Measured on testnet 674: an honest seal (<code>8696680-0006</code>) was admitted; another hotkey replaying its
          bytes (<code>8696684-0006</code>) was rejected; a seal two blocks after the close (<code>8696688-0006</code>)
          was accepted by the chain and not admitted.
        </p>
      </>
    ),
  },
  {
    slug: "scoring",
    group: "Mechanism",
    title: "Scoring",
    lede: "Miners are ranked by proven skill, and each is paid for the error it removes from what the miners above it left.",
    body: () => (
      <>
        <H2 id="steps">Four steps</H2>
        <div className="grid grid-2">
          <div className="card card-pad flat">
            <span className="eyebrow">1 · Gate</span>
            <p>
              A miner counts only if its Brier skill over the reference is positive beyond 3.54 standard errors,
              clustered by resolution batch. That is the 5% level across 256 UID slots.
            </p>
          </div>
          <div className="card card-pad flat">
            <span className="eyebrow">2 · Rank</span>
            <p>
              Seniority first. A miner overtakes a more senior one only with 5% more skill and a significant paired
              difference.
            </p>
          </div>
          <div className="card card-pad flat">
            <span className="eyebrow">3 · Pay</span>
            <p>
              Walk the ranking once. Each miner is fitted against the error still unexplained; its pay is exactly the
              squared error that removes.
            </p>
          </div>
          <div className="card card-pad flat">
            <span className="eyebrow">4 · Burn</span>
            <p>
              Miners together receive min(1, skill ÷ 10%) of the emission, where skill is the share of the reference's
              error the oracle removes.
            </p>
          </div>
        </div>
        <H2 id="walk">The walk</H2>
        <pre>{`d_i = sheet_i − reference          r = outcome − reference

res = r
for i in ranking:
    c_i   = clamp( ⟨d_i, res⟩ / ⟨d_i, d_i⟩ , 0, 1 )
    pay_i = |res|² − |res − c_i·d_i|²
    res   = res − c_i·d_i

published forecast = reference + Σ c_i · d_i`}</pre>
        <p>
          An abstention counts as the reference, so it has zero deviation: no gain, no loss. The published ladder is then
          projected onto non-increasing values, because "at or above X" cannot become more likely as X rises.
        </p>
        <H2 id="guarantees">What the walk guarantees</H2>
        <Note>
          <strong>A miner's pay depends only on itself and the miners ranked above it.</strong> Nothing a lower-ranked
          identity submits can reduce it.
        </Note>
        <Note>
          <strong>A copy finds nothing left.</strong> Exact, jittered or re-derived, a copy ranks below its original
          unless it is significantly better, and the original has already explained what it knows.
        </Note>
        <H2 id="joint">Why not fit everything jointly</H2>
        <p>
          The first version did, and it passed every synthetic attack we had written. Replaying 27 days of mainnet state
          through it did not: a second identity submitting the best miner's sheet with ±1% noise took 86% of that
          miner's credit.
        </p>
        <p>
          A joint least-squares fit is free to put weight on the noise that separates a copy from its original, and that
          weight is <em>larger</em> for smaller jitter. The walk gives the copy nothing. The case is now a test.
        </p>
        <H2 id="exact">Exact arithmetic</H2>
        <p>
          Everything is integer arithmetic on basis points, in{" "}
          <a href={`${REPO}/blob/main/src/taotell/oracle/contribution.py`}>one Python function</a> and{" "}
          <a href={`${REPO}/blob/main/portal/src/engine/contribution.ts`}>one TypeScript function</a> that CI checks
          against each other bit for bit. The TypeScript one runs the <Link to="/app/simulator">simulator</Link> and the{" "}
          <Link to="/app/verify">in-browser verification</Link>.
        </p>
      </>
    ),
  },
  {
    slug: "attacks",
    group: "Mechanism",
    title: "Attacks",
    lede: "Nineteen adversarial populations run against the deployed scoring function in CI. Seven adversaries also run live on the testnet.",
    body: ({ evidence }) => (
      <>
        <H2 id="method">How they are measured</H2>
        <p>
          The scoring function itself — not a model of it — is run against a fixed honest population plus an attacker. An
          identity attack is compared with the same attacker running one identity; a no-skill attack with zero. A row
          over its bound fails the test suite.
        </p>
        <pre>uv run taotell prove-mechanism --compare</pre>
        <H2 id="table">Results</H2>
        {evidence ? <Attacks evidence={evidence} /> : <Loading />}
        <H2 id="live">Live adversaries</H2>
        <table>
          <thead>
            <tr>
              <th>Adversary</th>
              <th>What it does</th>
              <th>Expected</th>
            </tr>
          </thead>
          <tbody>
            {[
              ["coin", "50% on everything", "fails the gate"],
              ["reference", "the public reference on everything", "zero deviation, unpaid"],
              ["noise", "the reference plus random noise", "fails the gate"],
              ["clone", "another miner's exact sheet under a second hotkey", "duplicate of the senior hotkey"],
              ["jitter", "that sheet with ±1% noise", "ranked below it, paid nothing"],
              ["replay", "another miner's ciphertext, copied from chain state", "rejected: sealed for a different hotkey"],
              ["late", "a sheet sealed after the close block", "not admitted"],
            ].map(([name, what, expected]) => (
              <tr key={name}>
                <td>
                  <code>{name}</code>
                </td>
                <td>{what}</td>
                <td>{expected}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Their sheets and results are on the <Link to="/app/miners">miners page</Link>.
        </p>
      </>
    ),
  },
  {
    slug: "limits",
    group: "Mechanism",
    title: "What is not solved",
    lede: "Stated here so nobody has to find it.",
    body: () => (
      <>
        {[
          ["reference", "The reference is weak on purpose", "A base rate is easy to beat on the moving price, where knowing it is an EMA is already worth 25%. The intended remedy is a ratchet — each season the best published miner model becomes the next reference — and it is only a plan."],
          ["winner", "Winner-take-most", "Shared information is credited to whoever ranks first. A specialist whose knowledge a generalist also has is paid only for the difference, which can be nothing."],
          ["incumbents", "Incumbents are sticky", "A newcomer overtakes only with a 5% margin and a significant difference. One that is better by less is paid only for what it adds. Five noisy re-implementations of an incumbent's model still collect a third of the emission in the lab for the noise they average out."],
          ["warmup", "The first days pay nobody", "Twenty resolved batches are required before any weight: about two and a half days of rounds."],
          ["insample", "Coefficients are fitted in-sample", "One pass, no cross-fitting. Each ranked miner can pick up about one degree of freedom of chance fit — negligible at 20,000 questions, not at 500."],
          ["stake", "No stake at risk", "A miner cannot lose anything but its registration fee. The gate keeps noise out; it does not punish it."],
          ["operator", "One operator today", "Every miner and the validator on NetUID 674 are run by the author. An independent validator needs only the chain; proving that on a second machine is in progress."],
          ["archive", "Late validators need an archive node", "The public mainnet endpoint keeps about three hours of state. A validator that was down reads older anchors from the archive, which rate-limits bursts."],
          ["deps", "Dependencies", "drand quicknet and the commitments pallet. If drand stalls, sheets do not open; if the subnet owner enables commitment burn, the free hotkey-signed call is unavailable."],
          ["onchain", "On-chain metrics only", "Every question resolves from Subtensor storage. That makes resolution trustless, and it limits what can be asked."],
        ].map(([id, title, text]) => (
          <div key={id}>
            <H2 id={id}>{title}</H2>
            <p>{text}</p>
          </div>
        ))}
        <p style={{ marginTop: 36 }}>
          The longer version, with the numbers behind each point, is in the{" "}
          <a href={`${REPO}/blob/main/docs/oracle.md#6-what-is-not-solved`}>mechanism paper</a>.
        </p>
      </>
    ),
  },
  {
    slug: "mine",
    group: "Build",
    title: "Mine",
    lede: "One transaction per round. A miner needs a registered hotkey and a chain connection; there is no validator to reach and no reveal step.",
    body: ({ summary }) => (
      <>
        <H2 id="reference-miner">Run a reference miner</H2>
        <ol>
          <li>
            Install.
            <Code text={`git clone ${REPO} && cd taotell\nuv sync --extra miner`} />
          </li>
          <li>
            Register a hotkey on testnet NetUID {summary?.netuid ?? 674}. The burn is 0.0005 test TAO, and your coldkey
            pays the fee of each seal.
          </li>
          <li>
            Fetch the published bundle and start.
            <Code
              text={`mkdir -p live && curl -sL ${origin}/data/live/bundle.tar.gz | tar xz -C live\nuv run taotell oracle miner --data live \\\n  --wallet-name <wallet> --hotkey <hotkey> --mode trend`}
            />
          </li>
        </ol>
        <p>
          Modes: <code>trend</code>, <code>ema</code>, <code>flow</code>, <code>momentum</code>. They are starting
          points. Running the same model as someone ranked above you pays nothing.
        </p>
        <H2 id="own-model">Bring your own model</H2>
        <p>
          The questions of a round are a public file, <code>rounds/&lt;k&gt;/round.json</code> in the bundle. Answer in
          question order, one byte each, and seal to the round's <code>reveal_round</code>:
        </p>
        <Code text={`from taotell.oracle import chainio, sheet\n\npayload = sheet.encode(round_index, hotkey_public_key, values)   # values: 0 or 1..199\nawait chainio.seal(client, wallet, ${summary?.netuid ?? 674}, payload, reveal_round)`} />
        <H2 id="rules">The rules that decide your weight</H2>
        <ul>
          <li>
            <strong>Seal before the close block.</strong> A sheet counts only if it is in that block's state. Seal early.
          </li>
          <li>
            <strong>Abstain where you know nothing.</strong> A zero byte is scored as the reference. Guessing costs
            skill; abstaining does not.
          </li>
          <li>
            <strong>Beat the reference, significantly.</strong> Nothing is paid below 3.54 standard errors of skill, with
            at least {summary?.scoring.min_batches ?? 20} resolved batches in the 14-day window.
          </li>
          <li>
            <strong>Be different, or be better.</strong> You are paid for what the miners ranked above you left. To rank
            above someone you need 5% more skill and a significant difference.
          </li>
          <li>
            <strong>Stay calibrated.</strong> Half your true deviation loses skill; double fails the gate.
          </li>
        </ul>
      </>
    ),
  },
  {
    slug: "api",
    group: "Build",
    title: "HTTP API",
    lede: "Read-only JSON, no key. The API holds no data of its own: every answer is read from the same published files the site reads.",
    body: () => <Api />,
  },
  {
    slug: "mcp",
    group: "Build",
    title: "MCP server",
    lede: "One URL gives an agent five tools. Stateless and read-only; forecasts come with links to the files that prove them.",
    body: () => (
      <>
        <H2 id="connect">Connect</H2>
        <Code text={`{\n  "mcpServers": {\n    "taotell": { "url": "${origin}/api/mcp" }\n  }\n}`} />
        <p>
          Claude Code: <code>claude mcp add --transport http taotell {origin}/api/mcp</code>
        </p>
        <H2 id="tools">Tools</H2>
        <table>
          <thead>
            <tr>
              <th>Tool</th>
              <th>Returns</th>
            </tr>
          </thead>
          <tbody>
            {[
              ["get_forecast", "A probability for a subnet, metric and level, with the ladder it came from and where to verify it."],
              ["list_subnets", "The subnets in the latest round and the oracle's record on each."],
              ["get_round", "Phase, times and sheets of the latest or a given round."],
              ["track_record", "Brier against the reference by family, calibration, emission paid and burned."],
              ["explain_weight", "Why a miner has the weight it has: gate, rank, share adopted, sheets."],
            ].map(([name, what]) => (
              <tr key={name}>
                <td>
                  <code>{name}</code>
                </td>
                <td>{what}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <H2 id="raw">Without a client</H2>
        <p>The server speaks JSON-RPC 2.0 over POST.</p>
        <Code
          text={`curl -s ${origin}/api/mcp -H 'content-type: application/json' \\\n  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"get_forecast","arguments":{"netuid":64,"metric":"moving_price"}}}'`}
        />
      </>
    ),
  },
  {
    slug: "verify",
    group: "Build",
    title: "Verify",
    lede: "A validator is a pure function of public data. Its inputs and outputs are published as files; rebuild the outputs and compare bytes.",
    body: () => (
      <>
        <H2 id="browser">In your browser</H2>
        <p>
          The <Link to="/app/verify">Verify tool</Link> downloads the files of the current scoring window, checks each
          against its recorded sha256, runs the scoring function and compares every weight with the published one.
        </p>
        <H2 id="offline">Offline, from the repository</H2>
        <Code text={`git clone ${REPO} && cd taotell\nuv sync --extra miner\nmkdir -p live && curl -sL ${origin}/data/live/bundle.tar.gz | tar xz -C live\nuv run taotell oracle recompute --data live`} />
        <p>
          It rebuilds every question, opened sheet, outcome, score and weight from the stored chain reads, ciphertexts
          and drand signatures. No chain, no network. Expected: <code>"ok": true</code>.
        </p>
        <H2 id="bundle">What is in the bundle</H2>
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Holds</th>
              <th>Is</th>
            </tr>
          </thead>
          <tbody>
            {[
              ["config.json", "schedule, networks, every parameter", "written once"],
              ["sections/<unix>.json", "mainnet storage values at a schedule time", "input"],
              ["rounds/<k>/round.json", "open anchor, base rates, questions", "derived"],
              ["rounds/<k>/sealed.json", "close anchor, hotkeys, ciphertexts", "input"],
              ["rounds/<k>/sheets.json", "drand signature, opened sheets, rejections", "input + derived"],
              ["rounds/<k>/resolution-<h>.json", "resolve anchor, outcomes", "derived"],
              ["epochs/<unix>.json", "ranking, coefficients, pays, weights", "derived"],
            ].map(([file, holds, kind]) => (
              <tr key={file}>
                <td>
                  <code>{file}</code>
                </td>
                <td>{holds}</td>
                <td>{kind}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          Canonical JSON: sorted keys, no whitespace, no wall-clock time of the machine that wrote it. Two validators
          that read the same chain write the same bytes.
        </p>
        <H2 id="chain">Check an input against the chain</H2>
        <p>An outcome is two storage values at the resolve block and one comparison:</p>
        <pre>{`SubtensorModule.SubnetTAO[N]      # rao
SubtensorModule.SubnetAlphaIn[N]  # rao
price   = SubnetTAO * 10^9 // SubnetAlphaIn
outcome = price >= threshold`}</pre>
        <H2 id="more">The other checks</H2>
        <pre>{`uv run taotell prove-mechanism --compare     # the attack table
uv run --extra miner taotell oracle backtest  # 27 days of mainnet history
uv run pytest -q                              # everything, as in CI`}</pre>
      </>
    ),
  },
];

const ENDPOINTS: { id: string; call: string; what: string; params: [string, string][] }[] = [
  {
    id: "forecast",
    call: "/api/forecast?netuid=64&metric=moving_price&horizon=24h&at_or_above=0.0535",
    what: "One probability: that a metric of a subnet is at or above a level at the round's resolve time. Exact at the round's five thresholds, linear between them.",
    params: [
      ["netuid", "subnet id; rounds cover the 16 subnets with the most emission"],
      ["metric", "moving_price · tao_in_emission · tao_reserve · pool_price"],
      ["horizon", "24h, or 6h for tao_in_emission (default 24h)"],
      ["at_or_above", "level in TAO, or TAO per block for emission (default: the value at the open)"],
      ["source", "live (default) or replay"],
    ],
  },
  { id: "subnet", call: "/api/subnet?netuid=64", what: "Every family's forecast for one subnet and its record. Without netuid: the subnets in the latest round.", params: [["netuid", "optional"]] },
  { id: "round", call: "/api/round", what: "The latest round, or a given one: phase, times, sheets sealed, admitted and rejected with reasons.", params: [["index", "optional round index"]] },
  { id: "badge", call: "/api/badge?netuid=64&metric=moving_price", what: "An SVG badge: the probability that the metric ends at or above its opening value.", params: [["netuid, metric", "as above"]] },
];

function Api() {
  const [answer, setAnswer] = useState<Record<string, string>>({});
  const run = async (id: string, call: string) => {
    setAnswer((current) => ({ ...current, [id]: "…" }));
    try {
      const response = await fetch(call);
      const text = id === "badge" ? await response.text() : JSON.stringify(await response.json(), null, 1);
      setAnswer((current) => ({ ...current, [id]: text }));
    } catch (error) {
      setAnswer((current) => ({ ...current, [id]: String(error) }));
    }
  };
  return (
    <>
      {ENDPOINTS.map((endpoint) => (
        <div key={endpoint.id}>
          <H2 id={endpoint.id}>
            <span className="pill good" style={{ verticalAlign: 3, marginRight: 8 }}>
              GET
            </span>
            /api/{endpoint.id}
          </H2>
          <p>{endpoint.what}</p>
          <table>
            <tbody>
              {endpoint.params.map(([name, text]) => (
                <tr key={name}>
                  <td style={{ whiteSpace: "nowrap" }}>
                    <code>{name}</code>
                  </td>
                  <td>{text}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Code text={`curl "${origin}${endpoint.call}"`} />
          <div style={{ display: "flex", gap: 10, alignItems: "center", marginTop: 10 }}>
            <button type="button" className="btn btn-sm" onClick={() => run(endpoint.id, endpoint.call)}>
              Send it
            </button>
            {endpoint.id === "badge" && <img src={endpoint.call} alt="badge preview" style={{ height: 22 }} />}
          </div>
          {answer[endpoint.id] && endpoint.id !== "badge" && <pre style={{ maxHeight: 280, marginTop: 10 }}>{answer[endpoint.id]}</pre>}
        </div>
      ))}
      <H2 id="files">Or read the files</H2>
      <p>The read model and the evidence bundle are plain JSON on the same host.</p>
      <pre>{`${origin}/data/live/summary.json
${origin}/data/live/subnets.json
${origin}/data/live/rounds/00000.json
${origin}/data/live/bundle.tar.gz`}</pre>
    </>
  );
}

export function Docs({ slug, summary }: { slug: string; summary: Summary | null }) {
  const evidence = useJson<Evidence>("/data/evidence.json", false);
  const index = Math.max(0, PAGES.findIndex((page) => page.slug === slug));
  const page = PAGES[index];
  const [toc, setToc] = useState<{ id: string; text: string }[]>([]);
  useEffect(() => {
    const collect = () =>
      setToc([...document.querySelectorAll<HTMLElement>(".doc h2[id]")].map((node) => ({ id: node.id, text: node.innerText.replace(/^GET\s*/, "") })));
    collect();
    const timer = window.setTimeout(collect, 400);
    document.title = `${page.title} · TaoTell docs`;
    return () => window.clearTimeout(timer);
  }, [page, evidence.data]);
  const groups = [...new Set(PAGES.map((item) => item.group))];
  const previous = PAGES[index - 1];
  const next = PAGES[index + 1];
  const href = (item: Page) => (item.slug ? `/docs/${item.slug}` : "/docs");
  return (
    <div className="wrap docs">
      <nav className="docs-nav" aria-label="Documentation">
        {groups.map((group) => (
          <div key={group} style={{ display: "contents" }}>
            <div className="docs-group">{group}</div>
            {PAGES.filter((item) => item.group === group).map((item) => (
              <Link key={item.slug} to={href(item)} current={item.slug === page.slug}>
                {item.title}
              </Link>
            ))}
          </div>
        ))}
      </nav>
      <article className="doc">
        <header>
          <span className="eyebrow brand">{page.group}</span>
          <h1>{page.title}</h1>
          <p>{page.lede}</p>
        </header>
        {page.body({ summary, evidence: evidence.data })}
        <div className="doc-foot">
          {previous ? (
            <Link to={href(previous)}>
              <span>← Previous</span>
              <b>{previous.title}</b>
            </Link>
          ) : (
            <span />
          )}
          {next && (
            <Link to={href(next)}>
              <span style={{ textAlign: "right" }}>Next →</span>
              <b style={{ display: "block", textAlign: "right" }}>{next.title}</b>
            </Link>
          )}
        </div>
      </article>
      <aside className="docs-toc" aria-label="On this page">
        <span className="eyebrow">On this page</span>
        {toc.map((item) => (
          <a key={item.id} href={`#${item.id}`}>
            {item.text}
          </a>
        ))}
      </aside>
    </div>
  );
}
