"""A local-only model worker. WAV bytes enter stdin, validated JSON leaves stdout."""
import io
import json
import sys
from pathlib import Path

from faster_whisper import WhisperModel


def main():
    model_path = Path(sys.argv[1]).resolve(strict=True)
    if not model_path.is_dir():
        raise ValueError("The model path must identify a local directory")
    wav = sys.stdin.buffer.read(2_097_153)
    if len(wav) > 2_097_152:
        raise ValueError("Input exceeds the local WAV limit")
    model = WhisperModel(str(model_path), device="cpu", compute_type="int8",
                         local_files_only=True, cpu_threads=2)
    segments, _ = model.transcribe(
        io.BytesIO(wav), language="ko", beam_size=1, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 700},
        word_timestamps=True, condition_on_previous_text=False,
    )
    rows = [{"start": round(segment.start, 3), "end": round(segment.end, 3), "text": segment.text.strip()}
            for segment in segments if segment.text.strip()]
    sys.stdout.buffer.write(json.dumps(rows, ensure_ascii=False).encode("utf-8"))


if __name__ == "__main__":
    main()
