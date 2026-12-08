import Link from "next/link";

import { getStatus } from "@/lib/data";
import { FOOTER_GROUPS, live, REPO_URL } from "@/lib/routes";

/** The one site footer: logo, the four header groups in columns, the licence
 * line and the read-only testnet note. Every route renders this component. */
export function SiteFooter() {
  const status = getStatus();
  const netuid = status.network.netuid;
  return (
    <footer className="site-footer">
      <div className="site-footer__inner">
        <div className="site-footer__top">
          <Link href="/" className="site-footer__brand" aria-label="TaoTell home">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/assets/logo.svg" alt="" width={28} height={28} />
            <span>TaoTell</span>
          </Link>
          <p className="site-footer__tag">
            A public forecast record for Bittensor. Every claim is hashed before the fact and
            scored after it.
          </p>
        </div>

        <div className="site-footer__grid">
          {FOOTER_GROUPS.map((group) => (
            <nav key={group.title} aria-label={group.title}>
              <h2>{group.title}</h2>
              <ul>
                {live(group.items).map((item) => (
                  <li key={item.href}>
                    <Link href={item.href}>{item.label}</Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>

        <div className="site-footer__note">
          <span>
            <strong>Read-only testnet</strong>
            {netuid ? ` · NetUID ${netuid}` : ""} · no funds, no custody, no betting
          </span>
          <span>
            © 2026 TaoTell · Apache-2.0 licence ·{" "}
            <a href={REPO_URL} rel="noreferrer">
              Repository
            </a>{" "}
            · build {status.generated_at}
          </span>
        </div>
      </div>
    </footer>
  );
}
