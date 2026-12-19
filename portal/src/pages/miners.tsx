import { Loading } from "../components/shell";
import { Link, useApp } from "../lib/app";
import { dataUrl, useJson, type MinerRow, type Summary } from "../lib/data";
import { brier, pct, shortKey, signedPct } from "../lib/format";

export function statusOf(miner: MinerRow): { text: string; tone: "good" | "bad" | "warn" | ""; why: string } {
  if (miner.weight_bp > 0)
    return { text: "paid", tone: "good", why: "Ranked, and removes error the miners above it left." };
  if (miner.gate === "eligible")
    return {
      text: "eligible, nothing left to add",
      tone: "warn",
      why: "Its skill is real, but the miners ranked above it already explain what it knows.",
    };
  if (miner.gate?.startsWith("duplicate of"))
    return {
      text: "duplicate sheet",
      tone: "bad",
      why: `Identical to a more senior hotkey's sheet over the whole window (${miner.gate}).`,
    };
  if (miner.gate === "no skill over the reference")
    return { text: "no skill", tone: "bad", why: "Its Brier score is not better than the public reference." };
  if (miner.gate === "skill not significant")
    return { text: "not significant", tone: "bad", why: "Its edge over the reference is within what luck produces." };
  if (miner.last_rejection && miner.admitted === 0)
    return { text: "sheets rejected", tone: "bad", why: miner.last_rejection.reason };
  if (miner.gate?.startsWith("window has"))
    return { text: "window too short", tone: "", why: `Nobody is paid yet: the ${miner.gate}.` };
  if (miner.gate?.startsWith("answered"))
    return { text: "too few answers", tone: "", why: miner.gate };
  if (miner.sealed === 0) return { text: "no sheets", tone: "", why: "Registered, has not sealed a sheet." };
  return { text: "not scored yet", tone: "", why: "Its questions have not resolved." };
}

