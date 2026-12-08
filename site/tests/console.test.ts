/**
 * The signing console refuses what it should refuse.
 *
 * These are the pure decisions behind /mine — window phase, hotkey network,
 * probability parsing — so the "wrong network" and "window closed" states are
 * tested rather than described. No DOM, no extension: the page calls the same
 * functions.
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";

import {
  connectErrorMessage,
  networkVerdict,
  toConsoleQuestion,
  windowState,
  type ConsoleNetwork,
  type ConsoleQuestion,
} from "../lib/mine.ts";
import { bpToPercent, forecastProblem, percentToBp, utcSeconds } from "../lib/receipt.ts";
import type { QuestionRow } from "../lib/types.ts";

const MAINNET = "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03";
const TESTNET = "0x8f9cf856bf558a14440e75569c9e58594757048d7b3a84b5d25f6bd978263105";

const scoring: ConsoleNetwork = {
  role: "scoring",
  chainId: "test",
  label: "Bittensor testnet",
  genesisHash: TESTNET,
  rpc: "wss://test.finney.opentensor.ai:443",
  netuid: 674,
  note: "Scores forecasts.",
};

const dataChain: ConsoleNetwork = {
  role: "data",
  chainId: "mainnet",
  label: "Bittensor mainnet (finney)",
  genesisHash: MAINNET,
  rpc: "wss://entrypoint-finney.opentensor.ai:443",
  netuid: null,
  note: "Question data.",
};

function question(overrides: Partial<ConsoleQuestion> = {}): ConsoleQuestion {
  return {
    id: "sn64-uids-250-20261205",
    title: "Will netuid 64 still have at least 250 registered UIDs?",
    signable: true,
    note: "",
    chainId: "mainnet",
    chainLabel: dataChain.label,
    sourceLabel: "SubtensorModule.SubnetworkN · netuid 64",
    genesisHash: MAINNET,
    explorer: null,
    opensAt: "2026-12-05T21:00:00Z",
    closesAt: "2026-12-05T22:40:00Z",
    revealEndsAt: "2026-12-05T22:44:00Z",
    statusLabel: "Open",
    ...overrides,
  };
}

function row(overrides: Partial<QuestionRow> = {}): QuestionRow {
  return {
    id: "btcusdt-close-45000-20261225",
    title: "Will BTC/USDT close at or above 45,000.00 on the Gate.io daily candle?",
    category: "price",
    category_label: "Price",
    category_slug: "price",
    series: "tournament",
    closes_at: "2026-12-23T12:00:00Z",
    closes_at_short: "2026-12-23T12:00Z",
    opens_at: "2026-12-17T00:00:00Z",
    status: "scheduled",
    status_label: "Scheduled",
    raw_status: "draft",
    consensus: null,
    consensus_pct: "--",
    participants: 0,
    forecasts_total: 0,
    has_resolution: false,
    network: {
      kind: "exchange",
      chain_id: "mainnet",
      label: "gateio BTC_USDT 1d candle",
      genesis_hash: MAINNET,
      explorer: "https://www.tao.app/block/0",
      rpc: "wss://entrypoint-finney.opentensor.ai:443",
      source: "exchange candle close",
      signable: true,
    },
    ...overrides,
  };
}

const chains = { scoring, data: dataChain };

test("a price question shows the venue as the value source, not as the domain", () => {
  const mapped = toConsoleQuestion(row(), "2026-12-23T18:00:00Z", chains);
  assert.equal(mapped.signable, true);
  assert.equal(mapped.chainId, "mainnet");
  assert.equal(mapped.chainLabel, dataChain.label, "the domain label is the network, not the venue");
  assert.match(mapped.sourceLabel, /gateio BTC_USDT 1d candle/);
  assert.match(mapped.sourceLabel, /exchange candle close/);
  assert.equal(windowState(mapped, "2026-12-17T12:00:00Z").phase, "commit");
});

test("a question the protocol refuses stays unsignable with the protocol's reason", () => {
  const mapped = toConsoleQuestion(
    row({
      network: {
        kind: "exchange",
        chain_id: null,
        label: "gateio BTC_USDT 1d candle",
        genesis_hash: null,
        explorer: null,
        rpc: null,
        source: "exchange candle close",
        signable: false,
        signable_note:
          "question has no chain_id; refusing to sign (exchange source). Contract v2 signs a chain_id in every record, so there is nothing to sign here.",
      },
    }),
    "2026-12-23T18:00:00Z",
    chains,
  );
  assert.equal(mapped.signable, false);
  assert.equal(mapped.chainId, null);
  assert.match(mapped.note, /no chain_id/);
  assert.equal(windowState(mapped, "2026-12-17T12:00:00Z").phase, "unsignable");
  const verdict = networkVerdict({ address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY" }, mapped, scoring, dataChain);
  assert.equal(verdict.ok, false);
});

test("a chain question labels the storage item as its value source", () => {
  const mapped = toConsoleQuestion(
    row({
      id: "sn64-uids-250-20261224",
      network: {
        kind: "chain",
        chain_id: "mainnet",
        label: "Bittensor mainnet (finney)",
        genesis_hash: MAINNET,
        explorer: "https://www.tao.app/block/0",
        rpc: "wss://entrypoint-finney.opentensor.ai:443",
        source: "SubtensorModule.SubnetworkN · netuid 64",
        signable: true,
      },
    }),
    "2026-12-23T18:00:00Z",
    chains,
  );
  assert.equal(mapped.chainLabel, dataChain.label);
  assert.equal(mapped.sourceLabel, "SubtensorModule.SubnetworkN · netuid 64");
});

test("window phases follow opens_at, closes_at and reveal_ends_at", () => {
  assert.equal(windowState(question(), null).phase, "unknown");
  assert.equal(windowState(question(), "2026-12-05T20:59:59Z").phase, "waiting");
  const open = windowState(question(), "2026-12-05T22:10:00Z");
  assert.equal(open.phase, "commit");
  assert.equal(open.canCommit, true);
  assert.equal(open.canReveal, false);
  const revealed = windowState(question(), "2026-12-05T22:40:00Z");
  assert.equal(revealed.phase, "reveal");
  assert.equal(revealed.canReveal, true);
  assert.equal(windowState(question(), "2026-12-05T22:44:00Z").phase, "closed");
  const closed = windowState(question(), "2026-12-07T00:00:00Z");
  assert.equal(closed.canCommit, false);
  assert.match(closed.detail, /cooldown/);
});

test("a question without a chain_id cannot be signed", () => {
  const state = windowState(
    question({ signable: false, chainId: null, note: "No chain_id on this question." }),
    "2026-12-05T22:10:00Z",
  );
  assert.equal(state.phase, "unsignable");
  assert.equal(state.canCommit, false);
  const verdict = networkVerdict(
    { address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY" },
    question({ signable: false, chainId: null, note: "No chain_id on this question." }),
    scoring,
    dataChain,
  );
  assert.equal(verdict.ok, false);
  assert.match(verdict.detail, /nothing to sign/);
});

test("a hotkey on the scoring testnet is refused for a mainnet question", () => {
  const verdict = networkVerdict(
    { address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY", genesisHash: TESTNET },
    question(),
    scoring,
    dataChain,
  );
  assert.equal(verdict.ok, false);
  assert.equal(verdict.tone, "danger");
  assert.match(verdict.headline, /Bittensor testnet/);
  assert.match(verdict.detail, new RegExp(TESTNET));
  assert.match(verdict.detail, new RegExp(MAINNET));
  assert.match(verdict.detail, /674/);
  assert.match(verdict.detail, /mainnet/);
});

test("a hotkey bound to the question network may sign", () => {
  const verdict = networkVerdict(
    { address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY", genesisHash: MAINNET },
    question(),
    scoring,
    dataChain,
  );
  assert.equal(verdict.ok, true);
  assert.equal(verdict.tone, "ok");
  assert.match(verdict.headline, /mainnet/);
});

test("an unpinned account is allowed with a warning, never silently", () => {
  const verdict = networkVerdict(
    { address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY", genesisHash: null },
    question(),
    scoring,
    dataChain,
  );
  assert.equal(verdict.ok, true);
  assert.equal(verdict.tone, "warn");
  assert.match(verdict.detail, new RegExp(MAINNET));
});

test("probability parsing is exact and refuses anything else", () => {
  assert.equal(percentToBp("72"), 7200);
  assert.equal(percentToBp("72.25"), 7225);
  assert.equal(percentToBp(" 0.5 "), 50);
  assert.equal(percentToBp("100"), 10000);
  assert.equal(percentToBp("0"), 0);
  assert.equal(percentToBp("100.01"), null);
  assert.equal(percentToBp("72.256"), null);
  assert.equal(percentToBp("-1"), null);
  assert.equal(percentToBp("1e2"), null);
  assert.equal(percentToBp(""), null);
  assert.equal(bpToPercent(7225), "72.25");
  assert.equal(bpToPercent(0), "0.00");
  assert.equal(bpToPercent(10000), "100.00");
});

test("the forecast problem list mirrors the CLI's checks", () => {
  assert.equal(forecastProblem({ probabilityBp: 7200, reason: "steady" }), null);
  assert.match(forecastProblem({ probabilityBp: null, reason: "steady" }) ?? "", /percentage/);
  assert.match(forecastProblem({ probabilityBp: 7200, reason: "   " }) ?? "", /reason/);
  assert.match(forecastProblem({ probabilityBp: 7200, reason: "x".repeat(501) }) ?? "", /500/);
  assert.match(
    forecastProblem({ probabilityBp: 7200, reason: "steady", nonce: "abc" }) ?? "",
    /nonce/,
  );
});

test("signed timestamps are second-precision RFC3339 UTC", () => {
  assert.equal(utcSeconds(new Date("2026-12-05T22:10:00.987Z")), "2026-12-05T22:10:00Z");
  assert.match(utcSeconds(new Date()), /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
});

/** The signing surface must not keep key material, a receipt or a submission
 * anywhere but the file the miner saves. This is a source guard, so it fails in
 * review rather than after a deploy. */
