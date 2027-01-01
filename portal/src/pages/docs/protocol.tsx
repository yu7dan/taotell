import { useEffect, useState } from "react";

import { ATTACKS } from "../../engine/world";
import { REPO } from "../../lib/app";
import { dataUrl, latestReadable, minerName, nameOf, useJson, useRound, type Loaded, type MinerRow, type RuleKey, type Source, type Summary } from "../../lib/data";
import { FAMILIES, FAMILY, pct, signed, signedPct, thousands, val, when } from "../../lib/format";
import { tip } from "../../ui/feedback";
import { CalibrationChart, HistoryChart, familyName } from "./figures";
import {
  ARCHIVE,
  Cards,
  DRAND,
  Figure,
  H2,
  In,
  LOOPS,
  Note,
  Pending,
  Plain,
  Py,
  RUNGS,
  SHEET,
  Sh,
  Src,
  Table,
  Tag,
  Word,
  batchDays,
  dateTime,
  daysText,
  factoryOf,
  isAdversary,
  liveState,
  longDate,
  percent,
  plural,
  ranked,
  revealDelay,
  roleText,
  windowDays,
  word,
  zOf,
  type Backtest,
  type Ctx,
  type LabRow,
  type Page,
} from "./kit";

/* Protocol: how a round is built, sealed, resolved and scored, what has been
   tried against it, how it has done, and what is not solved. */

const FILE = "protocol.tsx";

const STORAGE: Record<string, { item: string; formula: string; unit: string; code: string }> = {
  moving_price: { item: "SubnetMovingPrice", formula: "SubnetMovingPrice.bits × 10⁹ >> 32", unit: "rao per alpha", code: "mp" },
  tao_in_emission: { item: "SubnetTaoInEmission", formula: "SubnetTaoInEmission", unit: "rao per block", code: "em" },
  tao_reserve: { item: "SubnetTAO", formula: "SubnetTAO", unit: "rao", code: "tr" },
  pool_price: { item: "SubnetTAO, SubnetAlphaIn", formula: "SubnetTAO × 10⁹ // SubnetAlphaIn", unit: "rao per alpha", code: "px" },
};

const multiple = (tenths: number) => (tenths === 0 ? "0" : signed(tenths / 10, 1));
const skillOf = (row: { oracle_brier: number | null; reference_brier: number | null }) =>
  row.oracle_brier !== null && row.reference_brier ? 1 - row.oracle_brier / row.reference_brier : null;

/* ---------- rounds and questions ---------- */

function Rounds({ ctx }: { ctx: Ctx }) {
  const season = ctx.live ?? ctx.summary;
  const { schedule } = season;
  const factory = factoryOf(ctx);
  const delay = revealDelay(ctx);
  const latest = season.rounds.at(-1);
  const questions = latest?.questions ?? factory.subnets * factory.families.length * RUNGS.length;
  const shown = latestReadable(ctx.summary);
  const round = useRound(ctx.source, shown);
  const ladders = round.data?.ladders ?? [];
  const ladder =
    ladders.find((item) => item.netuid === ctx.example.netuid && item.metric === "moving_price") ?? ladders.find((item) => item.metric === "moving_price") ?? ladders[0];
  const family = ladder ? `${ladder.metric}:${ladder.horizon}` : "";
  const current = ctx.liveSubnets.data && latest ? ctx.liveSubnets.data.filter((row) => row.round === latest.index) : null;
  const [h6, h24] = [Math.min(...schedule.horizons_hours), Math.max(...schedule.horizons_hours)];
  return (
    <>
      <p>
        A round is a set of questions that open, close and unlock together. Nobody writes them. They are generated from chain state at one block, and each
        one resolves with a storage read and one integer comparison.
      </p>

      <H2 id="schedule">Schedule</H2>
      <Plain
        title="one round"
        text={` opens_at             closes_at    +${delay} s          closes_at + ${h6} h      closes_at + ${h24} h
    |---- commit window ----|-------|------------------|-------------------|
    |  questions are fixed  |       sheets unlock      first batch         second batch
    |  miners seal sheets   |       (one drand round)  resolves            resolves
 open anchor            close anchor               resolve anchor      resolve anchor
 (mainnet)              (testnet)                  (mainnet)           (mainnet)`}
      />
      <Table
        head={["Constant", "Value", "Meaning"]}
        rows={[
          ["Period", `${schedule.period_hours} h`, "A round opens this often."],
          ["Commit window", `${schedule.commit_window_minutes} min`, "How long a round stays open. A sheet must be on chain before it ends."],
          ["Reveal delay", `${delay} s`, "Sheets unlock this long after the close, so the close block still sees them sealed."],
          ["Horizons", schedule.horizons_hours.map((hours) => `${hours} h`).join(", "), "Counted from the close. One resolution batch per horizon."],
        ]}
      />
      <p>
        {ctx.live
          ? `The live season’s round 0 opened ${when(ctx.live.schedule.genesis)}; ${plural(ctx.live.status.rounds, "round has", "rounds have")} opened so far (${thousands(ctx.live.status.questions)} questions).`
          : "The live season’s schedule is in the read model."}{" "}
        A round moves through four phases.
      </p>
      <Table
        head={["Phase", "From", "What is true"]}
        rows={[
          [<Tag key="t">open</Tag>, "the open time", "The questions are public. Miners seal sheets."],
          [<Tag key="t">sealed</Tag>, "the close time", "The window has closed. The sheets are on chain and unreadable."],
          [<Tag key="t">revealed</Tag>, "the drand round", "Anyone can open the sheets. The oracle’s forecast for the round exists from here on."],
          [<Tag key="t">resolved</Tag>, `the close + ${h24} h`, "Every outcome has been read. The scoring window has moved."],
        ]}
      />
      <Note>
        Times are integer Unix seconds and the drand round is computed from public parameters, so a miner needs no validator to know what to seal to.
      </Note>

      <H2 id="which-subnets">Which subnets</H2>
      <p>
        At the open block the factory takes the {factory.subnets} subnets with the largest <code>SubnetTaoInEmission</code>, lower netuid first on a tie.
        The root network and any subnet without a pool price are left out. The set is chosen again every round, so a subnet can enter or leave.
      </p>
      {current && latest ? (
        <>
          <div className="dchips" aria-label={`Subnets in live round ${latest.index}`}>
            {current.map((row) => (
              <span className="chip" key={row.netuid}>
                <b>{row.netuid}</b> {nameOf(ctx.names, row.netuid)}
              </span>
            ))}
          </div>
          <p className="dcap">The {current.length} subnets of live round {latest.index}. Names come from chain identity and are never part of a question.</p>
        </>
      ) : (
        <Pending what="The subnets of the latest round" error={ctx.liveSubnets.error} lines={2} />
      )}

      <H2 id="families">Five families</H2>
      <p>
        Four metrics, one of them at two horizons. Each is defined from storage at one block, in integers.{" "}
        <In to="/docs/resolution">Resolution</In> has the exact reads.
      </p>
      <Table
        head={["Family", "Metric", "Horizon", "In a question id"]}
        rows={factory.families.map(([metric, horizon]) => [
          familyName(`${metric}:${horizon}`),
          <code key="m">{STORAGE[metric]?.item ?? metric}</code>,
          `${horizon / 3600} h`,
          <code key="c">{`${STORAGE[metric]?.code ?? "?"}${String(horizon / 3600).padStart(2, "0")}`}</code>,
        ])}
      />
      <p>
        {factory.subnets} subnets × {word(factory.families.length)} families × {word(RUNGS.length)} levels is{" "}
        {factory.subnets * factory.families.length * RUNGS.length} questions at most; the latest round has {questions}. A family is skipped for a subnet that
        does not have enough history yet, and a level that would repeat a threshold is dropped, so a round can be shorter.
      </p>

      <H2 id="levels">Levels</H2>
      <p>
        For each subnet and family, {word(RUNGS.length)} questions share one shape, <i>“at or above X?”</i>, for {word(RUNGS.length)} values of X.
      </p>
      <Plain
        title="thresholds"
        text={`X    = base + floor( base × m × s )        m ∈ ${RUNGS.map((rung) => multiple(rung.tenths)).join(", ")}
base = the metric at the open block
s    = the median absolute relative change of that metric on that subnet,
       over the same horizon, in the last ${factory.lookback_rounds} rounds`}
      />
      <p>
        The scale <code>s</code> needs at least {factory.min_samples} past changes and is kept between {percent(factory.min_scale_ppm / 1e6, 2)} and{" "}
        {percent(factory.max_scale_ppm / 1e6, 0)}. The ladder is narrow for a quiet subnet and wide for a volatile one, so no question is trivially yes or
        no. {Word(RUNGS.length)} levels cut the future into {word(RUNGS.length + 1)} intervals; together they trace the forecast distribution.
      </p>
      {ladder && round.data ? (
        <>
          <Table
            head={["Level", `At or above (${FAMILY[family]?.unit ?? ""})`, "Reference", "Oracle", "Outcome"]}
            numeric={[1, 2, 3]}
            rows={ladder.rungs.map((rung) => [
              `${multiple(RUNGS.find((item) => item.label === rung.rung)?.tenths ?? 0)} × s`,
              FAMILY[family] ? val(rung.threshold, family, false) : rung.threshold,
              pct(rung.reference_bp),
              rung.oracle_bp === null ? "sealed" : pct(rung.oracle_bp),
              rung.outcome === null ? "pending" : rung.outcome === 1 ? "yes" : "no",
            ])}
          />
          <p className="dcap">
            {familyName(family)} of {nameOf(ctx.names, ladder.netuid)} (subnet {ladder.netuid}) in {ctx.source === "replay" ? "replay" : "live"} round{" "}
            {round.data.index}: value at the open {FAMILY[family] ? val(ladder.base_value, family) : ladder.base_value}, scale{" "}
            {percent(ladder.scale_ppm / 1e6, 2)}, resolves {when(ladder.resolves_at)}.
          </p>
        </>
      ) : (
        <Pending what="An example ladder" error={round.error} lines={5} />
      )}

      <H2 id="the-public-reference">The public reference</H2>
      <p>
        Every question carries a reference forecast: the base rate of its level, which is how often questions of that family on that level have resolved yes
        so far, pulled toward a fixed prior.
      </p>
      <Plain
        title="reference"
        text={`reference = ( prior × ${factory.prior_weight} + yes ) ÷ ( ${factory.prior_weight} + total )      kept between ${pct(factory.min_reference_bp)} and ${pct(factory.max_reference_bp)}

yes, total = questions of that family and level that resolved before the round opened`}
      />
      <Table
        head={["Level", ...RUNGS.map((rung) => `${multiple(rung.tenths)} × s`)]}
        numeric={[1, 2, 3, 4, 5]}
        rows={[["Prior that the answer is yes", ...RUNGS.map((rung) => pct(rung.prior_bp))]]}
      />
      <p>
        In a season’s first round nothing has resolved, so the reference is the prior. It is calibrated and knows nothing about any particular subnet.
      </p>
      <Note>
        <b>The reference is the bar.</b> A miner’s sheet enters the scoring only as its deviation from the reference, and an abstention is the reference.
        Repeating it is a zero vector and earns nothing. <In to="/docs/scoring">Scoring →</In>
      </Note>

      <H2 id="void-questions">Void questions</H2>
      <p>
        A question is void, and not scored, when the netuid is gone, was re-registered to another subnet, or the metric is undefined at the resolve block: an
        empty pool, a zero emission, an unset moving price.
      </p>
    </>
  );
}

