"use client";

/** The signing surface. Everything happens in this tab: the page builds the
 * canonical record, shows it, asks the Polkadot.js extension for an sr25519
 * signature with the hotkey, and hands the miner a receipt file.
 *
 * There is no fetch, no form post and no storage. The receipt is the only
 * output, and `taotell miner submit --file … --store …` is the only way it
 * enters a record store.
 */

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { humanTime, shortHash } from "@/lib/format";
import {
  connectErrorMessage,
  signingAttempt,
  signingKey,
  signingTimeProblem,
  type ConsoleNetwork,
  type ConsoleQuestion,
  type InjectedAccount,
  type InjectedExtension,
  type InjectedWeb3,
  type SigningAttempt,
  networkVerdict,
  polkadotExtension,
  windowState,
} from "@/lib/mine";
import {
  RECEIPT_KIND,
  attachSignature,
  bpToPercent,
  buildReceipt,
  forecastProblem,
  newNonce,
  newSubmissionId,
  payloadOf,
  percentToBp,
  receiptFileName,
  receiptText,
  submitCommand,
  utcSeconds,
  type Receipt,
  type ReceiptNetwork,
  type SignedRecord,
} from "@/lib/receipt";

type Preview = SigningAttempt;

type Export = {
  record: SignedRecord;
  receipt: Receipt;
  fileName: string;
  text: string;
  /** The exact canonical bytes handed to signRaw, and their digest. */
  canonical: string;
  sha: string;
  bytes: number;
};

const EXTENSION_APP = "TaoTell miner console";
const PROBABILITY_DEFAULT = "72.00";

