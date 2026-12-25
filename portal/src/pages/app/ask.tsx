import { memo, useMemo, useRef, useState, type FormEvent } from "react";

import { Ask, type AskSelection } from "../../ask/Ask";
import { answerOracleQuery, buildSuggestions, formatForecastSentence, type OracleAnswer } from "../../ask/queryParser";
import { FAMILY, signed, val } from "../../lib/format";
import { Icon } from "../../ui/icons";
import type { Shared } from "./shared";

/** Perplexity-style natural-language oracle prompt bar synced live to the 3-column workbench. */
export const AskView = memo(function AskView({ app, selection, onSelect }: { app: Shared; hour: number; selection: AskSelection | null; onSelect: (next: AskSelection) => void }) {
  const { index, latest, names, source } = app;
  const round = app.round && (app.round.index === index || app.pending) ? app.round : null;
  const past = round !== null && latest !== null && round.index !== latest;

  const [query, setQuery] = useState("");
  const [answer, setAnswer] = useState<OracleAnswer | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const suggestions = useMemo(() => (round ? buildSuggestions(round, names) : []), [round, names]);

  const runQuery = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || !round) return;
    setQuery(trimmed);
    const result = answerOracleQuery(trimmed, round, names);
    setAnswer(result);
    if (result.kind === "forecast") {
      onSelect(result.selection);
    } else if (result.kind === "compare") {
      onSelect(result.sides[0].selection);
    } else if ((result.kind === "risks" || result.kind === "edge") && result.items.length > 0) {
      onSelect(result.items[0].selection);
    }
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    runQuery(query);
  };

  const clearQuery = () => {
    setQuery("");
    setAnswer(null);
    inputRef.current?.focus();
  };

  return (
    <>
      <header className="vh">
        <div>
          <h1>Ask</h1>
          <p>
            Ask a natural-language question about any covered subnet, risk shift, or threshold — answered deterministically from round{" "}
            {round ? round.index : index ?? "…"} and synced directly to the threshold workbench &amp; API/MCP generator below.
          </p>
        </div>
        <div className="vh-r">
          {past && latest !== null && (
            <span className="chip is-warn" data-tip={`<b>An earlier round is on screen.</b><br>Forecasts is stepped to round ${index}. The API answers for the latest round, ${latest}.`}>
              round {round.index} of {latest}
              <button type="button" className="chip-act" onClick={() => app.setRound(latest)}>
                show the latest
              </button>
            </span>
          )}
          <span className="tag is-good">deterministic · zero llm</span>
          <span className="tag">no key</span>
        </div>
      </header>

      {/* Perplexity-style Natural-Language Oracle Prompt Bar */}
      <section className="panel ask-prompt-panel" aria-label="Ask the oracle in natural language">
        <form className="ask-prompt-form" onSubmit={onSubmit}>
          <span className="ask-prompt-ic" aria-hidden="true">
            <Icon name="ask" />
          </span>
          <input
            ref={inputRef}
            type="text"
            className="ask-prompt-input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              round
                ? `Ask round ${round.index} — e.g. "${suggestions[0] ?? "Will Chutes stay above open in 24h?"}" or "Compare two subnets"…`
                : "Loading latest round…"
            }
            disabled={!round}
            aria-label="Ask a question about Bittensor subnets"
          />
          {query && (
            <button type="button" className="ask-prompt-clear" aria-label="Clear question" onClick={clearQuery}>
              <Icon name="x" />
            </button>
          )}
          <button type="submit" className="btn btn-primary btn-sm ask-prompt-go" disabled={!round || !query.trim()}>
            Ask <Icon name="arrow" />
          </button>
        </form>

        {suggestions.length > 0 && (
          <div className="ask-suggest-row">
            <span className="micro">Try asking</span>
            <div className="ask-suggest-list">
              {suggestions.map((text) => (
                <button
                  key={text}
                  type="button"
                  className="sample"
                  aria-pressed={answer?.query === text}
                  onClick={() => runQuery(text)}
                >
                  {text}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Deterministic Structured Oracle Answer Card (synced live to workbench below) */}
        {answer && (
          <div className="ask-reply" role="region" aria-live="polite" aria-label="Oracle answer">
            {answer.kind === "forecast" && (
              <div className="ask-reply-forecast">
                <div className="ask-reply-head">
                  <div className="ask-reply-pills">
                    <span className="tag is-acc">
                      SN {answer.netuid} · {answer.subnetName}
                    </span>
                    <span className="tag">{FAMILY[answer.family].short}</span>
                    <span className="tag">
                      {answer.direction === "below" ? "<" : "≥"} {val(answer.thresholdRaw, answer.family)}
                    </span>
                    <span className={`tag ${answer.interpolated ? "is-warn" : "is-good"}`}>
                      {answer.interpolated ? "interpolated" : "exact rung"}
                    </span>
                  </div>
                  <span className="micro" style={{ color: "var(--accent-ink)" }}>
                    synced to workbench ↓
                  </span>
                </div>
                <div className="ask-reply-body">
                  <div className="ask-reply-big num">
                    {answer.oraclePct.toFixed(1)}
                    <sup>%</sup>
                  </div>
                  <div className="ask-reply-copy">
                    <p>{formatForecastSentence(answer)}</p>
                    <span className="mono dim" style={{ fontSize: 11.5 }}>
                      Public baseline {answer.refPct.toFixed(1)}% · Miner edge {signed(answer.edgePts)} pts ·{" "}
                      {answer.sealed ? "Reference only (round still sealing)" : `Round ${round?.index} calibrated oracle`}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {(answer.kind === "risks" || answer.kind === "edge") && (
              <div className="ask-reply-ranked">
                <div className="ask-reply-head">
                  <div>
                    <b style={{ fontSize: 14.5, fontWeight: 500 }}>{answer.title}</b>
                    <div className="small dim" style={{ marginTop: 2 }}>
                      {answer.subtitle}
                    </div>
                  </div>
                  <span className="micro" style={{ color: "var(--accent-ink)" }}>
                    click any card to sync ↓
                  </span>
                </div>
                <div className="ask-reply-grid">
                  {answer.items.map((item) => {
                    const active =
                      !!selection &&
                      selection.netuid === item.selection.netuid &&
                      selection.family === item.selection.family &&
                      selection.rung === item.selection.rung;
                    return (
                      <button
                        key={`${item.netuid}:${item.family}`}
                        type="button"
                        className={`card ask-mini-card${active ? " is-active" : ""}`}
                        onClick={() => onSelect(item.selection)}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                          <b style={{ fontSize: 13.5 }}>{item.headline}</b>
                          <span className={`tag is-${item.tone}`}>{item.metricValue}</span>
                        </div>
                        <span className="small dim" style={{ marginTop: 6, display: "block" }}>
                          {item.subValue}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {answer.kind === "compare" && (
              <div className="ask-reply-ranked">
                <div className="ask-reply-head">
                  <div>
                    <b style={{ fontSize: 14.5, fontWeight: 500 }}>
                      SN {answer.sides[0].netuid} ({answer.sides[0].subnetName}) vs SN {answer.sides[1].netuid} ({answer.sides[1].subnetName})
                    </b>
                    <div className="small dim" style={{ marginTop: 2 }}>
                      24h calibrated probabilities at open in round {round?.index}. Click either subnet to load its full curve below.
                    </div>
                  </div>
                </div>
                <div className="ask-reply-compare">
                  {answer.sides.map((side) => {
                    const active = selection?.netuid === side.netuid;
                    return (
                      <button
                        key={side.netuid}
                        type="button"
                        className={`card ask-mini-card${active ? " is-active" : ""}`}
                        onClick={() => onSelect(side.selection)}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                          <b style={{ fontSize: 14 }}>
                            SN {side.netuid} · {side.subnetName}
                          </b>
                          {side.priceEdgePts !== null && (
                            <span className={`tag ${side.priceEdgePts >= 0 ? "is-good" : "is-warn"}`}>{signed(side.priceEdgePts)} pts edge</span>
                          )}
                        </div>
                        <div className="ask-cmp-metrics num">
                          <div>
                            <span>Moving price ≥ open</span>
                            <b>{side.priceAbovePct !== null ? `${side.priceAbovePct.toFixed(1)}%` : "–"}</b>
                          </div>
                          <div>
                            <span>Emission ≥ open</span>
                            <b>{side.emissionAbovePct !== null ? `${side.emissionAbovePct.toFixed(1)}%` : "–"}</b>
                          </div>
                          <div>
                            <span>TAO reserve ≥ open</span>
                            <b>{side.reserveAbovePct !== null ? `${side.reserveAbovePct.toFixed(1)}%` : "–"}</b>
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {answer.kind === "unknown" && (
              <div className="ask-reply-unknown">
                <b>Could not match a covered subnet or oracle signal for “{answer.query}”.</b>
                <p className="small dim" style={{ marginTop: 4 }}>
                  {answer.hint}
                </p>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Synced 3-column Threshold Workbench & Code Generator */}
      <div className="panel">
        <div className="panel-bar" style={{ minHeight: 46, flexWrap: "wrap", rowGap: 8 }}>
          <span className="lights">
            <i />
            <i />
            <i />
          </span>
          <span className="path">
            workbench / <b>round {round ? round.index : index ?? "…"}</b>
          </span>
          <span className="sp" />
          <span className="small dim">
            Slide levels (<span className="kbd">←</span> <span className="kbd">→</span>) · Switch subnets (<span className="kbd">↑</span> <span className="kbd">↓</span>) · Exact at 5 rungs
          </span>
        </div>
        {round && selection ? (
          <div className={app.pending ? "is-busy" : undefined}>
            <Ask round={round} source={source} names={names} skill={app.subnets ?? undefined} selection={selection} onSelect={onSelect} />
          </div>
        ) : app.roundError ? (
          <div className="empty" style={{ margin: 18 }}>
            <b>Round {index} could not be loaded</b>
            {app.roundError}.
          </div>
        ) : index === null ? (
          <div className="empty" style={{ margin: 18 }}>
            <b>No round has opened yet</b>
            Questions appear when the first round opens.
          </div>
        ) : (
          <div style={{ minHeight: 520, padding: 18 }} aria-busy="true" aria-label="Loading the round">
            {[38, 72, 64, 80, 52, 68].map((width, line) => (
              <div key={line} className="skel" style={{ width: `${width}%`, height: line === 0 ? 44 : 18 }} />
            ))}
          </div>
        )}
      </div>
    </>
  );
});
