import React from 'react';

export interface ColumnDef<T> {
  key: string;
  header: string;
  render: (row: T) => React.ReactNode;
  align?: 'left' | 'right';
}

interface DataTableProps<T> {
  columns: ColumnDef<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  emptyMessage?: string;
  onRowClick?: (row: T) => void;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  emptyMessage = 'No records available.',
  onRowClick,
}: DataTableProps<T>) {
  if (rows.length === 0) {
    return (
      <div className="r360-panel rounded-xl p-4 text-xs text-[var(--text-muted)]">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className="r360-panel overflow-x-auto rounded-xl">
      <table className="w-full border-collapse text-left text-xs">
        <thead className="border-b-2 border-[#183D2B] dark:border-[#6866FF] bg-[var(--bg-muted)] text-[10px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
          <tr>
            {columns.map((c) => (
              <th
                key={c.key}
                className={`px-3.5 py-2.5 ${c.align === 'right' ? 'text-right' : 'text-left'}`}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[var(--border-subtle)] bg-[var(--bg-surface)]">
          {rows.map((row) => (
            <tr
              key={rowKey(row)}
              onClick={() => onRowClick?.(row)}
              className={`transition-colors duration-150 ${
                onRowClick
                  ? 'cursor-pointer hover:bg-[var(--bg-hover)]'
                  : 'hover:bg-[var(--bg-hover)]/60'
              }`}
            >
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={`px-3.5 py-2.5 text-[var(--text-secondary)] ${
                    c.align === 'right' ? 'text-right font-mono-data' : 'text-left'
                  }`}
                >
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
