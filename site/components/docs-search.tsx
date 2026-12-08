"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { DOCS_ROUTES } from "@/lib/routes";

const LIST_ID = "docs-search-results";

const normalize = (value: string) =>
  value
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "");

/** Client-side docs search over `DOCS_ROUTES`: title, hint and the page's
 * h1/section keywords. No network call, no index fetch, no page shift.
 *
 * The result list is an absolutely positioned popover inside the 56px docs
 * header; at narrow widths it pins to the viewport so it cannot overflow. */
export function DocsSearch() {
  const router = useRouter();
  const pathname = usePathname() ?? "/docs";
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const wrapRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const results = useMemo(() => {
    const terms = normalize(query.trim()).split(/\s+/).filter(Boolean);
    if (terms.length === 0) return [];
    return DOCS_ROUTES.filter((route) => {
      const haystack = normalize(
        [route.label, route.hint ?? "", route.keywords ?? ""].join(" "),
      );
      return terms.every((term) => haystack.includes(term));
    });
  }, [query]);

  const showing = open && query.trim().length > 0;

  // A route change closes the popover, whether the change came from a result,
  // from Enter or from the sidebar.
  useEffect(() => {
    setOpen(false);
    setQuery("");
    setActive(-1);
  }, [pathname]);

  // A click outside the field closes it without stealing focus.
  useEffect(() => {
    if (!showing) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [showing]);

  const go = (href: string) => {
    setOpen(false);
    setQuery("");
    setActive(-1);
    router.push(href);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      if (showing) {
        event.preventDefault();
        setOpen(false);
        setActive(-1);
      }
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      if (!showing) {
        setOpen(true);
        setActive(0);
        return;
      }
      setActive((index) => Math.min(index + 1, results.length - 1));
      return;
    }
    if (event.key === "ArrowUp") {
      if (!showing) return;
      event.preventDefault();
      setActive((index) => Math.max(index - 1, 0));
      return;
    }
    if (event.key === "Enter") {
      event.preventDefault();
      const target = results[active >= 0 ? active : 0];
      if (target) go(target.href);
      return;
    }
    if (event.key === "Tab") setOpen(false);
  };

  const onQueryChange = (value: string) => {
    setQuery(value);
    setOpen(value.trim().length > 0);
    setActive(-1);
  };

  return (
    <div className="docs-search" ref={wrapRef}>
      <form
        className="docs-header__search"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const target = results[active >= 0 ? active : 0];
          if (target) go(target.href);
        }}
      >
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.4" />
          <path d="M10.4 10.4L14 14" stroke="currentColor" strokeWidth="1.4" />
        </svg>
        <input
          ref={inputRef}
          type="search"
          name="q"
          value={query}
          autoComplete="off"
          placeholder="Search docs"
          aria-label="Search documentation"
          role="combobox"
          aria-expanded={showing}
          aria-haspopup="listbox"
          aria-controls={LIST_ID}
          aria-autocomplete="list"
          aria-activedescendant={
            showing && active >= 0 && results[active]
              ? `${LIST_ID}-${active}`
              : undefined
          }
          onChange={(event) => onQueryChange(event.target.value)}
          onFocus={() => {
            if (query.trim()) setOpen(true);
          }}
          onKeyDown={onKeyDown}
        />
        <button type="submit" className="sr-only">
          Search docs
        </button>
      </form>

      {showing ? (
        <div className="docs-search__pop" id={LIST_ID} role="listbox" aria-label="Docs results">
          {results.length === 0 ? (
            <p className="docs-search__empty" role="status">
              No docs page matches “{query.trim()}”.
            </p>
          ) : (
            results.map((route, index) => (
              <Link
                key={route.href}
                id={`${LIST_ID}-${index}`}
                className="docs-search__item"
                href={route.href}
                role="option"
                aria-selected={index === active}
                onMouseEnter={() => setActive(index)}
                onClick={() => {
                  setOpen(false);
                  setQuery("");
                }}
              >
                <span className="docs-search__label">{route.label}</span>
                <span className="docs-search__hint">{route.hint}</span>
              </Link>
            ))
          )}
        </div>
      ) : null}
    </div>
  );
}
