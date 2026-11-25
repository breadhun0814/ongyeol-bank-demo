"""One participating server or offline maintenance operation per database."""
from contextlib import contextmanager
import hashlib
from pathlib import Path

import portalocker

from .db import ROOT


class RuntimeBusy(RuntimeError):
    pass


def cache_path(database, root=None):
    key = hashlib.sha256(str(Path(database).resolve()).encode()).hexdigest()[:16]
    return Path(root or ROOT / "ai-cache") / key


@contextmanager
def runtime_lease(database):
    if database in (None, ":memory:"):
        yield
        return
    path = Path(database).resolve()
    # The file stays in place after release: deleting it would allow two inodes
    # to carry independent locks on Unix. Only the OS lock denotes ownership.
    lock = portalocker.Lock(path.with_name("." + path.name + ".ongyeol.lock"),
                           mode="a+b", timeout=0, flags=portalocker.LOCK_EX | portalocker.LOCK_NB)
    try:
        lock.acquire()
    except portalocker.exceptions.LockException as error:
        raise RuntimeBusy("이 원장을 사용하는 은행 서버 또는 백업 작업을 먼저 종료해 주세요.") from error
    try:
        yield
    finally:
        lock.release()
