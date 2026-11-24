"""Replay recorded test families as regression; never overwrite their first-pass record."""
import json
import argparse
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ai.provider import AIConfig, OllamaProvider
from backend.ai.retrieval import PolicyRetriever, authorized_documents, document_key
from backend.domain import stamp

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--output", default="test-results/retrieval-regression-current.json")
args = parser.parse_args()
target = root / args.output
if target.exists():
    raise RuntimeError("기록을 덮어쓰지 않습니다. --output으로 새 경로를 지정하세요.")
target.parent.mkdir(parents=True, exist_ok=True)
development = json.loads((root / "evaluation/retrieval-development.json").read_text(encoding="utf-8"))
dataset = json.loads((root / "evaluation/retrieval-heldout.json").read_text(encoding="utf-8"))
assert not {c["family"] for c in development["cases"]} & {c["family"] for c in dataset["cases"]}
assert not {c["query"] for c in development["cases"]} & {c["query"] for c in dataset["cases"]}
_, docs = authorized_documents("personal", "customer-1", at=dataset["asOf"])
records = []
with tempfile.TemporaryDirectory(prefix="ongyeol-heldout-") as directory:
    provider = OllamaProvider(AIConfig(vector_threshold=0))
    retriever = PolicyRetriever(provider, Path(directory)/"vectors")
    try:
        for case in dataset["cases"]:
            start=time.perf_counter()
            ranked = retriever.vectors(case["query"], docs)
            records.append({**case, "ranked":[{"id":d["id"],"score":d["score"]} for d in ranked], "elapsedMs":round((time.perf_counter()-start)*1000,2)})
    finally:
        retriever.close()
report={"type":"actual-local-embedding-regression-replay", "at":stamp(), "status":provider.status(), "split":"regression-replay", "originalSplit":dataset["split"],
        "description":"최초 시험 이후 관찰한 같은 질문의 회귀 재실행. 독립적인 새 시험이 아니다. 범위 문장 검사를 적용하기 전의 벡터 검색만 비교한다.",
        "corpus":[{"id":d["id"],"hash":document_key(d)}for d in docs], "thresholdSelectedFrom":"retrieval-development-scores.json", "results":{}}
for threshold in [0.55,0.455]:
    cases=[]
    for row in records:
        found=[d["id"] for d in row["ranked"] if d["score"]>=threshold][:3]
        correct=bool(set(found)&set(row["expected"])) if row["expected"] else not found
        cases.append({**row,"found":found,"pass":correct})
    relevant=[r for r in cases if r["expected"]];ood=[r for r in cases if not r["expected"]]
    report["results"][str(threshold)]={"relevantCorrect":sum(c["pass"] for c in relevant),"relevantTotal":len(relevant),"noAnswerCorrect":sum(c["pass"] for c in ood),"noAnswerTotal":len(ood),"cases":cases}
    print(threshold,report["results"][str(threshold)]["relevantCorrect"],"/",len(relevant),"OOD",report["results"][str(threshold)]["noAnswerCorrect"],"/",len(ood),flush=True)
target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
