import Link from "next/link";

import { live, type Cta } from "@/lib/routes";

export function CtaRow({ items }: { items: Cta[] }) {
  return (
    <div className="ctas">
      {live(items).map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className={`button${item.primary ? " button--primary" : ""}`}
        >
          <span>
            {item.label}
            <span className="button__hint">{item.hint}</span>
          </span>
        </Link>
      ))}
    </div>
  );
}
