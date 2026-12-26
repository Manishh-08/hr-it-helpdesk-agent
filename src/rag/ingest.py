"""Section-aware markdown chunker and idempotent Qdrant ingestion pipeline."""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from src.config import POLICIES_DIR, get_settings

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 1536
_POINT_NAMESPACE = uuid.UUID("6f9b42c8-2f71-4c2b-9a4e-5e7d91c08a11")
_H2_SPLIT_RE = re.compile(r"(?m)^##\s+(.+?)\s*$")


@dataclass(frozen=True)
class PolicyChunk:
    point_id: str
    source_file: str
    section_title: str
    content: str
    embedding_text: str


def _make_point_id(source_file: str, section_title: str) -> str:
    return str(uuid.uuid5(_POINT_NAMESPACE, f"{source_file}::{section_title}"))


def chunk_markdown_file(path: Path) -> list[PolicyChunk]:
    """Split a markdown policy document by `## ` headers preserving semantic boundaries."""
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []

    source_file = path.name
    matches = list(_H2_SPLIT_RE.finditer(raw))
    if not matches:
        return [
            PolicyChunk(
                point_id=_make_point_id(source_file, "Overview"),
                source_file=source_file,
                section_title="Overview",
                content=raw,
                embedding_text=f"{source_file}\n\n{raw}",
            )
        ]

    # Extract document H1 title if present so every chunk keeps document context
    preamble = raw[: matches[0].start()].strip()
    doc_title = source_file
    for line in preamble.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            doc_title = stripped[2:].strip()
            break

    chunks: list[PolicyChunk] = []
    for idx, match in enumerate(matches):
        section_title = match.group(1).strip()
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw)
        body = raw[start:end].strip()
        if not body:
            continue
        content = f"## {section_title}\n\n{body}"
        embedding_text = f"Document: {doc_title} ({source_file})\nSection: {section_title}\n\n{body}"
        chunks.append(
            PolicyChunk(
                point_id=_make_point_id(source_file, section_title),
                source_file=source_file,
                section_title=section_title,
                content=content,
                embedding_text=embedding_text,
            )
        )
    return chunks


def load_policy_chunks(policies_dir: Path = POLICIES_DIR) -> list[PolicyChunk]:
    if not policies_dir.exists():
        raise FileNotFoundError(f"Policies directory not found: {policies_dir}")
    chunks: list[PolicyChunk] = []
    for md_path in sorted(policies_dir.glob("*.md")):
        chunks.extend(chunk_markdown_file(md_path))
    return chunks


def _get_openai_client() -> OpenAI:
    settings = get_settings()
    kwargs: dict = {"api_key": settings.llm_api_key}
    if settings.effective_base_url:
        kwargs["base_url"] = settings.effective_base_url
    return OpenAI(**kwargs)


def _get_qdrant_client() -> QdrantClient:
    settings = get_settings()
    return QdrantClient(url=settings.qdrant_url)


def ensure_collection(client: QdrantClient, collection_name: str, recreate: bool = False) -> None:
    exists = client.collection_exists(collection_name)
    if exists and recreate:
        client.delete_collection(collection_name)
        exists = False
    if not exists:
        client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection '%s' (%d dims, Cosine).", collection_name, EMBEDDING_DIM)


def ingest_policies(policies_dir: Path = POLICIES_DIR, recreate: bool = False) -> int:
    """Chunk, embed, and idempotently upsert all policy markdown files into Qdrant."""
    settings = get_settings()
    chunks = load_policy_chunks(policies_dir)
    if not chunks:
        logger.warning("No policy chunks found in %s", policies_dir)
        return 0

    openai_client = _get_openai_client()
    qdrant_client = _get_qdrant_client()
    ensure_collection(qdrant_client, settings.qdrant_collection, recreate=recreate)

    texts = [c.embedding_text for c in chunks]
    response = openai_client.embeddings.create(
        model=settings.embedding_model,
        input=texts,
    )
    embeddings = [item.embedding for item in sorted(response.data, key=lambda d: d.index)]

    points = [
        PointStruct(
            id=chunk.point_id,
            vector=vector,
            payload={
                "source_file": chunk.source_file,
                "section_title": chunk.section_title,
                "content": chunk.content,
            },
        )
        for chunk, vector in zip(chunks, embeddings, strict=True)
    ]

    qdrant_client.upsert(
        collection_name=settings.qdrant_collection,
        points=points,
        wait=True,
    )

    info = qdrant_client.get_collection(settings.qdrant_collection)
    logger.info(
        "Upserted %d policy chunks into '%s' (total points in collection: %s).",
        len(points),
        settings.qdrant_collection,
        info.points_count,
    )
    return len(points)


def ensure_ingested() -> int:
    """Auto-ingest policy documents on startup if the collection is missing or empty."""
    settings = get_settings()
    client = _get_qdrant_client()
    if client.collection_exists(settings.qdrant_collection):
        count = client.get_collection(settings.qdrant_collection).points_count or 0
        if count > 0:
            logger.info(
                "Qdrant collection '%s' already populated with %d points.",
                settings.qdrant_collection,
                count,
            )
            return count
    logger.info("Qdrant collection '%s' empty or missing; ingesting policies...", settings.qdrant_collection)
    return ingest_policies()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    upserted = ingest_policies()
    client = _get_qdrant_client()
    settings = get_settings()
    total = client.get_collection(settings.qdrant_collection).points_count
    print(f"Ingested {upserted} chunks into '{settings.qdrant_collection}' (total points: {total}).")


if __name__ == "__main__":
    main()