test("the signing surface touches no browser storage and sends nothing", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const files = [
    "components/mine-console.tsx",
    "lib/canonical.ts",
    "lib/receipt.ts",
    "lib/mine.ts",
  ];
  const banned = ["localStorage", "sessionStorage", "document.cookie", "indexedDB"];
  for (const file of files) {
    const source = fs.readFileSync(path.join(root, file), "utf8");
    for (const needle of banned) {
      assert.ok(
        !source.includes(needle),
        `${file} references ${needle}; the console may not store anything client-side`,
      );
    }
  }
  const consoleSource = fs.readFileSync(path.join(root, "components/mine-console.tsx"), "utf8");
  assert.ok(!/\bfetch\(/.test(consoleSource), "the console must not call the network");
  assert.ok(
    !/type:\s*["']bytes["']/.test(consoleSource),
    "signRaw must use type: payload, not the legacy wrapped bytes mode",
  );
});

test("a question without a genesis hash is refused, never called a match", () => {
  const verdict = networkVerdict(
    { address: "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY", genesisHash: MAINNET },
    question({ genesisHash: null }),
    scoring,
    dataChain,
  );
  assert.equal(verdict.ok, false);
  assert.match(verdict.headline, /genesis hash is unknown/i);
  assert.match(verdict.detail, /cannot tell which network/);
  assert.ok(!/equals/.test(verdict.detail), "no equality claim without an expected hash");
});

test("a locked extension is told to unlock, a denial to approve", () => {
  const locked = connectErrorMessage("Cannot sign: the extension is locked");
  assert.match(locked, /unlock/i);
  assert.ok(!/click Connect to allow/i.test(locked));

  const denied = connectErrorMessage("The user rejected the request.");
  assert.match(denied, /refused the connection/i);
  assert.match(denied, /click Connect to allow/i);

  const unknown = connectErrorMessage("ECONNREFUSED");
  assert.match(unknown, /Unlock it if/);
  assert.match(unknown, /ECONNREFUSED/);
});
