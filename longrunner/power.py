from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes


_KERNEL32 = ctypes.windll.kernel32

# SetThreadExecutionState flags
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_AWAYMODE_REQUIRED = 0x00000040


class SleepBlocker:
    """Prevent Windows from entering sleep while active.

    This does not prevent the user from manually sleeping/shutting down.
    It only resets the idle sleep timer when the process is running.
    """

    def __init__(self) -> None:
        self._active = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._active:
                return
            self._active = True
            self._set_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED)

    def stop(self) -> None:
        with self._lock:
            if not self._active:
                return
            self._active = False
            self._set_state(ES_CONTINUOUS)

    def _set_state(self, flags: int) -> None:
        try:
            _KERNEL32.SetThreadExecutionState(wintypes.DWORD(flags))
        except Exception:
            # Best-effort. No raising in background runner.
            return

