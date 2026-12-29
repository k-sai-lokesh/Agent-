import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import Panel from "../components/visual/Panel";
import { errorMessage } from "../services/api";
import { uploadDataset } from "../services/datasets";
import type { HeaderMode } from "../types/datasets";

export default function UploadPanel({ onUploaded }: { onUploaded: (id: string) => void }) {
  const client = useQueryClient();
  const [header, setHeader] = useState<HeaderMode>("auto");
  const [percent, setPercent] = useState(0);
  const [dragging, setDragging] = useState(false);
  const upload = useMutation({
    mutationFn: (file: File) => uploadDataset(file, header, setPercent),
    onSuccess: async (dataset) => {
      await client.invalidateQueries({ queryKey: ["datasets", "list"] });
      onUploaded(dataset.id);
    },
  });

  function start(file: File | undefined) {
    if (!file || upload.isPending) return;
    setPercent(0);
    upload.mutate(file);
  }

  return (
    <Panel title="Upload a dataset">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          start(event.dataTransfer.files[0]);
        }}
        className={`block cursor-pointer rounded-lg border border-dashed p-4 text-center text-sm focus-within:outline-2 focus-within:outline-cyan-500 ${
          dragging ? "border-cyan-500 bg-cyan-500/10" : "border-slate-300 dark:border-indigo-400/30"
        }`}
      >
        Drop a CSV or Excel file here, or choose one
        <input
          type="file"
          accept=".csv,.tsv,.xlsx,.xls"
          aria-label="Choose a dataset file"
          disabled={upload.isPending}
          className="sr-only"
          onChange={(event) => {
            start(event.target.files?.[0]);
            event.target.value = ""; // so the same file can be chosen again
          }}
        />
      </label>
      <label className="mt-3 flex items-center justify-between gap-2 text-sm">
        First row has column names
        <select
          value={header}
          onChange={(event) => setHeader(event.target.value as HeaderMode)}
          className="rounded-md border border-slate-300 bg-white px-2 py-1 dark:border-indigo-400/30 dark:bg-[#0b1440]"
        >
          <option value="auto">Detect</option>
          <option value="yes">Yes</option>
          <option value="no">No</option>
        </select>
      </label>
      {upload.isPending && (
        <p role="status" className="mt-2 text-sm">
          {percent < 100 ? `Uploading… ${percent}%` : "Reading the file…"}
        </p>
      )}
      {upload.isError && (
        <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">
          {errorMessage(upload.error)}
        </p>
      )}
    </Panel>
  );
}
