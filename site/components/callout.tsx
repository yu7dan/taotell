import type { ReactNode } from "react";

export function Callout({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "warn" | "danger" | "plain";
  title?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className={`callout${tone === "plain" ? "" : ` callout--${tone}`}`} role="note">
      {title ? <p className="callout__title">{title}</p> : null}
      {children}
    </div>
  );
}
