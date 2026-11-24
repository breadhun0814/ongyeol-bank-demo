"""Prepare a bounded, reproducible subset of the official Korean FLEURS training split."""

import argparse
import csv
import hashlib
import json
import re
import tarfile
import unicodedata
from pathlib import Path


def reference_key(text):
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as source:
        for fields in csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(fields) != 7 or not re.fullmatch(r"[0-9]+\.wav", fields[1]):
                raise ValueError("Unexpected FLEURS TSV row")
            yield int(fields[0]), fields[1], fields[3]


def select(train, test, count):
    forbidden_ids, forbidden_text = set(), set()
    for identifier, _, text in rows(test):
        forbidden_ids.add(identifier)
        forbidden_text.add(reference_key(text))
    selected = {}
    for identifier, filename, text in sorted(rows(train), key=lambda row: hashlib.sha256(row[1].encode()).digest()):
        key = reference_key(text)
        if identifier in forbidden_ids or not key or key in forbidden_text:
            continue
        selected[filename] = {"id": identifier, "file": filename, "reference": text}
        forbidden_ids.add(identifier)
        forbidden_text.add(key)
        if len(selected) == count:
            return selected
    raise ValueError("Not enough unique training rows outside the held-out test split")


def prepare(archive, train, test, output, count):
    selected = select(train, test, count)
    output.mkdir(parents=True, exist_ok=False)
    remaining = set(selected)
    with tarfile.open(archive, "r|gz") as source:
        for member in source:
            filename = member.name.removeprefix("train/")
            if member.name != "train/" + filename or filename not in remaining:
                continue
            if not member.isfile() or not 0 < member.size <= 4_000_000:
                raise ValueError(f"Invalid training archive member: {filename}")
            with source.extractfile(member) as audio:
                payload = audio.read()
            if len(payload) != member.size or payload[:4] != b"RIFF" or payload[8:12] != b"WAVE":
                raise ValueError(f"Invalid WAV data: {filename}")
            (output / filename).write_bytes(payload)
            selected[filename]["sha256"] = hashlib.sha256(payload).hexdigest()
            remaining.remove(filename)
            if not remaining:
                break
    if remaining:
        raise ValueError(f"Archive is missing {len(remaining)} selected recordings")
    manifest = {"source": "google/fleurs", "config": "ko_kr", "split": "train",
                "license": "CC-BY-4.0", "revision": "4683b04", "heldoutSplit": "test",
                "selection": "SHA-256 filename order with distinct IDs and normalized references",
                "records": list(selected.values())}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "train", "test", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--count", type=int, default=64)
    args = parser.parse_args()
    if not 1 <= args.count <= 512:
        parser.error("--count must be between 1 and 512")
    prepare(args.archive, args.train, args.test, args.output, args.count)


if __name__ == "__main__":
    main()
