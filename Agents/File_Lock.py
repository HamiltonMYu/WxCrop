"""Advisory file locks that work on POSIX (fcntl) and on Windows (msvcrt).

fcntl does not exist on Windows, so a module that imports it cannot even be loaded there.
Windows byte-range locks are always exclusive; `try_lock_shared` therefore takes an exclusive
lock for an instant, which is enough for its one use (asking whether a worker holds the lock).
"""
from __future__ import annotations

import os
import time

if os.name == "nt":
    import msvcrt

    def lock_exclusive(f) -> None:
        """Block until this process holds the lock on the open file."""
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                return
            except OSError:
                time.sleep(0.05)

    def try_lock_shared(f) -> None:
        """Take the lock without waiting; raise BlockingIOError if another process holds it."""
        try:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise BlockingIOError(str(error)) from error

    def unlock(f) -> None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def lock_exclusive(f) -> None:
        """Block until this process holds the lock on the open file."""
        fcntl.flock(f, fcntl.LOCK_EX)

    def try_lock_shared(f) -> None:
        """Take a shared lock without waiting; raise BlockingIOError if a writer holds it."""
        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)

    def unlock(f) -> None:
        fcntl.flock(f, fcntl.LOCK_UN)
