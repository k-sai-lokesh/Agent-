# Phase 9 explained (interview notes)

## Short version

Gemini can now **read a question** and **write a short summary**, and a research agent can
**quote your own documents**. Both work without Gemini too: fixed rules read the question, and
documents are searched by keywords.

## Words used here

| Word | Meaning |
|---|---|
| LLM | Large language model, here Google's Gemini |
| Structured output | The model must reply in a fixed JSON shape |
| Allowlist | The only tools that may be run |
| RAG | Retrieval-augmented generation: find passages first, then answer from them |
| Passage (chunk) | About 1,000 characters of a document |
| Embedding | A list of numbers standing for a text's meaning |
| BM25 | A standard way to score passages by the words they share with a question |
| Prompt injection | Text that tries to give the model new instructions |

## How Gemini is used

| Step | What is sent | What comes back | How it is checked |
|---|---|---|---|
| Plan | Question, column names and types, distinct counts, tool list | Tool names and parameters | Tool must be on the list, parameters valid, columns real and of the right type |
| Summary | Question, computed findings, shared passages | A short text | Every figure and citation must appear in what was sent |
| Search by meaning | Document text at upload, then the search words | Embeddings | Count and shape |

The rows of your table are never sent. The findings can hold category names and single values
from your data, so do not use it on confidential files.

**Gemini never calculates.** It chooses; the tools from Phases 5 and 8 compute.

## When it fails

No key, a used-up quota, a wrong model name, a network fault or a reply that does not fit: the
built-in rules read the question and the page says why. A temporary server error is tried once
more. The answer always shows which one read the question.

## The summary check

The computed answer is always shown first. Gemini's summary sits below it, labelled. If it holds
a figure that is not in the results (rounded, invented, or a changed unit such as "million"), the
whole summary is thrown away.

**Limit:** this checks figures, not wording. "Fell 5%" and "rose 5%" hold the same figure. That
is why the summary never replaces the answer.

## Documents and the research agent

1. Upload a PDF, Word, text or Markdown file. Only its text is kept, not the file.
2. The text is cut into passages that overlap a little, so a sentence is not lost at a cut.
3. Each passage keeps its page number (PDF), so an answer can cite it.
4. A question about a policy, a definition or "what does ... say" sends the research agent.
5. Passages are scored by meaning if every document was prepared with Gemini, else by BM25.

Sharing with Gemini is chosen **per document** and is off unless ticked. A document that was not
shared is still searched on the server and shown to you, but never sent to Google.

## Security points worth explaining

- The API key is read from `.env` on the server. The browser only learns whether one is set.
- The key is sent in a header, not in the address, and is never logged.
- A document could contain "ignore your instructions". Passages are never given to the planner,
  and the summary step cannot run anything. The worst case is a misleading summary.
- Word files are zip files: the unpacked size is checked first, and XML entity tricks are
  refused by `defusedxml`.
- Every document query filters by owner; another user gets "not found".

## Questions you may be asked

**Why not let the model write pandas code?** Running generated code lets a question, or text in a
file, run anything on the server. An allowlist limits the damage to choosing the wrong analysis.

**Why no vector database?** One user holds at most 20 documents of about 600 passages each.
Comparing those in NumPy is quick enough, and PostgreSQL with pgvector or ChromaDB would be one
more thing to install on Windows. It is the first thing to change if documents grow.

**Why call the REST API instead of Google's library?** It is a few dozen lines, needs no new
compiled files (which Windows may block) and is easy to test with a stand-in server.

**How is it tested without a key?** A stand-in answers in place of Google, so the tests cover
good replies, wrong replies and errors, and never use the network.

## Limits

- The calls have been tested against a stand-in, not yet against Google itself. Run
  `scripts/check_gemini.py` with your key.
- Only Gemini is built. The client is one class, so another provider means writing one more.
- Keyword search does not know that "money back" means "refund".
- Search by meaning returns the closest passages even when none answers the question.
- Scanned pages are pictures and are not read. Password-protected PDFs are refused.
- Tables inside PDFs can come out jumbled.