/* ---------- sealed sheets ---------- */

interface MinerFile {
  hotkey: string;
  role: string | null;
  rounds: { index: number; sealed: boolean; admitted: boolean; rejection: string | null }[];
  receipts: { round: number; success: boolean; extrinsic: string | null }[];
}

/** Every listed miner's file of the live read model, fetched once. */
function useMinerFiles(hotkeys: string[]): Loaded<MinerFile[]> {
  const key = hotkeys.join(",");
  const [state, setState] = useState<Loaded<MinerFile[]>>({ data: null, error: null, stale: false });
  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    Promise.all(
      key.split(",").map(async (hotkey) => {
        const response = await fetch(dataUrl("live", `miners/${hotkey}.json`), { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return (await response.json()) as MinerFile;
      }),
    ).then(
      (data) => !cancelled && setState({ data, error: null, stale: false }),
      (error: unknown) => !cancelled && setState({ data: null, error: error instanceof Error ? error.message : String(error), stale: false }),
    );
    return () => {
      cancelled = true;
    };
  }, [key]);
  return state;
}

function Proof({ ctx }: { ctx: Ctx }) {
  const live = ctx.live;
  const row = live ? [...live.rounds].reverse().find((item) => item.admitted !== null) : undefined;
  const index = row ? row.index : null;
  const round = useRound("live", index);
  const miners = live ? live.miners.filter((miner) => miner.uid !== 0) : [];
  const files = useMinerFiles(index === null ? [] : miners.map((miner) => miner.hotkey));
  if (!live) return <Pending what="The live season" lines={3} />;
  if (index === null)
    return (
      <div className="empty" style={{ marginBottom: 20 }}>
        <b>No live round has been opened from the chain yet</b>
        The extrinsics appear here once the first round’s sheets unlock.
      </div>
    );
  if (!files.data || !round.data) return <Pending what="The live receipts" error={files.error ?? round.error} lines={3} />;
  const close = round.data.close_anchor?.block ?? null;
  const byKey = new Map(miners.map((miner) => [miner.hotkey, miner]));
  const facts = files.data
    .map((file) => ({
      miner: byKey.get(file.hotkey),
      state: file.rounds.find((item) => item.index === index),
      receipt: file.receipts.find((item) => item.round === index && item.success && item.extrinsic),
    }))
    .filter((item): item is { miner: MinerRow; state: MinerFile["rounds"][number]; receipt: MinerFile["receipts"][number] } => Boolean(item.miner && item.state && item.receipt))
    .sort((a, b) => (a.miner.uid ?? 0) - (b.miner.uid ?? 0));
  const admitted = facts.find((item) => item.state.admitted && !isAdversary(item.miner)) ?? facts.find((item) => item.state.admitted);
  const rejected = facts.filter((item) => item.state.rejection);
  const late = facts.filter((item) => !item.state.sealed);
  const rows = [
    ...(admitted ? [[admitted, <Tag key="t" kind="good">admitted</Tag>, "In the state of the close block, sealed to the round’s drand round, and it names its own hotkey."] as const] : []),
    ...rejected.map((item) => [item, <Tag key="t" kind="bad">rejected</Tag>, `In the state of the close block, but “${item.state.rejection}”.`] as const),
    ...late.map((item) => [item, <Tag key="t" kind="warn">not admitted</Tag>, "The chain accepted the extrinsic. It is not in the state of the close block, so no validator reads it."] as const),
  ];
  if (!rows.length)
    return (
      <div className="empty" style={{ marginBottom: 20 }}>
        <b>No receipts are published for round {index}</b>
        The read model lists a receipt for each sheet the operator’s own hotkeys sealed.
      </div>
    );
  return (
    <>
      <Table
        wrap
        head={["Hotkey", "Extrinsic", "Result", "Why"]}
        rows={rows.map(([item, tag, why]) => [
          <span key="h" data-tip={tip(item.miner.hotkey, [], item.miner.role ?? undefined)}>
            {minerName(item.miner)}
            {isAdversary(item.miner) && <span className="dsub">{roleText(item.miner)}</span>}
          </span>,
          <code key="x">{item.receipt.extrinsic}</code>,
          tag,
          why,
        ])}
      />
      <p className="dcap">
        Live round {index} on testnet NetUID {live.netuid}
        {close !== null ? `, close block ${thousands(close)}` : ""}. An extrinsic id is the block number, a dash, and the position in that block.
      </p>
    </>
  );
}

