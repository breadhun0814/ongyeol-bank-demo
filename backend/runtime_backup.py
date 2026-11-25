"""Offline, local-only bundles. Never merge with or overwrite an existing runtime."""
from contextlib import contextmanager, ExitStack, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import tempfile
import time
import unicodedata
import zipfile
import zlib

import portalocker

from .runtime import cache_path, runtime_lease, RuntimeBusy

FORMAT = "ongyeol-runtime-v1"
MAX_FILES = 5000
MAX_FILE = 512 * 1024 * 1024
MAX_TOTAL = 2 * 1024 * 1024 * 1024
MANIFEST = "RUNTIME_MANIFEST.json"


class BackupError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise BackupError(message)


def _hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _is_link(path):
    # NTFS directory junctions are not reported as symbolic links by pathlib.
    return path.is_symlink() or path.is_junction()


def _json_pairs(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "중복된 매니페스트 항목입니다.")
        result[key] = value
    return result


def _safe_name(name):
    _require(isinstance(name, str) and 0 < len(name) <= 240 and "\\" not in name,
             "백업 파일 경로를 확인해 주세요.")
    path = PurePosixPath(name)
    _require(not path.is_absolute() and str(path) == name, "절대 경로나 정리되지 않은 경로는 허용하지 않습니다.")
    for part in path.parts:
        _require(part not in {".", ".."} and part[-1] not in " ." and
                 not re.search(r'[<>:"|?*\x00-\x1f\x7f]', part), "지원하지 않는 백업 경로입니다.")
        _require(not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", part, re.I),
                 "Windows 예약 파일 이름은 허용하지 않습니다.")
    _require(name == "bank.sqlite" or (path.parts[0] == "cache" and len(path.parts) > 1),
             "백업에는 원장과 해당 AI 캐시만 포함할 수 있습니다.")
    _require(path.name != ".lock" and not name.endswith(("-wal", "-shm", "-journal")),
             "실행 잠금이나 SQLite 임시 파일은 백업 항목이 아닙니다.")
    return unicodedata.normalize("NFC", name).casefold()


def _sqlite_check(path, bank=False):
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0)) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchall()
            _require(result == [("ok",)], "SQLite 무결성 검사에 실패했습니다.")
            if bank:
                names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                _require({"users", "accounts", "alembic_version"} <= names, "온결은행 원장 파일을 지정해 주세요.")
                _require(not connection.execute("PRAGMA foreign_key_check").fetchall(), "원장 참조 무결성을 확인해 주세요.")
    except sqlite3.Error as error:
        raise BackupError("SQLite 원장을 읽을 수 없습니다. 서버 종료와 파일 손상을 확인해 주세요.") from error


def _snapshot(source, target, bank=False):
    _sqlite_check(source, bank)
    # SQLite's backup API includes committed WAL data without modifying source.
    with closing(sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True, timeout=0)) as original:
        with closing(sqlite3.connect(target)) as copied:
            started = time.monotonic()
            def progress(status, remaining, total):
                _require(time.monotonic() - started < 30, "SQLite 복사 제한 시간이 지났습니다. 서버 종료와 저장 공간을 확인해 주세요.")
            try:
                original.backup(copied, pages=128, progress=progress, sleep=0.05)
            except sqlite3.Error as error:
                raise BackupError("SQLite 복사에 실패했습니다. 서버 종료와 저장 공간을 확인해 주세요.") from error
            copied.execute("PRAGMA journal_mode=DELETE")
    _sqlite_check(target, bank)


def _is_sqlite(path):
    with path.open("rb") as stream:
        return stream.read(16) == b"SQLite format 3\x00"


@contextmanager
def _cache_lock(cache):
    lockfile = cache / "qdrant" / ".lock"
    if not lockfile.exists():
        yield
        return
    _require(not _is_link(lockfile), "캐시 잠금 파일의 링크는 허용하지 않습니다.")
    lock = portalocker.Lock(lockfile, mode="a+b", timeout=0, flags=portalocker.LOCK_EX | portalocker.LOCK_NB)
    try:
        lock.acquire()
    except portalocker.exceptions.LockException as error:
        raise RuntimeBusy("이 AI 캐시를 사용하는 서버를 먼저 종료해 주세요.") from error
    try:
        yield
    finally:
        lock.release()


