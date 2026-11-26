import base64
import io
import subprocess
import time
import wave

import pytest

from test_api import bank, login, ok, post


def pcm_wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(32000))
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def wait_for_status(bank, token, identifier, status):
    deadline = time.monotonic()+5
    while time.monotonic() < deadline:
        job = next(item for item in ok(bank, token, "stt-list")["jobs"] if item["id"] == identifier)
        if job["status"] == status:
            return job
        time.sleep(.02)
    raise AssertionError(f"Audio job did not reach {status}")


def test_local_audio_is_owned_and_failure_can_be_retried(bank):
    token, other, staff = login(bank), login(bank, "personal", "personal-2"), login(bank, "staff")
    bank.app.state.transcription.python = ""
    data = {"filename": "상담용-시연.wav", "content": pcm_wav()}
    bad = post(bank, token, "stt-create", {**data, "content": base64.b64encode(b"not wav").decode()})
    assert bad.status_code == 400
    assert post(bank, staff, "stt-create", data).status_code == 403
    job = ok(bank, token, "stt-create", data, key="audio-once")
    assert ok(bank, token, "stt-create", data, key="audio-once") == job
    failure = wait_for_status(bank, token, job["id"], "실패")
    assert failure["recordedAt"] is None and "설정되어 있지" in failure["error"]
    assert ok(bank, token, "stt-audio", {"id": job["id"]})["content"] == data["content"]
    assert post(bank, other, "stt-audio", {"id": job["id"]}).status_code == 404
    assert ok(bank, other, "stt-list")["jobs"] == []
    bank.app.state.transcription.transcribe = lambda content, duration: {"status": "음성 없음", "segments": []}
    retry = ok(bank, token, "stt-retry", {"id": job["id"]})
    assert retry["attempt"] == 2
    assert wait_for_status(bank, token, job["id"], "음성 없음")["segments"] == []
    assert post(bank, token, "stt-retry", {"id": job["id"]}).status_code == 409
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and state["tickets"] == []


@pytest.mark.parametrize(("python_starts", "message"), [
    (False, "전사용 Python을 시작하지 못했습니다."),
    (True, "로컬 전사 엔진이 파일을 처리하지 못했습니다."),
])
def test_transcription_distinguishes_unusable_python_and_worker_failure(bank, tmp_path, monkeypatch, python_starts, message):
    worker = bank.app.state.transcription
    executable = tmp_path / "python.exe"
    executable.touch()
    (tmp_path / "model.bin").touch()
    worker.python = str(executable)
    worker.model = tmp_path
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        if args[-1] == "--version" and python_starts:
            return subprocess.CompletedProcess(args, 0, stdout=b"Python 3.13")
        raise subprocess.CalledProcessError(1, args, stderr=b"test diagnostic")

    monkeypatch.setattr("backend.transcription.subprocess.run", run)
    token = login(bank)
    job = ok(bank, token, "stt-create", {"filename": "오류 안내.wav", "content": pcm_wav()})
    failure = wait_for_status(bank, token, job["id"], "실패")
    assert failure["error"].startswith(message)
    assert "test diagnostic" not in failure["error"] and str(executable) not in failure["error"]
    assert len(calls) == 2 and calls[-1] == [str(executable), "--version"]


