import Link from "next/link";

import { getStatus } from "@/lib/data";
import { LUMEN_FOOTER_LINKS, REPO_URL } from "@/lib/routes";

/** The Lumen shell's footer: one compact band — the brand, the network and the
 * licence — then one flat row of links. No link columns, no marketing blurb.
 *
 * Every page must print the build stamp (`scripts/check-build.mjs` asserts it),
 * so the generated instant stays in the legal line. */
export function LumenFooter() {
  const status = getStatus();
  const netuid = status.network.netuid;
  return (
    <footer className="lumen-footer">
      <div className="lumen-footer__inner">
        <div className="lumen-footer__top">
          <p className="lumen-footer__id">
            <span className="lumen-footer__word">TaoTell</span>
            <span className="lumen-footer__sep" aria-hidden="true">
              /
            </span>
            <span>{netuid ? `testnet NetUID ${netuid}` : "testnet"}</span>
            <span className="lumen-footer__sep" aria-hidden="true">
              /
            </span>
            <span>Apache-2.0</span>
          </p>
          <span className="lumen-footer__status">
            <i className="lumen-dot" aria-hidden="true" />
            Read-only · no funds
          </span>
        </div>

        <nav className="lumen-footer__links" aria-label="Footer">
          {LUMEN_FOOTER_LINKS.map((item) =>
            item.external ? (
              <a key={item.href} href={item.href} rel="noreferrer" target="_blank">
                {item.label}
              </a>
            ) : (
              <Link key={item.href} href={item.href}>
                {item.label}
              </Link>
            ),
          )}
        </nav>

        <div className="lumen-footer__legal">
          <span>
            Built from the signed record store · newest record {status.updated_at ?? "none"} ·
            build {status.generated_at}
          </span>
          <span>
            © 2026 TaoTell ·{" "}
            <a href={REPO_URL} rel="noreferrer">
              Repository
            </a>
          </span>
        </div>
      </div>
    </footer>
  );
}
