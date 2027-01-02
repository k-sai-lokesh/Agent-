"""A stand-in for Google's servers. No test makes a real network call."""

import json

import httpx

from app.llm.gemini import Gemini

KEY = "test-key-never-logged"


class FakeGoogle:
    """Answers generateContent with queued JSON and embeddings by counting marker words."""

    WORDS = ("refund", "holiday", "churn")

    def __init__(self, *replies: dict | int) -> None:
        self.replies = list(replies)  # a dict is the model's JSON; an int is a status code
        self.requests: list[httpx.Request] = []
        self.client = Gemini(
            KEY, "test-model", "test-embedding",
            transport=httpx.MockTransport(self._handle), pause=0,
        )

    def sent(self) -> str:
        """Everything sent to Google, as one string."""
        return "\n".join(r.content.decode() for r in self.requests)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path.endswith(":batchEmbedContents"):
            asked = json.loads(request.content)["requests"]
            return httpx.Response(200, json={"embeddings": [
                {"values": [
                    float(r["content"]["parts"][0]["text"].lower().count(w)) for w in self.WORDS
                ] + [0.1]}
                for r in asked
            ]})
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            return httpx.Response(reply, json={"error": {"message": f"echo {KEY}"}})
        return httpx.Response(200, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(reply)}]}}]
        })


def task(tool: str, **params) -> dict:
    return {"tool": tool, "params_json": json.dumps(params)}
