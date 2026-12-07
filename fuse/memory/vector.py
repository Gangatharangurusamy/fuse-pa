import hashlib
from datetime import datetime, timezone

import httpx
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, MatchValue, PointStruct, VectorParams

from config import settings

COLLECTION_NAME = "fuse_memories"
EMBEDDING_DIM = 1024
JINA_URL = "https://api.jina.ai/v1/embeddings"


def get_qdrant_client() -> QdrantClient:
    if not settings.QDRANT_URL or not settings.QDRANT_API_KEY:
        raise RuntimeError("Qdrant Cloud is not configured")

    return QdrantClient(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)


def ensure_collection() -> None:
    client = get_qdrant_client()
    collections = client.get_collections().collections
    if any(collection.name == COLLECTION_NAME for collection in collections):
        return

    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
    )


async def get_embedding(text: str, task: str = "retrieval.passage") -> list[float]:
    if not settings.JINA_API_KEY:
        raise RuntimeError("JINA_API_KEY is not configured")

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            JINA_URL,
            headers={"Authorization": f"Bearer {settings.JINA_API_KEY}"},
            json={"model": "jina-embeddings-v3", "input": [text], "task": task},
        )
        response.raise_for_status()
        data = response.json()

    values = data["data"][0]["embedding"]
    if len(values) != EMBEDDING_DIM:
        raise RuntimeError("Unexpected Jina embedding dimension")
    return values


def make_point_id(user_id: int, memory_type: str, source_id: int) -> int:
    digest = hashlib.sha256(f"{user_id}:{memory_type}:{source_id}".encode()).hexdigest()
    return int(digest[:15], 16)


async def upsert_memory(user_id: int, text: str, memory_type: str, source_id: int) -> None:
    ensure_collection()
    vector = await get_embedding(text, "retrieval.passage")
    point_id = make_point_id(user_id, memory_type, source_id)

    get_qdrant_client().upsert(
        collection_name=COLLECTION_NAME,
        points=[
            PointStruct(
                id=point_id,
                vector=vector,
                payload={
                    "user_id": user_id,
                    "text": text,
                    "type": memory_type,
                    "source_id": source_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
        ],
    )


async def search_memories(user_id: int, query: str, limit: int = 5) -> list[str]:
    ensure_collection()
    vector = await get_embedding(query, "retrieval.query")
    result = get_qdrant_client().search(
        collection_name=COLLECTION_NAME,
        query_vector=vector,
        limit=limit,
        query_filter=Filter(
            must=[FieldCondition(key="user_id", match=MatchValue(value=user_id))]
        ),
    )
    return [str(point.payload["text"]) for point in result if point.payload and "text" in point.payload]
