import { DocsShell } from "@/components/docs-shell";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";

/** The docs shell renders the one site header and the one site footer, like
 * every other route; inside them, the 240px sidebar, the 720px content column
 * and the 200px table of contents are generated from the page's own h2/h3
 * headings. The docs pages keep their own h1 and metadata. */
export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SiteHeader />
      <DocsShell footer={<SiteFooter />}>{children}</DocsShell>
    </>
  );
}
