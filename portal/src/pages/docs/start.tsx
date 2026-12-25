import { METRICS } from "../../../api/_lib.js";
import { REPO } from "../../lib/app";
import { minerName } from "../../lib/data";
import { pct, signed, signedPct, thousands, when } from "../../lib/format";
import { FlowDiagram, RoundFigure } from "./figures";
import {
  ARCHIVE,
  DRAND,
  H2,
  In,
  LOOPS,
  Note,
  Pending,
  Py,
  RUNGS,
  Sh,
  Src,
  Step,
  Steps,
  Table,
  Word,
  batchDays,
  daysText,
  factoryOf,
  isAdversary,
  liveState,
  longDate,
  plural,
  ranked,
  revealDelay,
  windowDays,
  word,
  zOf,
  type Ctx,
  type LabRow,
  type Page,
} from "./kit";

/* Start here: the overview, the two quickstarts, the architecture and the FAQ. */

const FILE = "start.tsx";
const TOOLS = ["get_forecast", "get_dtao_signals", "list_subnets", "get_round", "track_record", "explain_weight"];

const possessive = (name: string) => `${name}’${name.endsWith("s") ? "" : "s"}`;
const horizonsOf = (metric: string) => METRICS[metric].horizons.map((hours) => `${hours} h`).join(", ");

/** The sentence about the newest live round whose sheets have been read from the chain. */
function liveRound(ctx: Ctx): string | null {
  const live = ctx.live;
  if (!live || !live.rounds.length) return null;
  const first = live.rounds[0];
  const counted = [...live.rounds].reverse().find((row) => row.sealed !== null && row.admitted !== null);
  const opened = `Round ${first.index} opened on ${longDate(first.opens_at)}`;
  if (!counted) return `${opened}; its sheets have not been read from the chain yet.`;
  const rejected = Object.values(counted.rejected ?? {});
  const reasons = [...new Set(rejected)].map((reason) => `“${reason}”`).join(", ");
  const tally = `${plural(counted.sealed ?? 0, "sheet was", "sheets were")} sealed, ${counted.admitted} admitted and ${rejected.length} rejected${reasons ? ` (${reasons})` : ""}`;
  return counted.index === first.index ? `${opened}: ${tally}.` : `${opened}. In round ${counted.index}, the latest one opened, ${tally}.`;
}