function SealedSheets({ ctx }: { ctx: Ctx }) {
  const season = ctx.live ?? ctx.summary;
  const latest = season.rounds.at(-1);
  const questions = latest?.questions ?? 400;
  const delay = revealDelay(ctx);
  const shown = ctx.live ? [...ctx.live.rounds].reverse().find((row) => row.admitted !== null) : undefined;
  const round = useRound("live", shown ? shown.index : null);
  return (
    <>
      <p>
        A miner answers a whole round with one transaction: a timelocked commitment that the chain itself holds until the round has closed. There is no
        validator endpoint and no reveal step.
      </p>

      <H2 id="wire-format">Wire format</H2>
      <p>
        The plaintext a miner seals is {SHEET.header_bytes} header bytes and one byte per question, in the round’s question order: {SHEET.header_bytes} +{" "}
        {questions} = {SHEET.header_bytes + questions} bytes for a round of {questions}.
      </p>
      <Table
        head={["Offset", "Size", "Field"]}
        numeric={[0, 1]}
        rows={[
          ["0", "2", <>Magic, the ASCII bytes <code>TT</code></>],
          ["2", "1", "Version, 1"],
          ["3", "4", "Round index, u32 little endian"],
          ["7", "32", "The miner’s hotkey public key"],
          ["39", "2", "Question count n, u16 little endian"],
          [String(SHEET.header_bytes), "n", `One byte per question: 0 abstains, 1 to ${SHEET.max_value} is a probability in ${SHEET.step_bp / 100}% steps (${SHEET.step_bp / 100}% to ${(SHEET.max_value * SHEET.step_bp) / 100}%)`],
        ]}
      />
      <p>
        A commitment carries roughly 500 plaintext bytes on testnet (500 were accepted, 1,000 rejected), which bounds a round at {SHEET.max_questions}{" "}
        questions. The format is <Src path="src/taotell/oracle/sheet.py">one small file</Src>.
      </p>

      <H2 id="timelock">Timelock</H2>
      <p>
        The sheet is encrypted to a future round of the drand quicknet beacon and submitted as <code>Commitments.set_commitment</code>, signed by the
        hotkey. The round is the first one published at or after the close time plus {delay} seconds; quicknet publishes one every {DRAND.period} seconds.
      </p>
      <Plain
        title="what the chain stores"
        text={`Commitments.set_commitment( netuid, info )
  info.fields[0].TimelockEncrypted = { encrypted: <ciphertext>, reveal_round: <drand round> }`}
      />
      {round.data?.drand_signature ? (
        <Table
          head={[`Live round ${round.data.index}`, "Value"]}
          rows={[
            ["Closed", when(round.data.closes_at)],
            ["drand round", <code key="r">{round.data.reveal_round}</code>],
            ["Published", when(round.data.reveals_at)],
            ["Signature", <code key="s" className="dbreak">{round.data.drand_signature}</code>],
          ]}
        />
      ) : (
        shown && <Pending what="The latest opened round" error={round.error} lines={3} />
      )}
      <p>
        Until that signature exists nobody can read a sheet, including the validator. Once it does, everyone can: it is stored in{" "}
        <code>sheets.json</code>, so the sheets reopen offline.
      </p>

      <H2 id="admission">Admission</H2>
      <Note>
        <b>The rule.</b> A sheet counts for a round if and only if a timelocked commitment by a registered hotkey is present in the state of the round’s
        close block, sealed to the round’s drand round.
      </Note>
      <p>
        The close block is the first block of the subnet’s chain whose timestamp is at or after the close time. The validator reads the commitments and the
        registered hotkeys at that block, opens each ciphertext with the drand signature, and checks the plaintext. Commitments sealed to another drand round
        are ignored. Every other failure is recorded with its reason.
      </p>
      <Table
        wrap
        head={["Recorded reason", "Meaning"]}
        rows={[
          [<code key="c">hotkey is not registered on the subnet</code>, "The committing hotkey is not in the registry at the close block."],
          [<code key="c">ciphertext does not open: …</code>, "The bytes are not a timelock ciphertext for that drand round."],
          [<code key="c">not a TaoTell sheet</code>, "The plaintext is shorter than the header or does not start with the magic."],
          [<code key="c">unsupported sheet version …</code>, "The version byte is not 1."],
          [<code key="c">answer count does not match the sheet length</code>, "The count in the header is not the number of answer bytes."],
          [<code key="c">sheet is for round …, expected …</code>, "The sheet names another round."],
          [<code key="c">sheet was sealed for a different hotkey</code>, "The public key inside the sheet is not the committing hotkey’s: a replayed ciphertext."],
          [<code key="c">sheet has … answers, round has … questions</code>, "The answer count does not match the round."],
          [<code key="c">answers must be 0 (abstain) or 1..199</code>, "A byte is outside the allowed range."],
        ]}
      />
      <Cards
        items={[
          { label: "No validator endpoint", text: "A miner needs a wallet and a chain connection. Nothing has to be reachable, and a second validator needs no cooperation from the first." },
          { label: "No reveal step", text: "Nobody can read a sheet before the last moment anyone can submit one, and nobody can decline to reveal a bad one." },
          { label: "No backdating", text: "A commitment made after the close block is not in the state of the close block." },
          { label: "No copying", text: "A sheet is unreadable until after the close. A replayed ciphertext names someone else’s hotkey and is void." },
        ]}
      />
      <p>
        The hotkey is inside the plaintext because a timelock ciphertext is not bound to its sender, and the chain does accept a replayed ciphertext from
        another hotkey. Without the key, a miner could own an identical sheet without being able to read it.
      </p>

      <H2 id="on-chain-proof">On-chain proof</H2>
      <p>
        The operator’s testnet fleet includes one hotkey that replays another’s ciphertext and one that seals after the close, so both rules are exercised
        by real extrinsics. These are the ones from the latest opened live round.
      </p>
      <Proof ctx={ctx} />
      <p>
        The ciphertexts and the registry the validator read at the close block are in <code>sealed.json</code>; the opened sheets and the rejections are in{" "}
        <code>sheets.json</code>. <In to="/docs/verify#the-evidence-bundle">The evidence bundle →</In>
      </p>
    </>
  );
}

/* ---------- resolution ---------- */

interface ResolutionFile {
  anchor: { chain: string; block: number; hash: string; timestamp_ms: number };
  batch: string;
  horizon: number;
  values: Record<string, number | null>;
  outcomes: Record<string, 0 | 1 | null>;
}

/** The newest round of a source that has a resolution, and the longest horizon resolved in it. */
function resolvedRound(summary: Summary | null): { index: number; hours: number } | null {
  if (!summary) return null;
  const longest = Math.max(...summary.schedule.horizons_hours);
  const rows = [...summary.rounds].reverse();
  const full = rows.find((row) => row.resolved_horizons.includes(longest));
  if (full) return { index: full.index, hours: longest };
  const any = rows.find((row) => row.resolved_horizons.length > 0);
  return any ? { index: any.index, hours: Math.max(...any.resolved_horizons) } : null;
}

