import json
import math
import os
import re
from collections import Counter

from backend.database import get_connection


EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been", "before",
    "being", "between", "could", "does", "during", "each", "from", "have", "into",
    "more", "most", "other", "should", "some", "such", "than", "that", "their",
    "there", "these", "they", "this", "those", "through", "under", "very", "what",
    "when", "where", "which", "while", "with", "would", "your",
}


class RetrievalError(Exception):
    pass


def terms(text: str) -> list[str]:
    return [
        word for word in re.findall(r"[a-zA-Z0-9]+", text.lower())
        if len(word) > 2 and word not in STOP_WORDS
    ]


def _embed_texts(texts: list[str]) -> list[list[float]]:
    try:
        from google import genai
    except ImportError as error:
        raise RetrievalError("Gemini is configured but its SDK is not installed. Install requirements.txt.") from error

    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY", "").strip())
        vectors = []
        for offset in range(0, len(texts), 50):
            response = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=texts[offset : offset + 50],
            )
            batch = getattr(response, "embeddings", None) or []
            if len(batch) != len(texts[offset : offset + 50]):
                raise RetrievalError("Gemini returned an incomplete embedding batch. Please retry.")
            vectors.extend([list(item.values) for item in batch])
        return vectors
    except RetrievalError:
        raise
    except Exception as error:
        raise RetrievalError("Could not create study-material embeddings. Check the Gemini API key and try again.") from error


def _semantic_retrieve(user_id: int, query: str, top_k: int, allowed_types: tuple[str, ...]) -> list[dict]:
    placeholders = ",".join("?" for _ in allowed_types)
    with get_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT c.id, c.content, c.page_number, c.section_heading, c.embedding,
                   d.filename, d.doc_type
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.user_id = ? AND d.doc_type IN ({placeholders})
            """,
            (user_id, *allowed_types),
        ).fetchall()
    if not rows:
        return []

    missing_rows = [row for row in rows if not row["embedding"]]
    vectors_by_id = {}
    if missing_rows:
        generated = _embed_texts([row["content"] for row in missing_rows])
        vectors_by_id = {
            row["id"]: vector for row, vector in zip(missing_rows, generated)
        }
        with get_connection() as connection:
            connection.executemany(
                "UPDATE chunks SET embedding = ? WHERE id = ? AND user_id = ?",
                [
                    (json.dumps(vector), row["id"], user_id)
                    for row, vector in zip(missing_rows, generated)
                ],
            )

    query_vector = _embed_texts([query])[0]
    query_norm = math.sqrt(sum(value * value for value in query_vector))
    if not query_norm:
        return []

    scored = []
    for row in rows:
        vector = (
            json.loads(row["embedding"])
            if row["embedding"]
            else vectors_by_id.get(row["id"])
        )
        if vector is None:
            continue
        norm = math.sqrt(sum(value * value for value in vector))
        if not norm or len(vector) != len(query_vector):
            continue
        score = sum(left * right for left, right in zip(query_vector, vector)) / (query_norm * norm)
        if score > 0:
            scored.append((score, dict(row)))
    scored.sort(key=lambda item: (-item[0], item[1]["filename"], item[1]["page_number"]))
    return [chunk for _, chunk in scored[:top_k]]


def retrieve(user_id: int, query: str, top_k: int = 4, include_syllabus: bool = False) -> list[dict]:
    """Retrieve this user's source chunks with Gemini vectors or local term matching."""
    allowed_types = ("notes", "syllabus") if include_syllabus else ("notes",)
    if os.getenv("GEMINI_API_KEY", "").strip():
        return _semantic_retrieve(user_id, query, top_k, allowed_types)

    query_terms = Counter(terms(query))
    if not query_terms:
        return []

    placeholders = ",".join("?" for _ in allowed_types)
    with get_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT c.content, c.page_number, c.section_heading, d.filename, d.doc_type
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.user_id = ? AND d.doc_type IN ({placeholders})
            """,
            (user_id, *allowed_types),
        ).fetchall()

    scored = []
    for row in rows:
        content_terms = Counter(terms(row["content"]))
        overlap = sum(min(count, content_terms[term]) for term, count in query_terms.items())
        if overlap == 0:
            continue
        score = overlap / max(1, len(query_terms)) + overlap / max(1, len(content_terms))
        scored.append((score, dict(row)))
    scored.sort(key=lambda item: (-item[0], item[1]["filename"], item[1]["page_number"]))
    return [chunk for _, chunk in scored[:top_k]]


def citation(chunk: dict) -> str:
    section = f", {chunk['section_heading']}" if chunk.get("section_heading") else ""
    return f"{chunk['filename']}, page {chunk['page_number']}{section}"