function WhatIs({ ctx }: { ctx: Ctx }) {
  const { summary, live, replay, example } = ctx;
  const season = live ?? summary;
  const factory = factoryOf(ctx);
  const questions = season.rounds.at(-1)?.questions ?? factory.subnets * factory.families.length * RUNGS.length;
  const state = liveState(ctx);
  const days = daysText(batchDays(season));
  return (
    <>
      <p>
        TaoTell is a probability oracle for Bittensor, built as a subnet. Every {word(season.schedule.period_hours)} hours it asks {questions} yes-or-no questions
        about the {factory.subnets} subnets with the most emission, such as{" "}
        <i>
          {example.level === null
            ? "“will this subnet’s moving price be at or above today’s value in 24 hours?”"
            : `“will ${possessive(example.name)} moving price be at or above ${example.level} τ in 24 hours?”`}
        </i>{" "}
        Miners answer with probabilities. The chain supplies the outcomes. What the subnet sells is the combined forecast.
      </p>
      <RoundFigure ctx={ctx} />

      <H2 id="what-you-get">What you get</H2>
      <p>
        For each subnet and metric, {word(RUNGS.length)} probabilities: that the value ends at or above {word(RUNGS.length)} levels spaced around today’s value,
        from {signed(RUNGS[0].tenths / 10)} to {signed(RUNGS[RUNGS.length - 1].tenths / 10)} times that subnet’s own recent volatility. Together they describe a distribution.
        The <In to="/app/ask">Ask</In> tool and the <In to="/docs/http-api">HTTP API</In> interpolate between them for any level you name.
      </p>
      <Table
        head={["Metric", "What it is", "Horizons"]}
        rows={[
          ["Moving price", "The chain’s EMA of the subnet token price, in TAO per alpha", horizonsOf("moving_price")],
          ["Spot price", "TAO reserve ÷ alpha reserve of the pool", horizonsOf("pool_price")],
          ["Emission", "TAO injected into the pool per block", horizonsOf("tao_in_emission")],
          ["TAO reserve", "TAO held by the subnet’s pool", horizonsOf("tao_reserve")],
        ]}
      />

      <H2 id="why-a-subnet">Why this needs a subnet</H2>
      <p>
        A single model can forecast these numbers. What a single model cannot do is keep being the best one. The subnet pays whoever removes error from the
        published forecast, measured against a public base rate that anyone can compute, and pays nothing to anyone who merely repeats what is already known.
      </p>
      <Note>
        <b>The rule in one sentence.</b> A miner is paid for the error it removes from the oracle after every miner ranked ahead of it has had its turn. A copy
        arrives later and finds nothing left. <In to="/docs/scoring">Scoring →</In>
      </Note>

      <H2 id="what-is-live">What is live today</H2>
      <ul>
        <li>
          <b>Testnet NetUID {season.netuid}.</b> Sheets are sealed on chain and opened from chain state. {liveRound(ctx)}
        </li>
        <li>
          <b>Mainnet data.</b> Every question and every outcome is read from mainnet state at a pinned block.
        </li>
        <li>
          <b>A replay of mainnet history.</b>{" "}
          {replay?.epoch ? (
            <>
              The same engine over {replay.status.rounds} historical rounds: {thousands(replay.status.resolved)} resolved questions,{" "}
              {pct(replay.epoch.skill_bp, 2)} of the reference’s error removed in the latest window, {pct(replay.epoch.burn_bp, 1)} of emission burned.{" "}
              <In to="/docs/track-record">Track record →</In>
            </>
          ) : (
            "The same engine over recorded mainnet state."
          )}
        </li>
      </ul>
      {state === "no-round" && (
        <Note warn>
          The live season has not opened a round yet. Until it has a scored epoch the app shows the replay by default.{" "}
          <In to="/docs/limits">What is not proven yet →</In>
        </Note>
      )}
      {state === "no-epoch" && (
        <Note warn>
          The live season is young and has no scored epoch yet. Until it has one the app shows the replay by default, and until the scoring window holds{" "}
          {season.scoring.min_batches} resolved batches (about {days}) every live epoch burns. <In to="/docs/limits">What is not proven yet →</In>
        </Note>
      )}
      {state === "warming" && live?.epoch && (
        <Note warn>
          The live season is young: its scoring window holds {live.epoch.batches} of the {live.scoring.min_batches} resolved batches the gate needs (about{" "}
          {days} of rounds), so every live epoch burns for now. <In to="/docs/limits">What is not proven yet →</In>
        </Note>
      )}
      {(state === "burning" || state === "paying") && live?.epoch && (
        <Note warn>
          Scores and weights are on testnet. The latest live epoch paid miners {pct(live.epoch.miners_total_bp, 1)} of emission and burned{" "}
          {pct(live.epoch.burn_bp, 1)}. <In to="/docs/limits">What is not proven yet →</In>
        </Note>
      )}
    </>
  );
}

function QuickAsk({ ctx }: { ctx: Ctx }) {
  const { origin, example } = ctx;
  const adopted = ctx.live?.miners.some((miner) => miner.coefficient > 0) ?? false;
  return (
    <>
      <Steps>
        <Step title="Ask in the browser">
          <p>
            Open <In to="/app/ask">Ask</In>, pick a subnet and a metric, and move the level with the arrow keys. The request that produced the number is shown
            next to it.
          </p>
        </Step>
        <Step title="Ask from a terminal">
          <Sh text={`curl "${origin}/api/forecast?netuid=${example.netuid}&metric=moving_price&horizon=24h"`} />
          <p>
            Leave out <code>at_or_above</code> and the level defaults to the value at the round’s open: the answer to “will it be higher tomorrow?” Every
            parameter and field is on the <In to="/docs/http-api">HTTP API</In> page.
          </p>
        </Step>
        <Step title="Give it to an agent">
          <Sh text={`claude mcp add --transport http taotell ${origin}/api/mcp`} />
          <p>
            {Word(TOOLS.length)} tools:{" "}
            {TOOLS.map((tool, index) => (
              <span key={tool}>
                {index > 0 && ", "}
                <code>{tool}</code>
              </span>
            ))}
            . <In to="/docs/mcp-server">MCP server →</In>
          </p>
        </Step>
        <Step title="Check it">
          <p>
            Every answer names the round it came from. <In to="/app/verify">Verify</In> recomputes an epoch in your browser from the raw files, and{" "}
            <In to="/docs/verify">Verify an epoch</In> explains what it compares.
          </p>
        </Step>
      </Steps>
      {ctx.live && !adopted && (
        <Note warn>
          Requests read the live testnet season unless you say otherwise. No miner is past the gate there yet, so no deviation is adopted and a live
          probability equals the public reference. Add <code>&amp;source=replay</code> to ask the replay of mainnet history instead.
        </Note>
      )}
    </>
  );
}