function Resolution({ ctx }: { ctx: Ctx }) {
  const fromLive = resolvedRound(ctx.live);
  const fromReplay = resolvedRound(ctx.replay);
  const source: Source | null = fromLive ? "live" : fromReplay ? "replay" : null;
  const pick = fromLive ?? fromReplay;
  const round = useRound(source ?? "replay", pick ? pick.index : null);
  const file = useJson<ResolutionFile>(
    source && pick ? dataUrl(source, `bundle/rounds/${String(pick.index).padStart(5, "0")}/resolution-${String(pick.hours).padStart(2, "0")}h.json`) : null,
    false,
  );
  const ladders = (round.data?.ladders ?? []).filter((item) => pick && item.horizon === pick.hours * 3600);
  const ladder = ladders.find((item) => item.netuid === ctx.example.netuid && item.metric === "moving_price") ?? ladders.find((item) => item.netuid === ctx.example.netuid) ?? ladders[0];
  const family = ladder ? `${ladder.metric}:${ladder.horizon}` : "";
  const read = ladder && file.data ? file.data.values[`${ladder.netuid}:${ladder.metric}`] : null;
  const anchor = file.data?.anchor;
  const waiting = ctx.live !== null && !fromLive;
  return (
    <>
      <p>
        Nobody reports an outcome. A question names a metric, a level and a time; the time names a block; the block’s state holds the value. The answer is
        one comparison.
      </p>

      <H2 id="the-four-reads">The four reads</H2>
      <Table
        head={["Metric", "From storage at the resolve block", "Unit"]}
        rows={FAMILIES.filter((item, index, all) => all.findIndex((other) => other.metric === item.metric) === index).map((item) => [
          item.short.replace(/ · .*/, ""),
          <code key="f">{STORAGE[item.metric].formula}</code>,
          STORAGE[item.metric].unit,
        ])}
      />
      <Plain title="outcome" text={`value   = the metric, read at the resolve block\noutcome = 1 if value ≥ threshold else 0`} />
      <p>
        All four are items of <code>SubtensorModule</code> on mainnet, and all arithmetic is on the raw integers. A fifth read,{" "}
        <code>NetworkRegisteredAt</code>, tells a subnet from a later one that took over its netuid: if it changed, the question is{" "}
        <In to="/docs/rounds#void-questions">void</In>.
      </p>

      <H2 id="anchors">Anchors</H2>
      <p>
        An <b>anchor</b> is the first block whose <code>Timestamp.Now</code> is at or after a schedule time. It is found by search and accepted only after
        reading that the block’s timestamp is at or after the time and the previous block’s is before it. Every participant finds the same block.
      </p>
      <Table
        head={["Anchor", "Chain", "What is read there"]}
        rows={[
          ["open", "mainnet", "The state the questions and thresholds are computed from"],
          ["close", "testnet, the subnet’s chain", "The sealed sheets that count, and the registered hotkeys"],
          ["resolve", "mainnet", "The outcomes, one batch per horizon"],
        ]}
      />
      <p>
        The validator waits {LOOPS.finality_margin} seconds past a schedule time before reading, so that the block is finalized. State older than about{" "}
        {word(LOOPS.lite_state_hours)} hours is read from an archive endpoint.
      </p>
      <Note warn>
        The outcome is fixed by the chain the moment the resolve block is finalized. A validator that reads it late, or a second validator that reads it
        from another node, gets the same value or has not read that block.
      </Note>

      <H2 id="reproducing-one">Reproducing one</H2>
      {waiting && (
        <p>
          The live season has not resolved a batch yet, so this example is taken from the replay. Its blocks are real mainnet blocks and the values are what
          the chain held at them.
        </p>
      )}
      {ladder && anchor && round.data && pick && source ? (
        <>
          <Table
            head={["Level", "Threshold (rao)", "Value read (rao)", "Outcome"]}
            numeric={[1, 2]}
            rows={ladder.rungs.map((rung) => [
              `${multiple(RUNGS.find((item) => item.label === rung.rung)?.tenths ?? 0)} × s`,
              thousands(rung.threshold),
              read === null || read === undefined ? "undefined" : thousands(read),
              rung.outcome === null ? <Tag key="t">void</Tag> : rung.outcome === 1 ? <Tag key="t" kind="good">yes</Tag> : <Tag key="t">no</Tag>,
            ])}
          />
          <p className="dcap">
            {familyName(family)} of {nameOf(ctx.names, ladder.netuid)} (subnet {ladder.netuid}), {source} round {round.data.index}, {pick.hours} h horizon.
            Resolve block {thousands(anchor.block)} on {anchor.chain}
            {FAMILY[family] && read != null ? `; the value read is ${val(read, family)}` : ""}.
          </p>
          <p>To read the same values yourself, ask an archive node for that block. The repository’s own reader does it in a few lines:</p>
          <Py
            text={`import asyncio
from taotell.oracle import data, factory

async def main():
    client = await data.connect("${ARCHIVE}")
    pinned = {"chain": "${anchor.chain}", "block": ${anchor.block}, "hash": "${anchor.hash}", "timestamp_ms": ${anchor.timestamp_ms}}
    section = await data.section(client, pinned)
    row = section["subnets"]["${ladder.netuid}"]
    print(factory.metric_value("${ladder.metric}", row))      # compare with the thresholds above

asyncio.run(main())`}
          />
          <p>
            The file the validator wrote for this batch is{" "}
            <a className="in" href={dataUrl(source, `bundle/rounds/${String(pick.index).padStart(5, "0")}/resolution-${String(pick.hours).padStart(2, "0")}h.json`)} target="_blank" rel="noreferrer">
              resolution-{String(pick.hours).padStart(2, "0")}h.json
            </a>
            : the anchor, every value read, every outcome.
            {source === "replay" && " In the replay the recorded block stands in for the schedule time, because the dataset holds one block every six hours."}
          </p>
        </>
      ) : pick ? (
        <Pending what="A resolved ladder" error={round.error ?? file.error} lines={5} />
      ) : (
        <div className="empty" style={{ marginBottom: 20 }}>
          <b>Nothing has resolved yet</b>
          An example appears here with the first resolution batch.
        </div>
      )}
    </>
  );
}

/* ---------- scoring ---------- */

