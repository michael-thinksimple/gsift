"""File-based locking to prevent duplicate gsift instances.

Uses fcntl.flock() for exclusive locking - the standard Linux pattern
for preventing duplicate cron jobs.
"""

import fcntl
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Generator


@dataclass
class LockResult:
    """Result of attempting to acquire a lock."""

    acquired: bool
    message: str


@contextmanager
def acquire_lock(data_dir: Path, command: str) -> Generator[LockResult, None, None]:
    """Acquire exclusive lock for gsift operations.

    Uses non-blocking flock() to prevent multiple gsift processes from
    running simultaneously on the same profile.

    Args:
        data_dir: Profile data directory
        command: Command name for logging

    Yields:
        LockResult indicating if lock was acquired
    """
    lock_file = data_dir / "gsift.lock"
    lock_file.touch(exist_ok=True)

    fp = open(lock_file, "w")
    try:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fp.write(f"{command}\n")
        fp.flush()
        yield LockResult(acquired=True, message="")
    except BlockingIOError:
        yield LockResult(
            acquired=False,
            message=f"Another gsift process is running (lock: {lock_file})",
        )
    finally:
        fp.close()
