import Link from "next/link";

import { getStatus } from "@/lib/data";
import { FOOTER_GROUPS, live, REPO_URL } from "@/lib/routes";

export function SiteFooter() {
  const status = getStatus();
  const { generated_at, updated_at, verify } = status;
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="site-footer__grid">
          {FOOTER_GROUPS.map((group) => (
            <div key={group.title}>
              <h2>{group.title}</h2>
              <ul>
                {live(group.items).map((item) => (
                  <li key={item.href}>
                    <Link href={item.href}>{item.label}</Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <div className="site-footer__note">
          <span>
            Built from the signed record store; newest record {updated_at ?? "none"} · build{" "}
            {generated_at}. Recompute it (unsettled questions report pending):{" "}
            <code className="code--inline">{verify.record_store}</code>
          </span>
          <span>
            Testnet, no funds · Apache-2.0 · <a href={REPO_URL}>Repository</a>
          </span>
        </div>
      </div>
    </footer>
  );
}