function Scoring({ ctx }: { ctx: Ctx }) {
  const { scored, summary } = ctx;
  const scoring = summary.scoring;
  const target = scoring.full_payout_skill_bp;
  const epoch = scored?.epoch ?? null;
  const order = scored ? ranked(scored) : [];
  const unranked = scored ? scored.miners.filter((miner) => miner.rank === 0 && miner.epoch_answered > 0) : [];
  const points = (miner: MinerRow) => (epoch ? ((miner.pay_bp / 10000) * epoch.skill_bp) / 100 : 0);
  const copy = order.find((miner) => isAdversary(miner) && miner.coefficient === 0);
  const original = copy ? order.find((miner) => miner.rank < copy.rank && signedPct(miner.epoch_skill) === signedPct(copy.epoch_skill)) : undefined;
  const unpaid = order.filter((miner) => miner.weight_bp === 0);
  const short = epoch ? (target - epoch.skill_bp) / 100 : 0;
  return (
    <>
      <H2 id="four-steps">Four steps</H2>
      <Cards
        items={[
          {
            label: "1 · Gate",
            text: `A miner counts only if its Brier skill over the reference is positive beyond ${zOf(scoring.z2_num, scoring.z2_den)} standard errors, clustered by resolution batch, on at least ${scoring.min_answered} answers in ${scoring.min_batches} batches.`,
          },
          { label: "2 · Rank", text: `Seniority first. A miner overtakes a more senior one only with ${pct(scoring.rank_min_gain_bp)} higher skill per question over the batches since it registered, and a significant paired difference.` },
          { label: "3 · Walk", text: "Go down the ranking once. Each miner is fitted against the error still unexplained. Its pay is exactly the squared error that removes." },
          { label: "4 · Burn", text: `Miners together receive min(1, skill ÷ ${pct(target)}) of emission, where skill is the share of the reference’s error the oracle removes.` },
        ]}
      />

      <H2 id="the-walk">The walk</H2>
      <Py
        title="pseudocode"
        text={`d_i = sheet_i − reference          r = outcome − reference

res = r
for i in ranking:
    c_i   = clamp( ⟨d_i, res⟩ / ⟨d_i, d_i⟩ , 0, 1 )
    pay_i = |res|² − |res − c_i·d_i|²
    res   = res − c_i·d_i

published forecast = reference + Σ c_i · d_i`}
      />
      <p>
        An abstention counts as the reference, so it has zero deviation: no gain, no loss. The published ladder is then projected onto non-increasing
        values, because “at or above X” cannot become more likely as X rises.
      </p>

      <H2 id="worked-example">A worked example</H2>
      {scored && epoch ? (
        <>
          <p>
            The epoch of {dateTime(epoch.batch)}, in the {ctx.scoredSource === "replay" ? "mainnet replay" : "live season"}: {thousands(epoch.questions)}{" "}
            questions in a {windowDays(ctx)}-day window.
          </p>
          <Table
            head={["Rank", "Miner", "Skill", "Adopted", "Error removed", "Weight"]}
            numeric={[2, 3, 4, 5]}
            rows={[
              ...order.map((miner) => [
                String(miner.rank),
                <span key="m">
                  {minerName(miner)}{" "}
                  {isAdversary(miner) && (
                    <Tag kind="warn" tip={tip("Declared adversary", [], roleText(miner))}>
                      adversary
                    </Tag>
                  )}
                </span>,
                signedPct(miner.epoch_skill),
                miner.coefficient > 0 ? `${Math.round(miner.coefficient / 1e7)}%` : "–",
                miner.pay_bp > 0 ? `${points(miner).toFixed(2)} pts` : "0",
                pct(miner.weight_bp, miner.weight_bp > 0 ? 1 : 0),
              ]),
              ["", "burned", "", "", short > 0 ? `${short.toFixed(2)} pts short of ${target / 100}` : "–", pct(epoch.burn_bp, 1)],
            ]}
          />
          <p className="dcap">
            Skill is each miner’s own, on the questions it answered. Error removed is in points of the reference’s squared error; the rows add up to the
            oracle’s {pct(epoch.skill_bp, 2)}.
          </p>
          <p>
            {copy && original ? (
              <>
                {minerName(copy)} has the same skill as {minerName(original)} to one decimal. It is paid nothing because it comes after{" "}
                {minerName(original)} and {minerName(original)} has already moved the oracle where {minerName(copy)} points.{" "}
              </>
            ) : unpaid.length > 0 ? (
              <>
                {unpaid.map((miner) => minerName(miner)).join(" and ")} passed the gate and {unpaid.length === 1 ? "is" : "are"} paid nothing: the miners ranked
                above had already moved the oracle where {unpaid.length === 1 ? "it points" : "they point"}.{" "}
              </>
            ) : null}
            <In to="/app/miners">See each miner’s reasoning in the app →</In>
          </p>
          {unranked.length > 0 && (
            <>
              <p>{Word(unranked.length)} more hotkeys answered in the window and are not ranked:</p>
              <Table
                head={["Hotkey", "Declared role", "Why it is not ranked"]}
                rows={unranked.map((miner) => [minerName(miner), miner.role ?? "–", miner.gate ?? "–"])}
              />
            </>
          )}
        </>
      ) : (
        <Pending what="A scored epoch" lines={6} />
      )}

      <H2 id="guarantees">What the walk guarantees</H2>
      <Note>
        <b>A miner’s pay depends only on itself and the miners ranked above it.</b> Nothing a lower-ranked identity submits can reduce it.
      </Note>
      <Note>
        <b>A copy finds nothing left.</b> Exact, jittered or re-derived, a copy ranks below its original unless it is significantly better, and the original
        has already explained what it knows.
      </Note>
      <p>
        Both are tests in the repository. Sheets that are identical over the whole window are one sheet, kept by the most senior hotkey.{" "}
        <In to="/docs/attacks">The attack table →</In>
      </p>

      <H2 id="why-not-joint">Why not fit everything jointly</H2>
      <p>
        The first version did, and it passed every synthetic attack we had written. Replaying 27 days of mainnet state through it did not: a second identity
        submitting the best miner’s sheet with ±1% noise took 86% of that miner’s credit.
      </p>
      <p>
        A joint least-squares fit is free to put weight on the noise that separates a copy from its original, and that weight is <i>larger</i> for smaller
        jitter. The walk gives the copy nothing. The case is now a test.
      </p>

      <H2 id="exact-arithmetic">Exact arithmetic</H2>
      <p>
        Everything is integer arithmetic on basis points, in <Src path="src/taotell/oracle/contribution.py">one Python function</Src> and{" "}
        <Src path="portal/src/engine/contribution.ts">one TypeScript function</Src> that CI checks against each other bit for bit. The TypeScript one runs
        the <In to="/app/simulator">simulator</In> and the <In to="/app/verify">in-browser verification</In>. Every constant is on the{" "}
        <In to="/docs/parameters">Parameters</In> page.
      </p>
    </>
  );
}

/* ---------- attacks ---------- */

const RULES: [RuleKey, string, string][] = [
  ["brier-floor", "Score above 0.75", "No reference, no gate. What this subnet deployed before."],
  ["proportional", "Gate, then share by skill", "Significant skill over the reference, weight in proportion to it."],
  ["contribution", "Rank, then pay for error removed", "The deployed rule."],
];

function liveResult(miner: MinerRow): string {
  if (miner.last_rejection) return `rejected: ${miner.last_rejection.reason}`;
  if (miner.admitted === 0) return miner.sealed === 0 ? "no sheet in a close block’s state" : "sealed, not admitted";
  return miner.gate ?? "admitted; no epoch yet";
}

