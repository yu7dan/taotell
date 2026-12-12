import Link from "next/link";

/** The TaoTell mark: the approved D1 eye with an orange star, served as a
 * transparent PNG (`/assets/eye-mark.png`, 340x223) and drawn at its display
 * size by `lumen.css`, so the nav and the footer never stretch it.
 *
 * `/` is the static Lumen document, not a Next route, so a link home is a
 * plain anchor: it loads the page instead of prefetching an RSC payload that
 * does not exist. Every other target is a Next route and keeps client routing. */
export function LumenBrand({
  href = "/",
  label = "TaoTell home",
}: {
  href?: string;
  label?: string;
}) {
  const mark = (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        className="lumen-brand__mark"
        src="/assets/eye-mark.png"
        alt=""
        width={64}
        height={42}
      />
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
