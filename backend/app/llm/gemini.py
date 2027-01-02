"""Google Gemini over its REST API. The key stays on the server and is never logged.

Everything that can go wrong becomes a GeminiError with a message that is safe to show,
so callers can fall back to the built-in rules and say why.
"""

import json
import logging
import time
from typing import Any

import httpx

from app.core.config import get_settings

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT = 30.0
EMBED_DIMENSIONS = 768
EMBED_BATCH = 100
TEMPORARY = {500, 502, 503, 504}

logger = logging.getLogger("agentiq.gemini")


class GeminiError(Exception):
    pass


class _BadRequest(GeminiError):
    """Google refused the shape of the request. The older field names may still work."""


class Gemini:
    def __init__(
        self,
        key: str,
        model: str,
        embedding_model: str,
        transport: httpx.BaseTransport | None = None,  # tests put a stand-in here
        pause: float = 1.0,
    ) -> None:
        self._key = key
        self.model = model
        self.embedding_model = embedding_model
        self._transport = transport
        self._pause = pause

    def _send(self, path: str, body: dict) -> dict:
        if not self._key.isascii():
            raise GeminiError("the API key holds characters a key cannot have")
        with httpx.Client(
            base_url=BASE_URL,
            timeout=TIMEOUT,
            transport=self._transport,
            headers={"x-goog-api-key": self._key},
        ) as client:
            for last_try in (False, True):  # one more try for a passing fault
                try:
                    response = client.post(path, json=body)
                except httpx.HTTPError as error:
                    logger.warning("Gemini unreachable: %s", type(error).__name__)
                    if last_try:
                        raise GeminiError("Google could not be reached") from None
                else:
                    if response.status_code not in TEMPORARY or last_try:
                        break
                time.sleep(self._pause)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                raise GeminiError("the reply could not be read") from None
        # Only the status is logged: an error body can repeat what was sent.
        logger.warning("Gemini refused a request with status %s", response.status_code)
        code = response.status_code
        if code in (401, 403) or (code == 400 and "api key" in response.text.lower()):
            raise GeminiError("the API key was not accepted")
        if code == 404:
            raise GeminiError("the model was not found; check GEMINI_MODEL in .env")
        if code == 429:
            raise GeminiError("the request limit of your API key has been reached for now")
        if code == 400:
            raise _BadRequest("Google did not accept the request")
        raise GeminiError(f"Google returned error {code}")

    def generate_json(self, system: str, prompt: str, schema: dict) -> dict:
        """A reply that must be a JSON object. The caller still checks every value."""
        path = f"/models/{self.model}:generateContent"
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseFormat": {"text": {"mimeType": "APPLICATION_JSON", "schema": schema}}
            },
        }
        try:
            reply = self._send(path, body)
        except _BadRequest:
            body["generationConfig"] = {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            }
            reply = self._send(path, body)
        try:
            parts = reply["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            value = json.loads(text)
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            raise GeminiError("the reply could not be read") from None
        if not isinstance(value, dict):
            raise GeminiError("the reply could not be read")
        return value

    def embed(self, texts: list[str], task: str) -> list[list[float]]:
        """One vector per text. `task` is RETRIEVAL_DOCUMENT or RETRIEVAL_QUERY."""
        path = f"/models/{self.embedding_model}:batchEmbedContents"
        options = {"taskType": task, "outputDimensionality": EMBED_DIMENSIONS}
        vectors: list[list[float]] = []
        for start in range(0, len(texts), EMBED_BATCH):
            batch = [
                {"model": f"models/{self.embedding_model}", "content": {"parts": [{"text": t}]}}
                for t in texts[start : start + EMBED_BATCH]
            ]
            try:
                reply = self._send(
                    path, {"requests": [r | {"embedContentConfig": options} for r in batch]}
                )
            except _BadRequest:
                reply = self._send(path, {"requests": [r | options for r in batch]})
            try:
                found = [[float(v) for v in e["values"]] for e in reply["embeddings"]]
            except (KeyError, TypeError, ValueError):
                raise GeminiError("the reply could not be read") from None
            if len(found) != len(batch) or not all(found):
                raise GeminiError("the reply could not be read")
            vectors += found
        return vectors


def configured() -> Gemini | None:
    """The client, or None when no key is set. Restart the server after editing .env."""
    settings = get_settings()
    key = settings.gemini_api_key.get_secret_value().strip()
    if not key or settings.llm_provider.strip().lower() not in ("", "gemini"):
        return None
    return Gemini(key, settings.gemini_model, settings.gemini_embedding_model)
