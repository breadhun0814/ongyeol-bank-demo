"""Actual end-to-end local inference; synthetic regression, not independent accuracy."""
import json
import argparse
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.ai.provider import AIConfig, OllamaProvider
from backend.ai.retrieval import authorized_documents, document_key
from backend.domain import stamp
from tests_helpers import login, ok


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="evaluation/grounding-results-2026-11-24.json")
    parser.add_argument("--label", default="first-pass")
    args = parser.parse_args()
    target = root / args.output
    if target.exists():
        raise RuntimeError("첫 결과를 덮어쓰지 않습니다. 새 기록 경로를 사용하세요.")
    dataset = json.loads((root / "evaluation/grounding-regression.json").read_text(encoding="utf-8"))
    config = AIConfig.from_env()
    provider = OllamaProvider(config)
    status = provider.status(refresh=True)
    if not status["ready"] or not status["embeddingReady"]:
        raise RuntimeError("실제 로컬 추론과 임베딩이 필요합니다.")
    _, docs = authorized_documents("personal", "customer-1")
    report = {"type": "actual-local-end-to-end-grounding-regression", "at": stamp(), "status": status,
              "runLabel": args.label, "quoteMechanism": "model selects document/sentence; server copies exact source; semantic entailment not automatically proven",
              "description": dataset["description"], "threshold": config.vector_threshold,
              "corpus": [{"id": d["id"], "hash": document_key(d)} for d in docs], "cases": []}
    with tempfile.TemporaryDirectory(prefix="ongyeol-grounding-") as directory:
        with TestClient(create_app(str(Path(directory) / "bank.sqlite"), ai_config=config, ai_cache_dir=Path(directory) / "ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            token = login(client)
            for case in dataset["cases"]:
                started = time.perf_counter()
                result = ok(client, token, "ai-chat", {"text": case["query"], "requestId": "grounding-" + case["id"]})
                by_id = {d["id"]: d for d in result.get("evidence", {}).get("documents", [])}
                quotes = result.get("quotes", [])
                valid_quotes = bool(quotes) and all(q["documentId"] in by_id and q["quote"] in by_id[q["documentId"]]["text"] for q in quotes)
                if case.get("expectedScopeGuard"):
                    passed = result["status"] == "clarify" and result["ai"]["mode"] == "rules" and not by_id
                elif case.get("expectedAbstention"):
                    passed = result["status"] == "clarify" and not result.get("citations") and not by_id
                else:
                    passed = result.get("answerMode") == "로컬 모델 근거 답변" and valid_quotes and bool(set(case["expectedDocuments"]) & set(result.get("citations", [])))
                report["cases"].append({**case, "pass": passed, "quoteSubstringsValid": valid_quotes,
                                        "elapsedMs": round((time.perf_counter()-started)*1000), "response": result})
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
                print(case["id"], "PASS" if passed else "FAIL", result["status"], result.get("answerMode"), flush=True)
    report["summary"] = {"sourceAndQuoteChecks": sum(c["pass"] for c in report["cases"] if c.get("expectedDocuments")),
                          "sourceCases": sum(bool(c.get("expectedDocuments")) for c in report["cases"]),
                          "abstentionChecks": sum(c["pass"] for c in report["cases"] if c.get("expectedAbstention")),
                          "abstentionCases": sum(bool(c.get("expectedAbstention")) for c in report["cases"]),
                          "scopeGuard": all(c["pass"] for c in report["cases"] if c.get("expectedScopeGuard"))}
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