function Attacks({ ctx }: { ctx: Ctx }) {
  const evidence = ctx.evidence.data;
  const scoring = ctx.summary.scoring;
  const season = ctx.live ?? ctx.summary;
  const lab = evidence?.lab;
  const rows = (lab?.rows ?? []) as LabRow[];
  const comparison = evidence?.comparison;
  const reimplement = rows.find((row) => row.key === "reimplement-incumbent-5");
  const liveAdversaries = ctx.live ? ctx.live.miners.filter(isAdversary) : [];
  const replayAdversaries = ctx.replay ? ctx.replay.miners.filter(isAdversary) : [];
  const names = [...new Set([...liveAdversaries.map((miner) => minerName(miner)), ...replayAdversaries.map((miner) => minerName(miner))])].sort();
  return (
    <>
      <p>
        The scoring function itself, not a model of it, is run against a fixed honest population plus an attacker. An identity attack is compared with the
        same attacker running one identity; a no-skill attack with zero. A row over its bound fails the test suite.
      </p>
      <Sh text="uv run taotell prove-mechanism --compare" />

      <H2 id="the-table">The table</H2>
      {lab ? (
        <>
          <p>
            {Word(rows.length)} attacks, averaged over {word(lab.seeds.length)} synthetic worlds of {thousands(lab.questions)} questions in {lab.batches}{" "}
            batches, where questions in a batch share a common shock.{" "}
            {lab.passed ? <Tag kind="good">all within bounds</Tag> : <Tag kind="bad">a bound is exceeded</Tag>}
          </p>
          <Table
            head={["#", "Attack", "Attacker’s share", "vs one identity", "Bound", "Result"]}
            numeric={[2, 3, 4]}
            rows={rows.map((row, index) => {
              const identity = row.kind ? row.kind === "identity" : typeof row.gain === "number";
              return [
                String(index + 1),
                <span key="a">
                  {row.title}
                  <span className="dsub">{row.defense}</span>
                </span>,
                percent(row.attacker_share),
                typeof row.gain === "number" ? `${row.gain.toFixed(2)}×` : "–",
                identity ? `${row.bound.toFixed(2)}×` : percent(row.bound, row.bound === 0 ? 0 : 1),
                row.passed ? <Tag key="t" kind="good">pass</Tag> : <Tag key="t" kind="bad">fail</Tag>,
              ];
            })}
          />
          <p className="dcap">
            Share is the attacker’s share of all emission. With one honest identity the same attacker earns {percent(lab.single_identity_share)}. The world
            is synthetic: the numbers are a property of this generator, not a forecast of mainnet.
          </p>
        </>
      ) : (
        <Pending what="The attack table" error={ctx.evidence.error} lines={8} />
      )}

      <H2 id="three-rules-compared">Three rules compared</H2>
      <p>The same attackers, on the same worlds, under three ways of dividing emission. Each cell is the attacker’s share.</p>
      {comparison ? (
        <Table
          wrap
          head={[
            "Attacker",
            ...RULES.map(([key, name, note]) => (
              <span key={key} data-tip={tip(name, [], note)}>
                {name}
              </span>
            )),
          ]}
          numeric={[1, 2, 3]}
          rows={[
            ["One identity, one real model", ...RULES.map(([key]) => percent(comparison.single[key]))],
            ...Object.keys(comparison.rows).map((key) => [
              comparison.titles[key] ?? key,
              ...RULES.map(([rule]) => (rule === "contribution" ? <b key={rule}>{percent(comparison.rows[key][rule])}</b> : percent(comparison.rows[key][rule]))),
            ]),
          ]}
        />
      ) : (
        <Pending what="The comparison" error={ctx.evidence.error} lines={6} />
      )}
      <p>
        The first column is the rule this subnet deployed before: a score floor with no reference. The last is the deployed rule, described on{" "}
        <In to="/docs/scoring">Scoring</In>.
      </p>

      <H2 id="live-adversaries">Live adversaries</H2>
      <p>
        The operator also runs adversaries on the testnet next to its reference miners, so the defences meet real chain traffic. Two of them, replaying a
        ciphertext and sealing late, exist only on a chain. Each one is declared with its role in the read model.
      </p>
      {ctx.live || ctx.replay ? (
        <Table
          head={["Adversary", "What it does", "Live season", "Replay"]}
          rows={names.map((name) => {
            const live = liveAdversaries.find((miner) => minerName(miner) === name);
            const replay = replayAdversaries.find((miner) => minerName(miner) === name);
            return [
              <code key="n">{name}</code>,
              roleText(live ?? replay ?? { role: "" }),
              live ? liveResult(live) : "–",
              replay ? `${replay.gate ?? "–"}${replay.rank > 0 ? `, rank ${replay.rank}, ${replay.weight_bp > 0 ? `weight ${pct(replay.weight_bp, 1)}` : "paid nothing"}` : ""}` : "not in a replay: it needs a chain",
            ];
          })}
        />
      ) : (
        <Pending what="The declared adversaries" lines={5} />
      )}
      <p>
        Their sheets and results are on the <In to="/app/miners">miners view</In>, and the extrinsics of the two chain-level ones are under{" "}
        <In to="/docs/sealed-sheets#on-chain-proof">On-chain proof</In>.
      </p>

      <H2 id="what-each-defence-costs">What each defence costs</H2>
      <Table
        head={["Defence", "What it stops", "What it costs an honest miner"]}
        rows={[
          [
            "The gate",
            "Armies of no-skill identities passing by luck.",
            `Nothing is paid until the window holds ${scoring.min_batches} batches: about ${daysText(batchDays(season))} for a new season. A model whose skill is near the threshold lands on either side of it by luck.`,
          ],
          [
            "Seniority",
            "Late copies of an incumbent.",
            `A newcomer overtakes only with ${pct(scoring.rank_min_gain_bp)} higher skill per question over the batches since it registered, and a paired difference significant at Z = ${zOf(scoring.rank_z2_num, scoring.rank_z2_den)} over the same span. One that is better by less is paid only for what it adds.`,
          ],
          [
            "The walk",
            "Splitting, cloning and jittering one model.",
            "Shared information is credited to whoever ranks first. A specialist whose knowledge a generalist also has is paid for the difference only.",
          ],
        ]}
      />
      {reimplement && (
        <Note warn>
          <b>The row to look at twice.</b> “{reimplement.title}” still collects {percent(reimplement.attacker_share)} of emission in the lab
          {typeof reimplement.gain === "number" ? `, ${reimplement.gain.toFixed(2)}× what one identity would` : ""}, for the noise the copies average out.
          It is within its bound and it is not nothing.
        </Note>
      )}

      <H2 id="try-one">Try one</H2>
      <p>
        The <In to="/app/simulator">simulator</In> runs the same scoring function in your browser against a population you choose.
      </p>
      <Table head={["In the simulator", "What it is"]} rows={ATTACKS.map((attack) => [attack.title, attack.blurb])} />
    </>
  );
}

/* ---------- track record ---------- */

