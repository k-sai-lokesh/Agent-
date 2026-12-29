import type { ColumnQuality } from "../types/datasets";
import { count } from "./format";

const number = (value: number | null) =>
  value === null ? "too large" : value.toLocaleString("en-US", { maximumFractionDigits: 4 });

/** One line describing what is in a column, from the quality check. */
export function summarise(column: ColumnQuality): string {
  if (column.stats) {
    const { min, max, median } = column.stats;
    return `${number(min)} to ${number(max)}, median ${number(median)}`;
  }
  if (column.first_date) return `${column.first_date} to ${column.last_date}`;
  // Listing the most common values of an identifier would say nothing.
  if (column.top_values[0] && column.top_values[0].count > 1) {
    const top = column.top_values.slice(0, 3);
    return top.map((item) => `${item.value} (${count(item.count)})`).join(", ");
  }
  return "";
}
