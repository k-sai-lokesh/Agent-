import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import DocumentsPage from "../pages/DocumentsPage";
import * as agents from "../services/agents";
import * as documents from "../services/documents";
import type { DocumentInfo } from "../types/documents";

vi.mock("../services/agents");
vi.mock("../services/documents");

const terms: DocumentInfo = {
  id: "x1",
  filename: "terms.pdf",
  file_type: "pdf",
  size_bytes: 900,
  page_count: 2,
  chunk_count: 3,
  allow_ai: false,
  embedding_model: null,
  created_at: "2027-01-01T00:00:00Z",
};

function renderPage() {
  const client = new QueryClient();
  client.setDefaultOptions({ queries: { retry: false } });
  render(
    <QueryClientProvider client={client}>
      <DocumentsPage />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(agents.getLlm).mockResolvedValue({ available: true, model: "gemini-x" });
  vi.mocked(documents.listDocuments).mockResolvedValue([terms]);
  vi.mocked(documents.uploadDocument).mockResolvedValue({ document: terms, warning: null });
  vi.mocked(documents.searchDocuments).mockResolvedValue({
    method: "keywords",
    documents: 1,
    passages: [{ document_id: "x1", document: "terms.pdf", page: 2, text: "Ten days.", score: 1 }],
    note: null,
  });
});

describe("documents page", () => {
  it("keeps a document away from Gemini unless the box is ticked", async () => {
    const user = renderPage();
    const box = await screen.findByRole("checkbox", { name: /Let Gemini read/ });
    expect(box).not.toBeChecked();
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    await user.upload(screen.getByLabelText("Document file"), file);
    await user.click(screen.getByRole("button", { name: "Upload" }));
    expect(vi.mocked(documents.uploadDocument).mock.calls[0]![0]).toEqual({
      file,
      useGemini: false,
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Added terms.pdf");
  });

  it("asks before deleting", async () => {
    const user = renderPage();
    await user.click(await screen.findByRole("button", { name: "Delete terms.pdf" }));
    expect(documents.deleteDocument).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Delete it" }));
    expect(vi.mocked(documents.deleteDocument).mock.calls[0]![0]).toBe("x1");
  });

  it("shows matching passages with their page", async () => {
    const user = renderPage();
    await user.type(await screen.findByRole("textbox", { name: "Search words" }), "refund");
    await user.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByText("terms.pdf, page 2")).toBeInTheDocument();
    // No document was prepared for search by meaning, so nothing goes to Google.
    expect(vi.mocked(documents.searchDocuments).mock.calls[0]![0]).toEqual({
      query: "refund",
      use_gemini: false,
    });
  });
});
