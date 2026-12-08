"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { DOCS_GROUPS, DOCS_ORDER } from "@/lib/routes";

type Heading = { id: string; text: string; level: number };

/** The docs shell's client half: the drawer/collapsible sidebar, the table of
 * contents read from the rendered page, the breadcrumb and previous/next.
 *
 * Everything it shows comes from the route list or from the page's own
 * headings, so a new docs page needs no edits here. */
export function DocsShell({
  children,
  footer,
}: {
  children: ReactNode;
  footer?: ReactNode;
}) {
  const pathname = usePathname() ?? "/docs";
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  const [navOpen, setNavOpen] = useState(false);
  const [headings, setHeadings] = useState<Heading[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);

  const current = DOCS_ORDER.find((route) => route.href === here) ?? DOCS_ORDER[0];
  const group = DOCS_GROUPS.find((entry) => entry.items.some((item) => item.href === here));
  const index = DOCS_ORDER.findIndex((route) => route.href === current.href);
  const previous = index > 0 ? DOCS_ORDER[index - 1] : null;
  const next = index >= 0 && index < DOCS_ORDER.length - 1 ? DOCS_ORDER[index + 1] : null;

  // The sidebar is a drawer on small screens; a route change closes it.
  useEffect(() => {
    setNavOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!navOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavOpen(false);
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKey);
    };
  }, [navOpen]);

  // Read the page's own headings after hydration: h2 and h3, in order. A
  // heading without an id gets one derived from its text, so every TOC link
  // has an anchor that exists in the document.
  useEffect(() => {
    const content = document.querySelector<HTMLElement>("[data-docs-content]");
    if (!content) {
      setHeadings([]);
      return;
    }
    const nodes = Array.from(content.querySelectorAll<HTMLElement>("h2, h3"));
    const seen = new Set<string>();
    const found: Heading[] = nodes.map((node, i) => {
      const text = (node.textContent ?? "").trim();
      let id = node.id;
      if (!id) {
        const base =
          text
            .toLowerCase()
            .replace(/[^a-z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "") || `section-${i + 1}`;
        id = base;
        let suffix = 2;
        while (seen.has(id) || document.getElementById(id)) id = `${base}-${suffix++}`;
        node.id = id;
      }
      seen.add(id);
      return { id, text, level: node.tagName === "H3" ? 3 : 2 };
    });
    setHeadings(found);
    setActiveId(found[0]?.id ?? null);

    if (found.length === 0 || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]) setActiveId(visible[0].target.id);
      },
      { rootMargin: "-80px 0px -65% 0px", threshold: [0, 1] },
    );
    for (const heading of found) {
      const node = document.getElementById(heading.id);
      if (node) observer.observe(node);
    }
    return () => observer.disconnect();
  }, [pathname]);

  const toc = useMemo(
    () => (
      <ul className="docs-toc__list">
        {headings.map((heading) => (
          <li key={heading.id} data-level={heading.level}>
            <a
              href={`#${heading.id}`}
              aria-current={activeId === heading.id ? "true" : undefined}
            >
              {heading.text}
            </a>
          </li>
        ))}
      </ul>
    ),
    [headings, activeId],
  );

  return (
    <div className="docs-shell">
      {/* The docs shell keeps its own 56px header: the same logo, type and
          colour tokens as the site, but docs navigation (brand, search, Back
          to site). The marketing routes keep the one site header. */}
      <header className="docs-header">
        <div className="docs-header__bar">
          <Link href="/docs" className="docs-brand" aria-label="TaoTell Docs">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/assets/logo.svg" alt="" width={24} height={24} />
            <span className="docs-brand__word">TaoTell</span>
            <span className="docs-brand__sep" aria-hidden="true">
              /
            </span>
            <span className="docs-brand__doc">Docs</span>
          </Link>

          {/* A real form: Enter submits to /docs?q=…, so the field behaves like
              a search box even though this build has no index to query. */}
          <form className="docs-header__search" action="/docs" role="search">
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.4" />
              <path d="M10.4 10.4L14 14" stroke="currentColor" strokeWidth="1.4" />
            </svg>
            <input
              type="search"
              name="q"
              placeholder="Search docs"
              aria-label="Search documentation"
              title="Search is a placeholder in this build: Enter opens /docs?q=… and the sidebar lists every page."
            />
            <button type="submit" className="sr-only">
              Search docs
            </button>
          </form>

          <div className="docs-header__actions">
            <button
              type="button"
              className="docs-menu-toggle"
              aria-expanded={navOpen}
              aria-controls="docs-sidebar"
              onClick={() => setNavOpen((open) => !open)}
            >
              <span aria-hidden="true" className="docs-menu-toggle__icon">
                <i />
                <i />
                <i />
              </span>
              <span className="docs-menu-toggle__label">Docs menu</span>
            </button>
            <Link className="docs-back" href="/">
              <span aria-hidden="true">←</span> Back to site
            </Link>
          </div>
        </div>
      </header>

      <div className="docs-scrim" data-open={navOpen ? "true" : undefined} onClick={() => setNavOpen(false)} aria-hidden="true" />

      <div className="docs-layout">
        <aside className="docs-side" id="docs-sidebar" data-open={navOpen ? "true" : undefined}>
          <div className="docs-side__head">
            <span>Docs</span>
            <button type="button" className="docs-side__close" onClick={() => setNavOpen(false)}>
              Close
            </button>
          </div>
          <nav className="docs-nav" aria-label="Documentation">
            {DOCS_GROUPS.map((entry) => (
              <div className="docs-nav__group" key={entry.title}>
                <p className="docs-nav__title">{entry.title}</p>
                <ul>
                  {entry.items.map((item) => (
                    <li key={item.href}>
                      <Link
                        href={item.href}
                        aria-current={here === item.href ? "page" : undefined}
                      >
                        {item.label}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
            <div className="docs-nav__group">
              <p className="docs-nav__title">More</p>
              <ul>
                <li>
                  <Link href="/evidence">Evidence</Link>
                </li>
                <li>
                  <Link href="/security">Security and limits</Link>
                </li>
                <li>
                  <Link href="/glossary">Glossary</Link>
                </li>
                <li>
                  <Link href="/">Back to the site</Link>
                </li>
              </ul>
            </div>
          </nav>
        </aside>

        <div className="docs-content">
          <nav className="docs-crumbs" aria-label="Breadcrumb">
            <ol>
              <li>
                <Link href="/">Home</Link>
              </li>
              <li>
                <Link href="/docs">Docs</Link>
              </li>
              {group ? <li>{group.title}</li> : null}
              <li>
                <span aria-current="page">{current.label}</span>
              </li>
            </ol>
          </nav>

          <main id="main" className="docs-main" data-docs-content>
            {children}
          </main>

          <nav className="docs-pager" aria-label="Docs pages">
            {previous ? (
              <Link className="docs-pager__link docs-pager__prev" href={previous.href}>
                <span>Previous</span>
                <strong>{previous.label}</strong>
              </Link>
            ) : (
              <span />
            )}
            {next ? (
              <Link className="docs-pager__link docs-pager__next" href={next.href}>
                <span>Next</span>
                <strong>{next.label}</strong>
              </Link>
            ) : (
              <span />
            )}
          </nav>

          <details className="docs-toc-inline">
            <summary>On this page</summary>
            {headings.length > 0 ? (
              toc
            ) : (
              <p className="docs-toc__empty">This page has no subsections.</p>
            )}
          </details>
        </div>

        <aside className="docs-toc" aria-label="On this page">
          <p className="docs-toc__title">On this page</p>
          {headings.length > 0 ? (
            toc
          ) : (
            <p className="docs-toc__empty">This page has no subsections.</p>
          )}
        </aside>
      </div>

      {footer}
    </div>
  );
}
