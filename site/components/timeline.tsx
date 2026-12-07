import { DASH, stamp } from "@/lib/format";
import { Pill } from "./pill";
import type { TimelineItem } from "@/lib/types";

const STATE_LABEL: Record<TimelineItem["state"], string> = {
  done: "done",
  active: "next",
  pending: "pending",
};

export function Timeline({ items }: { items: TimelineItem[] }) {
  return (
    <ol className="timeline">
      {items.map((item) => (
        <li className={`timeline__item timeline__item--${item.state}`} key={item.label}>
          <div className="timeline__body">
            <span className="timeline__what">
              {item.label}{" "}
              <Pill tone={item.state === "done" ? "accent" : item.state === "active" ? "warn" : "quiet"}>
                {STATE_LABEL[item.state]}
              </Pill>
            </span>
            <span className="timeline__when">{item.at ? stamp(item.at) : DASH}</span>
          </div>
        </li>
      ))}
    </ol>
  );
}
