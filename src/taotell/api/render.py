"""HTML rendering for the static read-only site.

No framework, no CDN, no client-side fetch: every page is a function of the same
view dictionaries the JSON API returns. Charts are inline SVG so the site works
from ``file://`` and from any static host.
"""

from __future__ import annotations

import re
from html import escape
from typing import Any

from . import views
from .dataset import Dataset, parse_utc

_CODE_RE = re.compile(r"`([^`]+)`")

NAV = [
    ("index.html", "Board"),
    ("track-record.html", "Track record"),
    ("how-it-works.html", "How it works"),
]


def esc(value: Any) -> str:
    return escape("" if value is None else str(value), quote=True)


def code(text: Any) -> str:
    """Escape, then turn ``backtick spans`` into <code>."""
    escaped = esc(text)
    return _CODE_RE.sub(lambda match: f"<code>{match.group(1)}</code>", escaped)


def short_hotkey(hotkey: str) -> str:
    if len(hotkey) <= 14:
        return hotkey
    return f"{hotkey[:6]}…{hotkey[-4:]}"


def pct(value: float | None) -> str:
    return "--" if value is None else f"{round(value * 100)}%"


def fmt(value: float | None, digits: int = 4) -> str:
    return "--" if value is None else f"{value:.{digits}f}"


# --- shell ------------------------------------------------------------------


def banner_html(label: str | None) -> str:
    """A visible build label; normal builds emit nothing."""
    if not label:
        return ""
    return (
        f'<div class="banner" role="note">'
        f"<strong>{esc(label)}</strong>"
        f"<span>Labelled build: these numbers are not production subnet data. "
        f"Check the label and the data source before citing them.</span>"
        f"</div>"
    )


