import Link from "next/link";

import { getStatus } from "@/lib/data";
import { Nav } from "./nav";
import { Pill } from "./pill";

export function SiteHeader() {
  const status = getStatus();
  const netuid = status.network.netuid;
  return (
    <header className="site-header">
      <div className="wrap">
        <div className="site-header__inner">
          <Link href="/" className="brand">
            <span className="brand__mark" aria-hidden="true" />
            TaoTell
            <span className="brand__tag">forecast record</span>
          </Link>
          <Nav />
        </div>
        <div className="networks" aria-label="Networks">
          <Pill tone="accent">
            Scoring subnet · Bittensor testnet{netuid ? ` NetUID ${netuid}` : ""}
          </Pill>
          <Pill>Question data · {status.chains.data.label}</Pill>
          <Pill tone="quiet">No funds · no custody · board read-only</Pill>
        </div>
      </div>
    </header>
  );
}
