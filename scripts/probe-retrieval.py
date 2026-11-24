"""Calibration scores from real local embeddings. Does not select using test questions."""
import json
import argparse
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ai.provider import AIConfig, OllamaProvider
from backend.ai.retrieval import PolicyRetriever, authorized_documents, document_key
from backend.domain import stamp

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--output", default="test-results/retrieval-development-current.json")
args = parser.parse_args()
target = root / args.output
if target.exists():
    raise RuntimeError("기록을 덮어쓰지 않습니다. --output으로 새 경로를 지정하세요.")
target.parent.mkdir(parents=True, exist_ok=True)
dataset = json.loads((root / "evaluation/retrieval-development.json").read_text(encoding="utf-8"))
config = AIConfig(vector_threshold=0)
provider = OllamaProvider(config)
assert provider.status()["embeddingReady"], "실제 로컬 임베딩이 필요합니다."
_, docs = authorized_documents("personal", "customer-1", at=dataset["asOf"])
records = []
with tempfile.TemporaryDirectory(prefix="ongyeol-calibration-") as directory:
    retriever = PolicyRetriever(provider, Path(directory)/"vectors")
    try:
        for case in dataset["cases"]:
            found = retriever.vectors(case["query"], docs)
            record = {**case, "ranked": [{"id": d["id"], "score": d["score"]} for d in found]}
            records.append(record)
            print(case["family"],[(d["id"],round(d["score"],3)) for d in found[:3]],flush=True)
    finally:
        retriever.close()
result = {"type":"actual-embedding-development-calibration", "at":stamp(), "model":provider.status(),"split":dataset["split"],"records":records,
          "corpus":[{"id":d["id"],"hash":document_key(d)}for d in docs]}
target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
