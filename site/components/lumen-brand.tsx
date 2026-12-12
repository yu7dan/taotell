import Link from "next/link";

/** The TaoTell circle mark, the same one the Lumen homepage ships: a gradient
 * ring with an amber core. `markId` keeps the gradient's id unique when the
 * mark appears twice on one page (nav and footer).
 *
 * `/` is the static Lumen document, not a Next route, so a link home is a
 * plain anchor: it loads the page instead of prefetching an RSC payload that
 * does not exist. Every other target is a Next route and keeps client routing. */
export function LumenBrand({
  href = "/",
  label = "TaoTell home",
  markId = "lumen-mark",
}: {
  href?: string;
  label?: string;
  markId?: string;
}) {
  const mark = (
    <>
      <svg className="lumen-brand__mark" viewBox="0 0 32 32" fill="none" aria-hidden="true">
        <circle cx="16" cy="16" r="11.5" stroke={`url(#${markId})`} strokeWidth="2.4" />
        <circle cx="16" cy="16" r="4.2" fill="#ff6a2b" />
        <defs>
          <linearGradient id={markId} x1="4" y1="4" x2="28" y2="28">
            <stop stopColor="#fff" />
            <stop offset="1" stopColor="#ff6a2b" />
          </linearGradient>
        </defs>
      </svg>
      <span className="lumen-brand__word">TaoTell</span>
    </>
  );
  if (href === "/") {
    return (
      <a className="lumen-brand" href={href} aria-label={label}>
        {mark}
      </a>
    );
  }
  return (
    <Link className="lumen-brand" href={href} aria-label={label}>
      {mark}
    </Link>
  );
}
