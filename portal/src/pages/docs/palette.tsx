import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { AppProvider } from "../../lib/app";
import { clamp } from "../../ui/feedback";
import { Icon } from "../../ui/icons";
import { ledeOf, type Ctx, type Page } from "./kit";

/* The command palette: ⌘K / Ctrl+K, arrow keys, Enter, Esc, click outside.
   It searches page titles, headings and body text. The body text comes from
   rendering every page once, off screen, with the data the reader is seeing. */

interface Entry {
  page: string;
  heading: string | null;
  title: string;
  sub: string;
  group: string;
  text: string;
}

const MAX_HITS = 9;

/** Titles and ledes: what the palette knows before the pages have been rendered. */
function titles(pages: Page[], ctx: Ctx): Entry[] {
  return pages.map((page) => ({ page: page.id, heading: null, title: page.title, sub: ledeOf(page, ctx), group: page.group, text: "" }));
}

async function buildIndex(pages: Page[], ctx: Ctx): Promise<Entry[]> {
  const { renderToStaticMarkup } = await import("react-dom/server");
  const parser = new DOMParser();
  const entries: Entry[] = [];
  for (const page of pages) {
    const lede = ledeOf(page, ctx);
    const sections: { id: string | null; title: string; text: string }[] = [{ id: null, title: page.title, text: "" }];
    try {
      const html = renderToStaticMarkup(<AppProvider>{page.body(ctx)}</AppProvider>);
      const tree = parser.parseFromString(html, "text/html");
      const walker = tree.createTreeWalker(tree.body, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (node.nodeType === Node.ELEMENT_NODE) {
          const element = node as Element;
          if (element.tagName === "H2" && element.id) sections.push({ id: element.id, title: (element.textContent ?? "").replace(/^\s*#/, "").trim(), text: "" });
          continue;
        }
        if (node.parentElement?.closest("h2, .copy, .code-h, svg, .panel-bar")) continue;
        sections[sections.length - 1].text += ` ${node.textContent ?? ""}`;
      }
    } catch {
      // a page that cannot render off screen is still found by its title
    }
    sections.forEach((section, index) =>
      entries.push({
        page: page.id,
        heading: section.id,
        title: section.title,
        sub: lede,
        group: index === 0 ? page.group : page.title,
        text: section.text.replace(/\s+/g, " ").trim(),
      }),
    );
  }
  return entries;
}

/** The words around a match in body text. */
function snippet(text: string, needle: string): string | null {
  const at = text.toLowerCase().indexOf(needle);
  if (at < 0) return null;
  let from = Math.max(0, at - 44);
  let to = Math.min(text.length, at + needle.length + 64);
  if (from > 0) from = text.indexOf(" ", from) + 1 || from;
  if (to < text.length) to = text.lastIndexOf(" ", to) > at + needle.length ? text.lastIndexOf(" ", to) : to;
  return `${from > 0 ? "… " : ""}${text.slice(from, to)}${to < text.length ? " …" : ""}`;
}

function search(index: Entry[], query: string): Entry[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return index.filter((entry) => entry.heading === null).slice(0, MAX_HITS);
  const rank = (entry: Entry) =>
    entry.title.toLowerCase().includes(needle) ? (entry.heading === null ? 0 : 1) : `${entry.sub} ${entry.group}`.toLowerCase().includes(needle) && entry.heading === null ? 2 : 3;
  return index
    .filter((entry) => `${entry.title} ${entry.heading === null ? entry.sub : ""} ${entry.group} ${entry.text}`.toLowerCase().includes(needle))
    .map((entry, position) => ({ entry, position, score: rank(entry) }))
    .sort((a, b) => a.score - b.score || a.position - b.position)
    .slice(0, MAX_HITS)
    .map(({ entry }) => {
      const inTitle = `${entry.title} ${entry.heading === null ? entry.sub : ""}`.toLowerCase().includes(needle);
      return inTitle ? entry : { ...entry, sub: snippet(entry.text, needle) ?? entry.sub };
    });
}

export function Palette({
  open,
  pages,
  ctx,
  onClose,
  onPick,
}: {
  open: boolean;
  pages: Page[];
  ctx: Ctx;
  onClose: () => void;
  onPick: (page: string, heading: string | null) => void;
}) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const [index, setIndex] = useState<Entry[] | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const fallback = useMemo(() => titles(pages, ctx), [pages, ctx]);

  // render the pages for the index the first time the palette opens, and again when the data changes
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    void buildIndex(pages, ctx).then(
      (entries) => !cancelled && setIndex(entries),
      () => undefined,
    );
    return () => {
      cancelled = true;
    };
  }, [open, pages, ctx]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setSelected(0);
    input.current?.focus();
  }, [open]);

  const hits = useMemo(() => search(index ?? fallback, query), [index, fallback, query]);
  const at = clamp(selected, 0, Math.max(0, hits.length - 1));

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (event.key === "Tab") {
        // one field, one list: focus stays in the field while the palette is open
        event.preventDefault();
        input.current?.focus();
      } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        setSelected(clamp(at + (event.key === "ArrowDown" ? 1 : -1), 0, Math.max(0, hits.length - 1)));
      } else if (event.key === "Enter") {
        const hit = hits[at];
        if (!hit) return;
        event.preventDefault();
        onPick(hit.page, hit.heading);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, hits, at, onClose, onPick]);

  useEffect(() => {
    if (open) list.current?.querySelector(".pal-item.is-on")?.scrollIntoView({ block: "nearest" });
  }, [open, at, hits]);

  if (typeof document === "undefined") return null;
  return createPortal(
    <div
      className={`pal${open ? " is-open" : ""}`}
      role="dialog"
      aria-modal="true"
      aria-label="Search docs"
      aria-hidden={!open}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="pal-box">
        <div className="pal-in">
          <Icon name="search" />
          <input
            ref={input}
            value={query}
            placeholder="Search the docs"
            autoComplete="off"
            spellCheck={false}
            aria-label="Search the docs"
            aria-controls="pal-list"
            aria-activedescendant={hits[at] ? `pal-hit-${at}` : undefined}
            onChange={(event) => {
              setQuery(event.target.value);
              setSelected(0);
            }}
          />
          <span className="kbd">esc</span>
        </div>
        <div className="pal-list" id="pal-list" ref={list} role="listbox" aria-label="Results">
          {hits.length ? (
            hits.map((hit, position) => (
              <button
                key={`${hit.page}#${hit.heading ?? ""}`}
                id={`pal-hit-${position}`}
                type="button"
                role="option"
                tabIndex={-1}
                aria-selected={position === at}
                className={`pal-item${position === at ? " is-on" : ""}`}
                onPointerMove={() => position !== at && setSelected(position)}
                onClick={() => onPick(hit.page, hit.heading)}
              >
                <span>
                  <b>{hit.title}</b>
                  <span>{hit.sub}</span>
                </span>
                <i>{hit.group}</i>
              </button>
            ))
          ) : (
            <div className="empty" style={{ border: 0, padding: "34px 20px" }}>
              <b>Nothing matches “{query}”</b>
              Try “scoring”, “seal”, “api” or “burn”.
            </div>
          )}
        </div>
        <div className="pal-foot">
          <span>
            <span className="kbd">↑</span> <span className="kbd">↓</span> move
          </span>
          <span>
            <span className="kbd">↵</span> open
          </span>
        </div>
      </div>
    </div>,
    document.body,
  );
}