def page(
    *, title: str, prefix: str, active: str, body: str, footer: str, banner: str | None = None
) -> str:
    nav = "".join(
        f'<a href="{prefix}{href}"'
        + (' aria-current="page"' if href == active else "")
        + f">{esc(label)}</a>"
        for href, label in NAV
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="icon" type="image/svg+xml" href="{prefix}assets/logo.svg">
<link rel="icon" sizes="512x512" href="{prefix}assets/logo.png">
<link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
<div class="wrap">
{banner_html(banner)}<header class="site">
  <a class="brand" href="{prefix}index.html"><img class="brand-mark" src="{prefix}assets/logo.svg" alt="" width="28" height="28">TaoTell</a>
  <nav class="tabs" aria-label="Sections">{nav}</nav>
  <span class="badge">testnet · NetUID 674</span>
</header>
<main id="main">
{body}
</main>
<footer class="site">{footer}</footer>
</div>
</body>
</html>
"""


REPO_URL = "https://github.com/yu7dan/taotell"
EVIDENCE_URL = "https://github.com/yu7dan/taotell/tree/main/docs/evidence"
SITE_URL = "https://taotell-site.vercel.app"

FOOTER_LINKS = [
    (REPO_URL, "GitHub"),
    (EVIDENCE_URL, "Evidence"),
    (SITE_URL, "Vercel"),
]


def footer_text(generated: str | None, updated_at: str | None) -> str:
    parts = ["Read-only board · testnet · no funds, no custody, no order book."]
    if updated_at:
        parts.append(f"Newest record {updated_at}.")
    if generated:
        parts.append(f"Page generated {generated}.")
    parts.append("Built from the JSON record store with scripts/build_site.py.")
    links = "".join(
        f'<a href="{esc(url)}" rel="noopener">{esc(label)}</a>' for url, label in FOOTER_LINKS
    )
    spans = "".join(f"<span>{esc(part)}</span>" for part in parts)
    return f'<nav class="foot-links" aria-label="Project links">{links}</nav>{spans}'


def category_chip(row: dict[str, Any]) -> str:
    slug = esc(row.get("category_slug") or "other")
    return f'<span class="chip cat-{slug}">{esc(row.get("category_label") or "")}</span>'


def cta_row(prefix: str) -> str:
    return (
        '<nav class="cta-row" aria-label="Next steps">'
        f'<a class="button" href="{prefix}how-it-works.html#mechanism">How it works</a>'
        f'<a class="button ghost" href="{REPO_URL}" rel="noopener">GitHub</a>'
        f'<a class="button ghost" href="{EVIDENCE_URL}" rel="noopener">Evidence</a>'
        "</nav>"
    )


def flow_strip(prefix: str) -> str:
    href = f"{prefix}how-it-works.html#mechanism"
    items = [
        f'<a class="flow-step" href="{href}"><span class="flow-num">1</span>Commit</a>',
        '<span class="flow-arrow" aria-hidden="true">→</span>',
        f'<a class="flow-step" href="{href}"><span class="flow-num">2</span>Reveal</a>',
        '<span class="flow-arrow" aria-hidden="true">→</span>',
        f'<a class="flow-step" href="{href}"><span class="flow-num">3</span>Settle &amp; score</a>',
    ]
    return f'<nav class="flow" aria-label="How a question settles">{"".join(items)}</nav>'


def human_time(value: Any) -> str:
    """``2026-12-17T00:00Z`` -> ``17 Dec 2026, 00:00 UTC`` (display only)."""
    parsed = parse_utc(value)
    if parsed is None:
        return str(value or "")
    return f"{parsed.day} {parsed.strftime('%b %Y')}, {parsed.strftime('%H:%M')} UTC"


def human_date(value: Any) -> str:
    """``2026-12-24`` -> ``24 Dec 2026`` (display only)."""
    parsed = parse_utc(value if "T" in str(value) else f"{value}T00:00:00Z")
    if parsed is None:
        return str(value or "")
    return f"{parsed.day} {parsed.strftime('%b %Y')}"


def human_time_short(value: Any) -> str:
    """Compact timestamp for chips: ``17 Dec, 00:00 UTC``."""
    parsed = parse_utc(value)
    if parsed is None:
        return str(value or "")
    return f"{parsed.day} {parsed.strftime('%b')}, {parsed.strftime('%H:%M')} UTC"


def time_tag(value: Any, *, date_only: bool = False) -> str:
    """Human text with the exact value kept copyable in ``datetime``/``title``."""
    raw = str(value or "")
    label = human_date(raw) if date_only else human_time(raw)
    return f'<time datetime="{esc(raw)}" title="{esc(raw)}">{esc(label)}</time>'


def time_tag_short(value: Any) -> str:
    """Chip-sized timestamp with the exact value kept in ``datetime``/``title``."""
    raw = str(value or "")
    return f'<time datetime="{esc(raw)}" title="{esc(raw)}">{esc(human_time_short(raw))}</time>'


def _wave_meta(wave: dict[str, Any]) -> str:
    parts = [f"{wave['questions']} question{'s' if wave['questions'] != 1 else ''}"]
    if wave.get("opens_at"):
        parts.append(f"opens {time_tag(wave['opens_at'])}")
    if wave.get("settles"):
        parts.append(f"settles {time_tag(wave['settles'], date_only=True)}")
    for later in wave.get("later", []):
        parts.append(f"{later['questions']} later on {time_tag(later['date'], date_only=True)}")
    return " · ".join(parts)


def evidence_strip_html(items: list[dict[str, Any]]) -> str:
    """Boundary facts on the board itself: NetUID, G1/G2, attacks, read-only."""
    if not items:
        return ""
    cells = []
    for item in items:
        label = esc(item.get("label") or "")
        detail = esc(item.get("detail") or "")
        href = item.get("href")
        kind = esc(item.get("kind") or "other")
        if href:
            cells.append(
                f'<li class="ev ev-{kind}"><a href="{esc(href)}" rel="noopener">'
                f'<span class="ev-label">{label}</span>'
                f'<span class="ev-detail">{detail}</span></a></li>'
            )
        else:
            cells.append(
                f'<li class="ev ev-{kind} ev-static"><span class="ev-label">{label}</span>'
                f'<span class="ev-detail">{detail}</span></li>'
            )
    return (
        '<ul class="evidence-strip" aria-label="Published evidence">'
        + "".join(cells)
        + "</ul>"
    )


def _qrow(row: dict[str, Any], prefix: str) -> str:
    if row["participants"]:
        probability = (
            f'<span class="prob">{esc(row["consensus_pct"])}</span>'
            '<span class="prob-cap">consensus</span>'
        )
    else:
        probability = (
            '<span class="prob prob-empty" aria-label="no consensus yet">—</span>'
            '<span class="prob-cap">no forecasts yet</span>'
        )
    return f"""<a class="qrow" href="{prefix}questions/{esc(row['id'])}.html">
  <div class="qrow-main">
    <div class="qrow-top">{category_chip(row)}<span class="qrow-closes">Closes {time_tag(row['closes_at'])}</span></div>
    <div class="qrow-title">{esc(row['title'])}</div>
  </div>
  <div class="qrow-prob">{probability}</div>
  <div class="qrow-status"><span class="status status-{esc(row['status'])}">{esc(row['status_label'])}</span></div>
</a>"""


def callout_sub_line(first_scores: dict[str, str] | None, event: dict[str, Any]) -> str:
    """The three facts a reader needs before wave 1: when scores land, and who does what."""
    first = ""
    if first_scores:
        start = parse_utc(first_scores["start"])
        end = parse_utc(first_scores["end"])
        if start is not None and end is not None and (start.month, start.year) == (end.month, end.year):
            start_tag = f'<time datetime="{esc(first_scores["start"])}" title="{esc(first_scores["start"])}">{start.day}</time>'
            end_tag = f'<time datetime="{esc(first_scores["end"])}" title="{esc(first_scores["end"])}">{end.day}</time>'
            if start.day == end.day:
                first = f"first scores {end_tag} {end.strftime('%b %Y')}"
            else:
                first = f"first scores {start_tag}–{end_tag} {end.strftime('%b %Y')}"
        else:
            first = f"first scores {time_tag(first_scores['start'], date_only=True)}–{time_tag(first_scores['end'], date_only=True)}"
    facts = [first, "miners submit with the CLI", "the web is read-only"]
    return " · ".join(part for part in facts if part)


def render_board(view: dict[str, Any], *, generated: str, banner: str | None = None, prefix: str = "") -> str:
    counts = view["counts"]
    rows = view["rows"]
    groups = view.get("groups") or []

    if rows and groups:
        sections = []
        for index, group in enumerate(groups, start=1):
            anchor = f"wave-{index}"
            sections.append(
                f"""<section class="wave-group" aria-labelledby="{anchor}">
  <header class="wave-head">
    <h2 id="{anchor}">{esc(group['label'])}</h2>
    <p class="wave-meta">{_wave_meta(group)}</p>
  </header>
  <div class="qlist">{"".join(_qrow(row, prefix) for row in group["rows"])}</div>
</section>"""
            )
        board = "".join(sections)
    else:
        board = f"""<div class="card preopen-card">
  <h2>No questions yet</h2>
  <p>This board is built from <code>data/questions/</code>. Nothing is published there yet, so
  there is no question, no consensus and no track record to show.</p>
  <ul class="plain">
    <li>When a wave opens, each question appears here with a fixed close time and a fixed settlement source.</li>
    <li>Miners commit a probability hash with the CLI before close, then reveal it after close; an unrevealed commit scores nothing.</li>
    <li>Each question settles at its own resolve time against a pinned chain block or a named exchange candle, then is scored by Brier.</li>
  </ul>
  {cta_row(prefix)}
</div>"""

    stats = f"""<dl class="stats">
  <div><dt>Scheduled</dt><dd>{counts['scheduled']}</dd></div>
  <div><dt>Open</dt><dd>{counts['open']}</dd></div>
  <div><dt>Locked</dt><dd>{counts['locked']}</dd></div>
  <div><dt>Settled</dt><dd>{counts['settled']}</dd></div>
  <div><dt>Miners</dt><dd>{counts['miners']}</dd></div>
  <div><dt>Forecasts</dt><dd>{counts['forecasts']}</dd></div>
</dl>"""

    callout = ""
    event = view.get("next_event")
    if event:
        kicker = {"upcoming": "Pre-open", "open": "Open now", "settled": "Settled"}.get(
            str(event.get("kind")), "Status"
        )
        questions = event.get("questions") or 0
        plural = "s" if questions != 1 else ""
        if event.get("kind") == "upcoming":
            line = (
                f"Next: {esc(str(event.get('label') or '').lower())} opens "
                f"{time_tag(event.get('opens_at'))} · {questions} question{plural}"
            )
        elif event.get("kind") == "open":
            line = (
                f"Open now: {esc(str(event.get('label') or '').lower())} · "
                f"{questions} question{plural} · settles "
                f"{time_tag(event.get('settles'), date_only=True)}"
            )
        else:
            line = esc(event.get("text") or "")
        sub = callout_sub_line(view.get("first_scores"), event)
        callout = f"""<div class="callout">
  <span class="callout-kicker">{esc(kicker)}</span>
  <p>{line}</p>
  <p class="callout-sub">{sub}</p>
</div>"""

    body = f"""<section class="hero">
  <h1>{esc(view['hero_title'])}</h1>
  <p class="hero-sub">{esc(view['hero_subhead'])}</p>
{callout}
{flow_strip(prefix)}
{evidence_strip_html(view.get("evidence") or [])}
</section>
{stats}
{board}
<p class="note">Sorted by close time, all times UTC. Consensus is the mechanism's median of
revealed forecasts (stake-weighted once five miners hold at least 1 TAO), and the question page
shows the spread next to it.</p>"""
    return page(
        title="TaoTell · Board",
        prefix=prefix,
        active="index.html",
        body=body,
        footer=footer_text(generated, view.get("updated_at")),
        banner=banner,
    )


# --- question ---------------------------------------------------------------


def histogram_svg(bins: list[dict[str, Any]]) -> str:
    width, height, pad_left, pad_bottom, pad_top = 360, 150, 6, 24, 8
    plot_height = height - pad_bottom - pad_top
    max_count = max((bin_["count"] for bin_ in bins), default=0)
    bar_width = (width - 2 * pad_left) / len(bins)
    parts = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Distribution of revealed forecasts">'
    ]
    if max_count == 0:
        parts.append(
            f'<line class="axis" x1="{pad_left}" y1="{height - pad_bottom}" '
            f'x2="{width - pad_left}" y2="{height - pad_bottom}"></line>'
        )
    for index, bin_ in enumerate(bins):
        count = bin_["count"]
        bar_height = 0 if max_count == 0 else (count / max_count) * plot_height
        x = pad_left + index * bar_width + 2
        y = height - pad_bottom - bar_height
        parts.append(
            f'<rect class="bar" x="{x:.1f}" y="{y:.1f}" width="{max(bar_width - 4, 1):.1f}" '
            f'height="{max(bar_height, 0.6):.1f}" rx="2">'
            f"<title>{bin_['index'] * 10}–{(bin_['index'] + 1) * 10}%: {count} forecast"
            f"{'s' if count != 1 else ''}</title></rect>"
        )
        if count:
            parts.append(
                f'<text x="{x + (bar_width - 4) / 2:.1f}" y="{y - 3:.1f}" text-anchor="middle">{count}</text>'
            )
    for index in range(0, len(bins) + 1, 2):
        x = pad_left + index * bar_width
        label = min(index * 10, 100)
        anchor = "end" if label == 100 else "middle"
        parts.append(f'<text x="{x:.1f}" y="{height - 8}" text-anchor="{anchor}">{label}</text>')
    parts.append("</svg>")
    return "".join(parts)


def calibration_svg(bins: list[dict[str, Any]]) -> str:
    width, height, pad = 360, 230, 34
    plot_w = width - pad - 12
    plot_h = height - pad - 16
    x = lambda value: pad + value * plot_w
    y = lambda value: height - pad - value * plot_h
    parts = ['<svg viewBox="0 0 360 230" role="img" aria-label="Calibration: predicted probability versus observed frequency">']
    for tick in (0, 0.25, 0.5, 0.75, 1):
        parts.append(
            f'<line class="grid" x1="{x(0):.1f}" y1="{y(tick):.1f}" x2="{x(1):.1f}" y2="{y(tick):.1f}"></line>'
        )
        parts.append(f'<text x="{pad - 6}" y="{y(tick) + 3:.1f}" text-anchor="end">{round(tick * 100)}%</text>')
    for tick in (0, 0.5, 1):
        parts.append(f'<text x="{x(tick):.1f}" y="{height - 12}" text-anchor="middle">{round(tick * 100)}%</text>')
    parts.append(
        f'<line class="axis" x1="{x(0):.1f}" y1="{y(0):.1f}" x2="{x(1):.1f}" y2="{y(0):.1f}"></line>'
        f'<line class="axis" x1="{x(0):.1f}" y1="{y(0):.1f}" x2="{x(0):.1f}" y2="{y(1):.1f}"></line>'
    )
    parts.append(
        f'<line class="ideal" x1="{x(0):.1f}" y1="{y(0):.1f}" x2="{x(1):.1f}" y2="{y(1):.1f}"></line>'
    )
    if bins:
        points = " ".join(f"{x(bin_['predicted']):.1f},{y(bin_['observed']):.1f}" for bin_ in bins)
        parts.append(f'<polyline class="line" points="{points}"></polyline>')
        for bin_ in bins:
            parts.append(
                f'<circle class="dot" cx="{x(bin_["predicted"]):.1f}" cy="{y(bin_["observed"]):.1f}" r="3.2">'
                f"<title>{bin_['label']}: n={bin_['n']}, predicted {bin_['predicted']:.2f}, "
                f"observed {bin_['observed']:.2f}</title></circle>"
            )
    parts.append("</svg>")
    return "".join(parts)


def brier_svg(rows: list[dict[str, Any]]) -> str:
    width, height, pad_left, pad_bottom = 360, 170, 34, 26
    plot_w = width - pad_left - 12
    plot_h = height - pad_bottom - 12
    top = max([0.25] + [row["mean_brier"] for row in rows])
    parts = ['<svg viewBox="0 0 360 170" role="img" aria-label="Mean Brier score per scored question">']
    parts.append(
        f'<line class="axis" x1="{pad_left}" y1="{height - pad_bottom}" x2="{width - 12}" '
        f'y2="{height - pad_bottom}"></line>'
        f'<line class="axis" x1="{pad_left}" y1="12" x2="{pad_left}" y2="{height - pad_bottom}"></line>'
    )
    for tick in (0, top / 2, top):
        y = height - pad_bottom - (tick / top) * plot_h
        parts.append(
            f'<line class="grid" x1="{pad_left}" y1="{y:.1f}" x2="{width - 12}" y2="{y:.1f}"></line>'
            f'<text x="{pad_left - 5}" y="{y + 3:.1f}" text-anchor="end">{tick:.2f}</text>'
        )
    step = plot_w / max(len(rows), 1)
    bar_width = min(step * 0.6, 44)
    for index, row in enumerate(rows):
        x = pad_left + step * (index + 0.5)
        bar_h = (row["mean_brier"] / top) * plot_h
        parts.append(
            f'<rect class="bar" x="{x - bar_width / 2:.1f}" y="{height - pad_bottom - bar_h:.1f}" '
            f'width="{bar_width:.1f}" height="{max(bar_h, 1):.1f}" rx="2">'
            f"<title>{row['id']}: mean Brier {row['mean_brier']:.4f} over {row['n']} forecasts</title></rect>"
        )
    if rows:
        parts.append(
            f'<text x="{pad_left}" y="{height - 8}" text-anchor="start">{esc(rows[0]["at"][:10])}</text>'
            f'<text x="{width - 12}" y="{height - 8}" text-anchor="end">{esc(rows[-1]["at"][:10])}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def render_question(view: dict[str, Any], *, generated: str, banner: str | None = None, prefix: str = "../") -> str:
    question = view["question"]
    aggregate = view["consensus"]
    settlement = view["settlement"]

    unrevealed = view["unrevealed_total"]
    reveal_note = ""
    if unrevealed:
        reveal_note = (
            f'<p class="note">{unrevealed} commit{"s" if unrevealed != 1 else ""} not revealed yet; '
            "an unrevealed commit produces no score.</p>"
        )

    if aggregate["n"]:
        weighted = aggregate["stake_mode"] == "stake"
        spread = (
            f"Mean {pct(aggregate['mean'])} · "
            f"IQR {fmt(aggregate['iqr'], 2)} (p25 {pct(aggregate['p25'])} – p75 {pct(aggregate['p75'])})"
        )
        method = (
            f"{'Stake-weighted median' if weighted else 'Median'} of {aggregate['n']} revealed "
            f"forecast{'s' if aggregate['n'] != 1 else ''}. "
            + (
                "Weighted once five miners hold at least 1 TAO of stake; "
                "below that the median is unweighted."
                if not weighted
                else "Each miner's weight is capped at max(1 TAO, 3 x median stake)."
            )
        )
        consensus_card = f"""<div class="card">
  <div class="bigprob">{esc(pct(aggregate["median"]))}</div>
  <p class="prob-caption">subnet consensus<span class="muted small">{esc(method)}</span></p>
  <p class="spread">{esc(spread)}</p>
  {reveal_note}
</div>"""
    else:
        heading = "Pre-open" if view["status"] == "scheduled" else "No forecasts yet"
        consensus_card = f"""<div class="card preopen">
  <div class="qrow-top"><span class="status status-{esc(view['status'])}">{esc(view['status_label'])}</span>
    <span class="muted small">no forecasts revealed</span></div>
  <h2 class="sub">{esc(heading)}</h2>
  <p>Miners commit a probability hash with the CLI until {time_tag(view['question'].get('closes_at'))},
  then reveal it until {time_tag(view['question'].get('reveal_ends_at'))}. Nothing but the hash is
  public before close, so there is no consensus number to show yet.</p>
  <pre>{esc(view['miner_entry']['commit'])}</pre>
  <p class="note">The first settlement is <strong>{time_tag(view['question'].get('resolves_at'))}</strong>,
  against the source pinned in the rules.
  <a href="{prefix}how-it-works.html#mechanism">How it works</a> has the four steps and the scoring.</p>
</div>"""

    histogram_block = (
        histogram_svg(view["histogram"])
        if aggregate["n"]
        else '<div class="empty"><strong>No revealed forecasts yet.</strong>'
        "The histogram is drawn from revealed probabilities only. Before the reveal window a "
        "commit is a hash, not a probability.</div>"
    )

    rules_rows = "".join(
        f"<dt>{esc(row['label'])}</dt><dd>{code(row['value'])}</dd>" for row in view["rules"]
    )
    void_items = "".join(f"<li>{code(item)}</li>" for item in view["void_conditions"])
    timeline_items = "".join(
        f'<li class="{esc(step["state"])}">{esc(step["label"])}'
        + (f' · {time_tag_short(step["at"])}' if step["at"] else "")
        + "</li>"
        for step in view["timeline"]
    )

    if settlement is not None:
        anchor = settlement["anchor"]
        snapshot = settlement["snapshot"]
        anchor_text = ""
        if anchor.get("block_number") is not None:
            anchor_text = f"block {anchor.get('block_number')} · {anchor.get('block_hash')}"
        elif anchor.get("candle_open"):
            anchor_text = (
                f"{anchor.get('exchange')} {anchor.get('pair')} candle {anchor.get('candle_open')}"
            )
        observed = settlement["observed"]
        observed_text = str(observed.get("raw", observed.get("value", "--")))
        if observed.get("value") is not None and str(observed.get("value")) != observed_text:
            observed_text = f"{observed_text} (value {observed['value']})"
        if settlement["void"]:
            outcome_line = f'<span class="pill pill-fail">VOID</span> {esc(settlement["void_reason"] or "")}'
        else:
            css = "pill-pass" if settlement["outcome_label"] == "YES" else "pill-fail"
            outcome_line = f'<span class="pill {css}">{esc(settlement["outcome_label"])}</span>'

        score_rows = "".join(
            f"<tr><td data-label=\"Miner\"><code class=\"hotkey\" title=\"{esc(row['miner_hotkey'])}\">"
            f"{esc(short_hotkey(row['miner_hotkey']))}</code></td>"
            f"<td data-label=\"Forecast\">{pct(row['probability'])}</td>"
            f"<td data-label=\"Brier\">{fmt(row['brier'])}</td>"
            f"<td data-label=\"Score\">{fmt(row['score'])}</td></tr>"
            for row in view["scores"]
        )
        if view["scores"]:
            scores_table = f"""<table class="stack">
  <thead><tr><th>Miner</th><th>Forecast</th><th>Brier</th><th>Score</th></tr></thead>
  <tbody>{score_rows}</tbody>
</table>"""
        elif settlement["status"] in ("finalized", "settled"):
            scores_table = (
                '<p class="note">No scored forecasts: this question settled with no '
                "revealed forecasts, so no score records were written.</p>"
            )
        else:
            scores_table = '<p class="note">No score record yet. Scores are written only after the resolution is finalized.</p>'
        settlement_block = f"""<div class="card">
  <h2>Settlement record</h2>
  <p class="outcome-line">{outcome_line}</p>
  <dl class="kv">
    <dt>Observed at anchor</dt><dd><code>{esc(observed_text)}</code></dd>
    <dt>Anchor</dt><dd><code>{esc(anchor_text or "not recorded")}</code></dd>
    <dt>Snapshot</dt><dd><code>{esc(snapshot.get("path") or "not recorded")}</code>
      <br><span class="muted">sha256 {esc(snapshot.get("sha256") or "--")}</span></dd>
    <dt>Resolution state</dt><dd>{esc(settlement["status"])}{" · finalized " + esc(settlement["finalized_at"]) if settlement["finalized_at"] else ""}</dd>
    <dt>Attestations</dt><dd>{settlement["attestations"]}</dd>
  </dl>
  <h2 class="sub">Per-miner score</h2>
  {scores_table}
</div>"""
    else:
        settlement_block = f"""<div class="card">
  <h2>Settlement record</h2>
  <div class="empty"><strong>Not settled yet.</strong>
  The anchor is scheduled for {time_tag(view['question'].get('resolves_at'))}. When it passes, the
  pinned snapshot and its sha256 appear here, followed by a published dispute window (24 hours by
  default; 2 hours for the tournament waves, so a 12/24 question finalizes by 02:00Z and scores
  land the same night) and one score per miner. The
  <a href="{prefix}how-it-works.html#mechanism">four steps</a> explain the order.</div>
</div>"""

    body = f"""<p class="breadcrumb"><a href="{prefix}index.html">← Board</a></p>
<div class="qhead">
  <span class="chip">{esc(view['category_label'])}</span>
  <span class="status status-{esc(view['status'])}">{esc(view['status_label'])}</span>
</div>
<h1>{esc(question.get("title", ""))}</h1>
<p class="mono small muted">{esc(question.get("id", ""))}</p>

<div class="grid2">
  <div>
    {consensus_card}

    <div class="card">
      <h2>Distribution of miner forecasts</h2>
      {histogram_block}
      <p class="note">Ten bins, 0–100%. Consensus is the mechanism's median (stake-weighted once
      five miners hold at least 1 TAO of stake, otherwise unweighted); the mean, p25/p75 and IQR
      are published next to it so one number cannot pass for the crowd.</p>
    </div>

    {settlement_block}
  </div>

  <div>
    <div class="card">
      <h2>Settlement rules</h2>
      <dl class="rules">{rules_rows}</dl>
      <h2 class="sub">Void conditions</h2>
      <ul class="plain">{void_items}</ul>
    </div>

    <div class="card">
      <h2>Timeline</h2>
      <ul class="timeline">{timeline_items}</ul>
      <p class="note">All times UTC. A commit is valid only before close; a reveal only until the
      reveal deadline. A committed-but-unrevealed submission scores nothing.</p>
    </div>

    <div class="card">
      <h2>Miner entry</h2>
      <p class="note">{esc(view['miner_entry']['note'])}</p>
      <pre>{esc(view['miner_entry']['commit'])}
{esc(view['miner_entry']['reveal'])}
{esc(view['miner_entry']['status'])}</pre>
    </div>
  </div>
