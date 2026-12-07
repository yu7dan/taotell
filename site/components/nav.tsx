"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { live, NAV_ITEMS } from "@/lib/routes";

/** Renders only routes that are live at this milestone (design/site-v2.md §3). */
export function Nav() {
  const pathname = usePathname() ?? "/";
  const here = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return (
    <nav className="nav" aria-label="Main">
      {live(NAV_ITEMS).map((item) => (
        <Link
          key={item.href}
          href={item.href}
          aria-current={here === item.href || here.startsWith(`${item.href}/`) ? "page" : undefined}
        >
          {item.label}
        </Link>
      ))}
    </nav>
  );
}
