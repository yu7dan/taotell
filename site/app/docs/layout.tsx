import { DocsNav } from "@/components/docs-nav";

/** Documentation shell: one navigation column, one content column. The pages
 * themselves own their single h1 and their metadata. */
export default function DocsLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="docs">
      <aside className="docs__side">
        <DocsNav />
      </aside>
      <div className="docs__body">{children}</div>
    </div>
  );
}
