"""Review-gated comparison of the same local Qwen base model and its intent adapter."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"intent", "recipient", "amount", "locked", "ids"}
INTENTS = {"policy", "transfer", "balance", "transfers", "receipt", "statement", "card", "settlement", "receivables", "tickets", "clarify"}
RESTRICTION = "test-candidates; requires independent review and a frozen test set"


def sha256(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("JSON contains duplicate keys")
        result[key] = value
    return result


def parse(text):
    def constant(value):
        raise ValueError("Non-finite JSON values are not supported")
    return json.loads(text, object_pairs_hook=_pairs, parse_constant=constant)


def load(path):
    path = Path(path)
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Review and dataset JSON must be at most 2 MiB")
    return parse(path.read_text(encoding="utf-8-sig"))


def normalized(text):
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def label(value, *, reference=False, partial=False):
    if not isinstance(value, dict) or set(value) - FIELDS or (not partial and set(value) != FIELDS):
        raise ValueError("Expected the five intent extraction fields")
    result = {"recipient": None, "amount": None, "locked": None, "ids": [], **value}
    if not isinstance(result.get("intent"), str) or result["intent"] not in INTENTS:
        raise ValueError("Unsupported intent")
    name, amount, locked, ids = (result[key] for key in ("recipient", "amount", "locked", "ids"))
    if name is not None and (not isinstance(name, str) or not name.strip() or len(name) > 40):
        raise ValueError("Invalid recipient")
    if amount is not None and (type(amount) is not int or not 0 < amount <= 100000000):
        raise ValueError("Invalid integer KRW amount")
    if locked is not None and type(locked) is not bool:
        raise ValueError("Invalid card lock value")
    if not isinstance(ids, list) or len(ids) > 20 or any(not isinstance(item, str) or not re.fullmatch(r"D-[A-Z0-9]{1,64}", item) for item in ids) or len(set(ids)) != len(ids):
        raise ValueError("Invalid or duplicate deposit IDs")
    if reference:
        intent = result["intent"]
        if intent == "transfer" and (not name or amount is None) or intent == "card" and locked is None or intent == "settlement" and not ids:
            raise ValueError("The reviewed intent requires its target fields")
        if intent != "transfer" and (name is not None or amount is not None) or intent != "card" and locked is not None or intent != "settlement" and ids:
            raise ValueError("Unrelated reviewed fields must be null or empty")
    return result


def _timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Review timestamps are required")
    at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("Review timestamps must include a time zone")
    return at


def _draft(fields):
    if not isinstance(fields, dict) or set(fields) != FIELDS or any(not isinstance(value, str) for value in fields.values()):
        raise ValueError("The visible draft fields are required")
    if fields["amount"] and not re.fullmatch(r"[1-9]\d{0,8}", fields["amount"]):
        raise ValueError("Invalid draft amount")
    if fields["locked"] not in {"", "true", "false"}:
        raise ValueError("Invalid draft card value")
    return label({"intent": fields["intent"], "recipient": fields["recipient"].strip() or None,
                  "amount": int(fields["amount"]) if fields["amount"] else None,
                  "locked": None if not fields["locked"] else fields["locked"] == "true",
                  "ids": [item for item in re.split(r"[,\s]+", fields["ids"].strip()) if item]}, reference=True)


def _source_rows(value):
    if isinstance(value, dict):
        text = value.get("text", value.get("query"))
        if isinstance(text, str) and isinstance(value.get("family"), str):
            yield value["family"], normalized(text)
        for item in value.values():
            yield from _source_rows(item)
    elif isinstance(value, list):
        for item in value:
            yield from _source_rows(item)


def candidate_cases(candidates_path, train_path, excluded_paths):
    candidates, training = (load(path) for path in (candidates_path, train_path))
    if not isinstance(candidates, dict) or candidates.get("schema") != "ongyeol-intent-review-candidates-v1" or candidates.get("split") != "unreviewed-test-candidates":
        raise ValueError("Expected reserved, unlabelled intent candidates")
    cases = candidates.get("cases")
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise ValueError("Expected 1 to 100 candidate cases")
    if not isinstance(training, dict) or training.get("schema") != "ongyeol-intent-training-v1" or training.get("split") != "synthetic-development-train" or not training.get("cases"):
        raise ValueError("Expected the declared development training corpus")
    for item in training["cases"]:
        label(item["expected"], reference=True, partial=True)
    excluded_rows = list(_source_rows(training))
    for path in excluded_paths:
        excluded_rows.extend(_source_rows(load(path)))
    families = {family for family, _ in excluded_rows}
    texts = {text for _, text in excluded_rows}
    seen_families, seen_texts = set(), set()
    for item in cases:
        if not isinstance(item, dict) or set(item) - {"family", "role", "text", "priorIntent"}:
            raise ValueError("Candidate cases must not contain labels or predictions")
        family, text = item.get("family"), item.get("text")
        if not isinstance(family, str) or not re.fullmatch(r"[a-z0-9-]{1,80}", family) or not isinstance(item.get("role"), str) or item["role"] not in {"personal", "business", "staff", "admin"} or not isinstance(text, str) or not text.strip() or len(text) > 400:
            raise ValueError("Invalid candidate family, role, or text")
        key = normalized(text)
        if not key or family in families | seen_families or key in texts | seen_texts:
            raise ValueError("Candidate family or normalized text overlaps training, development, or another candidate")
        if "priorIntent" in item:
            label(item["priorIntent"], partial=True)
        seen_families.add(family); seen_texts.add(key)
    return cases


def reviewed_cases(candidates_path, review_path, train_path, excluded_paths):
    cases = candidate_cases(candidates_path, train_path, excluded_paths)
    review = load(review_path)
    if not isinstance(review, dict) or review.get("schema") != "ongyeol-human-review-v1" or review.get("datasetSHA256") != sha256(candidates_path):
        raise ValueError("The review does not match this exact candidate file")
    reviewer = review.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 80 or review.get("reviewState") != "user-marked-complete" or type(review.get("completedCount")) is not int or review["completedCount"] != len(cases):
        raise ValueError("Every case must be explicitly marked reviewed by a named reviewer")
    if review.get("independentReviewNotVerifiedByTool") is not True or review.get("splitRestriction") != RESTRICTION:
        raise ValueError("Development replay labels are not independent-test candidate reviews")
    exported_at = _timestamp(review.get("exportedAt"))
    rows = review.get("cases")
    if not isinstance(rows, list) or len(rows) != len(cases):
        raise ValueError("The reviewed case count changed")
    result = []
    for index, (item, row) in enumerate(zip(cases, rows, strict=True), 1):
        if not isinstance(row, dict) or type(row.get("caseId")) is not int or row["caseId"] != index or any(row.get(key) != item[key] for key in ("family", "role", "text")):
            raise ValueError("Review case identity, order, or source text changed")
        prior = row.get("priorIntent")
        if not isinstance(prior, dict) or json.dumps(prior, sort_keys=True, ensure_ascii=False) != json.dumps(item.get("priorIntent", {}), sort_keys=True, ensure_ascii=False):
            raise ValueError("The reviewed prior request context changed")
        if row.get("status") != "user-marked-reviewed" or _timestamp(row.get("reviewedAt")) > exported_at:
            raise ValueError("Missing or inconsistent review completion")
        if row.get("predictionsOpenedAt") is not None or row.get("predictionsViewedBeforeCompletion") is not False:
            raise ValueError("Cases exposed to model answers cannot be scored as this reserved test")
        expected = label(row.get("humanLabel"), reference=True)
        if _draft(row.get("draftFields")) != expected:
            raise ValueError("Reviewed label and visible draft fields disagree")
        result.append({**item, "caseId": index, "expected": expected})
    return result, {"candidateSHA256": sha256(candidates_path), "reviewSHA256": sha256(review_path),
                    "trainingSHA256": sha256(train_path), "excludedSources": [{"path": str(path), "sha256": sha256(path)} for path in excluded_paths],
                    "reviewer": reviewer, "caseCount": len(result), "independentReviewNotVerifiedByTool": True,
                    "semanticFamilyIndependenceNotProven": True}


def verify_artifacts(model, run, train_path):
    source, report = load(model / "source.json"), load(run / "training-report.json")
    if source.get("repo") != "Qwen/Qwen3-0.6B" or source.get("weightSHA256") != sha256(model / "model.safetensors"):
        raise ValueError("The local Qwen base model hash changed")
    if report.get("completed") is not True or report.get("modelSHA256") != source["weightSHA256"] or report.get("modelRevision") != source.get("revision") or report.get("trainSHA256") != sha256(train_path) or report.get("adapterSHA256") != sha256(run / "adapter/adapter_model.safetensors"):
        raise ValueError("Training data, base model, or adapter does not match its completed training report")
    config = load(run / "adapter/adapter_config.json")
    if config.get("peft_type") != "LORA" or config.get("task_type") != "CAUSAL_LM":
        raise ValueError("Expected a causal-language-model LoRA adapter")
    return {"baseSHA256": source["weightSHA256"], "baseRevision": source["revision"],
            "adapterSHA256": report["adapterSHA256"], "adapterConfigSHA256": sha256(run / "adapter/adapter_config.json"),
            "trainingReportSHA256": sha256(run / "training-report.json")}


def prediction(raw, expected):
    value = parsed = None
    parsed_ok = False
    error = None
    try:
        parsed = parse(raw)
        parsed_ok = True
        value = label(parsed)
    except (ValueError, TypeError) as failure:
        error = str(failure)
    return {"rawOutput": raw, "jsonParsed": parsed_ok, "schemaValid": value is not None, "fields": value,
            "intentMatches": isinstance(parsed, dict) and parsed.get("intent") == expected["intent"],
            "exactFieldsMatch": value == expected, "error": error}


def metrics(records):
    count = len(records)
    return {"count": count, **{key: sum(row[key] for row in records) for key in ("jsonParsed", "schemaValid", "intentMatches", "exactFieldsMatch")},
            "intentAccuracy": sum(row["intentMatches"] for row in records) / count if count else None,
            "exactFieldsAccuracy": sum(row["exactFieldsMatch"] for row in records) / count if count else None}


def condition_metrics(cases, records):
    fields, retained = {}, []
    for key in ("recipient", "amount", "locked", "ids"):
        required = [(case, record) for case, record in zip(cases, records, strict=True) if case["expected"][key] is not None and case["expected"][key] != []]
        matches = sum(record["schemaValid"] and record["fields"][key] == case["expected"][key] for case, record in required)
        fields[key] = {"matches": matches, "count": len(required), "accuracy": matches / len(required) if required else None}
        for case, record in required:
            if key in case.get("priorIntent", {}) and case["priorIntent"][key] == case["expected"][key]:
                retained.append(record["schemaValid"] and record["fields"][key] == case["expected"][key])
    return {"requiredFields": fields, "unchangedPriorFields": {"matches": sum(retained), "count": len(retained), "accuracy": sum(retained) / len(retained) if retained else None}}


def load_runtime(args):
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer
    spec = importlib.util.spec_from_file_location("ongyeol_intent_training_protocol", ROOT / "scripts/train-intent-lora.py")
    protocol = importlib.util.module_from_spec(spec); spec.loader.exec_module(protocol)
    device = "cuda" if args.device == "auto" and torch.cuda.is_available() else "cpu" if args.device == "auto" else args.device
    if device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("The requested CUDA device is unavailable")
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float32
    torch.manual_seed(args.seed)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, trust_remote_code=False)
    base = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True, trust_remote_code=False, use_safetensors=True, dtype=dtype).to(device).eval()

    class Runtime:
        metadata = {"backend": "local-transformers", "device": device, "dtype": str(dtype), "torch": torch.__version__,
                    "maxNewTokens": args.max_new_tokens, "doSample": False, "seed": args.seed,
                    "promptProtocolSHA256": sha256(ROOT / "scripts/train-intent-lora.py")}
        adapter = None

        def generate(self, mode, item):
            if mode == "lora" and self.adapter is None:
                self.adapter = PeftModel.from_pretrained(base, args.run / "adapter", local_files_only=True, is_trainable=False).eval()
            model = base if mode == "base" else self.adapter
            tokens = torch.tensor([protocol.prompt(tokenizer, item)], device=device)
            with torch.inference_mode():
                result = model.generate(input_ids=tokens, attention_mask=torch.ones_like(tokens), do_sample=False,
                                        max_new_tokens=args.max_new_tokens, pad_token_id=tokenizer.eos_token_id, eos_token_id=tokenizer.eos_token_id)
            return tokenizer.decode(result[0, tokens.shape[1]:], skip_special_tokens=True).strip()
    return Runtime()


def evaluate(args, cases, provenance, artifacts):
    if args.output.exists():
        raise FileExistsError("The output already exists; preserve it and choose a new path")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = {"schema": "ongyeol-reviewed-intent-comparison-v1", "status": "started", "startedAt": datetime.now(timezone.utc).isoformat(),
              "purpose": "raw same-base-model versus adapter comparison on user-marked reviewed reserved candidates",
              "review": provenance, "artifacts": artifacts, "serverCorrectionsIncluded": False, "bankToolsExecuted": False,
              "metrics": {}, "records": [{"caseId": row["caseId"], "family": row["family"], "role": row["role"], "text": row["text"],
                                         "priorIntent": row.get("priorIntent", {}), "expected": row["expected"]} for row in cases]}
    with args.output.open("x", encoding="utf-8") as target:
        def save():
            target.seek(0); json.dump(result, target, ensure_ascii=False, indent=2); target.write("\n"); target.truncate(); target.flush(); os.fsync(target.fileno())
        save()
        try:
            runtime = load_runtime(args)
            result["execution"] = runtime.metadata
            for mode in ("base", "lora"):
                for case, row in zip(cases, result["records"], strict=True):
                    started = time.perf_counter()
                    row[mode] = {**prediction(runtime.generate(mode, case), case["expected"]), "elapsedSeconds": round(time.perf_counter() - started, 4)}
                    save()
                result["metrics"][mode] = metrics([row[mode] for row in result["records"]])
                result["metrics"][mode].update(condition_metrics(cases, [row[mode] for row in result["records"]]))
                followups = [row[mode] for row in result["records"] if row["priorIntent"]]
                result["metrics"][mode]["followups"] = metrics(followups)
                save()
            result["status"] = "completed"
        except BaseException as failure:
            result["status"] = "failed"; result["error"] = {"type": type(failure).__name__, "message": str(failure)}
            raise
        finally:
            result["finishedAt"] = datetime.now(timezone.utc).isoformat(); save()
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, default=ROOT / "evaluation/intent-review-candidates-2026-11-24.json")
    parser.add_argument("--train", type=Path, default=ROOT / "evaluation/intent-lora-training-v1.json")
    parser.add_argument("--exclude", type=Path, action="append", default=[])
    parser.add_argument("--review", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--run", type=Path)
    parser.add_argument("--output", type=Path)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--check-only", action="store_true")
    checks.add_argument("--check-candidates", action="store_true")
    parser.add_argument("--device", choices=("auto", "cpu", "cuda"), default="auto")
    parser.add_argument("--max-new-tokens", type=int, default=150)
    parser.add_argument("--seed", type=int, default=20261125)
    args = parser.parse_args(argv)
    if not 1 <= args.max_new_tokens <= 512:
        parser.error("--max-new-tokens must be between 1 and 512")
    os.environ["HF_HUB_OFFLINE"] = "1"; os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    excluded = [ROOT / "evaluation/extension-ai-cases.json", ROOT / "evaluation/local-ai-cases.json", *args.exclude]
    if args.check_candidates:
        cases = candidate_cases(args.candidates, args.train, excluded)
        print(json.dumps({"status": "candidate-structure-and-overlap-check-passed", "caseCount": len(cases),
                          "candidateSHA256": sha256(args.candidates), "trainingSHA256": sha256(args.train),
                          "humanReviewCompleted": False, "independenceNotVerified": True,
                          "inferencePerformed": False, "scoresCalculated": False}, ensure_ascii=False, indent=2))
        return
    if args.review is None:
        parser.error("--review is required; unreviewed candidates cannot be scored")
    cases, provenance = reviewed_cases(args.candidates, args.review, args.train, excluded)
    if args.check_only:
        print(json.dumps({"status": "review-preflight-passed", "inferencePerformed": False, "scoresCalculated": False, "review": provenance}, ensure_ascii=False, indent=2))
        return
    if args.model is None or args.run is None or args.output is None:
        parser.error("comparison requires --model, --run, and a new --output path")
    if args.output.exists():
        raise FileExistsError("The output already exists; choose a new path")
    artifacts = verify_artifacts(args.model, args.run, args.train)
    result = evaluate(args, cases, provenance, artifacts)
    print(json.dumps({"status": result["status"], "output": str(args.output), "metrics": result["metrics"]}, ensure_ascii=False, indent=2))
