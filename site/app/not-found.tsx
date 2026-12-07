import Link from "next/link";

export default function NotFound() {
  return (
    <div className="stack-lg" data-page="not-found">
      <section className="stack">
        <span className="eyebrow">404</span>
        <h1>That page is not here</h1>
        <p className="lede">
          The link may be from an older build. Everything the site publishes is reachable from the
          board, the track record and the mechanism page.
        </p>
        <div className="ctas">
          <Link className="button button--primary" href="/board">
            <span>
              Open the board
              <span className="button__hint">every question, by wave</span>
            </span>
          </Link>
          <Link className="button" href="/how-it-works">
            <span>
              How it works
              <span className="button__hint">commit to weights</span>
            </span>
          </Link>
          <Link className="button" href="/docs/quickstart">
            <span>
              Miner quickstart
              <span className="button__hint">zero to a submission</span>
            </span>
          </Link>
        </div>
      </section>
    </div>
  );
}
