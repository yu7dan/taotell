import type { ReactNode } from "react";

export function Card({
  title,
  meta,
  tone,
  children,
  as: Tag = "section",
  id,
}: {
  title?: ReactNode;
  meta?: ReactNode;
  tone?: "surface" | "accent";
  children: ReactNode;
  as?: "section" | "article" | "div" | "li";
  id?: string;
}) {
  const className = `card${tone ? ` card--${tone}` : ""}`;
  return (
    <Tag className={className} id={id}>
      {title || meta ? (
        <div className="card__head">
          {title ? <h3>{title}</h3> : null}
          {meta ? <span className="card__meta">{meta}</span> : null}
        </div>
      ) : null}
      {children}
    </Tag>
  );
}
