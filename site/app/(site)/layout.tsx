import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";

/** The marketing/product shell. Every route outside `docs` renders this: one
 * header, one content column, one footer. `/` opens the column full-bleed from
 * its own module stylesheet. */
export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="page">
      <SiteHeader />
      <main className="main" id="main">
        <div className="wrap">{children}</div>
      </main>
      <SiteFooter />
    </div>
  );
}