</div>"""
    return page(
        title=f"TaoTell · {question.get('title', 'Question')}",
        prefix=prefix,
        active="",
        body=body,
        footer=footer_text(generated, None),
        banner=banner,
    )


# --- track record -----------------------------------------------------------


def render_track(view: dict[str, Any], *, generated: str, banner: str | None = None, prefix: str = "") -> str:
    if view["scored_questions"]:
        calibration = calibration_svg(view["calibration"])
        brier = brier_svg(view["per_question"])
        per_question_rows = "".join(
            f"<tr><td data-label=\"Question\"><code>{esc(row['id'])}</code></td>"
            f"<td data-label=\"Category\">{esc(row['category_label'])}</td>"
            f"<td data-label=\"Outcome\">{'YES' if row['outcome'] == 1 else 'NO'}</td>"
            f"<td data-label=\"Forecasts\">{row['n']}</td>"
            f"<td data-label=\"Mean Brier\">{fmt(row['mean_brier'])}</td>"
            f"<td data-label=\"Settled\">{esc(row['at'][:10])}</td></tr>"
            for row in view["per_question"]
        )
        history = f"""<table class="stack">
  <thead><tr><th>Question</th><th>Category</th><th>Outcome</th><th>Forecasts</th><th>Mean Brier</th><th>Settled</th></tr></thead>
  <tbody>{per_question_rows}</tbody>
