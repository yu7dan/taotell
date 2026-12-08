import type { ReactNode } from "react";

export type TableRow = {
  key: string;
  cells: ReactNode[];
  /** indexes of right-aligned numeric cells */
  numeric?: number[];
};

export function Table({
  caption,
  head,
  rows,
  rowsAttribute = "rows",
  emptyNote,
  emptyRow,
  className,
}: {
  caption?: ReactNode;
  head: string[];
  rows: TableRow[];
  rowsAttribute?: string;
  emptyNote?: ReactNode;
  /** rendered inside the table body, under the real column headers, when there
   * are no rows: a deliberate empty state instead of a blank box */
  emptyRow?: ReactNode;
  className?: string;
}) {
  if (rows.length === 0 && emptyNote) {
    return (
      <div className="table-wrap">
        <div className="empty">
          <p className="empty__title">Nothing to list yet</p>
          <p>{emptyNote}</p>
        </div>
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table className={`table${className ? ` ${className}` : ""}`} data-rows={rows.length} {...{ [`data-${rowsAttribute}`]: rows.length }}>
        {caption ? <caption>{caption}</caption> : null}
        <thead>
          <tr>
            {head.map((label) => (
              <th scope="col" key={label}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && emptyRow ? (
            <tr>
              <td className="table__empty" colSpan={head.length}>
                {emptyRow}
              </td>
            </tr>
          ) : null}
          {rows.map((row) => (
            <tr key={row.key}>
              {row.cells.map((cell, index) => (
                <td
                  key={index}
                  data-label={head[index]}
                  className={row.numeric?.includes(index) ? "num" : undefined}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