def test_shared_voice_is_a_snapshot_and_current_assignment_controls_audio(bank):
    owner, other = login(bank), login(bank, "personal", "personal-2")
    staff, next_staff, admin = login(bank, "staff"), login(bank, "staff", "staff-2"), login(bank, "admin")
    bank.app.state.transcription.transcribe = lambda content, duration: {
        "status": "완료", "engine": "test fixture", "model": "test", "segments": [
            {"start": .1, "end": .3, "text": "자동 원문"}, {"start": .5, "end": .8, "text": "공유하지 않은 구간"},
        ],
    }
    content = pcm_wav()
    job = ok(bank, owner, "stt-create", {"filename": "원본.wav", "content": content})
    wait_for_status(bank, owner, job["id"], "완료")
    share = {"transcriptId": job["id"], "segments": [{"index": 0, "text": "고객 정정 문구"}], "reviewed": True}
    assert post(bank, other, "ticket", {"subject": "타인 음성 시도", "voiceShare": share}).status_code == 404
    assert post(bank, owner, "ticket", {"subject": "번호 오류", "voiceShare": {**share, "segments": [{"index": 3, "text": "없음"}]}}).status_code == 400
    text_only = ok(bank, owner, "ticket", {"subject": "텍스트만 공유", "voiceShare": share})
    audio = ok(bank, owner, "ticket", {"subject": "원본 포함", "voiceShare": {**share, "includeOriginal": True}})
    visible = {ticket["id"]: ticket["voiceShare"] for ticket in ok(bank, staff, "state")["tickets"]}
    assert visible[text_only["id"]]["segments"] == [{"index": 0, "start": .1, "end": .3, "text": "고객 정정 문구", "edited": True}]
    assert visible[text_only["id"]]["reviewedAt"] and not visible[text_only["id"]]["recordedAt"]
    assert ok(bank, owner, "stt-list")["jobs"][0]["segments"][0]["text"] == "자동 원문"
    assert post(bank, staff, "stt-ticket-audio", {"id": text_only["id"]}).status_code == 404
    assert ok(bank, staff, "stt-ticket-audio", {"id": audio["id"]}, key="cached-read-attempt")["content"] == content
    assert post(bank, next_staff, "stt-ticket-audio", {"id": audio["id"]}).status_code == 404
    ok(bank, admin, "assign-ticket", {"id": audio["id"], "assignee": "staff-2"})
    assert post(bank, staff, "stt-ticket-audio", {"id": audio["id"]}, key="cached-read-attempt").status_code == 404
    assert not any(ticket["id"] == audio["id"] for ticket in ok(bank, staff, "state")["tickets"])
    assert ok(bank, next_staff, "stt-ticket-audio", {"id": audio["id"]})["content"] == content


def test_reviewed_shared_voice_chat_rechecks_assignment_even_on_cached_retry(bank):
    owner, staff, admin = login(bank), login(bank, "staff"), login(bank, "admin")
    bank.app.state.transcription.transcribe = lambda content, duration: {
        "status": "완료", "engine": "test", "model": "test", "segments": [
            {"start": .1, "end": .3, "text": "자동 전사 원문"},
            {"start": .5, "end": .8, "text": "숨긴 구간"},
        ],
    }
    job = ok(bank, owner, "stt-create", {"filename": "원본.wav", "content": pcm_wav()})
    wait_for_status(bank, owner, job["id"], "완료")
    share = {"transcriptId": job["id"], "segments": [{"index": 0, "text": "고객이 검토한 구간"}]}
    unreviewed = ok(bank, owner, "ticket", {"subject": "검토 전", "voiceShare": share})
    reviewed = ok(bank, owner, "ticket", {"subject": "검토 및 공유", "voiceShare": {**share, "reviewed": True}})
    assert not ok(bank, staff, "chat", {"text": "전사 근거 " + unreviewed["id"]}).get("evidence")
    query = {"text": "전사 근거 " + reviewed["id"]}
    result = ok(bank, staff, "chat", query, key="voice-evidence")
    assert result["text"] == "0.10~0.30초 · 고객이 검토한 구간"
    assert result["evidence"]["documents"][0]["ticketId"] == reviewed["id"]
    ok(bank, admin, "assign-ticket", {"id": reviewed["id"], "assignee": "staff-2"})
    assert ok(bank, staff, "chat", query, key="voice-evidence")["restricted"]
    assert not ok(bank, staff, "chat", query).get("evidence")
    assert ok(bank, login(bank, "staff", "staff-2"), "chat", query)["text"] == result["text"]
