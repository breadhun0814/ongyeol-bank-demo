from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import zipfile

from fastapi.testclient import TestClient
import portalocker
import pytest

from backend.app import create_app
from backend.ai.retrieval import authorized_documents
from backend.runtime import cache_path, runtime_lease, RuntimeBusy
from backend.runtime_backup import create_backup, verify_backup, restore_backup, BackupError, FORMAT, MANIFEST
from test_ai import FixtureProvider, ask, approve
from test_api import login, ok


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(path, cache_root):
    provider = FixtureProvider()
    with TestClient(create_app(str(path), ai_config=provider.config, ai_provider=provider,
                               ai_cache_dir=cache_path(path, cache_root), local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        token = login(client)
        run = ask(client, token, "홍길동에게 500원 이체")
        assert run["status"] == "awaiting"
        found = ask(client, token, "예약 이체 실패 약관")
        assert found["status"] == "done"
        assert cache_path(path, cache_root).joinpath("qdrant").exists()
    return token, run


def test_roundtrip_keeps_source_session_pending_approval_and_vectors_at_new_unicode_path(tmp_path):
    source = tmp_path / "이전 원장.sqlite"
    caches = tmp_path / "원본 캐시"
    token, run = prepare(source, caches)
    source_hash = digest(source)
    archive = tmp_path / "synthetic.ongyeol-runtime.zip"
    created = create_backup(source, archive, cache_root=caches)
    assert created["verified"] and created["hasAICache"] and not created["encrypted"]
    assert verify_backup(archive)["archiveSHA256"] == digest(archive)
    destination = tmp_path / "새 컴퓨터 원장.sqlite"
    restored = restore_backup(archive, destination, cache_root=caches)
    assert restored["restored"] and Path(restored["cache"]) != cache_path(source, caches)
    assert not list(cache_path(destination, caches).rglob("*-wal"))

    class NoInference(FixtureProvider):
        def structured(self, *args):
            raise AssertionError("대기 승인 복구에 모델을 다시 호출하면 안 됨")
        def embed(self, texts, query=False):
            assert query, "복원한 Qdrant의 문서 벡터를 다시 생성하면 안 됨"
            return super().embed(texts, query=query)

    provider = NoInference()
    with TestClient(create_app(str(destination), ai_config=provider.config, ai_provider=provider,
                               ai_cache_dir=cache_path(destination, caches), local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert any(item["id"] == run["id"] for item in ok(client, token, "ai-list")["workflows"])
        first = approve(client, token, run)
        assert first["status"] == "done"
        assert approve(client, token, run) == first
        state = ok(client, token, "state")
        assert state["balance"] == 3849500 and len(state["transfers"]) == 1
        retriever = client.app.state.assistant.retriever
        vectors = retriever.vectors("예약 이체", authorized_documents("personal", "customer-1")[1])
        assert vectors and retriever.client
    assert digest(source) == source_hash


def test_lease_blocks_second_server_and_backup_then_releases(tmp_path):
    path = tmp_path / "bank.sqlite"
    cache = tmp_path / "cache"
    with TestClient(create_app(str(path), ai_cache_dir=cache, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):
        with pytest.raises(RuntimeBusy):
            with TestClient(create_app(str(path), ai_cache_dir=cache, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):pass
        with pytest.raises(RuntimeBusy):create_backup(path, tmp_path / "blocked.zip")
    with runtime_lease(path):pass
    assert create_backup(path, tmp_path / "after.zip")["verified"]


def test_failed_startup_releases_lease(tmp_path, monkeypatch):
    path = tmp_path / "bank.sqlite"
    def fail(*args):raise RuntimeError("synthetic startup failure")
    monkeypatch.setattr("backend.app.migrate", fail)
    with pytest.raises(RuntimeError, match="synthetic"):
        with TestClient(create_app(str(path), local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):pass
    with runtime_lease(path):pass


def test_runtime_lease_works_across_processes_and_crash_releases_it(tmp_path):
    path = tmp_path / "bank.sqlite"
    script = "from backend.runtime import runtime_lease; from pathlib import Path; import sys,time;\nwith runtime_lease(sys.argv[1]):\n print('locked',flush=True); time.sleep(20)"
    process = subprocess.Popen([sys.executable, "-u", "-c", script, str(path)], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    try:
        assert process.stdout.readline().strip() == "locked"
        with pytest.raises(RuntimeBusy):
            with runtime_lease(path):pass
    finally:
        process.terminate()
        process.communicate(timeout=10)
    with runtime_lease(path):pass


def test_legacy_qdrant_lock_blocks_backup(tmp_path):
    path = tmp_path / "bank.sqlite"
    caches = tmp_path / "caches"
    prepare(path, caches)
    with portalocker.Lock(cache_path(path, caches) / "qdrant" / ".lock", mode="a+b", timeout=0):
        with pytest.raises(RuntimeBusy):create_backup(path, tmp_path / "blocked.zip", cache_root=caches)
    assert not (tmp_path / "blocked.zip").exists()


def test_existing_paths_are_never_overwritten_or_merged(tmp_path):
    path, caches = tmp_path / "bank.sqlite", tmp_path / "caches"
    prepare(path, caches)
    archive = tmp_path / "archive.zip"
    create_backup(path, archive, cache_root=caches)
    before = digest(archive), digest(path)
    with pytest.raises(BackupError):create_backup(path, archive, cache_root=caches)
    with pytest.raises(BackupError):restore_backup(archive, path, cache_root=caches)
    destination = tmp_path / "new.sqlite"
    cache_path(destination, caches).mkdir()
    with pytest.raises(BackupError):restore_backup(archive, destination, cache_root=caches)
    assert not destination.exists() and (digest(archive), digest(path)) == before


def bundle(path, files, *, overrides=None):
    manifest = {"format": FORMAT, "createdAt": "synthetic", "files": {
        name: {"size": len(value), "sha256": hashlib.sha256(value).hexdigest()} for name, value in files.items()}}
    if overrides:overrides(manifest)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(MANIFEST, json.dumps(manifest))
        for name, value in files.items():
            info = zipfile.ZipInfo("raw-name")
            info.filename = name  # Preserve adversarial backslashes on Windows.
            archive.writestr(info, value)


@pytest.mark.parametrize("name", ["../escape", "/absolute", "cache/../../escape", "cache\\escape", "cache/C:escape",
                                 "cache/file. ", "cache/CON", "cache/NUL.txt", "cache/x/../file", "cache/.lock"])
def test_archive_paths_cannot_escape_or_use_windows_ambiguous_names(tmp_path, name):
    archive = tmp_path / "bad.zip"
    bundle(archive, {"bank.sqlite": b"synthetic", "cache/checkpoints.sqlite": b"synthetic", name: b"synthetic"})
    with pytest.raises(BackupError, match="경로|이름|잠금|항목"):
        restore_backup(archive, tmp_path / "new.sqlite", cache_root=tmp_path / "cache")
    assert not (tmp_path / "new.sqlite").exists() and not (tmp_path / "escape").exists()


def test_case_collisions_symlinks_and_hash_changes_are_rejected(tmp_path):
    archive = tmp_path / "case.zip"
    bundle(archive, {"bank.sqlite": b"x", "cache/checkpoints.sqlite": b"x", "cache/A": b"a", "cache/a": b"b"})
    with pytest.raises(BackupError, match="충돌"):verify_backup(archive)
    archive = tmp_path / "symlink.zip"
    payloads = {"bank.sqlite": b"x", "cache/checkpoints.sqlite": b"x", "cache/link": b"../../escape"}
    manifest = {"format": FORMAT, "createdAt": "synthetic", "files": {name: {"size": len(value), "sha256": hashlib.sha256(value).hexdigest()} for name, value in payloads.items()}}
    with zipfile.ZipFile(archive, "w") as edited:
        edited.writestr(MANIFEST, json.dumps(manifest))
        edited.writestr("bank.sqlite", b"x");edited.writestr("cache/checkpoints.sqlite", b"x")
        link = zipfile.ZipInfo("cache/link");link.external_attr = (stat.S_IFLNK | 0o777) << 16
        edited.writestr(link, b"../../escape")
    with pytest.raises(BackupError, match="링크"):verify_backup(archive)
    archive = tmp_path / "changed.zip"
    bundle(archive, {"bank.sqlite": b"x"}, overrides=lambda manifest:manifest["files"]["bank.sqlite"].update(sha256="0"*64))
    with pytest.raises(BackupError):verify_backup(archive)


@pytest.mark.parametrize("limit,value", [("MAX_FILES", 1), ("MAX_FILE", 0), ("MAX_TOTAL", 0)])
def test_archive_resource_limits_are_checked_before_restore(tmp_path, monkeypatch, limit, value):
    archive = tmp_path / "size.zip"
    bundle(archive, {"bank.sqlite": b"large", "cache/checkpoints.sqlite": b"large"})
    monkeypatch.setattr("backend.runtime_backup." + limit, value)
    with pytest.raises(BackupError, match="제한|크기"):
        restore_backup(archive, tmp_path / "new.sqlite", cache_root=tmp_path / "cache")
    assert not (tmp_path / "new.sqlite").exists()


def test_incomplete_or_corrupt_cache_is_not_reported_as_a_complete_backup(tmp_path):
    path, caches = tmp_path / "bank.sqlite", tmp_path / "caches"
    with TestClient(create_app(str(path), ai_cache_dir=tmp_path / "unused", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):pass
    cache = cache_path(path, caches);cache.mkdir(parents=True)
    with pytest.raises(BackupError, match="체크포인트"):create_backup(path, tmp_path / "missing.zip", cache_root=caches)
    (cache / "checkpoints.sqlite").write_bytes(b"not a database")
    with pytest.raises(BackupError, match="SQLite"):create_backup(path, tmp_path / "invalid.zip", cache_root=caches)
    assert not (tmp_path / "invalid.zip").exists()


def test_invalid_sqlite_bundle_does_not_publish_database_or_cache(tmp_path):
    archive = tmp_path / "invalid.zip"
    bundle(archive, {"bank.sqlite": b"not a database", "cache/checkpoints.sqlite": b"not a database"})
    destination = tmp_path / "new.sqlite"
    with pytest.raises(BackupError):restore_backup(archive, destination, cache_root=tmp_path / "cache")
    assert not destination.exists() and not cache_path(destination, tmp_path / "cache").exists()


def test_cache_publish_failure_leaves_no_database_and_untouched_archive(tmp_path, monkeypatch):
    source, caches = tmp_path / "bank.sqlite", tmp_path / "caches"
    prepare(source, caches)
    archive = tmp_path / "good.zip"
    create_backup(source, archive, cache_root=caches)
    before = digest(archive)
    destination = tmp_path / "new.sqlite"
    def fail(*args, **kwargs):raise OSError("synthetic disk failure")
    monkeypatch.setattr("backend.runtime_backup.shutil.copytree", fail)
    with pytest.raises(OSError):restore_backup(archive, destination, cache_root=caches)
    assert not destination.exists() and not cache_path(destination, caches).exists() and digest(archive) == before


def test_backup_preserves_committed_wal_data_and_source_bytes(tmp_path):
    path = tmp_path / "bank.sqlite"
    with TestClient(create_app(str(path), local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)):pass
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("UPDATE accounts SET balance=12345 WHERE owner='customer-1'")
        connection.commit()
        before = digest(path), digest(Path(str(path) + "-wal"))
        result = create_backup(path, tmp_path / "wal.zip")
        assert result["verified"]
        assert (digest(path), digest(Path(str(path) + "-wal"))) == before
        target = tmp_path / "restored.sqlite"
        restore_backup(tmp_path / "wal.zip", target, cache_root=tmp_path / "caches")
        with closing(sqlite3.connect(target)) as restored:
            assert restored.execute("SELECT balance FROM accounts WHERE owner='customer-1'").fetchone()[0] == 12345


@pytest.mark.parametrize("location", ["cache-root", "nested"])
def test_directory_links_cannot_import_files_outside_the_selected_cache(tmp_path, location):
    source, caches = tmp_path / "bank.sqlite", tmp_path / "caches"
    if location == "cache-root":
        actual = tmp_path / "actual-caches"
        prepare(source, actual)
        target, link = cache_path(source, actual), cache_path(source, caches)
        link.parent.mkdir(parents=True)
    else:
        prepare(source, caches)
        target, link = tmp_path / "outside-cache", cache_path(source, caches) / "linked"
        target.mkdir();(target / "outside-sentinel.txt").write_text("Synthetic file outside the selected cache.")
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
        assert link.is_junction() and not link.is_symlink()
    else:
        link.symlink_to(target, target_is_directory=True)
    try:
        with pytest.raises(BackupError, match="링크"):
            create_backup(source, tmp_path / "linked.zip", cache_root=caches)
        assert not (tmp_path / "linked.zip").exists()
    finally:
        assert link.parent.resolve().is_relative_to(tmp_path.resolve())
        if os.name == "nt":link.rmdir()  # Remove this exact owned junction, not its target.
        else:link.unlink()
    assert target.exists()