export function Miners({ summary }: { summary: Summary }) {
  const miners = [...summary.miners]
    .filter((miner) => miner.uid !== 0)
    .sort((a, b) => b.weight_bp - a.weight_bp || (b.skill ?? -9) - (a.skill ?? -9));
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <h2>Miners</h2>
          <p>
            Every hotkey registered on the subnet, what it sealed, and how it was scored. The roles are declared by
            the operator, who runs all of them on the testnet: forecasters and adversaries side by side.
          </p>
        </div>
      </div>
      <div className="card table-wrap">
        <table>
          <thead>
            <tr>
              <th>Hotkey</th>
              <th>Declared role</th>
              <th className="r">Sheets</th>
              <th className="r">Rejected</th>
              <th className="r">Scored answers</th>
              <th className="r">Brier</th>
              <th className="r">Reference</th>
              <th className="r">Skill</th>
              <th className="r">Coefficient</th>
              <th className="r">Weight</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {miners.map((miner) => {
              const status = statusOf(miner);
              return (
                <tr key={miner.hotkey}>
                  <td>
                    <Link to={`/app/miner/${miner.hotkey}`} className="mono">
                      {shortKey(miner.hotkey)}
                    </Link>
                    {miner.uid !== null && <div className="faint small">uid {miner.uid}</div>}
                  </td>
                  <td className="muted">{miner.role ?? "–"}</td>
                  <td className="r num">{miner.admitted}</td>
                  <td className="r num">{miner.rejected || "–"}</td>
                  <td className="r num">{miner.scored_answers.toLocaleString()}</td>
                  <td className="r num">{brier(miner.brier)}</td>
                  <td className="r num muted">{brier(miner.reference_brier)}</td>
                  <td className="r num">{miner.scored_answers ? signedPct(miner.skill) : "–"}</td>
                  <td className="r num">{miner.coefficient ? (miner.coefficient / 1e9).toFixed(3) : "–"}</td>
                  <td className="r num" style={{ fontWeight: 650 }}>
                    {pct(miner.weight_bp, 1)}
                  </td>
                  <td title={status.why}>
                    <span className={`pill ${status.tone}`}>{status.text}</span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="small faint" style={{ marginTop: 10 }}>
        Skill is 1 − (miner Brier ÷ reference Brier) on the questions the miner answered. Coefficient is how much of
        the miner's deviation from the reference the oracle adopts. Weight is its share of emission in the latest
        epoch; {pct(summary.epoch?.burn_bp ?? 10000, 1)} is burned.
      </p>
    </div>
  );
}

interface MinerView {
  hotkey: string;
  role: string | null;
  rounds: { index: number; sealed: boolean; admitted: boolean; rejection: string | null }[];
  receipts: { round: number; mode: string; answered: number; questions: number; extrinsic: string | null }[];
}

export function Miner({ summary, hotkey }: { summary: Summary; hotkey: string }) {
  const { source } = useApp();
  const detail = useJson<MinerView>(dataUrl(source, `miners/${hotkey}.json`), source === "live");
  const row = summary.miners.find((miner) => miner.hotkey === hotkey);
  if (!row) {
    return (
      <div className="wrap">
        <div className="card empty" style={{ marginTop: 10 }}>
          <b>Unknown hotkey</b>
          <Link to="/app/miners">All miners</Link>
        </div>
      </div>
    );
  }
  const status = statusOf(row);
  const receipts = Object.fromEntries((detail.data?.receipts ?? []).map((receipt) => [receipt.round, receipt]));
  return (
    <div className="wrap">
      <div className="section-head" style={{ marginTop: 10 }}>
        <div>
          <div className="small">
            <Link to="/app/miners">Miners</Link> <span className="faint">/</span>
          </div>
          <h2 style={{ marginTop: 4, overflowWrap: "anywhere" }} className="mono">
            {hotkey}
          </h2>
          <p>
            {row.role ?? "No declared role."} {row.uid !== null && <>UID {row.uid}.</>}
          </p>
        </div>
        <span className={`pill ${status.tone}`}>{status.text}</span>
      </div>
      <div className="grid grid-4">
        <Tile label="Weight" value={pct(row.weight_bp, 1)} note="share of emission, latest epoch" />
        <Tile label="Skill vs reference" value={row.scored_answers ? signedPct(row.skill) : "–"} note={`${row.scored_answers.toLocaleString()} scored answers`} />
        <Tile label="Brier" value={brier(row.brier)} note={`reference ${brier(row.reference_brier)} on the same questions`} />
        <Tile label="Sheets" value={`${row.admitted}`} note={row.rejected ? `${row.rejected} rejected` : "admitted"} />
      </div>
      <p className="muted" style={{ marginTop: 14 }}>
        {status.why}
      </p>
      <section className="section">
        <div className="section-head">
          <h2>Rounds</h2>
        </div>
        {!detail.data ? (
          <Loading />
        ) : (
          <div className="card table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Round</th>
                  <th>Sheet</th>
                  <th className="r">Answered</th>
                  <th>Extrinsic</th>
                </tr>
              </thead>
              <tbody>
                {[...detail.data.rounds].reverse().map((item) => {
                  const receipt = receipts[item.index];
                  return (
                    <tr key={item.index}>
                      <td>
                        <Link to={`/app/round/${item.index}`}>#{item.index}</Link>
                      </td>
                      <td>
                        {item.admitted ? (
                          <span className="pill good">✓ admitted</span>
                        ) : item.rejection ? (
                          <span className="pill bad">✕ {item.rejection}</span>
                        ) : item.sealed ? (
                          <span className="pill warn">sealed</span>
                        ) : (
                          <span className="faint small">no sheet in the close block</span>
                        )}
                      </td>
                      <td className="r num">{receipt ? `${receipt.answered} / ${receipt.questions}` : "–"}</td>
                      <td className="mono small">{receipt?.extrinsic ?? "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="card card-pad">
      <div className="eyebrow">{label}</div>
      <div style={{ fontSize: 28, fontWeight: 650, letterSpacing: "-0.02em", marginTop: 4 }}>{value}</div>
      <div className="small faint">{note}</div>
    </div>
  );
}
