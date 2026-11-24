"""Choose a threshold only from development records, never from test questions."""
import json
import argparse
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--scores", default="evaluation/retrieval-development-scores.json")
parser.add_argument("--output", default="test-results/retrieval-calibration-current.json")
args = parser.parse_args()
target = root / args.output
if target.exists():
    raise RuntimeError("기록을 덮어쓰지 않습니다. --output으로 새 경로를 지정하세요.")
target.parent.mkdir(parents=True, exist_ok=True)
data = json.loads((root / args.scores).read_text(encoding="utf-8"))
records = data["records"]
levels = sorted({0.0, 1.0, *[d["score"] for r in records for d in r["ranked"]]})
options = []
for low, high in zip(levels, levels[1:]):
    threshold = (low + high) / 2
    decisions = []
    for row in records:
        found = [d["id"] for d in row["ranked"] if d["score"] >= threshold][:3]
        correct = bool(set(found) & set(row["expected"])) if row["expected"] else not found
        decisions.append({"family": row["family"], "correct": correct, "found": found})
    positives = sum(d["correct"] for d, r in zip(decisions, records) if r["expected"])
    negatives = sum(d["correct"] for d, r in zip(decisions, records) if not r["expected"])
    options.append({"threshold": threshold, "correct": positives + negatives, "positiveCorrect": positives,
                    "negativeCorrect": negatives, "intervalWidth": high-low, "decisions": decisions})
best = max(options, key=lambda o: (o["correct"], o["negativeCorrect"], o["intervalWidth"]))
result = {"type":"development-only-threshold-selection", "model":data["model"], "selected":best,
          "rule":"maximize correct cases; prefer out-of-domain correctness; then widest stable interval midpoint",
          "warning":"Small synthetic calibration set, no independent human review. Evaluate on separate test families."}
target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(json.dumps({k:v for k,v in best.items() if k!='decisions'},indent=2))
