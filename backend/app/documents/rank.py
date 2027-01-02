"""Score passages against a question: by shared words (BM25), or by embedding vectors."""

import math
from collections import Counter

import numpy as np

from app.agents.planner import stem, words

STOP = frozenset(
    "a an and are as at be by can do does for from has have how i in is it its me my of on "
    "or our say says should that the their them there these they this to was we were what "
    "when where which who why will with would you your about according document documents "
    "define defined definition".split()
)
# Words about asking, or about the kind of document. They are only searched for when a
# question has nothing more specific: "the parking policy" must not match every policy.
GENERIC = frozenset("show tell give list find please policy handbook manual guideline procedure".split())


def terms(text: str) -> list[str]:
    return [stem(w) for w in words(text) if w not in STOP]


def by_words(question: str, passages: list[str]) -> list[float]:
    """BM25. A passage that shares no word with the question scores 0."""
    asked = set(terms(question))
    wanted = asked - GENERIC or asked
    counted = [Counter(terms(p)) for p in passages]
    if not wanted or not counted:
        return [0.0] * len(passages)
    average = sum(sum(c.values()) for c in counted) / len(counted) or 1
    appears = {t: sum(1 for c in counted if t in c) for t in wanted}
    rarity = {t: math.log(1 + (len(counted) - n + 0.5) / (n + 0.5)) for t, n in appears.items()}
    scores = []
    for count in counted:
        length = sum(count.values())
        scores.append(sum(
            rarity[t] * count[t] * 2.5 / (count[t] + 1.5 * (0.25 + 0.75 * length / average))
            for t in wanted if count[t]
        ))
    return scores


def pack(vector: list[float]) -> bytes:
    return np.asarray(vector, dtype="<f4").tobytes()


def by_meaning(query: list[float], stored: list[bytes]) -> list[float]:
    """Cosine similarity, -1 to 1."""
    matrix = np.vstack([np.frombuffer(s, dtype="<f4") for s in stored]).astype("float64")
    asked = np.asarray(query, dtype="float64")
    if matrix.shape[1] != asked.shape[0]:
        raise ValueError("The stored vectors have a different size")
    lengths = np.linalg.norm(matrix, axis=1) * np.linalg.norm(asked)
    return list(np.divide(matrix @ asked, lengths, out=np.zeros(len(stored)), where=lengths > 0))