const MODES: [string, string, string][] = [
  ["trend", "every family", "Recent changes and volatility of the metric itself, plus the spot price move."],
  ["ema", "moving price only", "Knows the moving price is an EMA of the pool price, so the gap between the two says where it goes."],
  ["flow", "emission and TAO reserve", "Recent changes of emission and of the pool’s TAO reserve."],
  ["momentum", "every family", "Last-change features only: a weaker trend."],
  ["generalist", "every family", "Every feature above in one model. Not part of the testnet fleet."],
  ["regime", "every family", "Trend plus two non-linear terms: the product of the short and long moves, and the gap weighted by its size. A stronger baseline, not part of the testnet fleet."],
];

const QUESTION_FIELDS: [string, string][] = [
  ["id", "r<round>-sn<netuid>-<metric code><hours>-<rung>, for example r00000-sn004-mp24-m25"],
  ["netuid, metric, horizon", "What is asked: the subnet, one of the four metrics, and the horizon in seconds from the close"],
  ["rung", "m25, m08, z00, p08 or p25: which of the five levels"],
  ["base_value, scale_ppm", "The metric at the open block, and the subnet’s volatility scale for it in parts per million"],
  ["threshold", "The level. The answer is yes if the metric is at or above it at the resolve block. Raw chain integer (rao)"],
  ["reference_bp", "The public reference forecast in basis points. Abstaining is answering this"],
  ["resolves_at", "Unix seconds of the resolve time"],
];

