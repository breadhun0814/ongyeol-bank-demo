"""Run a local Whisper LoRA development training pass. This command does not score a test set."""

import argparse
import hashlib
import json
import math
import os
import random
import re
from pathlib import Path

def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def training_cases(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("source"), manifest.get("config"), manifest.get("split"), manifest.get("heldoutSplit")) != (
        "google/fleurs", "ko_kr", "train", "test"
    ):
        raise ValueError("Only the separated Korean FLEURS training manifest is accepted")
    records = manifest["records"]
    if not records or len({item["id"] for item in records}) != len(records):
        raise ValueError("Training records must have distinct IDs")
    for item in records:
        if not re.fullmatch(r"[0-9]+\.wav", item["file"]) or not item["reference"].strip():
            raise ValueError("Invalid training record")
        if sha256(folder / item["file"]) != item["sha256"]:
            raise ValueError(f"Training file hash changed: {item['file']}")
    return records


def samples(path):
    import av
    import numpy as np

    with av.open(str(path)) as source:
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        frames = [part.to_ndarray().ravel() for frame in source.decode(audio=0) for part in resampler.resample(frame)]
        frames.extend(part.to_ndarray().ravel() for part in resampler.resample(None))
    speech = np.concatenate(frames)
    if not 0 < speech.size <= 480000:
        raise ValueError("Whisper training examples must be within 30 seconds")
    return speech


def train(args):
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    model_source = json.loads((args.model / "source.json").read_text(encoding="utf-8-sig"))
    if model_source.get("repo") != "openai/whisper-base" or sha256(args.model / "model.safetensors") != model_source["weightSHA256"]:
        raise ValueError("The expected local Whisper base model weights could not be verified")
    cases = training_cases(args.data)
    if args.steps > len(cases):
        raise ValueError("This development pass visits each training example at most once")
    if not torch.cuda.is_available():
        raise RuntimeError("This local training configuration requires a working CUDA device")
    random.Random(args.seed).shuffle(cases)
    torch.manual_seed(args.seed)
    device = torch.device("cuda")
    processor = WhisperProcessor.from_pretrained(args.model, language="ko", task="transcribe", local_files_only=True)
    base = WhisperForConditionalGeneration.from_pretrained(args.model, local_files_only=True, use_safetensors=True)
    base.config.use_cache = False
    model = get_peft_model(base, LoraConfig(r=8, lora_alpha=16, target_modules=["q_proj", "v_proj"], lora_dropout=0.05)).to(device)
    model.train()
    parameters = [parameter for parameter in model.parameters() if parameter.requires_grad]
    optimizer = torch.optim.AdamW(parameters, lr=1e-4)
    amp = torch.cuda.is_bf16_supported()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {"purpose": "development training execution", "baseRevision": model_source["revision"],
              "baseSHA256": model_source["weightSHA256"], "trainingManifestSHA256": sha256(args.data / "manifest.json"),
              "device": torch.cuda.get_device_name(0), "torch": torch.__version__, "seed": args.seed,
              "trainableParameters": sum(parameter.numel() for parameter in parameters), "steps": []}
    report_path = args.output / "training-report.json"
    for index, item in enumerate(cases[:args.steps], 1):
        features = processor.feature_extractor(samples(args.data / item["file"]), sampling_rate=16000,
                                               return_tensors="pt").input_features.to(device)
        tokens = processor.tokenizer(item["reference"], return_tensors="pt").input_ids.to(device)
        if tokens[0, 0].item() == model.config.decoder_start_token_id:
            tokens = tokens[:, 1:]
        optimizer.zero_grad()
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=amp):
            loss = model(input_features=features, labels=tokens).loss
        value = loss.detach().item()
        if not math.isfinite(value):
            raise RuntimeError(f"Non-finite loss at training step {index}")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(parameters, 1.0, error_if_nonfinite=True)
        optimizer.step()
        report["steps"].append({"step": index, "id": item["id"], "trainingLoss": value})
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Step {index}/{args.steps}: training loss {value:.5f}", flush=True)

    model.save_pretrained(args.output / "adapter", safe_serialization=True)
    report["adapterSHA256"] = sha256(args.output / "adapter" / "adapter_model.safetensors")
    report["completed"] = True
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "data", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--seed", type=int, default=20261124)
    args = parser.parse_args()
    if args.steps < 1:
        parser.error("--steps must be positive")
    os.environ["HF_HUB_OFFLINE"] = "1"
    train(args)


if __name__ == "__main__":
    main()