</table>"""
    else:
        settles = (
            f" — the next settlement is {view['first_settlement']}"
            if view.get("first_settlement")
            else ""
        )
        if view["settled_questions"]:
            headline = (
                f"No scored questions yet — {view['settled_questions']} settled with no forecasts."
            )
        else:
            headline = f"No settled questions yet{settles}."
        calibration = f"""<div class="empty"><strong>{headline}</strong>
Calibration, Brier and hit rate will appear here from signed records. There is no curve to draw
from zero scored questions, and this page will not draw a sample one.</div>"""
        brier = """<div class="empty"><strong>No Brier history yet.</strong>
One point per scored question, in settlement order.</div>"""
        history = """<div class="empty"><strong>No reproducible records yet.</strong>
Every settled question will list its outcome, forecast count and mean Brier here.</div>"""

    category_rows = "".join(
        f"<tr><td data-label=\"Category\">{esc(row['category_label'])}</td>"
        f"<td data-label=\"Forecasts\">{row['n']}</td>"
        f"<td data-label=\"Direction hit rate\">"
        f"{'--' if row['hit_rate'] is None else str(round(row['hit_rate'] * 100)) + '%'}</td>"
        f"<td data-label=\"Mean Brier\">{fmt(row['mean_brier'])}</td></tr>"
        for row in view["categories"]
    )
    categories = (
        f"""<table class="stack">
  <thead><tr><th>Category</th><th>Forecasts</th><th>Direction hit rate</th><th>Mean Brier</th></tr></thead>
  <tbody>{category_rows}</tbody>