function QuickMine({ ctx }: { ctx: Ctx }) {
  const { origin, live, summary, scored } = ctx;
  const season = live ?? summary;
  const netuid = season.netuid;
  const scoring = season.scoring;
  const lab = (ctx.evidence.data?.lab.rows ?? []) as LabRow[];
  const row = (key: string) => lab.find((item) => item.key === key);
  const gain = (key: string) => {
    const found = row(key);
    return found && typeof found.gain === "number" ? `${found.gain.toFixed(2)}×` : null;
  };
  const paid = scored ? ranked(scored).filter((miner) => miner.weight_bp > 0) : [];
  const next = (live?.status.open_round ?? live?.status.next_round ?? 1).toString().padStart(5, "0");
  return (
    <>
      <Note>
        <b>Not a betting market: zero stake at risk, zero GPU, zero open ports.</b> Miners never wager funds or expose an HTTP server. You register one
        hotkey on testnet NetUID {netuid}, test a Python strategy offline, and run one command that automatically downloads each round and seals a
        drand-timelocked sheet on chain.
      </Note>

      <H2 id="four-step-path">The 4-step path</H2>
      <Steps>
        <Step title="1. Register a hotkey (once)">
          <p>
            Install Python 3.11/3.12 + <code>uv</code> and register a hotkey on testnet NetUID {netuid} (only the standard subnet registration fee is
            needed; no extra stake).
          </p>
        </Step>
        <Step title="2. Backtest your strategy offline">
          <p>
            Start from <Src path="examples/strategy_regime.py">examples/strategy_regime.py</Src> (31 lines) and score it against 27–60 days of recorded
            mainnet state with <code>uv run taotell oracle backtest --strategies plugin:my_strategy.py</code>.
          </p>
        </Step>
        <Step title="3. Run one miner command (auto-sync + auto-seal)">
          <p>
            Run <code>taotell oracle miner --bundle-url ... --mode plugin:my_strategy.py</code>. Every 6 hours it pulls the open round, packs 400
            probabilities into 441 bytes, timelocks them to drand, and submits one <code>set_commitment</code> transaction. No reveal step.
          </p>
        </Step>
        <Step title="4. Track gate, rank and weights live">
          <p>
            Open <In to="/app/miners">Miners</In> to verify your admitted sheets, batch-clustered Z-score gate, rank, adopted share, and live weights.
          </p>
        </Step>
      </Steps>

      <H2 id="requirements">Requirements</H2>
      <Table
        wrap
        head={["You need", "Why"]}
        rows={[
          ["Python 3.11 or 3.12 and uv", "The package and its lock file. No GPU: the reference strategies are small logistic models fitted with numpy."],
          [`A hotkey registered on testnet NetUID ${netuid}`, "A sheet counts only if a registered hotkey committed it. The seal is signed by the hotkey; its coldkey pays the transaction fee."],
          ["A chain connection", "Sealing is one extrinsic. Nothing has to be reachable from outside: there is no validator endpoint and no reveal step."],
        ]}
      />

      <H2 id="run-the-reference-miner">Run the reference miner</H2>
      <Steps>
        <Step title="Install">
          <Sh text={`git clone ${REPO} && cd taotell\nuv sync --extra miner`} />
        </Step>
        <Step title="Start">
          <Sh text={`uv run taotell oracle miner --data live \\\n  --bundle-url ${origin}/data/live/bundle.tar.gz \\\n  --wallet-name <wallet> --hotkey <hotkey> --mode trend`} />
          <p>
            <code>--bundle-url</code> points at the bundle the validator publishes: the season config, each round’s questions and the chain history the
            strategies fit on. The miner unpacks it to <code>live/oracle</code>, refreshes it every few minutes, and fetches it at once when a round is
            open but its questions have not arrived yet.
          </p>
          <p>
            Every 30 seconds (<code>--interval</code>) it looks for an open round, answers it, and seals one sheet. <code>--once</code> makes a single pass.
          </p>
        </Step>
      </Steps>
      <p>
        When a sheet is sealed the miner prints one line with the round, how many of the questions it answered, the drand round the sheet is locked to and
        the extrinsic id, and keeps the same facts as a receipt in <code>live/oracle/miners/&lt;hotkey&gt;/&lt;round&gt;.json</code>. It never seals twice for
        a round and does not start a sheet in the last {LOOPS.seal_margin} seconds before the close.
      </p>
      <Table
        head={["--mode", "Answers", "What it looks at"]}
        rows={MODES.map(([mode, answers, text]) => [<code key={mode}>{mode}</code>, answers, text])}
      />
      <Note warn>
        The miner reads each round’s questions from the bundle on disk, not from a validator. The copy on this site is a snapshot
        {live ? ` (published ${when(live.updated_at)})` : ""}: fetch it again when a round opens, or build the same files from the chain yourself with{" "}
        <code>taotell oracle validator --data live --no-weights</code>.
      </Note>
      <p>
        The modes are starting points. A strategy abstains on a family until it has enough resolved questions to fit, and running the same model as a hotkey
        ranked above you pays nothing. The adversarial modes that the testnet fleet runs are listed under <In to="/docs/attacks#live-adversaries">Attacks</In>.
      </p>

      <H2 id="write-your-own-strategy">Write your own strategy</H2>
      <p>
        The interface is a round’s questions in, one byte per question out. The questions are a public file, <code>rounds/&lt;k&gt;/round.json</code> in the
        bundle; answer them in file order and seal to the round’s <code>reveal_round</code>.
      </p>
      <Py
        text={`import asyncio, json
import bittensor as bt
from taotell.oracle import chainio, data, sheet

async def main():
    doc = json.load(open("live/oracle/rounds/${next}/round.json"))   # the open round
    wallet = bt.Wallet(name="<wallet>", hotkey="<hotkey>")
    # one value per question: 0 abstains, 1..199 is a probability in 0.5% steps
    values = [sheet.value_from_bp(my_model(q)) for q in doc["questions"]]
    payload = sheet.encode(doc["index"], bytes(wallet.hotkey.public_key), values)
    client = await data.connect("${season.scoring_network === "replay" ? "test" : season.scoring_network}")
    await chainio.seal(client, wallet, ${netuid}, payload, doc["reveal_round"])

asyncio.run(main())`}
      />
      <p>
        <code>my_model</code> is yours: it returns a probability in basis points for one question. Write <code>0</code> in place of{" "}
        <code>value_from_bp(...)</code> wherever you have no view.
      </p>
      <Table head={["Question field", "Meaning"]} rows={QUESTION_FIELDS.map(([field, text]) => [<code key={field}>{field}</code>, text])} />
      <p>
        To reuse the miner loop instead, follow the <Src path="src/taotell/oracle/strategies.py">Strategy class</Src>: <code>forecast()</code> returns{" "}
        <code>{"{question_id: basis points}"}</code> for the questions it answers, and <code>observe()</code> receives each outcome once it resolves. The
        wire format is on <In to="/docs/sealed-sheets">Sealed sheets</In>.
      </p>
      <p>
        With the reference miner, a strategy needs no fork: put <code>strategy()</code> (or a module-level{" "}
        <code>forecast(questions, history, period)</code>) in a Python file and run <code>--mode plugin:my_strategy.py</code>. Backtest it offline first
        with <code>taotell oracle backtest --strategies plugin:my_strategy.py</code>;{" "}
        <Src path="examples/strategy_regime.py">examples/strategy_regime.py</Src> is a complete one.
      </p>

      <H2 id="when-you-get-paid">When you get paid</H2>
      <Table
        head={["Step", "What has to be true"]}
        rows={[
          [
            "Enough history",
            `The ${windowDays(ctx)}-day scoring window holds at least ${scoring.min_batches} resolved batches and at least ${scoring.min_answered} of your answers. One batch resolves every ${season.schedule.period_hours} hours, so a new season pays nobody for about ${daysText(batchDays(season))}.`,
          ],
          ["The gate", `Your Brier skill over the public reference is positive beyond ${zOf(scoring.z2_num, scoring.z2_den)} standard errors, clustered by batch.`],
          ["Your rank", `Older hotkeys go first. You pass one only with ${pct(scoring.rank_min_gain_bp)} higher skill per question over the batches since you registered, and a significant paired difference.`],
          ["Your pay", "The squared error you remove from what the miners ranked above you left. Weights are proportional to it."],
        ]}
      />
      <p>
        A specialist is scored on what it answers: an abstention is the reference, so it costs nothing.{" "}
        {scored?.epoch && paid.length > 0 && (
          <>
            In the latest {ctx.scoredSource === "replay" ? "replay" : "live"} epoch {word(paid.length)} {paid.length === 1 ? "miner was" : "miners were"} paid:
          </>
        )}
      </p>
      {scored?.epoch && paid.length > 0 && (
        <Table
          head={["Miner", "Answered", "Share of the window", "Skill on its answers", "Weight"]}
          numeric={[1, 2, 3, 4]}
          rows={paid.map((miner) => [
            minerName(miner),
            thousands(miner.epoch_answered),
            pct((miner.epoch_answered / scored.epoch!.questions) * 10000),
            signedPct(miner.epoch_skill),
            pct(miner.weight_bp, 1),
          ])}
        />
      )}
      <p>
        The other side of the rule is that shared information is credited to whoever ranks first: a specialist whose knowledge a higher-ranked generalist
        also has is paid only for the difference. <In to="/docs/limits#mechanism-trade-offs">Limits →</In>
      </p>

      <H2 id="common-mistakes">Common mistakes</H2>
      {ctx.evidence.data ? (
        <Table
          head={["Mistake", "What happens"]}
          rows={[
            [
              "Over-confidence",
              <>
                Reporting twice your true deviation loses Brier skill and fails the gate
                {row("overconfident") ? `: in the attack lab that miner earns ${(row("overconfident")!.attacker_share * 100).toFixed(1)}% of emission` : ""}.
              </>,
            ],
            [
              "Half-confidence",
              <>
                Reporting half your true deviation loses skill and rank
                {gain("underconfident") ? `: ${gain("underconfident")} what the honest report earns in the lab` : ""}. The coefficient is capped at 1, so it
                cannot scale you back up.
              </>,
            ],
            ["Guessing", "An answer without information adds noise to your skill. Abstain with 0 where you know nothing."],
            ["Copying the reference", "Zero deviation is a zero vector: nothing to adopt, nothing to pay."],
            ["Sealing late", "A sheet committed after the close block is not in that block’s state. The chain accepts it and no validator ever reads it."],
            ["A stale bundle", "If the open round’s file is not on disk, the miner reports “round not published yet” and seals nothing."],
            ["Replaying a ciphertext", "The sheet names the hotkey it was sealed for. Committed by another one, it is rejected."],
          ]}
        />
      ) : (
        <Pending what="The attack lab" error={ctx.evidence.error} lines={5} />
      )}
      <p>
        Every row of the lab is on the <In to="/docs/attacks">Attacks</In> page.
      </p>
    </>
  );
}