def _summary(manifest):
    return {"format": manifest["format"], "createdAt": manifest["createdAt"],
            "fileCount": len(manifest["files"]), "totalBytes": sum(item["size"] for item in manifest["files"].values()),
            "hasAICache": any(name.startswith("cache/") for name in manifest["files"]),
            "encrypted": False, "containsPrivateRuntime": True}


@contextmanager
def _verified_archive(archive):
    try:
        _require(Path(archive).stat().st_size <= MAX_TOTAL + 10 * 1024 * 1024, "백업 ZIP의 크기 제한을 넘었습니다.")
        with zipfile.ZipFile(archive) as bundle:
            infos = bundle.infolist()
            _require(1 < len(infos) <= MAX_FILES + 1, "백업의 파일 수 제한을 확인해 주세요.")
            _require(all(info.orig_filename == info.filename for info in infos), "자동 정리되는 ZIP 경로는 허용하지 않습니다.")
            _require(sum(info.file_size for info in infos) <= MAX_TOTAL + 1048576, "백업의 크기 제한을 넘었습니다.")
            _require(len({info.filename for info in infos}) == len(infos), "중복된 ZIP 파일 이름입니다.")
            _require(MANIFEST in bundle.namelist(), "백업 매니페스트가 없습니다.")
            _require(sum(info.file_size for info in infos if info.filename != MANIFEST) <= MAX_TOTAL,
                     "백업 파일의 총 크기 제한을 넘었습니다.")
            manifest_info = bundle.getinfo(MANIFEST)
            _require(manifest_info.file_size <= 1048576, "백업 매니페스트가 너무 큽니다.")
            manifest = json.loads(bundle.read(MANIFEST), object_pairs_hook=_json_pairs)
            _require(isinstance(manifest, dict) and manifest.get("format") == FORMAT and
                     isinstance(manifest.get("createdAt"), str) and isinstance(manifest.get("files"), dict),
                     "지원하는 백업 형식이 아닙니다.")
            files = manifest["files"]
            _require("bank.sqlite" in files and set(files) == set(bundle.namelist()) - {MANIFEST},
                     "매니페스트와 ZIP의 파일 목록이 다릅니다.")
            _require(not any(name.startswith("cache/") for name in files) or "cache/checkpoints.sqlite" in files,
                     "AI 캐시에 승인 체크포인트가 빠져 있습니다.")
            seen = set()
            for info in infos:
                mode = info.external_attr >> 16
                _require(not info.is_dir() and (stat.S_IFMT(mode) in {0, stat.S_IFREG}) and not info.flag_bits & 1,
                         "폴더·링크·암호화 ZIP 항목은 지원하지 않습니다.")
                if info.filename == MANIFEST:continue
                key = _safe_name(info.filename)
                _require(key not in seen, "대소문자 또는 Unicode가 충돌하는 경로입니다.")
                seen.add(key)
                record = files[info.filename]
                _require(isinstance(record, dict) and set(record) == {"size", "sha256"} and
                         type(record["size"]) is int and 0 <= record["size"] == info.file_size <= MAX_FILE and
                         isinstance(record["sha256"], str) and re.fullmatch("[a-f0-9]{64}", record["sha256"]),
                         "파일 크기·해시 기록이 잘못되었습니다.")
                with bundle.open(info) as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                _require(digest == record["sha256"], "파일 해시가 다릅니다. 손상되거나 변경된 백업입니다.")
            yield bundle, manifest
    except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError, KeyError, TypeError, EOFError,
            NotImplementedError, zlib.error) as error:
        raise BackupError("백업 파일을 검증할 수 없습니다.") from error


def verify_backup(archive):
    with _verified_archive(archive) as (_, manifest):
        return {**_summary(manifest), "verified": True, "archiveSHA256": _hash(archive)}


