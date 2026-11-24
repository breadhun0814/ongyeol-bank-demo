import math
import os
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama
from langsmith import tracing_context


class LocalAIError(Exception):
    pass


@dataclass
class AIConfig:
    mode: str = "auto"
    base_url: str = "http://127.0.0.1:11434"
    chat_model: str = "qwen3:4b"
    embedding_model: str = "qwen3-embedding:0.6b"
    timeout: float = 45
    vector_threshold: float = 0.455

    @classmethod
    def from_env(cls):
        return cls(mode=os.getenv("BANK_AI_MODE", "auto"), base_url=os.getenv("BANK_OLLAMA_URL", "http://127.0.0.1:11434"),
                   chat_model=os.getenv("BANK_CHAT_MODEL", "qwen3:4b"),
                   embedding_model=os.getenv("BANK_EMBED_MODEL", "qwen3-embedding:0.6b"),
                   timeout=float(os.getenv("BANK_AI_TIMEOUT", "45")),
                   vector_threshold=float(os.getenv("BANK_VECTOR_THRESHOLD", "0.455")))

    def __post_init__(self):
        parsed = urlsplit(self.base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
            raise ValueError("BANK_OLLAMA_URL은 로컬 HTTP 주소만 허용합니다.")
        if self.mode not in {"off", "auto", "local"}:
            raise ValueError("BANK_AI_MODE는 off, auto, local 중 하나여야 합니다.")
        if not 0 < self.timeout <= 120 or not 0 <= self.vector_threshold <= 1:
            raise ValueError("AI 제한 시간과 검색 기준을 확인해 주세요.")
        for name in [self.chat_model, self.embedding_model]:
            if not name or "cloud" in name.lower():
                raise ValueError("로컬 모델 이름을 지정해 주세요.")


class OllamaProvider:
    def __init__(self, config):
        self.config = config
        self._cached = None
        self._checked = 0

    def client(self, timeout=None):
        return httpx.Client(base_url=self.config.base_url, timeout=timeout or self.config.timeout,
                            trust_env=False, follow_redirects=False)

    def status(self, refresh=False):
        if self._cached is not None and not refresh and time.monotonic() - self._checked < 10:
            return self._cached.copy()
        result = {"mode": self.config.mode, "ready": False, "embeddingReady": False,
                  "chatModel": self.config.chat_model, "embeddingModel": self.config.embedding_model,
                  "chatDigest": None, "embeddingDigest": None, "localOnly": True,
                  "reason": "규칙 기반 모드", "runtime": "미확인"}
        if self.config.mode != "off":
            try:
                with self.client(3) as client:
                    tags = client.get("/api/tags"); tags.raise_for_status()
                    models = {m["name"]: m for m in tags.json()["models"]}
                    result["runtime"] = client.get("/api/version").json().get("version", "미확인")
                    for name, ready, digest, capability in [
                        (self.config.chat_model, "ready", "chatDigest", "completion"),
                        (self.config.embedding_model, "embeddingReady", "embeddingDigest", "embedding")]:
                        if name not in models:
                            continue
                        response = client.post("/api/show", json={"model": name}); response.raise_for_status()
                        info = response.json()
                        if info.get("remote_host") or info.get("remote_model"):
                            continue
                        result[ready] = capability in info.get("capabilities", [])
                        result[digest] = models[name].get("digest")
                result["reason"] = "로컬 모델 사용 가능" if result["ready"] else "로컬 채팅 모델이 없습니다. 규칙 기반으로 처리합니다."
            except (httpx.HTTPError, ValueError, KeyError):
                result["reason"] = "Ollama 연결을 확인해 주세요. 규칙 기반으로 처리합니다."
        self._cached, self._checked = result, time.monotonic()
        return result.copy()

    def structured(self, schema, instruction, payload):
        if not self.status()["ready"]:
            raise LocalAIError("로컬 채팅 모델 사용 불가")
        model = ChatOllama(model=self.config.chat_model, base_url=self.config.base_url, temperature=0,
                           reasoning=False, num_ctx=4096, num_predict=650, keep_alive="5m",
                           client_kwargs={"trust_env": False, "timeout": self.config.timeout, "follow_redirects": False})
        prompt = ChatPromptTemplate.from_messages([("system", instruction), ("human", "{payload}")])
        chain = prompt | model.with_structured_output(schema, method="json_schema")
        try:
            # Do not inherit remote tracing from another project or the shell.
            with tracing_context(enabled=False):
                return chain.invoke({"payload": payload}, config={"callbacks": []})
        except Exception as error:
            raise LocalAIError("로컬 모델 응답을 확인하지 못했습니다.") from error

    def embed(self, texts, query=False):
        if not self.status()["embeddingReady"]:
            raise LocalAIError("로컬 임베딩 모델 사용 불가")
        if query:
            texts = ["Instruct: Retrieve relevant Korean banking policy passages for the question.\nQuery: " + t for t in texts]
        try:
            with self.client() as client:
                response = client.post("/api/embed", json={"model": self.config.embedding_model, "input": texts,
                                                            "truncate": False, "keep_alive": "5m"})
                response.raise_for_status()
                vectors = response.json()["embeddings"]
            if len(vectors) != len(texts) or not vectors or not vectors[0] or any(len(v) != len(vectors[0]) or any(not math.isfinite(x) for x in v) for v in vectors):
                raise ValueError("임베딩 형식")
            return vectors
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise LocalAIError("로컬 임베딩 요청 실패") from error
