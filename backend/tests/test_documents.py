"""Uploading and searching reference documents, and the research agent."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter
from sqlalchemy import Engine

from app.core.config import get_settings
from app.documents.chunk import SIZE, chunks
from app.llm import gemini
from tests.fake_gemini import FakeGoogle, task
from tests.test_agents import SALES
from tests.test_datasets import signed_in, upload

POLICY = b"Refund policy. A customer may ask for a refund within 30 days of buying."
LEAVE = b"Staff handbook. Every holiday must be booked two weeks ahead."


def pdf(*pages: str) -> bytes:
    """A small PDF with one line of text per page."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, line in enumerate(pages):
        stream = f"BT /F1 12 Tf 72 720 Td ({line}) Tj ET"
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(f"{number} 0 obj\n{body}\nendobj\n".encode())
    start = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    out.write("".join(f"{o:010d} 00000 n \n" for o in offsets).encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF".encode()
    )
    return out.getvalue()


def docx(xml: str) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
    return out.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def add(client: TestClient, data: bytes, name: str, use_gemini: bool = False):
    return client.post(
        "/api/documents/upload", files={"file": (name, data)},
        data={"use_gemini": str(use_gemini).lower()},
    )


def find(client: TestClient, query: str, use_gemini: bool = False) -> dict:
    response = client.post(
        "/api/documents/search", json={"query": query, "use_gemini": use_gemini}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def user(database: Engine) -> TestClient:
    return signed_in("asha@example.com")


def test_upload_search_and_delete(user) -> None:
    body = add(user, POLICY, "refunds.txt").json()
    assert body["warning"] is None
    assert body["document"]["chunk_count"] == 1 and body["document"]["allow_ai"] is False
    add(user, LEAVE, "handbook.md")
    assert len(user.get("/api/documents").json()) == 2

    found = find(user, "How long do I have to ask for a refund?")
    assert found["method"] == "keywords" and found["documents"] == 2
    assert [p["document"] for p in found["passages"]] == ["refunds.txt"]
    assert "30 days" in found["passages"][0]["text"]
    assert find(user, "quarterly marketing spend")["passages"] == []

    assert user.delete(f"/api/documents/{body['document']['id']}").status_code == 204
    assert find(user, "refund")["passages"] == []


def test_another_user_cannot_see_search_or_delete_them(user) -> None:
    document = add(user, POLICY, "refunds.txt").json()["document"]
    other = signed_in("ben@example.com")
    assert other.get("/api/documents").json() == []
    assert find(other, "refund")["passages"] == []
    assert other.delete(f"/api/documents/{document['id']}").status_code == 404
    assert len(user.get("/api/documents").json()) == 1


def test_requires_sign_in(client: TestClient) -> None:
    assert client.get("/api/documents").status_code == 401
    assert add(client, POLICY, "a.txt").status_code == 401
    assert client.post("/api/documents/search", json={"query": "refund"}).status_code == 401


def test_pdf_passages_carry_their_page(user) -> None:
    body = add(user, pdf("Opening hours are long", "Refunds take ten days"), "terms.pdf")
    assert body.status_code == 201, body.text
    assert body.json()["document"]["page_count"] == 2
    assert find(user, "refunds")["passages"][0]["page"] == 2


def test_reads_word_files(user) -> None:
    xml = (
        f"<w:document {W}><w:body><w:p><w:r><w:t>Refunds need a </w:t></w:r>"
        "<w:r><w:t>receipt.</w:t></w:r></w:p></w:body></w:document>"
    )
    assert add(user, docx(xml), "rules.docx").status_code == 201
    assert find(user, "receipt")["passages"][0]["text"] == "Refunds need a receipt."


def test_refuses_files_it_cannot_use(user, monkeypatch) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    blank = io.BytesIO()
    writer.write(blank)
    locked = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf("secret"))))
    locked.encrypt("password", algorithm="RC4-128")
    sealed = io.BytesIO()
    locked.write(sealed)
    bomb = (
        '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaaaaaaaa">'
        f'<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]><w:document {W}>&b;</w:document>'
    )
    for data, name, status, message in [
        (b"MZ...", "tool.exe", 415, ".pdf, .docx"),
        (b"", "empty.txt", 422, "empty"),
        (b"\x00\x01\x02", "binary.txt", 422, "not a plain text"),
        (blank.getvalue(), "scan.pdf", 422, "No text was found"),
        (sealed.getvalue(), "locked.pdf", 422, "password"),
        (b"%PDF-1.4 broken", "bad.pdf", 422, "could not be read"),
        (b"not a zip", "bad.docx", 422, "not a readable Word"),
        (docx(bomb), "bomb.docx", 422, "not a readable Word"),
        (b"a " * 300_000, "long.txt", 422, "characters"),
    ]:
        response = add(user, data, name)
        assert response.status_code == status, (name, response.text)
        assert message in response.json()["detail"], (name, response.text)
    monkeypatch.setattr(get_settings(), "max_document_size", 100)
    assert add(user, b"x" * 101, "big.txt").status_code == 413
    assert user.get("/api/documents").json() == []


