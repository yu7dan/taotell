import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Link, REPO, useApp } from "../../lib/app";
import { dataUrl, nameOf, useData, useEvidence, useJson, useSubnets, type Source } from "../../lib/data";
import { Icon } from "../../ui/icons";
import { BUILD } from "./build";
import { ledeOf, type BundleConfig, type Ctx, type Group, type Page } from "./kit";
import { Palette } from "./palette";
import { PROTOCOL } from "./protocol";
import { START } from "./start";

/* The documentation section: sidebar · article · on this page.
   Every page is /docs/<id>; a section is /docs/<id>#<heading-id>. */

const PAGES: Page[] = [...START, ...PROTOCOL, ...BUILD];
const GROUPS: Group[] = ["Start here", "Protocol", "Build and verify"];
/** The subnet the API's own source comments use; shown only until the live round has loaded. */
const EXAMPLE_NETUID = 64;

const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);

export function Docs({ slug }: { slug: string }) {
  const data = useData();
  const { navigate, sourceParam } = useApp();
  const evidence = useEvidence();
  const liveSubnets = useSubnets("live");
  const configSource: Source = data.live ? "live" : data.source;
  const config = useJson<BundleConfig>(dataUrl(configSource, "bundle/config.json"), false);

  const page = PAGES.find((item) => item.id === slug) ?? PAGES[0];
  const position = PAGES.indexOf(page);
  const previous = PAGES[position - 1];
  const next = PAGES[position + 1];

  const { source, summary, live, replay, names } = data;
  const ctx = useMemo<Ctx>(() => {
    const scoredSource: Source | null = summary.epoch ? source : replay?.epoch ? "replay" : live?.epoch ? "live" : null;
    const scored = scoredSource === null ? null : scoredSource === source ? summary : scoredSource === "replay" ? replay : live;
    // the example subnet: the one with the most emission in the latest live round
    const latest = live?.rounds.at(-1)?.index;
    const pool = (liveSubnets.data?.subnets ?? []).filter((row) => latest === undefined || row.round === latest);
    const emission = (row: (typeof pool)[number]) => Number(row.families["tao_in_emission:86400"]?.base_value ?? row.families["tao_in_emission:21600"]?.base_value ?? 0);
    const top = pool.reduce<(typeof pool)[number] | null>((best, row) => (best === null || emission(row) > emission(best) ? row : best), null);
    const base = top?.families["moving_price:86400"]?.base_value;
    const netuid = top?.netuid ?? EXAMPLE_NETUID;
    return {
      source,
      summary,
      live,
      replay,
      scored,
      scoredSource,
      names,
      evidence,
      config: config.data,
      liveSubnets: { data: liveSubnets.data?.subnets ?? null, error: liveSubnets.error },
      origin: window.location.origin,
      example: { netuid, name: nameOf(names, netuid), level: base ? Number((Number(base) / 1e9).toPrecision(3)) : null },
    };
  }, [source, summary, live, replay, names, evidence, config.data, liveSubnets.data, liveSubnets.error]);

  /* ---- palette ---- */
  const [palette, setPalette] = useState(false);
  // on a phone the page list folds away so the article is the first thing on screen
  const [menu, setMenu] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const closePalette = useCallback(() => {
    setPalette(false);
    opener.current?.focus({ preventScroll: true });
  }, []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((value) => !value);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  const pick = useCallback(
    (id: string, heading: string | null) => {
      setPalette(false);
      navigate(`/docs/${id}${sourceParam ? `?source=${sourceParam}` : ""}${heading ? `#${heading}` : ""}`);
    },
    [navigate, sourceParam],
  );

  /* ---- article, "on this page" ---- */
  const body = useMemo(() => page.body(ctx), [page, ctx]);
  const article = useRef<HTMLElement>(null);
  const [toc, setToc] = useState<{ id: string; text: string }[]>([]);
  const [active, setActive] = useState<string | null>(null);

  useEffect(() => {
    const heads = [...(article.current?.querySelectorAll<HTMLElement>("h2[id]") ?? [])].map((node) => ({ id: node.id, text: (node.textContent ?? "").replace(/^\s*#/, "").trim() }));
    setToc((current) => (current.map((item) => `${item.id}\n${item.text}`).join("\n") === heads.map((item) => `${item.id}\n${item.text}`).join("\n") ? current : heads));
  }, [body]);

  const tocKey = toc.map((item) => item.id).join(",");
  useEffect(() => {
    setActive(null);
    const nodes = tocKey ? tocKey.split(",").map((id) => document.getElementById(id)).filter((node): node is HTMLElement => node !== null) : [];
    if (!nodes.length) return;
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach((entry) => {
          if (entry.isIntersecting) setActive(entry.target.id);
        }),
      { rootMargin: "-80px 0px -65% 0px" },
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [tocKey, page.id]);

  // a link to a section opens at that section
  useEffect(() => {
    const hash = window.location.hash.slice(1);
    if (hash) document.getElementById(hash)?.scrollIntoView({ block: "start" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page.id]);

  useEffect(() => {
    const before = document.title;
    document.title = `${page.title} · TaoTell docs`;
    return () => {
      document.title = before;
    };
  }, [page.title]);

  // keep the current page visible in a sidebar that scrolls on its own
  const side = useRef<HTMLElement>(null);
  useEffect(() => {
    const box = side.current;
    const link = box?.querySelector<HTMLElement>("a.sl.is-on");
    if (!box || !link || box.scrollHeight <= box.clientHeight) return;
    const top = link.offsetTop;
    if (top < box.scrollTop || top + link.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = Math.max(0, top - box.clientHeight / 2);
  }, [page.id]);

  return (
    <main className="wrap-wide docs">
      <aside className="side" ref={side} aria-label="Documentation">
        <button type="button" className="field search" ref={opener} aria-haspopup="dialog" aria-expanded={palette} aria-keyshortcuts="Meta+K Control+K" onClick={() => setPalette(true)}>
          <Icon name="search" />
          <span className="ph">Search docs</span>
          <span className="kbd">{isMac ? "⌘K" : "Ctrl K"}</span>
        </button>
        <button type="button" className="side-toggle" aria-expanded={menu} onClick={() => setMenu((value) => !value)}>
          <span>
            <i>{page.group}</i>
            {page.title}
          </span>
          <Icon name="chevron" />
        </button>
        <div className={`side-list${menu ? " is-open" : ""}`} onClick={() => setMenu(false)}>
        {GROUPS.map((group) => (
          <div key={group} style={{ display: "contents" }}>
            <h4>{group}</h4>
            {PAGES.filter((item) => item.group === group).map((item) => (
              <Link key={item.id} className={`sl${item.id === page.id ? " is-on" : ""}`} to={`/docs/${item.id}`} current={item.id === page.id}>
                {item.title}
              </Link>
            ))}
          </div>
        ))}
        <hr />
        <Link className="ext" to="/app">
          <Icon name="grid" />
          Open the app
        </Link>
        <Link className="ext" to={REPO}>
          <Icon name="github" />
          Star on GitHub
        </Link>
        </div>
      </aside>

      <article className="doc" key={page.id} ref={article}>
        <div className="crumb">
          Docs <span>/</span> {page.group} <span>/</span> <b>{page.title}</b>
        </div>
        <h1>{page.title}</h1>
        <p className="lede">{ledeOf(page, ctx)}</p>
        <div style={{ height: 28 }} />
        {body}
        <div className="pn">
          {previous ? (
            <Link to={`/docs/${previous.id}`}>
              <span>Previous</span>
              <b>{previous.title}</b>
            </Link>
          ) : (
            <span />
          )}
          {next && (
            <Link className="nx" to={`/docs/${next.id}`}>
              <span>Next</span>
              <b>{next.title}</b>
            </Link>
          )}
        </div>
        <div className="doc-foot">
          <span>{page.data ? "Numbers on this page are read from the published read model." : ""}</span>
          <Link to={`${REPO}/blob/main/portal/src/pages/docs/${page.file}`}>Edit this page on GitHub →</Link>
        </div>
      </article>

      <nav className="toc" aria-label="On this page">
        {toc.length > 0 && (
          <>
            <h5>On this page</h5>
            {toc.map((item) => (
              <a key={item.id} href={`#${item.id}`} className={item.id === active ? "is-on" : undefined} aria-current={item.id === active ? "location" : undefined}>
                {item.text}
              </a>
            ))}
          </>
        )}
      </nav>

      <Palette open={palette} pages={PAGES} ctx={ctx} onClose={closePalette} onPick={pick} />
    </main>
  );
}