function TrackRecord({ ctx }: { ctx: Ctx }) {
  const replay = ctx.replay;
  const backtest = (ctx.evidence.data?.backtest ?? null) as Backtest | null;
  const state = liveState(ctx);
  if (!replay)
    return (
      <>
        <H2 id="calibration">Calibration</H2>
        <Pending what="The replay" lines={6} />
      </>
    );
  const scoring = replay.scoring;
  const bins = replay.calibration.filter((bin) => bin.n > 0 && bin.mean_forecast_bp !== null && bin.observed_bp !== null);
  const worst = bins.reduce((most, bin) => Math.max(most, Math.abs((bin.mean_forecast_bp ?? 0) - (bin.observed_bp ?? 0))), 0);
  const families = [...replay.families].sort((a, b) => (skillOf(b) ?? -1) - (skillOf(a) ?? -1));
  const history = replay.history;
  const gateOpen = history.find((epoch) => epoch.batches >= scoring.min_batches);
  const firstPaid = history.find((epoch) => epoch.burn_bp < 10000);
  const best = history.reduce<(typeof history)[number] | null>((top, epoch) => (top === null || epoch.skill_bp > top.skill_bp ? epoch : top), null);
  const last = history.at(-1);
  const first = replay.rounds[0];
  const final = replay.rounds.at(-1);
  const adversaries = replay.miners.filter(isAdversary).length;
  const references = replay.miners.filter((miner) => miner.role && !isAdversary(miner)).length;
  return (
    <>
      <Note warn>
        <b>This is a replay, not a live result.</b> Recorded mainnet state was run through the deployed question factory and scoring code, with the
        operator’s reference miners and declared adversaries answering. Nothing was sealed on a chain and no weight was set.{" "}
        {state === "no-epoch" || state === "no-round"
          ? "The live season has no scored epoch yet."
          : state === "warming" || state === "burning"
            ? "The live season has scored epochs and has paid no miner yet."
            : state === "paying"
              ? "The live season’s own numbers are in the app."
              : ""}
      </Note>
      <p>
        {replay.status.rounds} rounds{first && final ? `, from ${longDate(first.opens_at)} to ${longDate(final.opens_at)}` : ""}:{" "}
        {thousands(replay.status.questions)} questions, {thousands(replay.status.resolved)} of them resolved. A published forecast is prospective: for each
        round it uses the coefficients of the latest epoch scored before that round’s sheets unlocked.
      </p>

      <H2 id="calibration">Calibration</H2>
      <p>
        Every resolved forecast, put in one of ten bins by the probability the oracle published. If the oracle says 70%, it should happen about 70% of the
        time.
      </p>
      <Figure path="replay" name="said against happened" caption={`Disc area follows the number of questions in a bin. The largest gap between said and happened is ${(worst / 100).toFixed(1)} points.`}>
        <div className="dfig-pad">
          <CalibrationChart bins={replay.calibration} />
        </div>
      </Figure>
      <Table
        head={["Oracle said", "On average", "It happened", "Questions"]}
        numeric={[1, 2, 3]}
        rows={bins.map((bin) => [`${bin.from_bp / 100}% to ${bin.to_bp / 100}%`, pct(bin.mean_forecast_bp, 1), pct(bin.observed_bp, 1), thousands(bin.n)])}
      />

      <H2 id="by-metric">By metric</H2>
      <p>The Brier score is the mean squared error of a probability; lower is better. Error removed is the oracle’s improvement over the public reference.</p>
      <Table
        head={["Family", "Resolved", "Reference Brier", "Oracle Brier", "Error removed"]}
        numeric={[1, 2, 3, 4]}
        rows={families.map((row) => [
          familyName(row.family),
          thousands(row.questions),
          row.reference_brier === null ? "–" : row.reference_brier.toFixed(4),
          row.oracle_brier === null ? "–" : row.oracle_brier.toFixed(4),
          signedPct(skillOf(row)),
        ])}
      />
      <p>
        The spot price is the hard case: nothing built from past prices beats its base rate by much, as an efficient market predicts. It stays in the round
        because it is the question people ask first, and because a miner without information there should abstain, which costs nothing.
      </p>

      <H2 id="epoch-by-epoch">Epoch by epoch</H2>
      <p>
        An epoch is scored after every resolution batch, over the {windowDays(ctx)} days before it. The line is the share of the reference’s error the
        oracle removed in that window; miners are paid in full at {pct(scoring.full_payout_skill_bp)}.
      </p>
      {history.length > 1 && last ? (
        <>
          <Figure path="replay" name="error removed per epoch (%)" caption={`${history.length} epochs. Hover for the numbers of each one.`}>
            <div className="dfig-pad">
              <HistoryChart history={history} target={scoring.full_payout_skill_bp} />
            </div>
          </Figure>
          <Table
            head={["Epoch", "Batches in window", "Past the gate", "Error removed", "Burned"]}
            numeric={[1, 2, 3, 4]}
            rows={(
              [
                ["first", history[0]],
                ["gate can open", gateOpen],
                ["first weight", firstPaid],
                ["best", best],
                ["latest", last],
              ] as [string, (typeof history)[number] | null | undefined][]
            )
              .filter((item): item is [string, (typeof history)[number]] => Boolean(item[1]))
              .filter(([, epoch], index, all) => all.findIndex(([, other]) => other.batch === epoch.batch) === index)
              .map(([label, epoch]) => [
                <span key="e">
                  {dateTime(epoch.batch)}
                  <span className="dsub">{label}</span>
                </span>,
                String(epoch.batches),
                String(epoch.eligible.length),
                pct(epoch.skill_bp, 2),
                pct(epoch.burn_bp, 1),
              ])}
          />
        </>
      ) : (
        <Pending what="The epoch history" lines={4} />
      )}
      <p>
        Who was paid in the latest epoch, and why, is the <In to="/docs/scoring#worked-example">worked example</In> on the scoring page.
      </p>

      <H2 id="how-the-replay-is-built">How the replay is built</H2>
      <p>
        The dataset is <Src path="data/oracle/backtest/README.md">a file in the repository</Src>
        {backtest
          ? `: ${backtest.sections} sections of mainnet state, 1,800 blocks apart, from block ${thousands(backtest.first_block)} to block ${thousands(backtest.last_block)}`
          : ""}
        . Each section holds the raw storage values the factory reads, with the block hash, so any value can be checked against an archive node.
      </p>
      <Sh
        text={`# the summary table: Brier by family, skill, weights
uv run --extra miner taotell oracle backtest

# the same history as an evidence bundle, then as the read model this site shows
uv run --extra miner taotell oracle backtest --bundle replay
uv run taotell oracle export --data replay --out replay-model --now ${replay.updated_at} --no-sections`}
      />
      <Table
        head={["In the replay", "How it differs from the live season"]}
        rows={[
          ["Sheets", "Written directly by the strategies. There is no ciphertext, no drand signature and no admission step."],
          ["Blocks", `A recorded section stands in for each schedule time. The first ${factoryOf(ctx).lookback_rounds} sections are history only, for the volatility scale.`],
          ["Miners", `The operator’s ${word(references)} reference strategies and ${word(adversaries)} of its adversaries. The chain-level adversaries, which replay a ciphertext or seal late, need a chain.`],
          ["Learning", "Nothing is fitted on the future: a strategy sees an outcome only after its resolve section, and base rates count only what resolved before a round opened."],
          ["Weights", "Computed by the deployed scoring code, never set on a chain."],
        ]}
      />
      <p>
        Its config says <code>"replay": true</code>, and the <In to="/app/verify">Verify</In> tab recomputes its epochs like any other.
      </p>
    </>
  );
}

/* ---------- limits ---------- */

