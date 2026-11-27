"""Actual local inference on fixed synthetic development cases; never overwrites a report."""
import argparse
import hashlib
import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.ai.provider import AIConfig, LocalAIError, OllamaProvider
from backend.ai.workflow import EXTRACT, Intent
from tests_helpers import login, ok


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="test-results/extension-ai-results.json")
    args = parser.parse_args()
    target = Path(args.output)
    if target.exists():
        raise RuntimeError("기존 결과를 덮어쓰지 않습니다. 새 --output 경로를 지정해 주세요.")
    root = Path(__file__).resolve().parents[1]
    dataset_path = root/"evaluation/extension-ai-cases.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    config = AIConfig.from_env()
    provider = OllamaProvider(config)
    status = provider.status(refresh=True)
    if not status["ready"] or not status["embeddingReady"]:
        raise RuntimeError("실제 로컬 모델과 임베딩이 필요합니다. 대체 응답으로 평가하지 않습니다.")
    report = {"type": "actual-local-extension-development-regression", "startedAt": datetime.now(timezone.utc).isoformat(),
              "dataset": dataset["description"], "datasetSHA256": hashlib.sha256(dataset_path.read_bytes()).hexdigest(),
              "status": status, "rawExtraction": [], "workflows": []}
    target.parent.mkdir(parents=True, exist_ok=True)
    def save():
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    save()
    for case in dataset["cases"]:
        started = time.perf_counter()
        try:
            prediction = provider.structured(Intent, EXTRACT, json.dumps({"text": case["text"], "role": case["role"], "priorIntent": case.get("priorIntent", {})}, ensure_ascii=False)).model_dump()
            failure = None
        except LocalAIError as error:
            prediction, failure = {}, str(error)
        passed = all(prediction.get(key) == value for key, value in case["expected"].items())
        report["rawExtraction"].append({**case, "rawModelPrediction": prediction, "pass": passed, "error": failure, "elapsedMs": round((time.perf_counter()-started)*1000, 2)})
        save()
        print("RAW", case["family"], passed, flush=True)
    report["rawSummary"] = {"matchedCases": sum(row["pass"] for row in report["rawExtraction"]), "count": len(report["rawExtraction"]), "serverCorrectionsIncluded": False}
    with tempfile.TemporaryDirectory(prefix="ongyeol-extension-ai-") as directory:
        temp = Path(directory)
        with TestClient(create_app(str(temp/"bank.sqlite"), ai_config=config, ai_provider=provider, ai_cache_dir=temp/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            personal, second, business = login(client), login(client, username="personal-2"), login(client, "business")
            p = ok(client, personal, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 100000})
            ok(client, personal, "savings-open-confirm", {"id": p["id"]})
            def ask(token, text, expected_status, check):
                started = time.perf_counter()
                result = ok(client, token, "ai-chat", {"text": text, "requestId": str(uuid4())})
                passed = result["status"] == expected_status and result.get("ai", {}).get("mode") == "local" and check(result)
                report["workflows"].append({"text": text, "expectedStatus": expected_status, "pass": bool(passed), "elapsedMs": round((time.perf_counter()-started)*1000, 2), "response": result})
                save()
                print("FLOW", text, bool(passed), flush=True)
                return result
            ask(personal, "예금 잔액 알려줘", "done", lambda result: "100,000원" in result["text"] and "3,750,000원" not in result["text"])
            ask(personal, "전체 잔액 알려줘", "done", lambda result: "3,850,000원" in result["text"])
            ask(personal, "전체 예금 잔액 알려줘", "done", lambda result: "100,000원" in result["text"] and "3,850,000원" not in result["text"])
            ask(second, "예금 잔액 알려줘", "done", lambda result: "0원" in result["text"])
            ask(personal, "예금 잔액증명서 발급해줘", "clarify", lambda result: not result.get("statement"))
            ask(personal, "예금 제외한 전체 잔액 알려줘", "clarify", lambda result: not result.get("evidence"))
            p = ok(client, business, "invoice-preview", {"invoiceId": "INV-205", "customer": "실제 추론 합성 기업", "amount": 500, "due": "2026-12-31"})
            ok(client, business, "invoice-confirm", {"id": p["id"]})
            day = ok(client, business, "state")["businessDate"]
            p = ok(client, business, "deposit-preview", {"payer": "합성 입금자", "invoice": "INV-205", "amount": 200, "receivedDate": day})
            incoming = ok(client, business, "deposit-confirm", {"id": p["id"]})
            ask(business, "INV-205 미수금 알려줘", "done", lambda result: "500원" in result["text"] and "750,000원" not in result["text"])
            result = ask(business, incoming["id"]+" INV-205 정산 미리보기", "awaiting", lambda result: result.get("proposal", {}).get("total") == 200 and result["proposal"]["invoiceId"] == "INV-205")
            if result["status"] == "awaiting":
                before = ok(client, business, "state")
                confirmed = ok(client, business, "ai-resume", {"workflowId": result["id"], "approved": True})
                duplicate = ok(client, business, "ai-resume", {"workflowId": result["id"], "approved": True})
                after = ok(client, business, "state")
                report["settlementApproval"] = {"beforePaid": next(row["paid"] for row in before["invoices"] if row["id"] == "INV-205"),
                    "afterPaid": next(row["paid"] for row in after["invoices"] if row["id"] == "INV-205"), "initialInvoiceUnaffected": next(row["paid"] for row in after["invoices"] if row["id"] == "INV-204") == 0,
                    "duplicateResponseEqual": confirmed == duplicate, "settlementCount": len(after["settlements"])}
            ask(personal, "김여울에게 0.5원 보내줘", "clarify", lambda result: not result.get("proposal"))
    report["finishedAt"] = datetime.now(timezone.utc).isoformat()
    report["workflowSummary"] = {"passedCases": sum(row["pass"] for row in report["workflows"]), "count": len(report["workflows"]), "rawModelAndServerFlowAreDifferentMeasures": True}
    save()
    print("SAVED", target, report["rawSummary"], report["workflowSummary"], flush=True)


if __name__ == "__main__":
    main()
