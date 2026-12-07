import Link from "next/link";

import { getStatus } from "@/lib/data";
import { FOOTER_ITEMS, live, REPO_URL } from "@/lib/routes";

export function SiteFooter() {
  const status = getStatus();
  const { generated_at, updated_at, verify } = status;
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="site-footer__grid">
          <div>
            <h2>Product</h2>
            <ul>
              {live(FOOTER_ITEMS)
                .slice(0, 3)
                .map((item) => (
                  <li key={item.href}>
                    <Link href={item.href}>{item.label}</Link>
                  </li>
                ))}
            </ul>
          </div>
          <div>
            <h2>Miners</h2>
            <ul>
              {live(FOOTER_ITEMS)
                .slice(3)
                .map((item) => (
                  <li key={item.href}>
                    <Link href={item.href}>{item.label}</Link>
                  </li>
                ))}
            </ul>
          </div>
          <div>
            <h2>Evidence</h2>
            <ul>
              <li>
                <a href={`${REPO_URL}/blob/main/docs/evidence/g1.md`}>G1: on-chain run</a>
              </li>
              <li>
                <a href={`${REPO_URL}/blob/main/docs/evidence/g2.md`}>G2: six-question run</a>
              </li>
              <li>
                <a href={`${REPO_URL}/blob/main/docs/evidence/attacks.md`}>Attack checks</a>
              </li>
              <li>
                <a href={REPO_URL}>Repository</a>
              </li>
            </ul>
          </div>
          <div>
            <h2>Boundaries</h2>
            <ul>
              <li>Testnet, NetUID {status.network.netuid ?? "—"}</li>
              <li>No funds, no custody</li>
              <li>Board read-only; signing is client-side</li>
              <li>Apache-2.0</li>
            </ul>
          </div>
        </div>
        <div className="site-footer__note">
          <span>
            Built {generated_at} from the signed record store; newest record{" "}
            {updated_at ?? "none"}. Numbers are recomputable:{" "}
            <code className="code--inline">{verify.record_store}</code>
          </span>
          <span>TaoTell · a prediction subnet on Bittensor</span>
        </div>
      </div>
    </footer>
  );
}
