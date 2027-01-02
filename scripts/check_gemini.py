"""Check that your Gemini key works with AgentIQ. It sends two tiny test sentences.

Run it with the backend's Python, from the `backend` folder:

    .\\.venv\\Scripts\\python.exe ..\\scripts\\check_gemini.py

It never prints the key.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.llm import gemini  # noqa: E402

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


def main() -> int:
    client = gemini.configured()
    if not client:
        print("No Gemini key found. Add GEMINI_API_KEY=your-key to the .env file.")
        return 1
    checks = [
        (f"reading questions ({client.model})",
         lambda: client.generate_json("Reply with JSON.", "Set ok to true.", SCHEMA)),
        (f"search by meaning ({client.embedding_model})",
         lambda: client.embed(["a test sentence"], "RETRIEVAL_QUERY")),
    ]
    failed = 0
    for name, check in checks:
        try:
            check()
        except gemini.GeminiError as error:
            failed += 1
            print(f"FAIL  {name}: {error}")
        else:
            print(f"OK    {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
