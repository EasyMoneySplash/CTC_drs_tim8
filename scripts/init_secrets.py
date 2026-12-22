"""Create one local CTC credential set. Never rotate an existing set."""

import os
import re
import secrets
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

NAMES = (
    "postgres_admin_password",
    "postgres_app_password",
    "redis_password",
    "flask_secret_key",
)


def reject_link(path: Path) -> None:
    if path.is_symlink() or path.is_junction():
        raise ValueError("Unsafe path")


@contextmanager
def exclusive(root: Path) -> Iterator[None]:
    # Keep the lock file. Removing it could split the lock between two processes.
    path = root / ".init.lock"
    reject_link(path)
    if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
        raise ValueError("Unsafe lock")
    with path.open("a+b") as stream:
        stream.seek(0)
        if sys.platform == "win32":
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield  # Closing the handle releases the lock even on process termination.


def validate(folder: Path) -> None:
    reject_link(folder)
    if {p.name for p in folder.iterdir()} != set(NAMES):
        raise ValueError("Unexpected file set")
    values: set[bytes] = set()
    for name in NAMES:
        path = folder / name
        reject_link(path)
        if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size != 64:
            raise ValueError("Invalid file")
        value = path.read_bytes()
        if not re.fullmatch(rb"[0-9a-f]{64}", value) or value in values:
            raise ValueError("Invalid or duplicate value")
        values.add(value)


def discard(stage: Path) -> None:
    reject_link(stage)
    files = list(stage.iterdir())
    for path in files:
        reject_link(path)
        if path.name not in NAMES or not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Unrecognized staging contents")
    for path in files:
        path.unlink()
    stage.rmdir()


def write_secret(path: Path) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(secrets.token_hex(32).encode("ascii"))
        stream.flush()
        os.fsync(stream.fileno())


def initialize(root: Path) -> str:
    reject_link(root)
    root.mkdir(mode=0o700, exist_ok=True)
    with exclusive(root):
        current = root / "current"
        reject_link(current)
        marker = root / ".initialized"
        reject_link(marker)
        if marker.exists() and (not marker.is_file() or not current.exists()):
            raise ValueError("Missing active set")
        stale: list[Path] = []
        for entry in root.iterdir():
            if entry.name in {"current", ".init.lock", ".initialized"}:
                continue
            if not re.fullmatch(r"\.staging-[0-9a-f]{32}", entry.name):
                raise ValueError("Unexpected or legacy data")
            stale.append(entry)

        if current.exists():
            validate(current)
        for entry in stale:
            discard(entry)
        if current.exists():
            if not marker.exists():
                marker.touch(exist_ok=False)
            return "UNCHANGED"

        stage = root / f".staging-{uuid.uuid4().hex}"
        stage.mkdir(mode=0o700)
        try:
            for name in NAMES:
                write_secret(stage / name)
            validate(stage)
            reject_link(current)
            if current.exists():
                raise ValueError("Destination exists")
            stage.rename(current)
        finally:
            if stage.exists():
                discard(stage)
        validate(current)
        marker.touch(exist_ok=False)
        return "CREATED"


if __name__ == "__main__":
    try:
        status = initialize(Path(__file__).resolve().parents[1] / ".secrets")
        sys.stdout.write(f"{status}\n")
    except (OSError, ValueError):
        sys.exit("STOP: Check permissions and secret files. Do not delete existing secrets.")
