import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import Panel from "../components/visual/Panel";
import GeminiNotice from "../documents/GeminiNotice";
import { count } from "../datasets/format";
import { getLlm } from "../services/agents";
import { errorMessage } from "../services/api";
import {
  deleteDocument,
  listDocuments,
  searchDocuments,
  uploadDocument,
} from "../services/documents";
import type { DocumentInfo } from "../types/documents";

const field =
  "min-w-0 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm dark:border-indigo-400/30 dark:bg-[#0b1440]";
const primary = "rounded-md bg-blue-600 px-4 py-2 text-sm text-white disabled:opacity-50";
const secondary = "rounded-md border border-slate-300 px-3 py-1 text-sm dark:border-indigo-400/30";

function Problem({ error }: { error: unknown }) {
  return (
    <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">
      {errorMessage(error)}
    </p>
  );
}

function Upload({ geminiAvailable }: { geminiAvailable: boolean }) {
  const client = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [share, setShare] = useState(false); // sending a document anywhere is always a choice
  const upload = useMutation({
    mutationFn: uploadDocument,
    onSuccess: async () => {
      setFile(null);
      if (input.current) input.current.value = "";
      await client.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (file) upload.mutate({ file, useGemini: share && geminiAvailable });
  };

  return (
    <Panel title="Add a document">
      <p className="mb-3 text-sm text-slate-500">
        Policies, definitions or notes the research agent can quote. PDF, Word, text or Markdown,
        up to 10 MB. Only the text is kept.
      </p>
      <form onSubmit={submit} className="flex flex-wrap items-center gap-2">
        <input
          ref={input}
          type="file"
          aria-label="Document file"
          accept=".pdf,.docx,.txt,.md"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          className={`${field} flex-1 basis-60`}
        />
        <button type="submit" disabled={!file || upload.isPending} className={primary}>
          {upload.isPending ? "Reading…" : "Upload"}
        </button>
      </form>
      {geminiAvailable ? (
        <div className="mt-3">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} />
            Let Gemini read this document, to search it by meaning and summarise it
          </label>
          <GeminiNotice sends="this document's text" />
        </div>
      ) : (
        <p className="mt-3 text-xs text-slate-500">
          Documents are searched by keywords. Search by meaning needs a Gemini key on the server.
        </p>
      )}
      {upload.isError && <Problem error={upload.error} />}
      {upload.data && (
        <p role="status" className="mt-2 text-sm">
          Added {upload.data.document.filename}. {upload.data.warning}
        </p>
      )}
    </Panel>
  );
}

function Row({ document }: { document: DocumentInfo }) {
  const client = useQueryClient();
  const [confirming, setConfirming] = useState(false);
  const remove = useMutation({
    mutationFn: deleteDocument,
    onSuccess: () => client.invalidateQueries({ queryKey: ["documents"] }),
  });
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 py-2 dark:border-indigo-400/15">
      <div className="min-w-0">
        <p className="truncate text-sm font-medium">{document.filename}</p>
        <p className="text-xs text-slate-500">
          {document.page_count !== null && `${count(document.page_count)} page(s) · `}
          {count(document.chunk_count)} passage(s) ·{" "}
          {document.embedding_model ? "searched by meaning or keywords" : "searched by keywords"} ·{" "}
          {document.allow_ai ? "Gemini may read it" : "not shared with Gemini"}
        </p>
        {remove.isError && <Problem error={remove.error} />}
      </div>
      {confirming ? (
        <span className="flex gap-2">
          <button
            type="button"
            disabled={remove.isPending}
            onClick={() => remove.mutate(document.id)}
            className="rounded-md bg-red-600 px-3 py-1 text-sm text-white disabled:opacity-50"
          >
            Delete it
          </button>
          <button type="button" onClick={() => setConfirming(false)} className={secondary}>
            Keep
          </button>
        </span>
      ) : (
        <button
          type="button"
          aria-label={`Delete ${document.filename}`}
          onClick={() => setConfirming(true)}
          className={secondary}
        >
          Delete
        </button>
      )}
    </li>
  );
}

function Search({ byMeaning }: { byMeaning: boolean }) {
  const [query, setQuery] = useState("");
  const search = useMutation({ mutationFn: searchDocuments });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    search.mutate({ query: query.trim(), use_gemini: byMeaning });
  };
  return (
    <Panel title="Search your documents">
      <form onSubmit={submit} className="flex flex-wrap gap-2">
        <input
          aria-label="Search words"
          value={query}
          maxLength={500}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="For example: how long do customers have to ask for a refund?"
          className={`${field} flex-1 basis-60`}
        />
        <button type="submit" disabled={search.isPending || query.trim().length < 3} className={primary}>
          {search.isPending ? "Searching…" : "Search"}
        </button>
      </form>
      {byMeaning && <GeminiNotice sends="your search words" />}
      {search.isError && <Problem error={search.error} />}
      {search.data && (
        <div className="mt-3 text-sm">
          <p className="text-slate-500">
            {search.data.passages.length === 0
              ? "Nothing matched."
              : search.data.method === "meaning"
                ? "The closest passages by meaning. They may still not answer your question."
                : "Passages that share words with your search."}{" "}
            {search.data.note}
          </p>
          <ol className="mt-2 space-y-3">
            {search.data.passages.map((passage, index) => (
              <li key={index}>
                <p className="font-medium">
                  {passage.document}
                  {passage.page !== null && `, page ${passage.page}`}
                </p>
                <p>{passage.text}</p>
              </li>
            ))}
          </ol>
        </div>
      )}
    </Panel>
  );
}

export default function DocumentsPage() {
  const llm = useQuery({ queryKey: ["llm"], queryFn: getLlm });
  const documents = useQuery({ queryKey: ["documents"], queryFn: listDocuments });
  const available = llm.data?.available === true;
  const byMeaning = available && !!documents.data?.some((d) => d.embedding_model);

  return (
    <main data-mesh-anchor="0.3" className="mt-4 grid gap-3">
      <h1 className="text-lg font-semibold">Documents</h1>
      <Upload geminiAvailable={available} />
      <Panel title="Your documents">
        {documents.isError && <Problem error={documents.error} />}
        {documents.isPending && <p className="text-sm">Loading…</p>}
        {documents.data?.length === 0 && <p className="text-sm text-slate-500">None yet.</p>}
        <ul>
          {documents.data?.map((document) => <Row key={document.id} document={document} />)}
        </ul>
      </Panel>
      {!!documents.data?.length && <Search byMeaning={byMeaning} />}
    </main>
  );
}