</table>
<p class="note">Hit rate counts a forecast as correct when it is on the same side of 50% as the
outcome. It is a coarse measure next to Brier; both come from the same scored records.</p>"""
        if view["categories"]
        else '<div class="empty"><strong>No category history yet.</strong>Hit rate needs settled questions.</div>'
    )

    leaderboard_rows = "".join(
        f"<tr><td data-label=\"Miner\">#{index + 1} <code class=\"hotkey\" title=\"{esc(row['miner_hotkey'])}\">"
        f"{esc(short_hotkey(row['miner_hotkey']))}</code></td>"
        f"<td data-label=\"Mean score\">{fmt(row['mean_score'])}</td>"
        f"<td data-label=\"Mean Brier\">{fmt(row['mean_brier'])}</td>"
        f"<td data-label=\"Questions\">{row['n']}</td>"
        f"<td data-label=\"Status\">{'ranked' if row['ranked'] else 'not ranked'}</td></tr>"
        for index, row in enumerate(view["leaderboard"])
    )
    leaderboard = (
        f"""<table class="stack">
  <thead><tr><th>Miner</th><th>Mean score</th><th>Mean Brier</th><th>Questions</th><th>Status</th></tr></thead>
  <tbody>{leaderboard_rows}</tbody>
</table>
<p class="note">A miner enters the leaderboard after {view['min_ranked_questions']} finalized
questions. Below that the row says "not ranked" instead of inventing a rank.</p>"""
        if view["leaderboard"]
        else '<div class="empty"><strong>No miner has a score yet.</strong>Nothing to rank.</div>'
    )

    body = f"""<section class="hero">
  <h1>{esc(view['hero_title'])}</h1>
  <p class="hero-sub">{esc(view['hero_subhead'])}</p>
