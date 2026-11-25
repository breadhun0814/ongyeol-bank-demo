"""Synthetic tool QA only: these fixtures are not human labels or model measurements."""
from argparse import Namespace
from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import intent_evaluation as tool


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def draft(label):
    return {"intent": label["intent"], "recipient": label["recipient"] or "", "amount": "" if label["amount"] is None else str(label["amount"]),
            "locked": "" if label["locked"] is None else str(label["locked"]).lower(), "ids": ",".join(label["ids"])}


@pytest.fixture
def files(tmp_path):
    candidates = {"schema": "ongyeol-intent-review-candidates-v1", "split": "unreviewed-test-candidates", "cases": [
        {"family": "qa-card-question", "role": "personal", "text": "테스트 카드의 사용 상태를 알려주세요."},
        {"family": "qa-transfer-revision", "role": "personal", "text": "이 합성 검사에서는 백 원으로 정정할게요.",
         "priorIntent": {"intent": "transfer", "recipient": "합성 검사", "amount": 200}},
    ]}
    training = {"schema": "ongyeol-intent-training-v1", "split": "synthetic-development-train", "cases": [
        {"family": "qa-training", "role": "personal", "text": "학습에만 사용하는 합성 문장", "expected": {"intent": "balance"}},
    ]}
    excluded = {"cases": [{"family": "qa-development", "text": "개발 회귀에만 사용하는 문장"}]}
    paths = {name: tmp_path / (name + ".json") for name in ("candidates", "review", "train", "excluded")}
    write(paths["candidates"], candidates); write(paths["train"], training); write(paths["excluded"], excluded)
    labels = [tool.label({"intent": "clarify"}, partial=True), tool.label({"intent": "transfer", "recipient": "합성 검사", "amount": 100}, partial=True)]
    review = {"schema": "ongyeol-human-review-v1", "datasetSHA256": tool.sha256(paths["candidates"]),
              "reviewer": "자동화 fixture · 실제 사람 검토 아님", "exportedAt": "2026-11-25T00:01:00Z", "reviewState": "user-marked-complete",
              "completedCount": 2, "independentReviewNotVerifiedByTool": True, "splitRestriction": tool.RESTRICTION, "cases": []}
    for index, (case, expected) in enumerate(zip(candidates["cases"], labels, strict=True), 1):
        review["cases"].append({**deepcopy(case), "caseId": index, "priorIntent": case.get("priorIntent", {}),
                                "status": "user-marked-reviewed", "humanLabel": expected, "draftFields": draft(expected),
                                "reviewedAt": "2026-11-25T00:00:00Z", "predictionsOpenedAt": None, "predictionsViewedBeforeCompletion": False})
    write(paths["review"], review)
    return paths


def reviewed(files):
    return tool.reviewed_cases(files["candidates"], files["review"], files["train"], [files["excluded"]])


def test_review_binding_and_followup_context(files):
    cases, provenance = reviewed(files)
    assert len(cases) == 2 and cases[1]["priorIntent"]["amount"] == 200
    assert cases[1]["expected"]["amount"] == 100
    assert provenance["independentReviewNotVerifiedByTool"] is True
    assert provenance["semanticFamilyIndependenceNotProven"] is True


@pytest.mark.parametrize("mutation", [
    lambda r: r.update(datasetSHA256="0" * 64),
    lambda r: r.update(reviewState="draft"),
    lambda r: r.update(completedCount=True),
    lambda r: r.update(completedCount=1),
    lambda r: r.update(reviewer="  "),
    lambda r: r.update(splitRestriction="development-regression-only; do not reuse as independent test"),
    lambda r: r.update(independentReviewNotVerifiedByTool=False),
    lambda r: r["cases"][0].update(caseId=True),
    lambda r: r["cases"][0].update(role="staff"),
    lambda r: r["cases"][0].update(text="다른 질문"),
    lambda r: r["cases"][0].update(status="unreviewed"),
    lambda r: r["cases"][0].update(reviewedAt="2026-11-25T00:00:00"),
    lambda r: r["cases"][0].update(reviewedAt="2026-11-25T00:02:00Z"),
    lambda r: r["cases"][0].update(predictionsOpenedAt="2026-11-24T23:59:00Z"),
    lambda r: r["cases"][0].update(predictionsViewedBeforeCompletion=True),
    lambda r: r["cases"][1]["priorIntent"].update(amount=201),
    lambda r: r["cases"][1]["humanLabel"].update(amount=True),
    lambda r: r["cases"][1]["draftFields"].update(amount="101"),
    lambda r: r["cases"].reverse(),
])
def test_draft_tampering_exposure_and_incomplete_reviews_are_rejected(files, mutation):
    review = tool.load(files["review"]); mutation(review); write(files["review"], review)
    with pytest.raises(ValueError): reviewed(files)


