import { DocsShell } from "@/components/docs-shell";
import { LumenFooter } from "@/components/lumen-footer";
import { LumenHeader } from "@/components/lumen-header";
import { lumenFontClass } from "@/lib/lumen-fonts";

/** The docs shell: the same Lumen nav and footer as the board, then a docs bar
 * (phone menu toggle, the current page, search, Back to site), a 240px sidebar
 * with the ten docs in Start / Reference / Trust, a content column on the dark
 * paper surface with a breadcrumb and previous/next, and a table of contents
 * generated from the page's own h2/h3 headings.
 *
 * Every route and all copy are unchanged: this file only swaps the shell. */
export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={`lumen-theme lumen-docs ${lumenFontClass}`}>
      <LumenHeader />
      <DocsShell footer={<LumenFooter />}>{children}</DocsShell>
    </div>
  );
}
