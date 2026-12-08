import Link from "next/link";

import { getStatus } from "@/lib/data";
import { FOOTER_GROUPS, live, REPO_URL } from "@/lib/routes";

/** The one site footer: four equal link columns, then two quiet note lines.
 * No logo and no tagline — the columns open the band. Every route renders this
 * component, so the markup is identical on marketing pages and docs. */
export function SiteFooter() {
  const status = getStatus();
  const { generated_at, updated_at } = status;
  const netuid = status.network.netuid;
  return (
    <footer className="site-footer">
      <div className="site-footer__inner">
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
          <p className="site-footer__built">
            Built from the signed record store · newest record {updated_at ?? "none"} · build{" "}
            {generated_at} · reproduce with{" "}
            <code className="code--inline">uv run taotell verify --all</code>
          </p>
          <p className="site-footer__meta">
            <span>
              Read-only testnet{netuid ? ` · NetUID ${netuid}` : ""} · no funds, no custody, no
              betting
            </span>
            <span>
              © 2026 TaoTell · Apache-2.0 ·{" "}
              <a href={REPO_URL} rel="noreferrer">
                Repository
              </a>
            </span>
          </p>
        </div>
      </div>
    </footer>
  );
}
