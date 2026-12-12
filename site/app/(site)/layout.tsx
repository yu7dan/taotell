import { LumenFooter } from "@/components/lumen-footer";
import { LumenHeader } from "@/components/lumen-header";
import { lumenFontClass } from "@/lib/lumen-fonts";

/** The site shell. Every route outside `docs` and `board` renders this: the
 * same floating Lumen nav and compact Lumen footer the board and the docs use,
 * one content column, one theme.
 *
 * The `.lumen-theme` wrapper is what makes the legacy pages dark: `lumen.css`
 * remaps the design-system tokens (`--ink`, `--bg`, `--surface`, `--accent`…)
 * inside it, so the shared components render in the Lumen palette without
 * editing `globals.css` or any page copy. URL, data and markup stay unchanged;
 * only the shell around the column is new. */
export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={`lumen-theme ${lumenFontClass}`}>
      <LumenHeader />
      <main className="main" id="main">
        <div className="wrap">{children}</div>
      </main>
      <LumenFooter />
    </div>
  );
}
