"""Qdrant semantic retriever for HR/IT policy chunks with citations."""

from __future__ import annotations

from typing import Any

from src.clients import get_qdrant_client, get_sync_openai_client
from src.config import get_settings


def format_citation(source_file: str, section_title: str) -> str:
    return f"[{source_file} § {section_title}]"


def search_policies(
    query: str,
    top_k: int | None = None,
    min_score: float | None = None,
) -> list[dict[str, Any]]:
    """Search Qdrant policy collection and return ranked chunks with citation labels.

    Returns an empty list when no chunk meets the confidence threshold (`min_score`).
    """
    settings = get_settings()
    limit = top_k if top_k is not None else settings.rag_top_k
    threshold = min_score if min_score is not None else settings.rag_min_score

    openai_client = get_sync_openai_client()
    emb_resp = openai_client.embeddings.create(
        model=settings.embedding_model,
        input=query,
    )
    query_vector = emb_resp.data[0].embedding

    qdrant_client = get_qdrant_client()
    if not qdrant_client.collection_exists(settings.qdrant_collection):
        return []

    response = qdrant_client.query_points(
        collection_name=settings.qdrant_collection,
        query=query_vector,
        limit=limit,
        with_payload=True,
    )

    points = response.points or []
    if not points or points[0].score < threshold:
        return []

    results: list[dict[str, Any]] = []
    for point in points:
        if point.score < threshold:
            continue
        payload = point.payload or {}
        source_file = str(payload.get("source_file", "unknown.md"))
        section_title = str(payload.get("section_title", "General"))
        content = str(payload.get("content", ""))
        results.append(
            {
                "score": round(float(point.score), 4),
                "source_file": source_file,
                "section_title": section_title,
                "citation": format_citation(source_file, section_title),
                "content": content,
            }
        )
    return results


def format_search_results(results: list[dict[str, Any]]) -> str:
    """Format retrieved chunks for LLM consumption with explicit low-confidence signal."""
    if not results:
        return (
            "No relevant policy section found in the company policy documents. "
            "Do NOT guess or invent policy details. Inform the employee that this topic "
            "is not covered in current HR/IT policies and offer to raise a support ticket."
        )

    blocks = []
    for item in results:
        blocks.append(
            f"Source: {item['citation']} (similarity={item['score']})\n{item['content']}"
        )
    return "\n\n---\n\n".join(blocks)
