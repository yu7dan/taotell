import type { ReactNode } from "react";

export type PillTone = "neutral" | "accent" | "warn" | "danger" | "quiet";

export function Pill({ tone = "neutral", children }: { tone?: PillTone; children: ReactNode }) {
  return <span className={`pill${tone === "neutral" ? "" : ` pill--${tone}`}`}>{children}</span>;
}

/** Lifecycle state -> pill tone. Unknown states stay neutral instead of guessing. */
export function statusTone(status: string): PillTone {
  switch (status) {
    case "open":
      return "accent";
    case "locked":
    case "resolving":
      return "warn";
    case "resolved":
      return "accent";
    case "void":
      return "danger";
    default:
      return "neutral";
  }
}