function downloadText(fileName: string, text: string): void {
  const blob = new Blob([text], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function prettyRecord(record: object): string {
  return JSON.stringify(record, null, 2);
}

export function MineConsole({
  questions,
  scoring,
  dataChain,
}: {
  questions: ConsoleQuestion[];
  scoring: ConsoleNetwork;
  dataChain: ConsoleNetwork;
}) {
  const firstSignable = questions.find((question) => question.signable) ?? questions[0];
  const [questionId, setQuestionId] = useState(firstSignable?.id ?? "");
  const [mode, setMode] = useState<"commit" | "reveal">("commit");
  const [probability, setProbability] = useState(PROBABILITY_DEFAULT);
  const [reason, setReason] = useState("");
  const [submissionId, setSubmissionId] = useState("");
  const [nonce, setNonce] = useState("");
  const [commitNonce, setCommitNonce] = useState<string | null>(null);
  const [commitSubmissionId, setCommitSubmissionId] = useState<string | null>(null);
  const [loadedCommit, setLoadedCommit] = useState<{ name: string; commit: string } | null>(null);
  const [now, setNow] = useState<string | null>(null);
  // P0-1: the record timestamp is frozen per input set, never re-read at click
  // time. `now` below only drives the window display and the arrival gate.
  const [frozenAt, setFrozenAt] = useState<{ key: string; createdAt: string } | null>(null);

  const [extension, setExtension] = useState<InjectedExtension | null>(null);
  const [extensionLabel, setExtensionLabel] = useState<string | null>(null);
  const [accounts, setAccounts] = useState<InjectedAccount[] | null>(null);
  const [address, setAddress] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);

  const [signing, setSigning] = useState(false);
  const [signError, setSignError] = useState<string | null>(null);
  const [exported, setExported] = useState<Export | null>(null);

  // The clock and the one-time random handles are client-only: rendering them
  // on the server would hydrate a different value and a preview the miner
  // never signed.
  useEffect(() => {
    setCommitNonce(newNonce());
    setCommitSubmissionId(newSubmissionId());
    setNow(utcSeconds(new Date()));
    const timer = setInterval(() => setNow(utcSeconds(new Date())), 1000);
    return () => clearInterval(timer);
  }, []);

  const question = useMemo(
    () => questions.find((item) => item.id === questionId) ?? firstSignable,
    [questions, questionId, firstSignable],
  );
  const account = useMemo(
    () => (accounts ?? []).find((item) => item.address === address) ?? null,
    [accounts, address],
  );
  // Named `signWindow`, not `window`: a local `window` would shadow the global
  // one and the extension lookup below would read this state object instead.
  const signWindow = useMemo(() => windowState(question, now), [question, now]);
  const verdict = useMemo(
    () => (account ? networkVerdict(account, question, scoring, dataChain) : null),
    [account, question, scoring, dataChain],
  );
  const probabilityBp = percentToBp(probability);
  const keyTypeOk = !account?.type || account.type === "sr25519";
  const submissionIdOk = mode === "commit" ? commitSubmissionId !== null : /^[0-9a-f]{32}$/.test(submissionId.trim());
  const nonceValue = mode === "commit" ? commitNonce : nonce.trim();
  const forecastError = forecastProblem({
    probabilityBp,
    reason,
    nonce: mode === "reveal" ? nonceValue ?? undefined : undefined,
  });

  const attemptInput = useMemo(
    () => ({
      mode,
      questionId: question?.id ?? "",
      chainId: question?.chainId ?? "",
      hotkey: account?.address ?? "",
      probabilityBp: probabilityBp ?? -1,
      reason,
      commitNonce: commitNonce ?? "",
      commitSubmissionId: commitSubmissionId ?? "",
      revealSubmissionId: submissionId.trim(),
      revealNonce: nonce.trim(),
    }),
    [
      mode,
      question?.id,
      question?.chainId,
      account?.address,
      probabilityBp,
      reason,
      commitNonce,
      commitSubmissionId,
      submissionId,
      nonce,
    ],
  );
  const attemptKey = useMemo(() => signingKey(attemptInput), [attemptInput]);

  // Freeze the record timestamp when the inputs change, and re-freeze after any
  // edit: a stale timestamp would make the preview and the signature disagree.
  useEffect(() => {
    if (frozenAt?.key !== attemptKey) {
      setFrozenAt({ key: attemptKey, createdAt: utcSeconds(new Date()) });
    }
  }, [attemptKey, frozenAt]);

  const createdAt = frozenAt?.key === attemptKey ? frozenAt.createdAt : null;

  const preview = useMemo<Preview | { error: string } | null>(() => {
    if (!question || !account || !createdAt) return null;
    if (!question.signable || !question.chainId) return null;
    if (probabilityBp === null || forecastError) return null;
    if (mode === "reveal" && !nonceValue) return null;
    if (!submissionIdOk) return null;
    return signingAttempt({ ...attemptInput, createdAt });
  }, [
    question,
    account,
    createdAt,
    probabilityBp,
    forecastError,
    mode,
    nonceValue,
    submissionIdOk,
    attemptInput,
  ]);

  const blockers = useMemo(() => {
    const list: string[] = [];
    if (!extension) list.push("Connect the Polkadot.js extension so a hotkey can sign.");
    else if (accounts && accounts.length === 0) {
      list.push("The extension holds no account, so there is nothing to sign with.");
    }
    if (accounts && accounts.length > 0 && !account) list.push("Choose a signing account.");
    if (account && !keyTypeOk) {
      list.push(
        `This account is ${account.type}, and TaoTell records are sr25519: pick an sr25519 account.`,
      );
    }
    if (question && !question.signable) list.push("This question has no chain_id, so it cannot be signed.");
    if (verdict && !verdict.ok) list.push(verdict.headline);
    if (question?.signable) {
      if (mode === "commit" && signWindow.phase !== "commit") list.push(signWindow.headline);
      if (mode === "reveal" && signWindow.phase !== "reveal") list.push(signWindow.headline);
    }
    if (forecastError) list.push(forecastError);
    if (mode === "reveal" && !submissionIdOk) {
      list.push("Paste the submission id from the commit receipt: 32 lowercase hex characters.");
    }
    if (preview && "error" in preview) list.push(preview.error);
    if (!preview) list.push("The payload preview is not ready yet.");
    return list;
  }, [
    extension,
    accounts,
    account,
    keyTypeOk,
    question,
    verdict,
    mode,
    signWindow,
    forecastError,
    submissionIdOk,
    preview,
  ]);

  const canSign = blockers.length === 0 && !signing;

  const connect = useCallback(async () => {
    setConnecting(true);
    setConnectError(null);
    try {
      const injected = (window as unknown as { injectedWeb3?: InjectedWeb3 }).injectedWeb3;
      const entry = polkadotExtension(injected);
      if (!entry) {
        setConnectError(
          "No Polkadot.js extension is installed in this browser. Install it, add or import a " +
            "hotkey, then reload this page. The CLI path works without any extension: " +
            "`taotell miner commit --wallet-name <name> --hotkey <name>`.",
        );
        return;
      }
      const enabled = await entry.enable(EXTENSION_APP);
      const list = await enabled.accounts.get();
      setExtension(enabled);
      setExtensionLabel(`Polkadot.js${entry.version ? ` ${entry.version}` : ""}`);
      setAccounts(list);
      setAddress(list[0]?.address ?? "");
      if (list.length === 0) {
        setConnectError(
          "The extension is installed but holds no account. Add or import an account in the " +
            "extension, then connect again — the button below stays available.",
        );
      }
    } catch (error) {
      setConnectError(connectErrorMessage(error instanceof Error ? error.message : String(error)));
    } finally {
      setConnecting(false);
    }
  }, []);

  const loadCommitReceipt = useCallback(async (file: File) => {
    setSignError(null);
    try {
      const parsed = JSON.parse(await file.text()) as Partial<Receipt>;
      if (parsed.kind !== RECEIPT_KIND || !parsed.record || parsed.record.type !== "commit") {
        throw new Error("this is not a commit receipt written by /mine");
      }
      const received = parsed.record;
      const known = questions.some((item) => item.id === received.question_id);
      if (!known) {
        throw new Error(`question ${received.question_id} is not on this site`);
      }
      setMode("reveal");
      setQuestionId(received.question_id);
      setSubmissionId(received.submission_id);
      setNonce(parsed.preimage?.nonce ?? "");
      if (parsed.preimage) {
        setProbability(bpToPercent(parsed.preimage.probability_bp));
        setReason(parsed.preimage.reason);
      }
      setLoadedCommit({ name: file.name, commit: received.commit });
    } catch (error) {
      setLoadedCommit(null);
      setSignError(
        `That file could not be read as a commit receipt: ${
          error instanceof Error ? error.message : String(error)
        }`,
      );
    }
  }, []);

  const sign = useCallback(async () => {
    if (!extension || !account || !question || !preview || "error" in preview) return;
    setSigning(true);
    setSignError(null);
    try {
      // The preview is the payload: no rebuild, so the bytes, record id and
      // payload sha256 on screen are the ones the extension signs. Both clocks
      // are checked first — the arrival clock and the frozen record stamp — so
      // a preview that was open a second before closes_at cannot be signed a
      // second after it.
      const unsigned = preview.unsigned;
      const problem = signingTimeProblem(question, preview.kind, utcSeconds(new Date()), unsigned.created_at);
      if (problem) {
        setExported(null);
        setSignError(problem);
        return;
      }
      const bytes = payloadOf(unsigned);
      const signed = await extension.signer.signRaw({
        address: account.address,
        data: `0x${[...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("")}`,
        // "payload" signs the bytes as given. "bytes" is the extension's legacy
        // message mode, which can wrap the input before signing; the CLI
        // verifies the bare canonical JSON, so the wrapper must not appear.
        type: "payload",
      });
      const signatureHex = signed.signature?.toLowerCase() ?? "";
      if (!/^0x[0-9a-f]{128}$/.test(signatureHex)) {
        throw new Error(
          "the extension returned something that is not a 64-byte sr25519 signature; " +
            "the receipt was not written",
        );
      }
      const record: SignedRecord =
        unsigned.type === "commit"
          ? attachSignature(unsigned, { signerHotkey: account.address, signatureHex })
          : attachSignature(unsigned, { signerHotkey: account.address, signatureHex });
      const network: ReceiptNetwork = {
        question_chain_id: question.chainId as string,
        question_genesis_hash: question.genesisHash,
        question_label: question.chainLabel,
        scoring_chain_id: scoring.chainId,
        scoring_netuid: scoring.netuid,
        scoring_genesis_hash: scoring.genesisHash,
      };
      const receipt = buildReceipt({
        record,
        network,
        preimage: preview.kind === "commit" ? preview.preimage : undefined,
      });
      const fileName = receiptFileName(record);
      const text = receiptText(receipt);
      downloadText(fileName, text);
      setExported({
        record,
        receipt,
        fileName,
        text,
        canonical: preview.canonical,
        sha: preview.sha,
        bytes: preview.bytes,
      });
    } catch (error) {
      setExported(null);
      setSignError(
        `Signing stopped: ${error instanceof Error ? error.message : String(error)}. Nothing was sent anywhere.`,
      );
    } finally {
      setSigning(false);
    }
  }, [extension, account, question, preview, scoring]);

  const signButtonLabel = signing
    ? "Waiting for the extension…"
    : exported
      ? "Receipt exported"
      : "Sign and download the receipt";

  return (
    <div className="sign" data-signing-console data-phase={signWindow.phase}>
      {/* 1 — extension ---------------------------------------------------- */}
      <section className="sign__step" aria-labelledby="sign-connect">
        <div className="sign__step-head">
          <h2 id="sign-connect">1 · Connect the extension</h2>
          <span className="small muted">
            {accounts === null
              ? "not connected"
              : `${accounts.length} account(s) · signing account only`}
          </span>
        </div>
        <p>
          This page needs the <strong>Polkadot.js extension</strong>: it asks the extension for the
          accounts it already holds, and nothing else. Without the extension there is no signer
          here — use the CLI, which signs the same records from a wallet on disk. The page never
          asks for a seed, a mnemonic or a private key, and no key material is stored by this site:
          the extension signs, the browser forgets.
        </p>
        {accounts === null || accounts.length === 0 ? (
          <div className="cluster">
            <button
              type="button"
              className="button button--primary"
              onClick={connect}
              disabled={connecting}
            >
              {connecting ? "Waiting for the extension…" : "Connect Polkadot.js extension"}
            </button>
            <a
              className="button"
              href="https://polkadot.js.org/extension/"
              rel="noreferrer noopener"
              target="_blank"
            >
              Install the extension
            </a>
          </div>
        ) : (
          <div className="sign__grid">
            <div className="field">
              <label htmlFor="sign-account">Signing account (use your hotkey)</label>
              <select
                id="sign-account"
                value={address}
                onChange={(event) => setAddress(event.target.value)}
              >
                {accounts.map((item) => (
                  <option key={item.address} value={item.address}>
                    {item.name ? `${item.name} · ` : ""}
                    {shortHash(item.address, 8, 6)}
                    {item.type ? ` · ${item.type}` : ""}
                  </option>
                ))}
              </select>
              <span className="field__hint">
                {extensionLabel ? `${extensionLabel} · ` : ""}
                <span className="mono">{account?.address ?? "no account selected"}</span>
                <br />
                TaoTell records whichever address signs. It cannot tell a hotkey from a coldkey and
                does not check UID registration or stake, so pick the hotkey you registered for
                NetUID {scoring.netuid ?? "674"}.
              </span>
            </div>
            <div className="field">
              <span className="field__label">Network this page checks</span>
              <p className="field__hint">
                The signed payload uses the question&apos;s chain, not the scoring subnet. A hotkey
                pinned to another genesis hash is refused below.
              </p>
            </div>
          </div>
        )}
        {connectError ? (
          <p className="callout callout--warn" role="status">
            {connectError}
          </p>
        ) : null}
      </section>

      {/* 2 — question ----------------------------------------------------- */}
      <section className="sign__step" aria-labelledby="sign-question">
        <div className="sign__step-head">
          <h2 id="sign-question">2 · Pick the question and read the window</h2>
          <span className="small muted">only questions with a chain_id can be signed</span>
        </div>
        <div className="field">
          <label htmlFor="sign-question-id">Question</label>
          <select
            id="sign-question-id"
            value={question?.id ?? ""}
            onChange={(event) => {
              setQuestionId(event.target.value);
              setExported(null);
            }}
          >
            {questions.map((item) => (
              <option key={item.id} value={item.id} disabled={!item.signable}>
                {item.id} — {item.title}
                {item.signable ? "" : " (no chain_id)"}
              </option>
            ))}
          </select>
        </div>
        {question ? (
          <dl className="facts">
            <dt>Question domain</dt>
            <dd>
              {question.chainLabel}
              {question.chainId ? ` · chain_id ${question.chainId}` : " · no chain_id"}
            </dd>
            <dt>Value source</dt>
            <dd>{question.sourceLabel || "—"}</dd>
            <dt>Genesis hash</dt>
            <dd className="mono">{question.genesisHash ?? "—"}</dd>
            <dt>Commit window</dt>
            <dd>
              opens {humanTime(question.opensAt)} · closes {humanTime(question.closesAt)}
            </dd>
            <dt>Reveal window</dt>
            <dd>closes {humanTime(question.revealEndsAt)}</dd>
            <dt>Store status</dt>
            <dd>{question.statusLabel}</dd>
          </dl>
        ) : null}
        <p
          className={`callout callout--${signWindow.phase === "commit" || signWindow.phase === "reveal" ? "info" : "warn"}`}
          role="status"
        >
          <strong>{signWindow.headline}.</strong> {signWindow.detail}
        </p>
        <p className="small muted">
          The scoring subnet is a separate network: {scoring.label}
          {scoring.netuid ? `, NetUID ${scoring.netuid}` : ""}, genesis{" "}
          <span className="mono">{scoring.genesisHash}</span>. It decides weight, not what you
          sign.
        </p>
      </section>

      {/* 3 — compose ------------------------------------------------------ */}
      <section className="sign__step" aria-labelledby="sign-compose">
        <div className="sign__step-head">
          <h2 id="sign-compose">3 · Compose the forecast</h2>
          <span className="small muted">probability, reason and nonce are inside the signature</span>
        </div>
        <div className="cluster" role="group" aria-label="Record type">
          <button
            type="button"
            className={`button${mode === "commit" ? " button--primary" : ""}`}
            aria-pressed={mode === "commit"}
            onClick={() => {
              setMode("commit");
              setExported(null);
            }}
          >
            Commit
          </button>
          <button
            type="button"
            className={`button${mode === "reveal" ? " button--primary" : ""}`}
            aria-pressed={mode === "reveal"}
            onClick={() => {
              setMode("reveal");
              setExported(null);
            }}
          >
            Reveal
          </button>
        </div>
        <div className="sign__grid">
          <div className="field">
            <label htmlFor="sign-probability">Probability of YES (%)</label>
            <input
              id="sign-probability"
              inputMode="decimal"
              value={probability}
              onChange={(event) => {
                setProbability(event.target.value);
                setExported(null);
              }}
              aria-describedby="sign-probability-hint"
            />
            <span className="field__hint" id="sign-probability-hint">
              Up to two decimals; stored as basis points ({probabilityBp === null ? "—" : probabilityBp}
              ).
            </span>
          </div>
          <div className="field">
            <label htmlFor="sign-reason">Reason (one sentence)</label>
            <textarea
              id="sign-reason"
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
                setExported(null);
              }}
              maxLength={500}
              rows={3}
            />
            <span className="field__hint">{reason.length}/500 characters</span>
          </div>
        </div>
        {mode === "commit" ? (
          <div className="sign__grid">
            <div className="field">
              <label htmlFor="sign-nonce">Nonce</label>
              <input id="sign-nonce" readOnly value={commitNonce ?? ""} className="mono" />
              <span className="field__hint">
                32 random bytes, generated in this tab. It goes into the receipt: without it the
                reveal cannot reproduce the commit hash.
              </span>
            </div>
            <div className="field">
              <label htmlFor="sign-submission">Submission id</label>
              <input id="sign-submission" readOnly value={commitSubmissionId ?? ""} className="mono" />
              <div className="cluster">
                <button
                  type="button"
                  className="button"
                  onClick={() => {
                    setCommitNonce(newNonce());
                    setCommitSubmissionId(newSubmissionId());
                    setExported(null);
                  }}
                >
                  New nonce and submission id
                </button>
              </div>
            </div>
          </div>
        ) : (
          <div className="sign__grid">
            <div className="field">
              <label htmlFor="sign-receipt">Load the commit receipt (optional)</label>
              <input
                id="sign-receipt"
                type="file"
                accept="application/json,.json"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) void loadCommitReceipt(file);
                }}
              />
              <span className="field__hint">
                {loadedCommit
                  ? `Loaded ${loadedCommit.name} · commit ${shortHash(loadedCommit.commit, 14, 8)}`
                  : "The file fills in the submission id, nonce, probability and reason below."}
              </span>
            </div>
            <div className="field">
              <label htmlFor="sign-submission-id">Submission id from the commit receipt</label>
              <input
                id="sign-submission-id"
                value={submissionId}
                onChange={(event) => {
                  setSubmissionId(event.target.value);
                  setExported(null);
                }}
                className="mono"
                placeholder="32 lowercase hex characters"
              />
            </div>
            <div className="field">
              <label htmlFor="sign-reveal-nonce">Nonce from the commit receipt</label>
              <input
                id="sign-reveal-nonce"
                value={nonce}
                onChange={(event) => {
                  setNonce(event.target.value);
                  setExported(null);
                }}
                className="mono"
                placeholder="64 lowercase hex characters"
              />
              <span className="field__hint">
                Probability, reason and nonce must be exactly the committed values, or the reveal
                will not match the commit hash.
              </span>
            </div>
          </div>
        )}
      </section>

      {/* 4 — preview ------------------------------------------------------ */}
      <section className="sign__step" aria-labelledby="sign-preview">
        <div className="sign__step-head">
          <h2 id="sign-preview">4 · Read the payload before you sign</h2>
          <span className="small muted">
            {preview && !("error" in preview) ? `${preview.bytes} bytes canonical JSON` : "waiting for inputs"}
          </span>
        </div>
        {preview && "error" in preview ? (
          <p className="callout callout--danger" role="alert">
            The payload cannot be encoded: {preview.error}
          </p>
        ) : preview ? (
          <>
            <div className="code">
              <span className="code__label">Decoded payload</span>
              <pre>
                <code>{prettyRecord(preview.unsigned)}</code>
              </pre>
            </div>
            <dl className="facts">
              <dt>Record id</dt>
              <dd className="mono">{preview.unsigned.id}</dd>
              <dt>Payload sha256</dt>
              <dd className="mono">{preview.sha}</dd>
              {preview.kind === "commit" ? (
                <>
                  <dt>Commit hash</dt>
                  <dd className="mono">{preview.unsigned.commit}</dd>
                </>
              ) : (
                <>
                  <dt>Commit hash this reveals</dt>
                  <dd className="mono">{preview.expectedCommit}</dd>
                  <dt>Receipt says</dt>
                  <dd className="mono">{loadedCommit?.commit ?? "no commit receipt loaded"}</dd>
                </>
              )}
              <dt>Signed with</dt>
              <dd className="mono">{account?.address ?? "—"}</dd>
            </dl>
            {preview.kind === "reveal" && loadedCommit ? (
              <p
                className={`callout callout--${preview.expectedCommit === loadedCommit.commit ? "info" : "danger"}`}
                role="status"
              >
                {preview.expectedCommit === loadedCommit.commit
                  ? "These values reproduce the commit hash on the loaded receipt."
                  : "These values do NOT reproduce the commit hash on the loaded receipt. Fix the probability, reason or nonce before signing."}
              </p>
            ) : null}
            <details className="code">
              <summary className="code__label">Canonical bytes (what sr25519 signs)</summary>
              <pre>
                <code>{preview.canonical}</code>
              </pre>
            </details>
            <p className="small muted">
              Sorted keys, compact separators, NFC strings, integers only, UTF-8 — the encoder the
              CLI verifies, pinned by the shared fixtures in{" "}
              <code className="code--inline">tests/fixtures/canonical</code>.
            </p>
          </>
        ) : (
          <p className="small muted">
            Connect a hotkey and fill in the forecast: the decoded record and its canonical bytes
            appear here, before any signature exists.
          </p>
        )}
      </section>

      {/* 5 — sign --------------------------------------------------------- */}
      <section className="sign__step" aria-labelledby="sign-submit">
        <div className="sign__step-head">
          <h2 id="sign-submit">5 · Sign, download, submit with the CLI</h2>
          <span className="small muted">nothing leaves this tab except the file you save</span>
        </div>
        {verdict ? (
          <p
            className={`callout callout--${verdict.tone === "ok" ? "info" : verdict.tone === "warn" ? "warn" : "danger"}`}
            role="status"
          >
            <strong>{verdict.headline}.</strong> {verdict.detail}
          </p>
        ) : null}
        {blockers.length > 0 ? (
          <div>
            <p className="small muted">Before signing:</p>
            <ul className="link-list">
              {blockers.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : (
          <p className="small">Every check passes: the window is open and the hotkey matches the question&apos;s chain.</p>
        )}
        <div className="cluster">
          <button
            type="button"
            className="button button--primary"
            onClick={() => void sign()}
            disabled={!canSign || exported !== null}
            data-sign-button
          >
            {signButtonLabel}
          </button>
          {exported ? (
            <button
              type="button"
              className="button"
              onClick={() => downloadText(exported.fileName, exported.text)}
            >
              Download the receipt again
            </button>
          ) : null}
        </div>
        {exported ? (
          <p className="small muted">
            The receipt is exported, so the sign button is done. To sign a corrected forecast,
            change a field or mint a new nonce and submission id: a second receipt for the same
            submission id is a different record, and the CLI would refuse it as a duplicate.
          </p>
        ) : null}
        {signError ? (
          <p className="callout callout--danger" role="alert">
            {signError}
          </p>
        ) : null}
        {exported ? (
          <div className="stack" role="status">
            <p className="callout callout--warn">
              <strong>Receipt downloaded as {exported.fileName}.</strong> Keep the file: the commit
              receipt carries <span className="mono">submission_id</span> and{" "}
              <span className="mono">nonce</span>. Lose it and the reveal is impossible — the
              forecast scores nothing and the next-round cooldown applies. Nothing has been sent
              anywhere yet.
            </p>
            <dl className="facts">
              <dt>Type</dt>
              <dd>{exported.record.type}</dd>
              <dt>Record id</dt>
              <dd className="mono" data-signed-record-id={exported.record.id}>
                {exported.record.id}
              </dd>
              <dt>Signed payload sha256</dt>
              <dd className="mono">{exported.sha}</dd>
              <dt>Signed bytes</dt>
              <dd>
                {exported.bytes} UTF-8 bytes — the same record id and payload sha256 shown in the
                preview above, because the preview is what was signed
              </dd>
              <dt>Submission id</dt>
              <dd className="mono">{exported.record.submission_id}</dd>
              {exported.receipt.preimage ? (
                <>
                  <dt>Nonce</dt>
                  <dd className="mono">{exported.receipt.preimage.nonce}</dd>
                  <dt>Commit hash</dt>
                  <dd className="mono">{exported.record.type === "commit" ? exported.record.commit : "—"}</dd>
                </>
              ) : (
                <>
                  <dt>Nonce</dt>
                  <dd className="mono">
                    {"nonce" in exported.record ? exported.record.nonce : "—"}
                  </dd>
                </>
              )}
            </dl>
            <details className="code" data-signed-canonical>
              <summary className="code__label">
                Canonical bytes of the signed {exported.record.type}
              </summary>
              <pre>
                <code>{exported.canonical}</code>
              </pre>
            </details>
            <div className="code">
              <span className="code__label">Submit it in your terminal</span>
              <pre>
                <code>{submitCommand(exported.fileName)}</code>
              </pre>
              <pre>
                <code>{`# then, after closes_at, reveal with the commit receipt:
uv run taotell miner submit --file <reveal-receipt>.json --store <path-to-store>`}</code>
              </pre>
            </div>
            <p className="small muted">
              The CLI verifies the sr25519 signature, the record id, the question&apos;s record
              domain, the timestamp inside the record and the arrival time, then duplicates, before
              it appends anything. It is the window gate as well as the format check: a receipt that
              arrives after the window is refused even if its signed timestamp says otherwise. A
              refused receipt is not a lost forecast: nothing is written.
            </p>
          </div>
        ) : null}
      </section>

      <p className="small muted">
        Committing from the command line instead? The{" "}
        <Link href="/docs/quickstart">quickstart</Link> covers install, wallet, UID registration and
        the same two records without a browser.
      </p>
    </div>
  );
}
