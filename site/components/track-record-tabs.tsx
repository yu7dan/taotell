"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

/** The two halves of /track-record. `?tab=miners` is the only state: the page
 * is a static export, so the tab is read from the URL after hydration and
 * written back with the History API — a shared link opens the same tab, and
 * Back returns to the previous one without a reload. */
const TABS = [
  { id: "questions", label: "Questions", hint: "the scoreboard" },
  { id: "miners", label: "Miners", hint: "the leaderboard" },
] as const;

type TabId = (typeof TABS)[number]["id"];

function isTab(value: string | null): value is TabId {
  return value === "questions" || value === "miners";
}

function tabFromUrl(): TabId {
  if (typeof window === "undefined") return "questions";
  const value = new URLSearchParams(window.location.search).get("tab");
  return isTab(value) ? value : "questions";
}

/** URL for a tab: the default tab has no parameter, so `/track-record` stays
 * the canonical Questions URL and `?tab=miners` is the shareable Miners one. */
function urlFor(tab: TabId): string {
  const url = new URL(window.location.href);
  if (tab === "questions") url.searchParams.delete("tab");
  else url.searchParams.set("tab", tab);
  return `${url.pathname}${url.search}${url.hash}`;
}

export function TrackRecordTabs({
  questions,
  miners,
}: {
  questions: ReactNode;
  miners: ReactNode;
}) {
  const [tab, setTab] = useState<TabId>("questions");
  const buttons = useRef(new Map<TabId, HTMLButtonElement>());

  // A shared link may carry ?tab=; the first paint is always Questions, so the
  // server HTML and the client tree agree before this runs.
  useEffect(() => {
    setTab(tabFromUrl());
    const onPop = () => setTab(tabFromUrl());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const select = useCallback(
    (next: TabId, focus = false) => {
      setTab(next);
      const target = urlFor(next);
      const here = `${window.location.pathname}${window.location.search}`;
      if (target !== here) window.history.pushState({ tab: next }, "", target);
      if (focus) buttons.current.get(next)?.focus();
    },
    [],
  );

  const onKeyDown = (event: React.KeyboardEvent, index: number) => {
    const keys = ["ArrowRight", "ArrowLeft", "Home", "End"];
    if (!keys.includes(event.key)) return;
    event.preventDefault();
    const last = TABS.length - 1;
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? last
          : event.key === "ArrowRight"
            ? (index + 1) % TABS.length
            : (index - 1 + TABS.length) % TABS.length;
    select(TABS[next].id, true);
  };

  return (
    <div className="tabs" data-tab={tab}>
      <div className="tabs__bar">
        <div className="tabs__list" role="tablist" aria-label="Track record sections">
          {TABS.map((entry, index) => {
            const active = entry.id === tab;
            return (
              <button
                key={entry.id}
                type="button"
                role="tab"
                id={`tab-${entry.id}`}
                className="tabs__tab"
                data-active={active ? "true" : undefined}
                aria-selected={active}
                aria-controls={`panel-${entry.id}`}
                tabIndex={active ? 0 : -1}
                ref={(node) => {
                  if (node) {
                    buttons.current.set(entry.id, node);
                  } else {
                    buttons.current.delete(entry.id);
                  }
                }}
                onClick={() => select(entry.id)}
                onKeyDown={(event) => onKeyDown(event, index)}
              >
                <span className="tabs__label">{entry.label}</span>
                <span className="tabs__hint">{entry.hint}</span>
              </button>
            );
          })}
        </div>
        <p className="tabs__url mono" aria-hidden="true">
          /track-record{tab === "miners" ? "?tab=miners" : ""}
        </p>
      </div>

      <div
        className="tabs__panel"
        role="tabpanel"
        id="panel-questions"
        aria-labelledby="tab-questions"
        hidden={tab !== "questions"}
      >
        {questions}
      </div>
      <div
        className="tabs__panel"
        role="tabpanel"
        id="panel-miners"
        aria-labelledby="tab-miners"
        hidden={tab !== "miners"}
      >
        {miners}
      </div>
    </div>
  );
}
