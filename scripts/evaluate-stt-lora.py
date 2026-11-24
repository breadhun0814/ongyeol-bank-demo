"""Compare local Whisper base and LoRA using a completed, separate speech review."""

import argparse
import json
import os
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from train_stt_lora import samples, sha256, training_cases


def normalized(text):
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def edits(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for row, expected in enumerate(reference, 1):
        current = [row]
        for column, predicted in enumerate(hypothesis, 1):
            current.append(min(current[-1] + 1, previous[column] + 1, previous[column - 1] + (predicted != expected)))
        previous = current
    return previous[-1]


def reviewed_cases(test, review, training):
    manifest_path = test / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if (manifest.get("dataset"), manifest.get("config")) != ("google/fleurs", "ko_kr"):
        raise ValueError("Expected the separate Korean FLEURS test manifest")
    review = json.loads(review.read_text(encoding="utf-8-sig"))
    if (review.get("schema") != "ongyeol-stt-human-review-v1" or
        review.get("manifestSHA256") != sha256(manifest_path) or
        not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()):
        raise ValueError("A completed human review for this exact test manifest is required")
    training_ids = {item["id"] for item in training}
    training_texts = {normalized(item["reference"]) for item in training}
    pairs = list(zip(manifest["cases"], review["cases"], strict=True))
    if not pairs or len({item["id"] for item, _ in pairs}) != len(pairs):
        raise ValueError("Test cases must have distinct IDs")
    for item, label in pairs:
        if (item["split"] != "test" or item["id"] in training_ids or item["id"] != label["id"] or
            item["pcm16Sha256"] != label["sha256"] or not label["reviewedAt"] or
            not normalized(label["text"]) or normalized(label["text"]) in training_texts):
            raise ValueError("Test audio is unreviewed, mismatched, or overlaps the training manifest")
        if datetime.fromisoformat(label["reviewedAt"].replace("Z", "+00:00")).tzinfo is None:
            raise ValueError("Review timestamp must include a time zone")
        name = "fleurs-test-" + str(int(item["id"])) + "-pcm16.wav"
        if item["pcm16"] != name or sha256(test / name) != item["pcm16Sha256"]:
            raise ValueError(f"Test recording hash changed: {name}")
        yield item["id"], test / name, label["text"]


def evaluate(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    training = training_cases(args.train)
    cases = list(reviewed_cases(args.test, args.review, training))
    run = json.loads((args.run / "training-report.json").read_text(encoding="utf-8"))
    if (run.get("completed") is not True or run["trainingManifestSHA256"] != sha256(args.train / "manifest.json") or
        run["baseSHA256"] != sha256(args.model / "model.safetensors") or
        run["adapterSHA256"] != sha256(args.run / "adapter" / "adapter_model.safetensors")):
        raise ValueError("The training report does not match the base model, adapter, or training manifest")
    from peft import PeftModel
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    processor = WhisperProcessor.from_pretrained(args.model, language="ko", task="transcribe", local_files_only=True)
    base = WhisperForConditionalGeneration.from_pretrained(
        args.model, local_files_only=True, use_safetensors=True
    ).to(device).eval()
    records = [{"id": identifier, "referenceCharacters": len(normalized(reference))} for identifier, _, reference in cases]
    options = {"language": "ko", "task": "transcribe", "max_new_tokens": 225, "do_sample": False}
    totals = {}
    for key in ("base", "lora"):
        model = base if key == "base" else PeftModel.from_pretrained(base, args.run / "adapter", local_files_only=True).eval()
        for index, (_, path, reference) in enumerate(cases):
            features = processor.feature_extractor(samples(path), sampling_rate=16000,
                                                    return_tensors="pt", return_attention_mask=True).to(device)
            start = time.perf_counter()
            with torch.inference_mode():
                output = model.generate(**features, **options)
            text = processor.batch_decode(output, skip_special_tokens=True)[0].strip()
            records[index][key] = {"text": text, "edits": edits(normalized(reference), normalized(text)),
                                   "elapsedSeconds": round(time.perf_counter() - start, 3)}
        totals[key] = sum(row[key]["edits"] for row in records) / sum(row["referenceCharacters"] for row in records)
    result = {"purpose": "separated test subset with user-marked reviews", "caseCount": len(records),
              "device": str(device), "generation": options, "normalization": "NFKC, casefold, retain letters and digits",
              "trainingReportSHA256": sha256(args.run / "training-report.json"), "reviewSHA256": sha256(args.review),
              "characterErrorRate": totals, "records": records}
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(result, target, ensure_ascii=False, indent=2)
        target.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "train", "test", "review", "run", "output"):
        parser.add_argument(name, type=Path)
    os.environ["HF_HUB_OFFLINE"] = "1"
    evaluate(parser.parse_args())


if __name__ == "__main__":
    main()