function Limits({ ctx }: { ctx: Ctx }) {
  const { live, replay, summary } = ctx;
  const season = live ?? summary;
  const scoring = season.scoring;
  const state = liveState(ctx);
  const backtest = (ctx.evidence.data?.backtest ?? null) as Backtest | null;
  const lab = (ctx.evidence.data?.lab.rows ?? []) as LabRow[];
  const reimplement = lab.find((row) => row.key === "reimplement-incumbent-5");
  const half = lab.find((row) => row.key === "underconfident");
  const spot = replay?.families.find((row) => row.metric === "pool_price");
  const moving = replay?.families.find((row) => row.metric === "moving_price");
  const fleet = live ? live.miners.filter((miner) => miner.role) : [];
  const undeclared = live ? live.miners.filter((miner) => !miner.role) : [];
  const externalLike = live ? live.miners.filter((miner) => !miner.role || /outside/i.test(miner.role)) : [];
  const history = replay?.history ?? [];
  const firstPaid = history.find((epoch) => epoch.burn_bp < 10000);
  const window = replay?.epoch;
  return (
    <>
      <p>Each item is something a careful reader would find. It is cheaper for everyone if it is written down first.</p>

      <H2 id="one-validator">One operator</H2>
      <p>
        The operator runs the validator and the miners on NetUID {season.netuid}. The design does not need the operator to: a validator is a pure function
        of public data, and a second one needs only the chain. A second validator has been run from a clean checkout, with its own data directory and no
        wallet: it read the chain again and reproduced the operator’s bundle file for file. The site publishes that comparison at{" "}
        <code>/data/live/crosscheck.json</code>.
      </p>
      <Note warn>
        Until a second validator runs on another host under a different operator, “anyone can recompute it” is proven by{" "}
        <In to="/docs/verify">recomputation from the published files</In> and by a second process on this host — not yet by an independent operator.
      </Note>

      <H2 id="history">27 days (60-day extension)</H2>
      <p>
        The track record is short.{" "}
        {backtest
          ? `The site replay uses ${backtest.sections} sections, six hours apart: one continuous stretch of about 27 days.`
          : "The site replay covers one continuous stretch of about 27 days."}{" "}
        {replay ? `After the history needed for the volatility scale, that leaves ${replay.status.rounds} rounds` : "That leaves a few dozen rounds"}
        {window ? ` and a latest scoring window of ${thousands(window.questions)} questions in ${window.batches} batches` : ""}. A 60-day extension dataset
        in the repository (240 sections, 232 rounds, 89,960 resolved questions) keeps the same ranking and removes 8.5% of the reference loss. Even so, both
        datasets come from one market season; nothing here proves how the oracle does in a different regime.
      </p>
      <p>
        The coefficients are fitted in-sample, in one pass, with no cross-fitting. Each ranked miner can pick up about one degree of freedom of chance fit:
        negligible at 20,000 questions, not at 500.
      </p>

      <H2 id="testnet">Testnet</H2>
      <p>
        Scores and weights are on testnet. Questions and outcomes are read from mainnet, and no mainnet emission is paid for them.{" "}
        {state === "no-epoch" || state === "no-round"
          ? "The live season has no scored epoch yet, so every number about skill and pay on this site comes from the replay or the attack lab."
          : state === "warming" || state === "burning"
            ? "The live season has scored epochs and has paid no miner yet, so the numbers about pay on this site come from the replay."
            : ""}
      </p>
      <Table
        wrap
        head={["Claim", "Where it has been shown"]}
        rows={[
          ["Sheets seal, unlock and are admitted by rule", `Live, on testnet NetUID ${season.netuid}`],
          ["Questions and outcomes come from mainnet state", "Live and replay"],
          ["The scoring pays for added information", state === "paying" ? "Live (testnet), replay and the attack lab" : "Replay and the attack lab"],
          ["Weights are set on chain from an epoch", live?.weights_on_chain ? `Live, at block ${thousands(live.weights_on_chain.block)}` : "Not yet in the live season"],
          ["A miner is paid on a live network", state === "paying" ? "Live, on testnet" : "Not yet"],
        ]}
      />
      <p>
        A new season pays nobody at first: the gate needs {scoring.min_batches} resolved batches, which is about {daysText(batchDays(season))} of rounds.
        {firstPaid && replay ? ` In the replay the first weight was paid at the epoch of ${dateTime(firstPaid.batch)}, with ${firstPaid.batches} batches in the window.` : ""}
      </p>

      <H2 id="spot-price">Spot price</H2>
      <p>
        The spot price is barely predictable from public history.
        {spot && skillOf(spot) !== null ? ` In the replay the oracle removes ${percent(skillOf(spot) ?? 0)} of the reference’s error on it` : ""}
        {spot && moving && skillOf(moving) !== null ? `, against ${percent(skillOf(moving) ?? 0)} on the moving price` : ""}. We publish the row instead of dropping
        the family. <In to="/docs/track-record#by-metric">By metric →</In>
      </p>
      <p>
        The reverse is also a limit. The reference is weak on purpose, and a base rate is easy to beat on the moving price, where knowing that it is an EMA
        is enough. The intended remedy is a ratchet, where each season the best published miner model becomes the next reference.
        That is a plan, not a feature.
      </p>

      <H2 id="operator">Mostly operator-run fleet</H2>
      <p>
        {live && externalLike.length > 0
          ? "Most hotkeys on the testnet subnet today are run by the operator: the validator, the reference miners, the adversaries that attack them, and clean-checkout rehearsals, alongside independent third-party Windows/WSL tester nodes (UID 13 ext-generalist and UID 14 ext-regime) that registered on NetUID 674, synced via the public bundle mirror, sealed forecasts, and verified byte-exact recomputation cross-OS. "
          : "Every hotkey on the testnet subnet today is the operator’s: the validator, the reference miners and the adversaries that attack them. "}
        {live
          ? `The live read model lists ${live.miners.length} registered hotkeys (${fleet.filter(isAdversary).length} declared adversaries${undeclared.length ? `, ${undeclared.length} without a declared role` : ""}).`
          : "Each of its hotkeys is declared with a role in the read model."}
        {live && externalLike.length === 0 ? " No outside miner has taken part yet." : " Broad open-market miner competition is still ahead."}
      </p>
      {live ? (
        <Table
          head={["Hotkey", "Declared role", "Sheets admitted", "Rejected"]}
          numeric={[2, 3]}
          rows={live.miners.map((miner) => [
            <span key="h" data-tip={tip(miner.hotkey)}>
              {minerName(miner)}
            </span>,
            miner.role ?? <Tag kind="acc">not declared</Tag>,
            String(miner.admitted),
            String(miner.rejected),
          ])}
        />
      ) : (
        <Pending what="The live fleet" lines={6} />
      )}

      <H2 id="outages">Mainnet halt resilience (2026-12-30)</H2>
      <p>
        Because TaoTell anchors questions and outcomes directly to Bittensor Finney blocks, an upstream mainnet halt pauses new round creation until
        Finney resumes producing blocks. On <strong>2026-12-30 06:22 UTC</strong>, Bittensor mainnet halted at block <code>9,833,943</code> across
        rounds 42–44. When Finney resumed on 2026-12-31, validators deterministically caught up missing anchors, closed the three halted rounds cleanly
        with zero admitted sheets and zero data corruption, settled rounds 38–41 intact, and resumed normal sealing and weight-setting at round 45 with
        no manual intervention.
      </p>

      <H2 id="mechanism-trade-offs">Mechanism trade-offs</H2>
      <Table
        wrap
        head={["Trade-off", "What it means"]}
        rows={[
          ["Winner-take-most", "Shared information is credited to whoever ranks first. A specialist whose knowledge a generalist also has is paid only for the difference, which can be nothing."],
          [
            "Incumbents are sticky",
            <>
              A newcomer overtakes only with a {pct(scoring.rank_min_gain_bp)} skill-rate margin over the batches since it registered, and a significant
              paired difference. One that is better by less is paid only for what it adds.
              {reimplement ? ` Five noisy re-implementations of an incumbent’s model still collect ${percent(reimplement.attacker_share)} of emission in the lab.` : ""}
            </>,
          ],
          [
            "Under-reporting is punished, over-reporting only by the gate",
            <>
              A miner that reports half its true deviation loses skill and rank
              {half && typeof half.gain === "number" ? ` (${half.gain.toFixed(2)}× in the lab)` : ""}. One that reports double fails the gate. In between,
              the coefficient absorbs the scale.
            </>,
          ],
          ["No stake at risk", "A miner cannot lose anything but its registration fee. The gate keeps noise out; it does not punish it."],
          ["On-chain metrics only", "Every question resolves from Subtensor storage. That is what makes resolution trustless, and it is the limit of what can be asked."],
        ]}
      />

      <H2 id="dependencies">Dependencies</H2>
      <Table
        head={["Depends on", "If it fails"]}
        rows={[
          ["drand quicknet", "If the beacon stalls, sheets do not open."],
          ["The commitments pallet", "If the subnet owner enables commitment burn, the hotkey-signed call that seals a sheet is no longer available as it is today."],
          ["An archive node", `The public mainnet endpoint keeps about three hours of state. A validator that was down reads older anchors from the archive (${ARCHIVE}), which rate-limits bursts.`],
          ["A commitment’s size", `About 500 plaintext bytes on testnet, which bounds a round at ${SHEET.max_questions} questions.`],
        ]}
      />
      <p>
        The longer version of this page is section 6 of the <a className="in" href={`${REPO}/blob/main/docs/oracle.md#6-what-is-not-solved`} target="_blank" rel="noreferrer">mechanism paper</a>.
      </p>
    </>
  );
}

export const PROTOCOL: Page[] = [
  {
    id: "rounds",
    group: "Protocol",
    title: "Rounds and questions",
    lede: (ctx) => {
      const questions = (ctx.live ?? ctx.summary).rounds.at(-1)?.questions ?? 400;
      return `How ${questions} questions are built from one block, and why none of them is a giveaway.`;
    },
    data: true,
    file: FILE,
    body: (ctx) => <Rounds ctx={ctx} />,
  },
  {
    id: "sealed-sheets",
    group: "Protocol",
    title: "Sealed sheets",
    lede: (ctx) => {
      const questions = (ctx.live ?? ctx.summary).rounds.at(-1)?.questions ?? 400;
      return `${SHEET.header_bytes + questions} bytes, one transaction, unreadable until the beacon.`;
    },
    data: true,
    file: FILE,
    body: (ctx) => <SealedSheets ctx={ctx} />,
  },
  {
    id: "resolution",
    group: "Protocol",
    title: "Resolution",
    lede: "An outcome is a storage read at a named block.",
    data: true,
    file: FILE,
    body: (ctx) => <Resolution ctx={ctx} />,
  },
  {
    id: "scoring",
    group: "Protocol",
    title: "Scoring",
    lede: "Miners are ranked by proven skill, and each is paid for the error it removes from what the miners above it left.",
    data: true,
    file: FILE,
    body: (ctx) => <Scoring ctx={ctx} />,
  },
  {
    id: "attacks",
    group: "Protocol",
    title: "Attacks",
    lede: (ctx) => {
      const count = ctx.evidence.data?.lab.rows.length;
      return `${count ? Word(count) : "The"} attacks, their bounds, and the result on every commit.`;
    },
    data: true,
    file: FILE,
    body: (ctx) => <Attacks ctx={ctx} />,
  },
  {
    id: "track-record",
    group: "Protocol",
    title: "Track record",
    lede: "27 days of mainnet state through the deployed engine (plus a 60-day extension in the repository).",
    data: true,
    file: FILE,
    body: (ctx) => <TrackRecord ctx={ctx} />,
  },
  {
    id: "limits",
    group: "Protocol",
    title: "Limits",
    lede: "What is not solved, stated before a judge has to find it.",
    data: true,
    file: FILE,
    body: (ctx) => <Limits ctx={ctx} />,
  },
];