</section>

<dl class="stats">
  <div><dt>Settled questions</dt><dd>{view['settled_questions']}</dd></div>
  <div><dt>Scored questions</dt><dd>{view['scored_questions']}</dd></div>
  <div><dt>Scored forecasts</dt><dd>{view['scores']}</dd></div>
</dl>

<div class="grid2">
  <div>
    <div class="card">
      <h2>Calibration</h2>
      {calibration}
      <p class="chart-caption">y: observed frequency · x: predicted probability</p>
      <p class="note">The dashed line is perfect calibration; a point above it means the subnet was
      under-confident, below it over-confident.</p>
    </div>
    <div class="card">
      <h2>Reproducible records</h2>
      {history}
    </div>
  </div>
  <div>
    <div class="card">
      <h2>Brier score over time</h2>
      {brier}
      <p class="note">Mean Brier per scored question; lower is better.</p>
    </div>
    <div class="card">
      <h2>Hit rate by category</h2>
      {categories}
    </div>
    <div class="card">
      <h2>Miner leaderboard</h2>
      {leaderboard}
    </div>
  </div>
</div>"""
    return page(
        title="TaoTell · Track record",
        prefix=prefix,
        active="track-record.html",
        body=body,
        footer=footer_text(generated, None),
        banner=banner,
    )


# --- how it works -----------------------------------------------------------


def render_how(
    view: dict[str, Any], *, generated: str, banner: str | None = None, prefix: str = ""
) -> str:
    network = view["network"]
    steps = "".join(
        f"""<li class="step"><span class="stepnum">{step['number']}</span>
  <div><b>{esc(step['title'])}</b><div class="muted">{esc(step['detail'])}</div></div></li>"""
        for step in view["steps"]
    )

    def pill_slug(check: dict[str, Any]) -> str:
        return str(check.get("status_label") or "not run").lower().replace(" ", "")

    def evidence_note(check: dict[str, Any]) -> str:
        if not check.get("evidence"):
            return ""
        return f'<br><span class="muted small">evidence {esc(check["evidence"])}</span>'

    check_rows = "".join(
        f"<tr><td data-label=\"Check\">{esc(check['name'])}"
        + (' <span class="muted small">simulated</span>' if check.get("simulated") else "")
        + "</td>"
        f"<td data-label=\"Status\"><span class=\"pill pill-{esc(pill_slug(check))}\">"
        f"{esc(check.get('status_label') or 'not run')}</span></td>"
        f"<td data-label=\"What it means\">{esc(check.get('summary') or '')}{evidence_note(check)}</td></tr>"
        for check in view["attack_checks"]
    )
    if view.get("attacks_source"):
        other_labels = sorted(
            {
                str(check.get("status_label"))
                for check in view["attack_checks"]
                if check.get("status") != "pass"
            }
        )
        results_note = (
            f'<p class="note">Results read from <code>{esc(view["attacks_source"])}</code>'
            + (f' (generated {esc(view["attacks_generated_at"])})' if view.get("attacks_generated_at") else "")
            + ". A Pass is a recorded harness result"
            + (
                f"; {esc(other_labels[0])} is published as it is"
                if len(other_labels) == 1
                else (
                    f"; {esc(', '.join(other_labels))} are published as they are"
                    if other_labels
                    else ""
                )
            )
            + ". Checks marked simulated used synthetic keys.</p>"
        )
    else:
        results_note = (
            '<p class="note">"not run" means no harness result has been published for this branch '
            "(data/attacks/results.json is absent). It is not a pass.</p>"
        )
    if view.get("attacks_error"):
        results_note += (
            f'<p class="note">The attack results file could not be read: {esc(view["attacks_error"])}.</p>'
        )
    checks = f"""<table class="stack">
  <thead><tr><th>Check</th><th>Status</th><th>What it means here</th></tr></thead>
  <tbody>{check_rows}</tbody>