function Architecture({ ctx }: { ctx: Ctx }) {
  const season = ctx.live ?? ctx.summary;
  return (
    <>
      <p>
        Everything the oracle knows arrives as a read of public data pinned to one block. A validator turns those reads into files and the files into
        weights; nothing else on this site holds state of its own.
      </p>

      <H2 id="components">Components</H2>
      <Table
        head={["Component", "What it does", "Source"]}
        rows={[
          ["Validator", "A loop of four pinned reads (open, close, reveal, resolve), each followed by a pure step. After a resolution it scores the window and sets weights.", <Src key="s" path="src/taotell/oracle/validator.py" />],
          ["Miner", "Answers the open round and seals one sheet on chain. Never contacts a validator.", <Src key="s" path="src/taotell/oracle/miner.py" />],
          ["Engine", "The pure steps: questions, opened sheets, outcomes, epochs. No chain, no clock.", <Src key="s" path="src/taotell/oracle/engine.py" />],
          ["Evidence bundle", "Every input and output of the validator as canonical JSON files.", <Src key="s" path="src/taotell/oracle/store.py" />],
          ["Read model", "Summaries derived from the bundle for the site: one file per round, subnet and miner.", <Src key="s" path="src/taotell/oracle/export.py" />],
          ["API and MCP", "Stateless functions that answer from the read model. They hold no data.", <Src key="s" path="portal/api/_lib.js" />],
          ["The app", "Reads the same files. Scoring runs again in the browser for the simulator and for verification.", <Src key="s" path="portal/src/engine/contribution.ts" />],
        ]}
      />

      <H2 id="data-flow">Data flow</H2>
      <div className="panel fig">
        <div className="panel-bar">
          <span className="path">
            a season / <b>from the pinned block to the weight vector</b>
          </span>
        </div>
        <FlowDiagram ctx={ctx} />
        <div className="fig-cap">Four public inputs per round. Every other box follows from them, and is rebuilt by anyone who has them.</div>
      </div>
      <p>
        The four inputs are the only things a validator fetches. <In to="/docs/rounds">Rounds and questions</In>,{" "}
        <In to="/docs/sealed-sheets">Sealed sheets</In>, <In to="/docs/resolution">Resolution</In> and <In to="/docs/scoring">Scoring</In> each describe one
        arrow.
      </p>

      <H2 id="what-runs-where">What runs where</H2>
      <Table
        head={["Where", "What"]}
        rows={[
          [`Mainnet (${season.data_network})`, "The state questions are built from and resolved against. Read-only: TaoTell writes nothing to mainnet."],
          [`Testnet, NetUID ${season.netuid}`, "Hotkey registrations, the sealed commitments, and the weights the validator sets."],
          ["drand quicknet", "One public signature per round, which unlocks every sheet of that round at once."],
          ["Validator host", "The loop and the bundle on disk. It holds no state that is not in the bundle."],
          ["Static hosting", "The read model, a copy of the bundle, and the API functions."],
          ["Your browser", "The app, the simulator, and the recomputation of an epoch from the raw files."],
        ]}
      />
      <Note>
        <b>Miners and validators never talk to each other.</b> The chain is the only channel, so a second validator needs nothing from the first and a miner
        cannot be censored by one.
      </Note>

      <H2 id="determinism">Determinism</H2>
      <p>Two validators that read the same chain write the same bytes. Four choices make that true.</p>
      <Table
        head={["Choice", "Consequence"]}
        rows={[
          ["Canonical JSON", "Sorted keys, no whitespace. Comparing two bundles is comparing hashes."],
          ["Integer arithmetic", "Probabilities in basis points, coefficients in fixed point, floor division only. A second implementation reproduces every number bit for bit."],
          [
            "No local timestamps",
            `Times are integer Unix seconds on the schedule. A time becomes a block by a rule: the first block whose timestamp is at or after it. The drand round is computed from public parameters (one round every ${DRAND.period} seconds), ${revealDelay(ctx)} seconds after the close.`,
          ],
          ["Idempotent steps", "A step is skipped when its output file exists, and events are processed in schedule order. A validator that was down replays the same steps and ends with the same files."],
        ]}
      />
      <p>
        State older than about {word(LOOPS.lite_state_hours)} hours is read from an archive endpoint (<code>{ARCHIVE}</code>). That, and the other
        dependencies, are on the <In to="/docs/limits#dependencies">Limits</In> page.
      </p>
    </>
  );
}

