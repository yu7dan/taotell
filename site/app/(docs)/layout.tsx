import { DocsShell } from "@/components/docs-shell";
import { SiteFooter } from "@/components/site-footer";

/** The docs shell: its own 56px docs header (logo, "Docs", search, Back to
 * site), a 240px sidebar with the ten docs in Start / Reference / Trust, a
 * 720px content column with a breadcrumb and previous/next, and a 200px table
 * of contents generated from the page's own h2/h3 headings. The marketing
 * routes keep the one site header; the footer is shared by every route. */
export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return <DocsShell footer={<SiteFooter />}>{children}</DocsShell>;
}
