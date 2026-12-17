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
      <div className="rounded border border-[#1d3250] bg-[#0b1526] p-3 text-xs text-slate-400">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded border border-[#1d3250] bg-[#0b1526]">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-[#1d3250] bg-[#0e1b30] text-[10px] font-semibold uppercase tracking-wider text-slate-400">
            {columns.map((c) => (
              <th key={c.key} className={`px-2.5 py-2 ${c.align === 'right' ? 'text-right' : ''}`}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-[#1d3250]/60">
          {rows.map((r) => (
            <tr
              key={rowKey(r)}
              onClick={onRowClick ? () => onRowClick(r) : undefined}
              className={onRowClick ? 'cursor-pointer hover:bg-[#101e34]' : ''}
            >
              {columns.map((c) => (
                <td key={c.key} className={`px-2.5 py-2 text-slate-200 ${c.align === 'right' ? 'text-right' : ''}`}>
                  {c.render(r)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
