import { memo, useMemo } from "react";

import { nameOf, type Ladder } from "../../lib/data";
import { FAMILY, signed, val, when } from "../../lib/format";
import { CopyButton, Scale, tip } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import type { Shared } from "./shared";

/* Radar: translate the latest round's 400 probability questions into three
   actionable dTAO decision views — deregistration downside risk for subnet
   owners, emission yield shifts and pool depth flows for stakers and agents. */

const prob = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return (item.oracle_bp ?? item.reference_bp) / 100;
};

const refProb = (ladder: Ladder, rungCode: string, fallback: number) => {
  const item = ladder.rungs.find((r) => r.rung === rungCode) ?? ladder.rungs[fallback];
  return item.reference_bp / 100;
};

interface RiskItem {
  netuid: number;
  ladder: Ladder;
  pBelowOpen: number;
  pDrop08: number;
  pDrop25: number;
  deltaPts: number;
}

interface ShiftItem {
  netuid: number;
  family: string;
  ladder: Ladder;
  oraclePct: number;
  refPct: number;
  deltaPts: number;
}

export const Radar = memo(function Radar({ app }: { app: Shared }) {
  const { source, names, round, index } = app;
  const shown = round && round.index === index ? round : app.pending ? round : null;

  const { risks, emissions, reserves } = useMemo(() => {
    const riskList: RiskItem[] = [];
    const emList: ShiftItem[] = [];
    const resList: ShiftItem[] = [];
    for (const ladder of shown?.ladders ?? []) {
      const pOpen = prob(ladder, "z00", 2);
      const rOpen = refProb(ladder, "z00", 2);
      const deltaPts = pOpen - rOpen;
      if (ladder.metric === "moving_price") {
        riskList.push({
          netuid: ladder.netuid,
          ladder,
          pBelowOpen: 100 - pOpen,
          pDrop08: 100 - prob(ladder, "m08", 1),
          pDrop25: 100 - prob(ladder, "m25", 0),
          deltaPts,
        });
      } else if (ladder.metric === "tao_in_emission") {
        emList.push({
          netuid: ladder.netuid,
          family: `${ladder.metric}:${ladder.horizon}`,
          ladder,
          oraclePct: pOpen,
          refPct: rOpen,
          deltaPts,
        });
      } else if (ladder.metric === "tao_reserve") {
        resList.push({
          netuid: ladder.netuid,
          family: `${ladder.metric}:${ladder.horizon}`,
          ladder,
          oraclePct: pOpen,
          refPct: rOpen,
          deltaPts,
        });
      }
    }
    riskList.sort((a, b) => b.pDrop08 - a.pDrop08 || b.pBelowOpen - a.pBelowOpen);
    emList.sort((a, b) => Math.abs(b.deltaPts) - Math.abs(a.deltaPts));
    resList.sort((a, b) => Math.abs(b.deltaPts) - Math.abs(a.deltaPts));
    return { risks: riskList.slice(0, 6), emissions: emList.slice(0, 6), reserves: resList.slice(0, 6) };
  }, [shown]);

  const curlCmd = `curl -s "https://taotell-site.vercel.app/api/signals?source=${source}&limit=5"`;
  const botCmd = `python3 examples/dtao_alert_bot.py --once --url "https://taotell-site.vercel.app/api/signals?source=${source}"`;

  return (
    <>
      <header className="vh">
        <div>
          <h1>dTAO Radar</h1>
          <p>
            The latest round translated into three operational feeds: 24h moving-price downside risk for subnet owners watching the deregistration line, plus
            emission yield and pool-depth shifts for stakers and agents.
          </p>
        </div>
        <div className="vh-r">
          {shown && (
            <span className="chip">
              round <b>{shown.index}</b> · {source}
            </span>
          )}
          <span className="tag is-good">no key</span>
        </div>
      </header>

      {!shown ? (
        <div className="empty">
          <b>No revealed round available yet</b>
          Signals populate as soon as a round unlocks.
        </div>
      ) : (
        <div style={{ display: "grid", gap: 20 }}>
          <section className="panel" style={{ padding: 20 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
              <div>
                <span className="micro">1 · Subnet owners</span>
                <h2 style={{ fontSize: 19, fontWeight: 500, marginTop: 4 }}>Moving-price downside watch (deregistration risk, 24h)</h2>
              </div>
              <span className="small dim">Ranked by P(moving price drops &gt;0.8σ in 24h)</span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 12 }}>
              {risks.map((item) => {
                const severe = item.pDrop08 >= 35;
                const refBelowOpen = item.pBelowOpen + item.deltaPts;
                return (
                  <button
                    key={item.netuid}
                    type="button"
                    className="card mover"
                    style={{ textAlign: "left" }}
                    onClick={() => app.ask({ netuid: item.netuid, family: "moving_price:86400", rung: 1 })}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <span className={`tag ${severe ? "is-bad" : "is-warn"}`}>{item.pDrop08.toFixed(1)}% drop risk</span>
                    </div>
                    <p className="small dim" style={{ marginTop: 6 }}>
                      At open {val(item.ladder.base_value, "moving_price:86400")} · resolves {when(item.ladder.resolves_at)}
                    </p>
                    <div className="nums" style={{ marginTop: 10 }}>
                      <b>{item.pBelowOpen.toFixed(1)}%</b>
                      <span>
                        P(below open) · −2.5σ tail {item.pDrop25.toFixed(1)}%
                      </span>
                    </div>
                    <Scale oracle={item.pBelowOpen} reference={refBelowOpen} />
                  </button>
                );
              })}
            </div>
          </section>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))", gap: 20 }}>
            <section className="panel" style={{ padding: 20 }}>
              <span className="micro">2 · Stakers &amp; allocators</span>
              <h2 style={{ fontSize: 18, fontWeight: 500, margin: "4px 0 12px" }}>Strongest emission yield shifts (6h / 24h)</h2>
              <div style={{ display: "grid", gap: 8 }}>
                {emissions.map((item) => (
                  <button
                    key={`${item.netuid}:${item.family}`}
                    type="button"
                    className="card"
                    style={{ padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, textAlign: "left" }}
                    data-tip={tip(`${nameOf(names, item.netuid)} · ${FAMILY[item.family].short}`, [
                      ["oracle P(>= open)", `${item.oraclePct.toFixed(1)}%`],
                      ["public reference", `${item.refPct.toFixed(1)}%`],
                    ])}
                    onClick={() => app.ask({ netuid: item.netuid, family: item.family, rung: 2 })}
                  >
                    <div>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <div className="small dim">{FAMILY[item.family].short}</div>
                    </div>
                    <div style={{ textAlign: "right" }} className="num">
                      <span className={`tag ${item.deltaPts >= 0 ? "is-good" : "is-warn"}`}>{signed(item.deltaPts)} pts</span>
                      <div className="small dim" style={{ marginTop: 4 }}>
                        {item.oraclePct.toFixed(1)}% vs {item.refPct.toFixed(1)}%
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </section>

            <section className="panel" style={{ padding: 20 }}>
              <span className="micro">3 · Liquidity &amp; slippage</span>
              <h2 style={{ fontSize: 18, fontWeight: 500, margin: "4px 0 12px" }}>Strongest pool TAO reserve flows (24h)</h2>
              <div style={{ display: "grid", gap: 8 }}>
                {reserves.map((item) => (
                  <button
                    key={`${item.netuid}:${item.family}`}
                    type="button"
                    className="card"
                    style={{ padding: "12px 14px", display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, textAlign: "left" }}
                    data-tip={tip(`${nameOf(names, item.netuid)} · TAO reserve 24h`, [
                      ["oracle P(>= open)", `${item.oraclePct.toFixed(1)}%`],
                      ["public reference", `${item.refPct.toFixed(1)}%`],
                    ])}
                    onClick={() => app.ask({ netuid: item.netuid, family: item.family, rung: 2 })}
                  >
                    <div>
                      <b>
                        SN {item.netuid} · {nameOf(names, item.netuid)}
                      </b>
                      <div className="small dim">Open reserve {val(item.ladder.base_value, item.family)}</div>
                    </div>
                    <div style={{ textAlign: "right" }} className="num">
                      <span className={`tag ${item.deltaPts >= 0 ? "is-good" : "is-warn"}`}>{signed(item.deltaPts)} pts</span>
                      <div className="small dim" style={{ marginTop: 4 }}>
                        {item.oraclePct.toFixed(1)}% vs {item.refPct.toFixed(1)}%
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </section>
          </div>

          <section className="panel" style={{ padding: 20 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
              <div>
                <span className="micro">Consume automatically</span>
                <h2 style={{ fontSize: 18, fontWeight: 500, marginTop: 4 }}>HTTP API, MCP tool &amp; Telegram/Discord alert bot</h2>
              </div>
              <span className="small dim">
                MCP tool: <code>get_dtao_signals</code> at <code>/api/mcp</code>
              </span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 12 }}>
              <div className="code" style={{ minWidth: 0 }}>
                <CopyButton text={curlCmd} />
                <pre style={{ overflowX: "auto" }}>{curlCmd}</pre>
              </div>
              <div className="code" style={{ minWidth: 0 }}>
                <CopyButton text={botCmd} />
                <pre style={{ overflowX: "auto" }}>{botCmd}</pre>
              </div>
            </div>
            <p className="small dim" style={{ marginTop: 12, display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ width: 15, height: 15, flex: "none", display: "inline-flex" }}>
                <Icon name="info" />
              </span>
              <span>
                Click any subnet card above to inspect its full 5-level distribution in Ask. Every probability comes from the same publicly recomputable round
                bundle.
              </span>
            </p>
          </section>
        </div>
      )}
    </>
  );
});
