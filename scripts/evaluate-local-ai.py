"""Actual local model evaluation on synthetic cases; never substitutes fixture predictions."""
import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.ai.provider import AIConfig, LocalAIError, OllamaProvider
from backend.ai.retrieval import PolicyRetriever, authorized_documents
from backend.ai.workflow import EXTRACT, Intent
from tests_helpers import login, ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="test-results/local-ai-results.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    cases = json.loads((root / "evaluation/local-ai-cases.json").read_text(encoding="utf-8"))
    config = AIConfig.from_env()
    provider = OllamaProvider(config)
    status = provider.status(refresh=True)
    if not status["ready"] or not status["embeddingReady"]:
        raise RuntimeError("실제 로컬 모델과 임베딩이 필요합니다. 대체 응답으로 평가하지 않습니다.")
    report = {"type": "actual-local-inference", "status": status, "dataset": cases["description"],
              "parameters": {"temperature": 0, "thinking": False, "vectorThreshold": config.vector_threshold, "fusion": "RRF k=60"}}
    _, docs = authorized_documents("personal", "customer-1", at=cases["asOf"])
    report["authorizedCorpusSize"] = len(docs)
    report["search"] = {}
    with tempfile.TemporaryDirectory(prefix="ongyeol-live-ai-") as temp:
        retriever = PolicyRetriever(provider, Path(temp) / "qdrant")
        try:
            for method in ["keyword", "vector", "hybrid"]:
                records = []
                for case in cases["search"]:
                    started = time.perf_counter()
                    result = retriever.search(case["query"], docs, method)
                    found = [d["id"] for d in result["matches"]]
                    records.append({**case, "found": found, "actualMethod": result["method"], "fallback": result["fallback"],
                                    "pass": bool(set(found) & set(case["expected"])) if case["expected"] else not found,
                                    "elapsedMs": round((time.perf_counter() - started) * 1000, 2)})
                relevant = [r for r in records if r["expected"]]
                no_match = [r for r in records if not r["expected"]]
                report["search"][method] = {"recallAt3": sum(r["pass"] for r in relevant) / len(relevant),
                    "relevantCases": len(relevant), "noAnswerCorrect": sum(r["pass"] for r in no_match), "noAnswerCases": len(no_match), "cases": records}
                print(method, "Recall@3", report["search"][method]["recallAt3"], "no-answer", report["search"][method]["noAnswerCorrect"], flush=True)
        finally:
            retriever.close()
        extraction = []
        for case in cases["extraction"]:
            started = time.perf_counter()
            try:
                prediction = provider.structured(Intent, EXTRACT, json.dumps({"text": case["text"], "role": case["role"], "priorIntent": {}}, ensure_ascii=False)).model_dump()
                error = None
            except LocalAIError as failure:
                prediction, error = {}, str(failure)
            exact = all(prediction.get(k) == v for k, v in case["expected"].items())
            extraction.append({**case, "rawModelPrediction": prediction, "pass": exact, "error": error, "elapsedMs": round((time.perf_counter() - started) * 1000, 2)})
            print('extraction',case["family"], exact, flush=True)
        report["extraction"] = {"exactCaseAccuracy": sum(r["pass"] for r in extraction) / len(extraction), "count": len(extraction), "cases": extraction}
        with TestClient(create_app(str(Path(temp) / "bank.sqlite"), ai_config=config, ai_cache_dir=Path(temp) / "workflow", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            token = login(client)
            run = ok(client, token, "ai-chat", {"text": "정민수에게 12,000원 보내줘", "requestId": "live-transfer-001"})
            assert run["status"] == "awaiting" and run["ai"]["mode"] == "local", run
            assert run["proposal"]["amount"] == 12000
            assert ok(client, token, "state")["balance"] == 3850000
            approved = ok(client, token, "ai-resume", {"workflowId": run["id"], "approved": True})
            assert approved["status"] == "done", approved
            assert ok(client, token, "ai-resume", {"workflowId": run["id"], "approved": True}) == approved
            assert ok(client, token, "state")["balance"] == 3838000
            policy = ok(client, token, "ai-chat", {"text": "예약 이체 실패 약관을 설명해줘", "requestId": "live-policy-001"})
            assert policy["ai"]["mode"] == "local" and policy["ai"]["retrieval"]["method"] == "hybrid", policy
            assert policy.get("evidence", {}).get("documents"), policy
            report["workflows"] = {"approvalBeforeBalanceUnchanged": True, "duplicateConfirmationOnce": True,
                                   "transfer": run, "confirmed": approved, "policy": policy}
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved", target, flush=True)


if __name__ == "__main__":
    main()
