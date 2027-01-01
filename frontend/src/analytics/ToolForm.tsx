import { useState, type FormEvent } from "react";
import type { FieldInfo, ToolInfo } from "../types/analytics";
import type { ColumnInfo } from "../types/datasets";
import { columnsFor, startingValues, toParams, unused, type Values } from "./params";

const input =
  "w-full rounded-md border border-slate-300 bg-white px-2 py-1 text-sm disabled:opacity-50 dark:border-indigo-400/30 dark:bg-[#0b1440]";

export default function ToolForm({
  tool,
  columns,
  busy,
  onRun,
  initial,
  action = "Run analysis",
}: {
  tool: ToolInfo;
  columns: ColumnInfo[];
  busy: boolean;
  onRun: (params: Record<string, unknown>) => void;
  /** Values to start with instead of the usual ones. */
  initial?: Values;
  action?: string;
}) {
  const [values, setValues] = useState<Values>(() => startingValues(tool.fields, columns, initial));
  const set = (name: string, value: Values[string]) => setValues({ ...values, [name]: value });
  const blocked = tool.fields.find((f) => f.required && f.kinds.length > 0 && !columnsFor(f, columns).length);

  // The column being predicted cannot also be one of the inputs.
  const inputsFor = (field: FieldInfo) =>
    columnsFor(field, columns).filter((column) => column.name !== values.target);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const params = toParams(tool.fields, values);
    for (const field of tool.fields) {
      const chosen = params[field.name];
      if (field.type === "columns" && Array.isArray(chosen)) {
        params[field.name] = chosen.filter((name) => name !== values.target);
      }
    }
    onRun(params);
  };

  const control = (field: FieldInfo) => {
    const value = values[field.name];
    if (field.type === "columns") {
      const chosen = value as string[];
      return (
        <fieldset key={field.name} className="col-span-full">
          <legend className="text-xs text-slate-500">
            {field.label} (tick none to use every one)
          </legend>
          <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
            {inputsFor(field).map((column) => (
              <label key={column.name} className="flex items-center gap-1 text-sm">
                <input
                  type="checkbox"
                  checked={chosen.includes(column.name)}
                  onChange={(event) =>
                    set(
                      field.name,
                      event.target.checked
                        ? [...chosen, column.name]
                        : chosen.filter((name) => name !== column.name),
                    )
                  }
                />
                {column.name}
              </label>
            ))}
          </div>
        </fieldset>
      );
    }
    if (field.type === "flag") {
      return (
        <label key={field.name} className="col-span-full flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={value as boolean}
            onChange={(event) => set(field.name, event.target.checked)}
          />
          {field.label}
        </label>
      );
    }
    return (
      <label key={field.name} className="grid gap-1 text-xs text-slate-500">
        {field.label}
        {field.type === "number" ? (
          <input
            type="number"
            className={`${input} text-slate-900 dark:text-slate-100`}
            value={value as string}
            onChange={(event) => set(field.name, event.target.value)}
          />
        ) : (
          <select
            className={`${input} text-slate-900 dark:text-slate-100`}
            value={value as string}
            disabled={unused(field, values)}
            onChange={(event) => set(field.name, event.target.value)}
          >
            {field.type === "column" ? (
              <>
                <option value="">{field.required ? "Choose a column" : "None"}</option>
                {columnsFor(field, columns).map((column) => (
                  <option key={column.name} value={column.name}>
                    {column.name}
                  </option>
                ))}
              </>
            ) : (
              field.choices.map((choice) => (
                <option key={choice.value} value={choice.value}>
                  {choice.label}
                </option>
              ))
            )}
          </select>
        )}
      </label>
    );
  };

  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {tool.fields.map(control)}
      {blocked && (
        <p className="col-span-full text-sm">
          This dataset has no {blocked.kinds.join(" or ")} column, so this analysis cannot run on it.
        </p>
      )}
      <div className="col-span-full">
        <button
          type="submit"
          disabled={busy || blocked !== undefined}
          className="rounded-md bg-blue-600 px-4 py-1.5 text-sm text-white disabled:opacity-50"
        >
          {busy ? "Running…" : action}
        </button>
      </div>
    </form>
  );
}
