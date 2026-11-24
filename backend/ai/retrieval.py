import hashlib
import json
import re
import threading
import unicodedata
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from ..db import ROOT
from ..domain import SEOUL
from .provider import LocalAIError
from .scope import foreign_lookup


def corpus(updates=()):
    from ..policy_updates import merge_revisions
    policies = json.loads((ROOT / "policy-data.json").read_text(encoding="utf-8"))
    docs = [{**d, "id": f'{d["id"]}-v{d["version"]}', "roles": ["personal", "business", "staff", "admin"], "scope": "public", "location": d["article"]} for d in policies]
    docs += json.loads((ROOT / "ai-documents.json").read_text(encoding="utf-8"))
    return merge_revisions(docs, updates)


def authorized_documents(role, owner, ticket_ids=(), extra=(), at=None, updates=()):
    from ..policy_updates import policy_day
    day = datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(SEOUL).date().isoformat() if at else policy_day()
    docs = []
    for doc in [*corpus(updates), *extra]:
        allowed = role in doc["roles"] and (doc["scope"] == "public" or
                    doc["scope"] == "owner" and doc.get("owner") == owner or
                    doc["scope"] == "ticket" and doc.get("ticketId") in ticket_ids)
        if allowed and doc["effective"] <= day < doc.get("until", "9999-12-31"):
            docs.append(doc.copy())
    return day, docs


def keyword_rank(query, docs):
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query))
    matches = [{**d, "score": sum(len(t) for t in d["terms"] if t in text)} for d in docs]
    return sorted([d for d in matches if d["score"]], key=lambda d: (-d["score"], d["id"]))


def document_key(doc):
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class PolicyRetriever:
    def __init__(self, provider, path=None):
        self.provider = provider
        self.path = path
        self.client = None
        self.lock = threading.RLock()

    def close(self):
        if self.client:
            self.client.close()

    def vectors(self, query, docs):
        status = self.provider.status()
        if not status["embeddingReady"]:
            raise LocalAIError("임베딩 모델 미설정")
        identity = status["embeddingModel"] + ":" + str(status.get("embeddingDigest"))
        collection = "policies_" + hashlib.sha256(identity.encode()).hexdigest()[:16]
        keyed = {document_key(d): d for d in docs}
        if not keyed:
            return []
        with self.lock:
            if self.client is None:
                if self.path:
                    Path(self.path).mkdir(parents=True, exist_ok=True)
                self.client = QdrantClient(path=str(self.path), force_disable_check_same_thread=True) if self.path else QdrantClient(":memory:")
            q = self.provider.embed([query], query=True)[0]
            if not self.client.collection_exists(collection):
                self.client.create_collection(collection, vectors_config=models.VectorParams(size=len(q), distance=models.Distance.COSINE))
            ids = {k: str(uuid5(NAMESPACE_URL, identity + k)) for k in keyed}
            present = {str(p.id) for p in self.client.retrieve(collection, ids=list(ids.values()), with_payload=False)}
            missing = [k for k in keyed if ids[k] not in present]
            if missing:
                embedded = self.provider.embed([keyed[k]["title"] + " · " + keyed[k]["text"] for k in missing])
                self.client.upsert(collection, points=[models.PointStruct(id=ids[k], vector=v, payload={"key": k}) for k, v in zip(missing, embedded)])
            # Filters are built from current server-authorized document hashes, never LLM fields.
            found = self.client.query_points(collection, query=q, query_filter=models.Filter(must=[models.FieldCondition(key="key", match=models.MatchAny(any=list(keyed)))]),
                                             limit=10, score_threshold=self.provider.config.vector_threshold).points
            return [{**keyed[p.payload["key"]], "score": p.score} for p in found if p.payload.get("key") in keyed]

    def search(self, query, docs, method="hybrid"):
        if foreign_lookup(query):
            return {"matches": [], "method": method, "fallback": None, "scopeRejected": True}
        lexical = keyword_rank(query, docs)
        if method == "keyword":
            return {"matches": lexical[:3], "method": "keyword", "fallback": None}
        try:
            semantic = self.vectors(query, docs)
        except Exception:
            # A missing/locked local cache or unavailable embedding never exposes a wider corpus.
            return {"matches": lexical[:3], "method": "keyword", "fallback": "임베딩 검색 실패 · 키워드 검색으로 대체"}
        if method == "vector":
            return {"matches": semantic[:3], "method": "vector", "fallback": None}
        scores, by_id = {}, {}
        for ranked in [lexical, semantic]:
            for index, doc in enumerate(ranked):
                scores[doc["id"]] = scores.get(doc["id"], 0) + 1 / (60 + index + 1)
                by_id[doc["id"]] = doc
        ids = sorted(scores, key=lambda key: (-scores[key], key))[:3]
        return {"matches": [{**by_id[key], "score": scores[key]} for key in ids], "method": "hybrid", "fallback": None}