</table>
{results_note}"""

    limits = "".join(f"<li>{esc(item)}</li>" for item in view["limits"])
    sources = "".join(
        f"<dt>{esc(source['name'])}</dt><dd>{esc(source['detail'])}</dd>" for source in view["sources"]
    )
    api_rows = "".join(
        f'<li><code>{esc(endpoint["method"])} {esc(endpoint["path"])}</code>'
        f'<span class="muted">{esc(endpoint["note"])}</span></li>'
        for endpoint in view["api"]
    )

    netuid = network.get("netuid")
    evidence = view.get("evidence_run") or {}
    evidence_row = ""
    if evidence:
        outcome = "YES" if evidence.get("outcome") == 1 else ("NO" if evidence.get("outcome") == 0 else "VOID")
        score = evidence.get("score_bp")
        evidence_row = (
            f"  <dt>Evidence run</dt><dd><code>{esc(evidence.get('question_id'))}</code>"
            f"<br><span class=\"muted\">anchor block {esc(evidence.get('anchor_block'))} "
            f"at {esc(evidence.get('anchor_at'))} · observed {esc(evidence.get('observed'))} · "
            f"outcome {outcome} · score "
            f"{'' if score is None else f'{score / 10000:.4f}'} · finalized "
            f"{esc(evidence.get('finalized_at'))}</span></dd>"
        )
    runtime = f"""<dl class="kv">
  <dt>Network</dt><dd>{esc(network.get('network'))}</dd>
  <dt>NetUID</dt><dd><code>{esc(netuid)}</code></dd>
  <dt>Subnet registered</dt><dd>block {esc(network.get('registered_block'))}
    <span class="muted">(extrinsic {esc(network.get('registration_extrinsic'))})</span></dd>
  <dt>Subnet started</dt><dd><span class="muted">extrinsic {esc(network.get('subnet_started_extrinsic'))}</span></dd>
  <dt>First miner</dt><dd>UID {esc(network.get('miner_uid'))}
    <span class="muted">(extrinsic {esc(network.get('miner_extrinsic'))})</span></dd>
  <dt>Weights</dt><dd>{esc(view['weights']['label'])}
    <br><span class="muted">{esc(view['weights']['detail'])}</span></dd>
{evidence_row}
  <dt>Source</dt><dd><code>{esc(network.get('evidence'))}</code>
    {f"· weights row: {esc(view['weights']['source'])}" if view['weights']['source'] else ""}</dd>
