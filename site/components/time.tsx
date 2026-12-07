import { humanDate, humanTime } from "@/lib/format";

/** Human time with the exact value in `datetime` (and `title` for hover). */
export function Time({ value }: { value: string | null | undefined }) {
  if (!value) return <>—</>;
  return (
    <time dateTime={value} title={value}>
      {humanTime(value)}
    </time>
  );
}

/** Date-only variant for settlement dates, which carry no clock. */
export function Day({ value }: { value: string | null | undefined }) {
  if (!value) return <>—</>;
  return (
    <time dateTime={value} title={value}>
      {humanDate(value)}
    </time>
  );
}
