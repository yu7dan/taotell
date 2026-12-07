"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { DOCS_ROUTES } from "@/lib/routes";

/** The docs sidebar. It lists all ten documentation routes on every docs page,
 * so a reader can reach the whole set in one click. */
export function DocsNav() {
  const pathname = usePathname() ?? "/docs";
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return (
    <nav className="docs__nav" aria-label="Documentation">
      <p className="docs__nav-title">Documentation</p>
      <ul>
        {DOCS_ROUTES.map((route) => (
          <li key={route.href}>
            <Link href={route.href} aria-current={here === route.href ? "page" : undefined}>
              {route.label}
            </Link>
          </li>
        ))}
      </ul>
      <p className="docs__nav-title">Trust</p>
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
      </ul>
    </nav>
  );
}
