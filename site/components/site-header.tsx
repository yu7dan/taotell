"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { HEADER_GROUPS, live, REPO_URL, sectionFor } from "@/lib/routes";

/** Pages that belong to a header section without sitting on its menu. */
const EXTRA_SECTION: Record<string, string> = {
  "/how-it-works": "Product",
  "/glossary": "About",
  "/legal": "About",
};

function currentSection(pathname: string): string | null {
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (here.startsWith("/questions/")) return "Product";
  return sectionFor(here) ?? EXTRA_SECTION[here] ?? null;
}

function isCurrent(pathname: string, href: string): boolean {
  const clean = href.split("#")[0];
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return here === clean || here.startsWith(`${clean}/`);
}

function slug(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, "-");
}

/** The one site header — the same component on every route, including /docs:
 * logo and wordmark, Product and About menus, the Docs link and GitHub.
 *
 * It is a client component only because the menus and the mobile drawer need
 * state. A group is a real link plus a toggle; the menu opens on hover or
 * click, steps with the arrow keys, and closes on Escape or a click outside.
 * Only the active section's 2px marker differs between routes. */
export function SiteHeader() {
  const pathname = usePathname() ?? "/";
  const active = currentSection(pathname);
  const [openMenu, setOpenMenu] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const navRef = useRef<HTMLElement>(null);
  const menuButtons = useRef(new Map<string, HTMLButtonElement>());
  const closeTimer = useRef<number>(0);

  // A route change closes everything: the drawer must not survive navigation.
  useEffect(() => {
    setOpenMenu(null);
    setDrawerOpen(false);
  }, [pathname]);

  // Escape closes the menu or the drawer; a click outside the nav closes menus.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (openMenu) {
        const button = menuButtons.current.get(openMenu);
        setOpenMenu(null);
        button?.focus();
      }
      setDrawerOpen(false);
    };
    const onPointer = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (target && navRef.current?.contains(target)) return;
      setOpenMenu(null);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPointer);
      window.clearTimeout(closeTimer.current);
    };
  }, [openMenu]);

  // A menu opens below its group; the right-most group's menu would reach past
  // the viewport, so it flips to open leftward. Measured before first paint of
  // the menu, and re-measured on resize, because a menu that is merely hidden
  // still contributes to the document's scroll width.
  useEffect(() => {
    const align = () => {
      const menus = navRef.current?.querySelectorAll<HTMLElement>(".site-menu");
      menus?.forEach((menu) => {
        menu.dataset.align = "left";
        const rect = menu.getBoundingClientRect();
        if (rect.right > window.innerWidth - 12) menu.dataset.align = "right";
      });
    };
    align();
    window.addEventListener("resize", align);
    return () => window.removeEventListener("resize", align);
  }, [pathname]);

  // The drawer covers the page, so the page behind it must not scroll.
  useEffect(() => {
    if (!drawerOpen) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.body.style.overflow = previous;
    };
  }, [drawerOpen]);

  const openWithFocus = (title: string) => {
    setOpenMenu(title);
    window.requestAnimationFrame(() => {
      const menu = document.getElementById(`site-menu-${slug(title)}`);
      menu?.querySelector<HTMLElement>("a")?.focus();
    });
  };

  const onGroupKeyDown = (event: React.KeyboardEvent, title: string, open: boolean) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      openWithFocus(title);
    } else if (open && (event.key === "Home" || event.key === "End")) {
      event.preventDefault();
      const links = Array.from(
        document.querySelectorAll<HTMLElement>(`#site-menu-${slug(title)} a`),
      );
      (event.key === "Home" ? links[0] : links[links.length - 1])?.focus();
    }
  };

  const onMenuKeyDown = (event: React.KeyboardEvent, title: string) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpenMenu(null);
      menuButtons.current.get(title)?.focus();
      return;
    }
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const links = Array.from(
      document.querySelectorAll<HTMLElement>(`#site-menu-${slug(title)} a`),
    );
    if (links.length === 0) return;
    const index = links.findIndex((link) => link === document.activeElement);
    const next =
      event.key === "ArrowDown"
        ? (index + 1 + links.length) % links.length
        : (index - 1 + links.length) % links.length;
    links[next]?.focus();
  };

  return (
    <header className="site-header" data-active-section={active ?? undefined}>
      <div className="site-header__bar">
        {/* The root is the static Lumen document, not a Next route: a plain
            anchor loads it, where a Link would prefetch a payload that is not built. */}
        <a href="/" className="site-brand" aria-label="TaoTell home">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="site-brand__logo" src="/assets/logo.svg" alt="" width={28} height={28} />
          <span className="site-brand__word">TaoTell</span>
        </a>

        <nav className="site-nav" aria-label="Main" ref={navRef}>
          <ul className="site-nav__list">
            {HEADER_GROUPS.map((group) => {
              const items = live(group.items ?? []);
              const groupActive = active === group.title;
              const id = `site-menu-${slug(group.title)}`;
              if (items.length === 0) {
                return (
                  <li key={group.title} className="site-nav__item">
                    <Link
                      href={group.href}
                      className="site-nav__link"
                      data-active={groupActive ? "true" : undefined}
                      aria-current={groupActive ? "page" : undefined}
                    >
                      {group.title}
                    </Link>
                  </li>
                );
              }
              const open = openMenu === group.title;
              return (
                <li
                  key={group.title}
                  className="site-nav__item site-nav__group"
                  data-active={groupActive ? "true" : undefined}
                  data-open={open ? "true" : undefined}
                  onMouseEnter={() => {
                    window.clearTimeout(closeTimer.current);
                    setOpenMenu(group.title);
                  }}
                  onMouseLeave={() => {
                    closeTimer.current = window.setTimeout(() => setOpenMenu(null), 120);
                  }}
                  onBlur={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget as Node | null)) {
                      setOpenMenu(null);
                    }
                  }}
                >
                  <span className="site-nav__groupHead">
                    <Link
                      href={group.href}
                      className="site-nav__link"
                      data-active={groupActive ? "true" : undefined}
                      aria-current={isCurrent(pathname, group.href) ? "page" : undefined}
                      onKeyDown={(event) => onGroupKeyDown(event, group.title, open)}
                    >
                      {group.title}
                    </Link>
                    <button
                      type="button"
                      className="site-nav__toggle"
                      data-active={groupActive ? "true" : undefined}
                      ref={(node) => {
                        if (node) menuButtons.current.set(group.title, node);
                        else menuButtons.current.delete(group.title);
                      }}
                      aria-expanded={open}
                      aria-controls={id}
                      aria-label={`${group.title} menu`}
                      onClick={() => setOpenMenu(open ? null : group.title)}
                      onKeyDown={(event) => onGroupKeyDown(event, group.title, open)}
                    >
                      <svg
                        className="site-nav__chevron"
                        viewBox="0 0 10 6"
                        width="10"
                        height="6"
                        aria-hidden="true"
                      >
                        <path
                          d="M1 1l4 4 4-4"
                          fill="none"
                          stroke="currentColor"
                          strokeWidth="1.4"
                        />
                      </svg>
                    </button>
                  </span>
                  <ul
                    className="site-menu"
                    id={id}
                    data-open={open ? "true" : undefined}
                    onKeyDown={(event) => onMenuKeyDown(event, group.title)}
                  >
                    {items.map((item) => (
                      <li key={item.href}>
                        <Link
                          href={item.href}
                          aria-current={isCurrent(pathname, item.href) ? "page" : undefined}
                          onClick={() => setOpenMenu(null)}
                        >
                          <span className="site-menu__label">{item.label}</span>
                          {item.hint ? <span className="site-menu__hint">{item.hint}</span> : null}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </li>
              );
            })}
            <li className="site-nav__item site-nav__item--icon">
              <a
                className="site-nav__icon"
                href={REPO_URL}
                rel="noreferrer"
                target="_blank"
                aria-label="TaoTell on GitHub"
              >
                <svg viewBox="0 0 16 16" width="18" height="18" aria-hidden="true">
                  <path
                    fill="currentColor"
                    d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z"
                  />
                </svg>
              </a>
            </li>
          </ul>
        </nav>

        <button
          type="button"
          className="site-burger"
          aria-expanded={drawerOpen}
          aria-controls="site-drawer"
          aria-label={drawerOpen ? "Close menu" : "Open menu"}
          onClick={() => setDrawerOpen((open) => !open)}
        >
          <span className="site-burger__box" aria-hidden="true">
            <i />
            <i />
            <i />
          </span>
          <span className="site-burger__label">{drawerOpen ? "Close" : "Menu"}</span>
        </button>
      </div>

      <div className="site-drawer" id="site-drawer" data-open={drawerOpen ? "true" : undefined}>
        <nav className="site-drawer__nav" aria-label="Site">
          {HEADER_GROUPS.map((group) => {
            const items = live(group.items ?? []);
            return (
              <div className="site-drawer__group" key={group.title}>
                <Link
                  href={group.href}
                  className="site-drawer__title"
                  data-active={active === group.title ? "true" : undefined}
                  aria-current={active === group.title ? "page" : undefined}
                  onClick={() => setDrawerOpen(false)}
                >
                  {group.title}
                </Link>
                {items.length > 0 ? (
                  <ul>
                    {items
                      .filter((item) => item.href !== group.href)
                      .map((item) => (
                        <li key={item.href}>
                          <Link
                            href={item.href}
                            aria-current={isCurrent(pathname, item.href) ? "page" : undefined}
                            onClick={() => setDrawerOpen(false)}
                          >
                            {item.label}
                          </Link>
                        </li>
                      ))}
                  </ul>
                ) : null}
              </div>
            );
          })}
          <div className="site-drawer__group">
            <a className="site-drawer__title" href={REPO_URL} rel="noreferrer" target="_blank">
              GitHub
            </a>
            <p className="site-drawer__note">Read-only testnet · no funds</p>
          </div>
        </nav>
      </div>
    </header>
  );
}