function Faq({ ctx }: { ctx: Ctx }) {
  const { live, summary, replay, scored } = ctx;
  const season = live ?? summary;
  const scoring = season.scoring;
  const factory = factoryOf(ctx);
  const started = live ? longDate(live.schedule.genesis) : null;
  const paid = scored ? ranked(scored).filter((miner) => miner.weight_bp > 0) : [];
  const narrow = scored?.epoch ? paid.filter((miner) => miner.epoch_answered < scored.epoch!.questions).sort((a, b) => a.epoch_answered - b.epoch_answered)[0] : undefined;
  const fleet = live ? live.miners.filter((miner) => miner.role && miner.uid !== 0) : [];
  const adversaries = fleet.filter(isAdversary).length;
  const outside = live ? live.miners.filter((miner) => !miner.role).length : 0;
  const spot = replay?.families.find((row) => row.metric === "pool_price");
  const spotSkill = spot?.oracle_brier != null && spot.reference_brier ? 1 - spot.oracle_brier / spot.reference_brier : null;
  const state = liveState(ctx);
  return (
    <>
      <H2 id="product">Product</H2>
      <h3>What can I ask it?</h3>
      <p>
        Whether a subnet’s moving price, spot price, emission or TAO reserve will be at or above a level you choose,{" "}
        {season.schedule.horizons_hours.join(" or ")} hours after the round closes. Rounds cover the {factory.subnets} subnets with
        the most emission. Levels between the {word(RUNGS.length)} published ones are interpolated along the ladder.{" "}
        <In to="/docs/rounds">Rounds and questions →</In>
      </p>
      <h3>Is this running on mainnet?</h3>
      <p>
        The questions and their outcomes are mainnet state, read at pinned blocks. The sealing, scoring and weights run on testnet NetUID {season.netuid}
        {started ? `, where the live season started on ${started}` : ""}. The track record is a replay of mainnet history through the same engine.{" "}
        {(state === "no-epoch" || state === "no-round") && "The live season has no scored epoch yet. "}
        <In to="/docs/track-record">Track record →</In>
      </p>
      <h3>Who is it for?</h3>
      <p>
        Anyone who has to act on tomorrow’s subnet economics today: stakers moving TAO between subnets, subnet owners watching their own emission, and agents
        that need a number rather than an opinion. <In to="/docs/quickstart-ask">Ask the oracle →</In>
      </p>
      <Note>
        There are no funds, no betting and no outcome tokens. The oracle publishes probabilities; what anyone does with them is outside the subnet.
      </Note>

      <H2 id="mechanism">Mechanism</H2>
      <h3>Why can’t miners just copy the best one?</h3>
      <p>
        They can, and they earn nothing. Scoring walks down a ranking where older hotkeys go first, and each miner is paid only for the error it removes
        after everyone ahead of it. A copy arrives second and finds nothing left. No similarity detector is involved. <In to="/docs/scoring#guarantees">What the walk guarantees →</In>
      </p>
      <h3>Why not fit all miners jointly?</h3>
      <p>
        We tried. In a replay on real data, a ±1% jittered copy of the best miner took 86% of its credit under a joint fit, because the two are
        interchangeable to an optimiser. The sequential walk gives the copy zero. <In to="/docs/scoring#why-not-joint">Why not a joint fit →</In>
      </p>
      <h3>Why burn emission?</h3>
      <p>
        Miners together receive min(1, skill ÷ {pct(scoring.full_payout_skill_bp)}) of emission. If the oracle removes less than{" "}
        {pct(scoring.full_payout_skill_bp)} of the reference’s error, the shortfall goes to UID 0. A subnet with no real forecasting skill pays nobody.
        {replay?.epoch ? ` The latest replay epoch burns ${pct(replay.epoch.burn_bp, 1)}.` : ""} <In to="/docs/parameters">Parameters →</In>
      </p>

      <H2 id="mining">Mining</H2>
      <h3>What does a miner have to do?</h3>
      <p>
        Register a hotkey, run <code>taotell oracle miner</code>, and seal one sheet per round: a single transaction with all your answers. You are scored
        once you have {scoring.min_answered} answers and the window holds {scoring.min_batches} batches. <In to="/docs/quickstart-mine">Run a miner →</In>
      </p>
      <h3>Do I have to answer every question?</h3>
      <p>
        No. A zero is an abstention, and a specialist that answers only moving-price questions is scored on those.
        {scored?.epoch && narrow
          ? ` Of the ${word(paid.length)} paid miners in the latest ${ctx.scoredSource === "replay" ? "replay" : "live"} epoch, ${minerName(narrow)} answers ${pct((narrow.epoch_answered / scored.epoch.questions) * 10000)} of the questions.`
          : ""}{" "}
        <In to="/docs/quickstart-mine#when-you-get-paid">When you get paid →</In>
      </p>

      <H2 id="trust">Trust</H2>
      <h3>What does the validator get to decide?</h3>
      <p>
        Nothing. Questions come from chain state, outcomes are storage reads, and scoring is integer arithmetic over files with published hashes. Anyone
        can recompute an epoch and compare bytes, including in a browser tab. <In to="/docs/verify">Verify an epoch →</In>
      </p>
      <h3>Who runs the miners today?</h3>
      <p>
        {outside > 0 ? `The operator, for all but ${plural(outside, "hotkey")}. ` : "The operator. "}
        {fleet.length > 0
          ? `The live read model declares ${fleet.length} of its own miner hotkeys with a role, ${adversaries} of them adversaries that exist to exercise the defences on real chain traffic.`
          : "Its reference miners and its adversaries are declared with a role in the read model."}{" "}
        <In to="/docs/limits#operator">Limits →</In>
      </p>
      <h3>What are the limits today?</h3>
      <p>
        One operator, a short history, and scores on testnet. Spot price is barely predictable
        {spotSkill !== null ? ` (${signedPct(spotSkill)} against the reference in the replay)` : ""} and we show that row. The{" "}
        <In to="/docs/limits">limits page</In> lists what is not yet proven.
      </p>
    </>
  );
}

