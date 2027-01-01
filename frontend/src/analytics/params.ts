import type { FieldInfo } from "../types/analytics";
import type { ColumnInfo } from "../types/datasets";

export type Values = Record<string, string | boolean | string[]>;

/** Columns a field accepts, the most suitable type first. */
export function columnsFor(field: FieldInfo, columns: ColumnInfo[]): ColumnInfo[] {
  return field.kinds.flatMap((kind) => columns.filter((column) => column.kind === kind));
}

export function startingValues(
  fields: FieldInfo[],
  columns: ColumnInfo[],
  initial: Values = {},
): Values {
  const values: Values = {};
  for (const field of fields) {
    if (field.type === "columns") values[field.name] = [];
    else if (field.type === "flag") values[field.name] = field.default === true;
    else if (field.type === "column") {
      // Optional groupings start empty; required columns and the measure are filled in.
      const fill = field.required || field.name === "measure";
      values[field.name] = fill ? (columnsFor(field, columns)[0]?.name ?? "") : "";
    } else values[field.name] = String(field.default ?? "");
  }
  return { ...values, ...initial };
}

/** Counting rows needs no column to measure. */
export const unused = (field: FieldInfo, values: Values) =>
  field.name === "measure" && values.aggregate === "count";

/** What is sent to the server. Empty inputs are left out so that its defaults apply. */
export function toParams(fields: FieldInfo[], values: Values): Record<string, unknown> {
  const params: Record<string, unknown> = {};
  for (const field of fields) {
    const value = values[field.name];
    if (value === undefined || value === "" || unused(field, values)) continue;
    params[field.name] = field.type === "number" ? Number(value) : value;
  }
  return params;
}