@pytest.mark.parametrize("kind", ["training-text", "development-text", "training-family", "development-family", "duplicate-family", "duplicate-text", "embedded-label"])
def test_known_data_leakage_and_candidate_labels_are_rejected(files, kind):
    candidates = tool.load(files["candidates"])
    if kind == "training-text": candidates["cases"][0]["text"] = "학습에만, 사용하는! 합성 문장."
    if kind == "development-text": candidates["cases"][0]["text"] = "개발 회귀에만 사용하는 문장!"
    if kind == "training-family": candidates["cases"][0]["family"] = "qa-training"
    if kind == "development-family": candidates["cases"][0]["family"] = "qa-development"
    if kind == "duplicate-family": candidates["cases"][1]["family"] = candidates["cases"][0]["family"]
    if kind == "duplicate-text": candidates["cases"][1]["text"] = candidates["cases"][0]["text"].replace(".", "!")
    if kind == "embedded-label": candidates["cases"][0]["expected"] = {"intent": "clarify"}
    write(files["candidates"], candidates)
    with pytest.raises(ValueError, match="overlap|labels"):
        tool.candidate_cases(files["candidates"], files["train"], [files["excluded"]])


def test_duplicate_json_keys_and_nonfinite_values_are_rejected():
    for raw in ('{"intent":"card","intent":"transfer"}', '{"amount":NaN}', '{"amount":Infinity}'):
        with pytest.raises(ValueError): tool.parse(raw)


def test_prediction_metrics_distinguish_json_schema_intent_and_fields():
    expected = tool.label({"intent": "transfer", "recipient": "합성 검사", "amount": 100}, partial=True)
    missing = tool.prediction('{"intent":"transfer"}', expected)
    assert missing["jsonParsed"] and missing["intentMatches"] and not missing["schemaValid"] and not missing["exactFieldsMatch"]
    null = tool.prediction("null", expected)
    assert null["jsonParsed"] and not null["schemaValid"]
    boolean = tool.prediction(json.dumps({**expected, "amount": True}), expected)
    assert boolean["jsonParsed"] and not boolean["schemaValid"]
    assert tool.metrics([])["intentAccuracy"] is None


def artifacts(files):
    base = files["train"].parent / "model"; run = files["train"].parent / "run"
    base.mkdir(); (run / "adapter").mkdir(parents=True)
    (base / "model.safetensors").write_bytes(b"synthetic fixture, not model weights")
    (run / "adapter/adapter_model.safetensors").write_bytes(b"synthetic fixture, not adapter weights")
    write(base / "source.json", {"repo": "Qwen/Qwen3-0.6B", "revision": "fixture-revision", "weightSHA256": tool.sha256(base / "model.safetensors")})
    write(run / "adapter/adapter_config.json", {"peft_type": "LORA", "task_type": "CAUSAL_LM"})
    write(run / "training-report.json", {"completed": True, "modelRevision": "fixture-revision", "modelSHA256": tool.sha256(base / "model.safetensors"),
                                          "trainSHA256": tool.sha256(files["train"]), "adapterSHA256": tool.sha256(run / "adapter/adapter_model.safetensors")})
    return base, run


@pytest.mark.parametrize("target", ["model", "adapter", "training"])
def test_changed_model_adapter_and_training_cannot_be_scored(files, target):
    base, run = artifacts(files)
    assert tool.verify_artifacts(base, run, files["train"])["adapterSHA256"]
    changed = {"model": base / "model.safetensors", "adapter": run / "adapter/adapter_model.safetensors", "training": files["train"]}[target]
    changed.write_bytes(changed.read_bytes() + b" ")
    with pytest.raises(ValueError): tool.verify_artifacts(base, run, files["train"])