export const START: Page[] = [
  {
    id: "what-is-taotell",
    group: "Start here",
    title: "What is TaoTell",
    lede: "A one-minute overview: what you can ask, where the answer comes from, and why you can check it.",
    data: true,
    file: FILE,
    body: (ctx) => <WhatIs ctx={ctx} />,
  },
  {
    id: "quickstart-ask",
    group: "Start here",
    title: "Quickstart: ask the oracle",
    lede: "From nothing to a probability in one request. No key, no wallet.",
    data: false,
    file: FILE,
    body: (ctx) => <QuickAsk ctx={ctx} />,
  },
  {
    id: "quickstart-mine",
    group: "Start here",
    title: "Quickstart: run a miner",
    lede: "Register a hotkey, run one command, seal one sheet per round.",
    data: true,
    file: FILE,
    body: (ctx) => <QuickMine ctx={ctx} />,
  },
  {
    id: "architecture",
    group: "Start here",
    title: "Architecture",
    lede: "One validator loop, one evidence bundle, a read model, and three ways to read it.",
    data: false,
    file: FILE,
    body: (ctx) => <Architecture ctx={ctx} />,
  },
  {
    id: "faq",
    group: "Start here",
    title: "FAQ",
    lede: "Short answers. Each links to the page with the numbers.",
    data: true,
    file: FILE,
    body: (ctx) => <Faq ctx={ctx} />,
  },
];
