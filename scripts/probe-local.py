"""Read-only local model smoke; outputs actual inference, never fixture data."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ai.provider import AIConfig, OllamaProvider
from backend.ai.workflow import EXTRACT, Intent

provider = OllamaProvider(AIConfig.from_env())
print(json.dumps(provider.status(), ensure_ascii=False), flush=True)
started = time.perf_counter()
result = provider.structured(Intent, EXTRACT, json.dumps({"text": "홍길동에게 5만 원 보내줘", "role": "personal", "priorIntent": {}}, ensure_ascii=False))
print(json.dumps({"actualModelExtraction": result.model_dump(), "seconds": round(time.perf_counter() - started, 2)}, ensure_ascii=False), flush=True)
