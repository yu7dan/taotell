import { memo, useMemo } from "react";

import { defaultSelection, subnetsOf } from "../../ask/Ask";
import { Link } from "../../lib/app";
import { nameOf, type RoundView } from "../../lib/data";
import { FAMILY, val } from "../../lib/format";
import { BrandIcon } from "../../ui/brandIcons";
import { Icon } from "../../ui/icons";
import { delay, published, SecHead } from "./shared";

/* 06 · Build on it. The example call and the two badges are real ladders of the round the hero shows. */

const EMISSION_6H = "tao_in_emission:21600";

function examples(round: RoundView | null, names: Record<string, string>) {
  if (!round || round.ladders.length === 0) return null;
  const subnets = subnetsOf(round);
  // the question the console opens on
  const pick = defaultSelection(round);
  const first = subnets.find((subnet) => subnet.netuid === pick.netuid)?.ladders[pick.family];
  if (!first) return null;
  const family = FAMILY[pick.family];
  const level = Number(first.rungs[pick.rung].threshold);
  // and whether the largest other subnet's emission ends the next six hours at or above where it started
  const other = subnets.find((subnet) => subnet.netuid !== pick.netuid && subnet.ladders[EMISSION_6H]) ?? subnets.find((subnet) => subnet.ladders[EMISSION_6H]);
  const second = other?.ladders[EMISSION_6H];
  const flat = second ? second.rungs.findIndex((rung) => rung.threshold === second.base_value) : -1;
  return {
    netuid: pick.netuid,
    metric: family.metric,
    level: (level / 1e9).toFixed(family.digits === 0 ? 0 : 9).replace(/(\.\d*?)0+$/, "$1").replace(/\.$/, ""),
    badges: [
      { text: `${nameOf(names, pick.netuid)} ${family.noun === "moving price" ? "price" : family.noun} ≥ ${val(level, pick.family)} · ${family.hz}`, bp: published(first, pick.rung) },
      ...(second && other && flat >= 0 ? [{ text: `${nameOf(names, other.netuid)} emission up · ${FAMILY[EMISSION_6H].hz}`, bp: published(second, flat) }] : []),
    ],
  };
}

export const Build = memo(function Build({ round, names }: { round: RoundView | null; names: Record<string, string> }) {
  const example = useMemo(() => examples(round, names), [round, names]);
  return (
    <section className="sec" id="build">
      <div className="wrap">
        <SecHead
          index="06"
          label="Build on it"
          title={
            <>
              One call.
              <br />
              <span className="tone">A calibrated probability.</span>
            </>
          }
        >
          For a staking dashboard, a risk model, or an agent deciding where to put TAO tomorrow.
        </SecHead>
        <div className="build">
          <Link className="card bcard rv" to="/docs/http-api">
            <span className="ic">
              <Icon name="route" />
            </span>
            <h4>HTTP API</h4>
            <p>Any level, not only the five rungs. The answer comes with the reference, the ladder and the round it came from.</p>
            <div className="code">
              <pre>
                <span className="hl">GET</span> /api/forecast<span className="p">?</span>netuid=<span className="n">{example ? example.netuid : "…"}</span>
                {"\n    "}&amp;metric=<span className="s">{example ? example.metric : "…"}</span>
                {"\n    "}&amp;at_or_above=<span className="n">{example ? example.level : "…"}</span>
              </pre>
            </div>
            <span className="more">
              API reference <Icon name="arrow" />
            </span>
          </Link>
          <Link className="card bcard rv" style={delay(70)} to="/docs/mcp-server">
            <span className="ic">
              <BrandIcon name="mcp" size={18} />
            </span>
            <h4>MCP server</h4>
            <p>Six tools an agent can call: forecasts, dTAO risk signals, the board, a round, the track record, and why a miner has its weight.</p>
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", margin: "2px 0 10px" }} aria-label="Supported AI agents">
              <BrandIcon name="claudecode" size={16} />
              <BrandIcon name="codex" size={16} />
              <BrandIcon name="cursor" size={16} />
              <BrandIcon name="claude" size={16} />
              <BrandIcon name="windsurf" size={16} />
              <BrandIcon name="geminicli" size={16} />
            </div>
            <div className="code">
              <pre>
                <span className="hl">claude mcp add</span> --transport http \{"\n  "}taotell <span className="s">…/api/mcp</span>
                {"\n"}
                <span className="c"># get_dtao_signals · get_forecast · …</span>
              </pre>
            </div>
            <span className="more">
              Connect an agent <Icon name="arrow" />
            </span>
          </Link>
          <Link className="card bcard rv" style={delay(140)} to="/docs/badge">
            <span className="ic">
              <Icon name="chart" />
            </span>
            <h4>Badge</h4>
            <p>A live probability as an image, for a README or a subnet’s own page. It updates when the round does.</p>
            <div style={{ display: "grid", gap: 8, justifyItems: "start", minHeight: 60 }}>
              {example
                ? example.badges.map((badge) => (
                    <span className="badge" key={badge.text}>
                      <span>{badge.text}</span>
                      <b>{Math.round(badge.bp / 100)}%</b>
                    </span>
                  ))
                : [0, 1].map((index) => <span key={index} className="skel land-skel-badge" aria-hidden="true" />)}
            </div>
            <span className="more">
              Embed a badge <Icon name="arrow" />
            </span>
          </Link>
        </div>
      </div>
    </section>
  );
});