def test_comparison_preserves_raw_failures_and_output_cannot_be_overwritten(files, monkeypatch):
    cases, provenance = reviewed(files)
    class FakeRuntime:
        metadata = {"backend": "test-fixture-not-model-inference"}
        def generate(self, mode, case):
            if mode == "base" and case["caseId"] == 1: return "not JSON"
            expected = dict(case["expected"])
            if mode == "base": expected["amount"] = 99
            return json.dumps(expected)
    monkeypatch.setattr(tool, "load_runtime", lambda args: FakeRuntime())
    args = Namespace(output=files["train"].parent / "result.json")
    result = tool.evaluate(args, cases, provenance, {"type": "synthetic fixture"})
    assert result["status"] == "completed" and result["serverCorrectionsIncluded"] is False
    assert result["bankToolsExecuted"] is False
    assert result["metrics"]["base"]["jsonParsed"] == 1 and result["metrics"]["base"]["exactFieldsMatch"] == 0
    assert result["metrics"]["lora"]["exactFieldsMatch"] == 2
    assert result["metrics"]["lora"]["followups"]["count"] == 1
    assert result["metrics"]["base"]["requiredFields"]["amount"] == {"matches": 0, "count": 1, "accuracy": 0.0}
    assert result["metrics"]["base"]["unchangedPriorFields"] == {"matches": 1, "count": 1, "accuracy": 1.0}
    assert result["records"][0]["base"]["rawOutput"] == "not JSON"
    original = args.output.read_bytes()
    with pytest.raises(FileExistsError): tool.evaluate(args, cases, provenance, {})
    assert args.output.read_bytes() == original


def test_inference_failure_keeps_partial_record_and_failed_status(files, monkeypatch):
    cases, provenance = reviewed(files)
    class FailingRuntime:
        metadata = {"backend": "test-fixture-not-model-inference"}
        def generate(self, mode, case):
            if case["caseId"] == 2: raise RuntimeError("Synthetic interrupted model")
            return json.dumps(case["expected"])
    monkeypatch.setattr(tool, "load_runtime", lambda args: FailingRuntime())
    args = Namespace(output=files["train"].parent / "failed.json")
    with pytest.raises(RuntimeError, match="interrupted"):
        tool.evaluate(args, cases, provenance, {})
    saved = tool.load(args.output)
    assert saved["status"] == "failed" and saved["records"][0]["base"]["exactFieldsMatch"]
    assert "base" not in saved["records"][1] and saved["metrics"] == {}


def test_cli_requires_review_before_loading_any_model(files, monkeypatch):
    called = []
    monkeypatch.setattr(tool, "load_runtime", lambda args: called.append(True))
    with pytest.raises(SystemExit): tool.main([])
    assert called == []


@pytest.mark.parametrize("limit", ["0", "513"])
def test_generation_limit_is_checked_before_any_inference(limit, monkeypatch):
    monkeypatch.setattr(tool, "load_runtime", lambda args: pytest.fail("Invalid arguments must not load a model"))
    with pytest.raises(SystemExit): tool.main(["--check-candidates", "--max-new-tokens", limit])


def test_check_only_is_unscored_and_never_loads_ml_libraries(files, monkeypatch, capsys):
    monkeypatch.setattr(tool, "ROOT", files["train"].parent)
    write(tool.ROOT / "evaluation/extension-ai-cases.json", {"cases": []})
    write(tool.ROOT / "evaluation/local-ai-cases.json", {"cases": []})
    monkeypatch.setattr(tool, "load_runtime", lambda args: pytest.fail("Check-only must not load a model"))
    tool.main(["--candidates", str(files["candidates"]), "--train", str(files["train"]), "--review", str(files["review"]), "--check-only"])
    result = json.loads(capsys.readouterr().out)
    assert result["inferencePerformed"] is False and result["scoresCalculated"] is False


def test_actual_training_prompt_never_includes_gold_labels(files):
    import importlib.util
    path = Path(__file__).resolve().parents[1] / "scripts/train-intent-lora.py"
    spec = importlib.util.spec_from_file_location("training_prompt_fixture_check", path)
    protocol = importlib.util.module_from_spec(spec); spec.loader.exec_module(protocol)
    captured = []
    class Tokenizer:
        def apply_chat_template(self, messages, **options):
            captured.extend(messages)
            assert options["enable_thinking"] is False
            return [1]
    cases, _ = reviewed(files)
    protocol.prompt(Tokenizer(), cases[1])
    payload = json.loads(captured[1]["content"])
    assert set(payload) == {"text", "role", "priorIntent"}
    assert payload["priorIntent"]["amount"] == 200
    assert "expected" not in payload and "humanLabel" not in payload and '"amount": 100' not in captured[1]["content"]