def test_limits_how_many_documents_one_user_keeps(user, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_documents_per_user", 1)
    assert add(user, POLICY, "a.txt").status_code == 201
    assert add(user, LEAVE, "b.txt").status_code == 409


def test_long_text_is_cut_into_overlapping_passages() -> None:
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    pieces = [piece for _, piece in chunks([(None, text)])]
    assert len(pieces) > 4 and all(len(p) <= SIZE for p in pieces)
    assert all(f"Sentence number {i} is here." in " ".join(pieces) for i in range(200))
    assert len(chunks([(1, "x" * 5000)])) >= 5  # no spaces at all still ends


def test_search_by_meaning_uses_gemini_vectors(user, monkeypatch) -> None:
    google = FakeGoogle()
    monkeypatch.setattr(gemini, "configured", lambda: google.client)
    assert add(user, LEAVE, "handbook.txt", True).json()["document"]["embedding_model"]
    add(user, POLICY, "refunds.txt", True)
    found = find(user, "refund", use_gemini=True)
    assert found["method"] == "meaning"
    assert found["passages"][0]["document"] == "refunds.txt"
    # Without opting in on this search, nothing is sent.
    before = len(google.requests)
    assert find(user, "refund")["method"] == "keywords"
    assert len(google.requests) == before


def test_a_failed_index_still_stores_the_document(user, monkeypatch) -> None:
    class Refusing:
        embedding_model = "x"

        def embed(self, *_):
            raise gemini.GeminiError("the request limit of your API key has been reached for now")

    monkeypatch.setattr(gemini, "configured", lambda: Refusing())
    body = add(user, POLICY, "refunds.txt", True).json()
    assert "searched by keywords" in body["warning"]
    assert body["document"]["embedding_model"] is None
    assert find(user, "refund", use_gemini=True)["method"] == "keywords"


def ask(client: TestClient, dataset_id: str, question: str, use_gemini: bool = False) -> dict:
    response = client.post("/api/agents/execute", json={
        "dataset_id": dataset_id, "question": question, "use_gemini": use_gemini,
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_the_research_agent_quotes_the_document_and_page(user) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    body = ask(user, dataset_id, "What does the refund policy say?")
    assert body["status"] == "not_available"
    assert body["answer"] == ["You have no documents yet. Add them on the Documents page."]

    add(user, pdf("Refund policy: money back within 30 days"), "terms.pdf")
    body = ask(user, dataset_id, "What does the refund policy say?")
    assert body["status"] == "completed"
    assert [t["agent"] for t in body["plan"]["tasks"]] == ["research"]
    assert body["answer"][0].startswith("From terms.pdf, page 1:")
    assert body["results"][0]["result"]["level"] == "research"


def test_a_long_passage_is_quoted_from_the_relevant_sentence(user) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    filler = "This part is about something else entirely. " * 10
    add(user, f"# Rules\n{filler}Parking is free for visitors. ".encode(), "rules.md")
    body = ask(user, dataset_id, "What does the parking policy say?")
    assert body["answer"] == ["From rules.md: “… Parking is free for visitors.”"]
    assert "#" not in body["results"][0]["result"]["table"]["rows"][0][2]


def test_column_names_in_the_rest_of_a_question_do_not_steer_the_search(user) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    filler = "This part is about something else entirely. " * 10
    text = f"{filler}Refunds take ten days. {filler}Revenue by region is reported monthly."
    add(user, text.encode(), "rules.txt")
    body = ask(user, dataset_id, "Rank region by revenue and show the refunds policy")
    assert body["answer"][-1].startswith("From rules.txt: “… Refunds take ten days.")


def test_a_question_can_use_the_data_and_the_documents(user) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    add(user, POLICY, "refunds.txt")
    body = ask(user, dataset_id, "Rank region by revenue and show the refund policy")
    assert [r["agent"] for r in body["results"]] == ["descriptive", "research"]
    body = ask(user, dataset_id, "Rank region by revenue and show the parking policy")
    assert body["status"] == "partial"
    assert body["answer"][-1] == "Nothing in your documents matched the question."


def test_only_shared_documents_reach_the_summary(user, monkeypatch) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    google = FakeGoogle(
        {"tasks": [], "search_documents": True},
        {"summary": "Refunds are allowed within 30 days [1]."},
    )
    monkeypatch.setattr(gemini, "configured", lambda: google.client)
    add(user, b"Refund secret: the manager code is PRIVATE-CODE.", "private.txt", False)
    add(user, POLICY, "shared.txt", True)
    body = ask(user, dataset_id, "What does the refund policy say?", True)
    assert body["narrative"] == "Refunds are allowed within 30 days [1]."
    # Both are shown to their owner; only the shared one was sent.
    assert len(body["results"][0]["result"]["table"]["rows"]) == 2
    assert "PRIVATE-CODE" not in google.sent()
    assert "did not share were not sent" in body["warnings"][-1]


def test_gemini_can_ask_for_both(user, monkeypatch) -> None:
    dataset_id = upload(user, SALES).json()["id"]
    google = FakeGoogle(
        {"tasks": [task("group_by", group_by="region", measure="revenue")],
         "search_documents": True},
        {"summary": "North is first."},
    )
    monkeypatch.setattr(gemini, "configured", lambda: google.client)
    body = ask(user, dataset_id, "Who leads, and what is our rule?", True)
    assert body["status"] == "completed" or body["status"] == "partial"
    assert [t["agent"] for t in body["plan"]["tasks"]] == ["descriptive", "research"]
