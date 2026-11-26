"""Persist owned audio and execute explicitly requested local transcription outside DB locks."""
import base64
import binascii
import hashlib
import io
import json
import os
import re
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Lock

from sqlalchemy import select

from .db import ROOT, transaction
from .domain import SEOUL, require, stamp, uid
from .models import AudioTranscript, Ticket

MAX_BYTES = 2_097_152
VOICE_EVIDENCE_REQUEST = re.compile(r"전사\s*근거\s+([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})", re.I | re.ASCII)


def reviewed_voice_text(ticket):
    share = ticket.body.get("voiceShare")
    if not share or not share.get("reviewedAt"):
        return ""
    return "\n".join(f'{item["start"]:.2f}~{item["end"]:.2f}초 · {item["text"]}' for item in share["segments"])


def voice_evidence_answer(bank, identifier):
    ticket = next((item for item in bank.visible_tickets() if item.id == identifier), None)
    text = reviewed_voice_text(ticket) if ticket else ""
    if not text:
        return {"text": "현재 조회할 수 있는 고객 검토 완료 전사 근거가 없습니다."}
    shared = datetime.fromisoformat(ticket.body["voiceShare"]["sharedAt"].replace("Z", "+00:00")).astimezone(SEOUL)
    doc = {"id": "TICKET-" + ticket.id, "title": "고객 검토·공유 전사", "article": "선택 음성 구간", "version": 1,
           "effective": shared.date().isoformat(), "text": text,
           "roles": ["staff", "admin"], "scope": "ticket", "ticketId": ticket.id}
    return {"text": text, "evidence": {**bank.evidence([doc["id"]], "현재 문의 권한 · 고객 검토·공유 구간"), "documents": [doc]}}


def decode(data):
    name = data["filename"]
    require(name.lower().endswith(".wav") and not re.search(r"[/\\:\x00-\x1f]", name), "WAV 파일 이름을 확인해 주세요.")
    try:
        raw = base64.b64decode(data["content"], validate=True)
    except (ValueError, binascii.Error):
        require(False, "음성 파일 내용을 읽을 수 없습니다.")
    require(0 < len(raw) <= MAX_BYTES, "음성 파일은 2MB 이하여야 합니다.")
    try:
        with wave.open(io.BytesIO(raw), "rb") as audio:
            channels, samples, rate = audio.getnchannels(), audio.getnframes(), audio.getframerate()
            require(channels in {1, 2} and audio.getsampwidth() == 2 and 8000 <= rate <= 48000,
                    "8~48kHz, 모노 또는 스테레오의 16비트 PCM WAV를 사용해 주세요.")
            require(0 < samples <= rate*60, "음성 길이는 60초 이하여야 합니다.")
            require(len(audio.readframes(samples)) == samples*channels*2, "음성 파일이 잘렸거나 손상되었습니다.")
    except (wave.Error, EOFError):
        require(False, "지원하는 16비트 PCM WAV 파일을 열 수 없습니다.")
    return raw, round(samples/rate, 3)


def view(row):
    return {"id": row.id, **row.body}


def owned(bank, identifier):
    row = bank.s.get(AudioTranscript, identifier)
    require(row and row.owner == bank.owner, "이 고객의 음성 자료를 찾을 수 없습니다.", 404)
    return row


def share_snapshot(bank, data):
    row = owned(bank, data["transcriptId"])
    require(row.body["status"] == "완료", "완료된 전사 구간을 선택해 주세요.", 409)
    source = row.body["segments"]
    segments = data["segments"]
    require(len({item["index"] for item in segments}) == len(segments) and all(item["index"] < len(source) for item in segments),
            "공유할 음성 구간을 다시 선택해 주세요.")
    edited = []
    for item in sorted(segments, key=lambda segment: segment["index"]):
        original = source[item["index"]]
        edited.append({"index": item["index"], "start": original["start"], "end": original["end"],
                       "text": item["text"], "edited": item["text"] != original["text"]})
    at = stamp()
    return {key: row.body[key] for key in ("filename", "uploadedAt", "recordedAt", "engine", "model")} | {
        "segments": edited, "includeOriginal": data["includeOriginal"], "sharedAt": at,
        "reviewedAt": at if data["reviewed"] else None, "transcriptId": row.id,
    }