def create_backup(database, output, *, cache_root=None):
    raw_database, output = Path(database), Path(output).absolute()
    _require(not _is_link(raw_database) and raw_database.is_file(), "존재하는 일반 원장 파일을 지정해 주세요.")
    database = raw_database.resolve()
    cache = cache_path(database, cache_root)
    _require(not output.exists() and not _is_link(output) and output.parent.is_dir(),
             "백업 대상의 상위 폴더가 있어야 하며 기존 파일은 덮어쓰지 않습니다.")
    _require(not output.is_relative_to(cache.resolve()), "AI 캐시 밖에 백업 파일을 저장해 주세요.")
    _require(not _is_link(cache), "AI 캐시 폴더의 링크는 허용하지 않습니다.")
    _require(database.stat().st_size <= MAX_FILE, "원장 파일의 크기 제한을 넘었습니다.")
    _require(not cache.exists() or (cache / "checkpoints.sqlite").is_file(), "AI 캐시에 승인 체크포인트가 없습니다.")
    with runtime_lease(database), _cache_lock(cache), tempfile.TemporaryDirectory(prefix="ongyeol-backup-", dir=output.parent) as temp:
        stage = Path(temp)
        _snapshot(database, stage / "bank.sqlite", bank=True)
        files = {"bank.sqlite": stage / "bank.sqlite"}
        if cache.exists():
            for item in sorted(cache.rglob("*")):
                _require(not _is_link(item), "캐시 내부 링크는 백업하지 않습니다.")
                if item.is_dir():continue
                _require(item.is_file(), "일반 캐시 파일만 백업할 수 있습니다.")
                if item.name == ".lock":continue
                if item.name.endswith(("-wal", "-shm", "-journal")):
                    base = Path(str(item).rsplit("-", 1)[0])
                    _require(base.is_file() and _is_sqlite(base), "원본 DB가 없는 SQLite 임시 파일이 있습니다.")
                    continue
                name = "cache/" + item.relative_to(cache).as_posix()
                _safe_name(name)
                _require(item.stat().st_size <= MAX_FILE and len(files) < MAX_FILES, "백업 크기·개수 제한을 넘었습니다.")
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                if item.name == "checkpoints.sqlite" or _is_sqlite(item):_snapshot(item, target)
                else:shutil.copyfile(item, target)
                files[name] = target
        _require(sum(item.stat().st_size for item in files.values()) <= MAX_TOTAL, "백업의 총 크기 제한을 넘었습니다.")
        manifest = {"format": FORMAT, "appVersion": "0.5.0", "createdAt": datetime.now(timezone.utc).isoformat(),
                    "offlineRequired": True, "encrypted": False,
                    "files": {name: {"size": item.stat().st_size, "sha256": _hash(item)} for name, item in files.items()}}
        packed = stage / "runtime.zip"
        with zipfile.ZipFile(packed, "x", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
            for name, item in files.items():bundle.write(item, name)
        result = verify_backup(packed)
        # Hard-link publication is exclusive and uses the same local volume.
        # The temporary tree can then be removed without deleting the archive.
        os.link(packed, output)
        return {**result, "archive": str(output)}


def restore_backup(archive, database, *, cache_root=None):
    database = Path(database).absolute()
    _require(database.parent.is_dir(), "복원 원장의 상위 폴더를 먼저 만들어 주세요.")
    _require(not database.exists() and not _is_link(database) and
             not any(Path(str(database) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")),
             "새 원장 경로를 지정해 주세요. 기존 파일·임시 파일은 덮어쓰지 않습니다.")
    database = database.resolve()
    cache = cache_path(database, cache_root)
    _require(not cache.exists() and not _is_link(cache), "새 원장의 AI 캐시가 이미 있습니다. 합치거나 덮어쓰지 않습니다.")
    with runtime_lease(database), _verified_archive(archive) as (bundle, manifest), ExitStack() as stack:
        archive_sha = _hash(archive)
        stage = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="ongyeol-restore-", dir=database.parent)))
        for name in manifest["files"]:
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with bundle.open(name) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
        _sqlite_check(stage / "bank.sqlite", bank=True)
        if (stage / "cache" / "checkpoints.sqlite").exists():_sqlite_check(stage / "cache" / "checkpoints.sqlite")
        created_cache = False
        committed = False
        try:
            if (stage / "cache").exists():
                cache.parent.mkdir(parents=True, exist_ok=True)
                cache.mkdir()  # Exclusive reservation of this exact new cache.
                created_cache = True
                shutil.copytree(stage / "cache", cache, dirs_exist_ok=True)
            os.link(stage / "bank.sqlite", database)  # Never replaces an existing path.
            committed = True
        finally:
            if not committed and created_cache:
                # Only this call's newly reserved, exact cache directory is owned.
                shutil.rmtree(cache)
        return {**_summary(manifest), "restored": True, "database": str(database), "cache": str(cache),
                "archiveSHA256": archive_sha}