</dl>
<p class="note">Questions on the board: {view['counts']['questions']} · settled:
{view['counts']['settled']} · miners seen in records: {view['counts']['miners']} ·
records: {view['counts']['records']}.</p>"""

    static_api_note = ""
    if view.get("static_api"):
        static_api_note = (
            '<p class="note">This build also ships the same envelopes as frozen files under '
            '<code>api/</code> (<code>health.json</code>, <code>questions.json</code>, '
            '<code>questions/&lt;id&gt;.json</code>, …), so the site can be served by a static host. '
            "Query parameters and pagination need the live server.</p>"
        )

    override = ""
    if view.get("facts_override"):
        override = f'<p class="note">Runtime facts overridden by <code>{esc(view["facts_override"])}</code>.</p>'

    body = f"""<section class="hero">
  <h1>{esc(view['hero_title'])}</h1>
  <p class="hero-sub">{esc(view['hero_subhead'])}</p>
</section>

<div class="grid2">
  <div>
    <div class="card" id="mechanism">
      <h2>Four steps</h2>
      <ol class="steps">{steps}</ol>
    </div>

    <div class="card">
      <h2>Attack checks</h2>
      {checks}
    </div>

    <div class="card">
      <h2>Where the numbers come from</h2>
      <dl class="kv">{sources}</dl>
    </div>
  </div>

  <div>
    <div class="card">
      <h2>Runtime</h2>
      {runtime}
      {override}
    </div>

    <div class="card">
      <h2>Claims and limits</h2>
      <ul class="plain">{limits}</ul>
    </div>

    <div class="card">
      <h2>Read-only API</h2>
      <ul class="api">{api_rows}</ul>
      <p class="note">Same data as these pages, JSON envelope
      <code>{{"ok": true, "data": {{}}, "updated_at": "...", "next_cursor": null}}</code>.</p>
      {static_api_note}
      <p class="note">{code(view['miner_entry'])}</p>
    </div>
  </div>
</div>"""
    return page(
        title="TaoTell · How it works",
        prefix=prefix,
        active="how-it-works.html",
        body=body,
        footer=footer_text(generated, None),
        banner=banner,
    )


# --- site -------------------------------------------------------------------


def site_pages(
    dataset: Dataset,
    *,
    now: str | None = None,
    label: str | None = None,
    static_api: bool = False,
) -> dict[str, str]:
    """Every page of the static site, keyed by its path under the output directory.

    ``label`` puts a visible banner on every page. It is only used for builds
    from synthetic data, so a screenshot can never be mistaken for subnet data.
    """
    generated = views.generated_at(now)
    board_view = views.board(dataset, now=now)
    pages = {
        "index.html": render_board(board_view, generated=generated, banner=label),
        "track-record.html": render_track(
            views.track_record(dataset, now=now), generated=generated, banner=label
        ),
        "how-it-works.html": render_how(
            views.mechanism_view(dataset, now=now, static_api=static_api),
            generated=generated,
            banner=label,
        ),
    }
    for question_id in dataset.question_ids():
        view = views.question_view(dataset, question_id)
        if view is None:
            continue
        pages[f"questions/{question_id}.html"] = render_question(
            view, generated=generated, banner=label
        )
    return pages
