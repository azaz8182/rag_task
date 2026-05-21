"""Diagnostic script for Chroma collection and metadata filters."""

from app.db.vector_store import get_vector_store
from app.services.embedding_service import get_embedding_service

vs = get_vector_store()
c = vs._collection
print("count:", c.count())
print("get no filter:", len(c.get(include=["metadatas"])["ids"]))
print("get eq False:", len(c.get(where={"is_deleted": {"$eq": False}}, include=["metadatas"])["ids"]))

emb = get_embedding_service().embed_query("proxy failure")
q = c.query(query_embeddings=[emb], n_results=3, include=["documents", "metadatas", "distances"])
print("query NO where:", len(q["ids"][0]))
q2 = c.query(
    query_embeddings=[emb],
    n_results=3,
    where={"is_deleted": {"$eq": False}},
    include=["documents", "metadatas", "distances"],
)
print("query WITH where:", len(q2["ids"][0]))
