import type { HistogramBin } from "@/lib/types";

export function Histogram({ bins, total }: { bins: HistogramBin[]; total: number }) {
  const max = Math.max(1, ...bins.map((bin) => bin.count));
  return (
    <div>
      <ul className="histogram" aria-label="Revealed forecasts by probability bucket">
        {bins.map((bin) => (
          <li key={bin.index} title={`${bin.label}%: ${bin.count}`}>
            <span
              className={`histogram__bar${bin.count === 0 ? " histogram__bar--zero" : ""}`}
              style={{ height: `${Math.round((bin.count / max) * 100)}%` }}
            />
            <span aria-hidden="true">{bin.label.split("-")[0]}</span>
          </li>
        ))}
      </ul>
      <p className="small muted">
        {total === 0
          ? "No revealed forecasts, so every bucket is empty."
          : `${total} revealed forecast${total === 1 ? "" : "s"}, bucketed in 10% steps.`}
      </p>
    </div>
  );
}
