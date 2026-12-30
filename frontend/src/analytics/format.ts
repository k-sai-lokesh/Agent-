import type { Cell, TableColumn } from "../types/analytics";

export function formatCell(value: Cell, format: TableColumn["format"]): string {
  if (value === null) return "n/a";
  if (typeof value !== "number") return value;
  if (format === "p_value") return value < 0.001 ? "< 0.001" : value.toFixed(3);
  if (format === "percent") return `${value.toFixed(1)}%`;
  // Text columns can hold codes and years, which must not gain thousands separators.
  if (format === "text") return String(value);
  if (value !== 0 && Math.abs(value) < 1) return String(Number(value.toPrecision(4)));
  return value.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

export const compact = (value: number) =>
  value.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 2 });
