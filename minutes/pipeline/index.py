"""Embedding and vector search. Heavy libraries load on first use."""
from dataclasses import dataclass
from functools import lru_cache

from django.conf import settings

COLLECTION = "minutes"
BATCH = 256


@dataclass(frozen=True)
class Hit:
    document_id: int
    page: int
    text: str
    similarity: float


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.EMBEDDING_MODEL)


@lru_cache(maxsize=1)
def _collection():
    import chromadb
    from chromadb.config import Settings

    client = chromadb.PersistentClient(
        path=str(settings.CHROMA_DIR), settings=Settings(anonymized_telemetry=False)
    )
    return client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})


def _embed(texts):
    vectors = _model().encode(
        texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False
    )
    return vectors.tolist()


def add_chunks(document, chunks):
    collection = _collection()
    for start in range(0, len(chunks), BATCH):
        batch = chunks[start : start + BATCH]
        texts = [chunk.text for chunk in batch]
        collection.add(
            ids=[f"{document.pk}:{start + i}" for i in range(len(batch))],
            embeddings=_embed(texts),
            documents=texts,
            metadatas=[
                {
                    "document_id": document.pk,
                    "meeting_id": document.meeting_id,
                    "page": chunk.page,
                }
                for chunk in batch
            ],
        )


def remove_document(document_id):
    _collection().delete(where={"document_id": document_id})


def _where(meeting_id, document_id):
    conditions = []
    if meeting_id:
        conditions.append({"meeting_id": meeting_id})
    if document_id:
        conditions.append({"document_id": document_id})
    if len(conditions) > 1:
        return {"$and": conditions}
    return conditions[0] if conditions else None


def search(query, meeting_id=None, limit=10, document_id=None):
    collection = _collection()
    total = collection.count()
    if total == 0:
        return []
    result = collection.query(
        query_embeddings=_embed([query]),
        n_results=min(total, limit * 4),
        where=_where(meeting_id, document_id),
        include=["documents", "metadatas", "distances"],
    )

    hits, seen = [], set()
    rows = zip(result["documents"][0], result["metadatas"][0], result["distances"][0])
    for text, meta, distance in rows:
        similarity = 1 - distance
        if similarity < settings.SEARCH_MIN_SIMILARITY:
            break  # rows arrive best-first
        key = (meta["document_id"], meta["page"])
        if key in seen:
            continue
        seen.add(key)
        hits.append(Hit(meta["document_id"], meta["page"], text, similarity))
        if len(hits) == limit:
            break
    return hits
