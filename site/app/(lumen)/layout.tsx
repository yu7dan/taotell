import { LumenFooter } from "@/components/lumen-footer";
import { LumenHeader } from "@/components/lumen-header";
import { lumenFontClass } from "@/lib/lumen-fonts";

/** The Lumen shell: the floating nav, one content column and the compact
 * footer, all inside a `.lumen-theme` wrapper.
 *
 * The wrapper is the whole point of the route group: `lumen.css` scopes every
 * token (dark surfaces, amber accent, Geist type) under it, so the pages that
 * keep the legacy shell — about, evidence, mine, track record — render exactly
 * as they did. URL and data are unchanged: `/board` is still `/board`. */
export default function LumenLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={`lumen-theme ${lumenFontClass}`}>
      <LumenHeader />
      <main className="lumen-main" id="main">
        {children}
      </main>
      <LumenFooter />
    </div>
  );
}