def route(bank, path, data):
    if path == "stt-ticket-audio":
        ticket = bank.s.get(Ticket, data["id"])
        visible = ticket and (bank.role == "admin" or
            bank.role == "personal" and ticket.owner == bank.owner or
            bank.role == "staff" and ticket.assignee == bank.user.id)
        share = ticket.body.get("voiceShare") if visible else None
        require(share and share["includeOriginal"], "공유된 원본 음성을 찾을 수 없습니다.", 404)
        row = bank.s.get(AudioTranscript, share["transcriptId"])
        require(row and row.owner == ticket.owner, "공유된 원본 음성을 찾을 수 없습니다.", 404)
        return {"filename": row.body["filename"], "content": base64.b64encode(row.content).decode("ascii")}
    if path == "stt-list":
        rows = sorted(bank.rows(AudioTranscript), key=lambda row: (row.body["uploadedAt"], row.id), reverse=True)
        return {"jobs": [view(row) for row in rows]}
    if path == "stt-create":
        require(len(bank.rows(AudioTranscript)) < 15, "음성 자료는 고객당 15개까지 저장할 수 있습니다.", 409)
        raw, duration = decode(data)
        row = AudioTranscript(id=uid(), owner=bank.owner, content=raw, body={
            "filename": data["filename"], "uploadedAt": stamp(), "recordedAt": None, "duration": duration,
            "sha256": hashlib.sha256(raw).hexdigest(), "status": "대기", "attempt": 1,
        })
        bank.s.add(row)
        return view(row)
    row = owned(bank, data["id"])
    if path == "stt-audio":
        return {"filename": row.body["filename"], "content": base64.b64encode(row.content).decode("ascii")}
    require(row.body["status"] == "실패", "실패한 전사만 다시 시도할 수 있습니다.", 409)
    row.body = {k: v for k, v in row.body.items() if k not in {"error", "finishedAt", "startedAt"}} | {
        "attempt": row.body["attempt"]+1, "status": "대기",
    }
    return view(row)


class LocalTranscription:
    def __init__(self, engine):
        self.engine = engine
        self.python = os.environ.get("BANK_STT_PYTHON", "")
        model = os.environ.get("BANK_STT_MODEL_DIR")
        self.model = Path(model).resolve() if model else None
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="local-stt")
        self.inflight = set()
        self.lock = Lock()
        with transaction(engine) as session:
            queued = []
            for row in session.scalars(select(AudioTranscript)):
                if row.body["status"] == "대기":
                    queued.append((row.id, row.body["attempt"]))
                elif row.body["status"] == "실행 중":
                    row.body = {**row.body, "status": "실패", "error": "서버가 중단되었습니다. 다시 시도해 주세요.", "finishedAt": stamp()}
        for identifier, attempt in queued:
            self.schedule(identifier, attempt)

    def schedule(self, identifier, attempt):
        key = (identifier, attempt)
        with self.lock:
            if key in self.inflight:
                return
            self.inflight.add(key)
            task = self.pool.submit(self.run, identifier, attempt)
        task.add_done_callback(lambda _: self.finish(key))

    def finish(self, key):
        with self.lock:
            self.inflight.discard(key)

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def transcribe(self, content, duration):
        if not (self.python and Path(self.python).is_file() and self.model and (self.model/"model.bin").is_file()):
            return {"status": "실패", "error": "로컬 음성 모델 또는 실행 환경이 설정되어 있지 않습니다."}
        try:
            completed = subprocess.run([self.python, str(ROOT/"scripts"/"transcribe-local.py"), str(self.model)],
                input=content, capture_output=True, timeout=90, check=True,
                env={**os.environ, "HF_HUB_OFFLINE": "1", "HF_HUB_DISABLE_TELEMETRY": "1"})
            raw = json.loads(completed.stdout)
            if not isinstance(raw, list) or len(raw) > 100:
                raise ValueError("invalid segment list")
            segments = []
            for item in raw:
                start, end, text = item["start"], item["end"], item["text"]
                if not (0 <= start < min(end, duration) and end <= duration + 0.05 and isinstance(text, str) and 0 < len(text) <= 1000):
                    raise ValueError("invalid segment")
                segments.append({"start": start, "end": min(end, duration), "text": text})
        except subprocess.TimeoutExpired:
            return {"status": "실패", "error": "전사 시간이 초과되었습니다. 더 짧은 파일로 시도해 주세요."}
        except subprocess.CalledProcessError:
            try:
                subprocess.run([self.python, "--version"], capture_output=True, timeout=5, check=True)
            except (OSError, subprocess.SubprocessError):
                return {"status": "실패", "error": "전사용 Python을 시작하지 못했습니다. 이 PC의 가상환경을 BANK_STT_PYTHON으로 지정해 주세요."}
            return {"status": "실패", "error": "로컬 전사 엔진이 파일을 처리하지 못했습니다."}
        except (OSError, ValueError, KeyError, TypeError):
            return {"status": "실패", "error": "로컬 전사 엔진이 파일을 처리하지 못했습니다."}
        return {"status": "완료" if segments else "음성 없음", "segments": segments,
                "engine": "faster-whisper · CPU int8", "model": self.model.name}

    def run(self, identifier, attempt):
        with transaction(self.engine) as session:
            row = session.get(AudioTranscript, identifier)
            if row is None or row.body["attempt"] != attempt or row.body["status"] != "대기":
                return
            row.body = {**row.body, "status": "실행 중", "startedAt": stamp()}
            content, duration = row.content, row.body["duration"]
        result = self.transcribe(content, duration)
        with transaction(self.engine) as session:
            row = session.get(AudioTranscript, identifier)
            if row and row.body["attempt"] == attempt and row.body["status"] == "실행 중":
                row.body = {**row.body, **result, "finishedAt": stamp()}
