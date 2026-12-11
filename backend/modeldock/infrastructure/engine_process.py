"""Bind a local engine to the Worker that owns it, including on a hard Worker exit."""

import os
import signal
import sys


def bind_to_parent(parent_pid: int) -> None:
    if sys.platform == "linux":
        import ctypes

        if ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL, 0, 0, 0) != 0:
            raise RuntimeError("Cannot bind engine lifetime to Worker")
    # Check after arming the signal to cover a Worker exit before the call above.
    if os.getppid() != parent_pid:
        os._exit(1)


if __name__ == "__main__":
    bind_to_parent(int(sys.argv[1]))
    os.execv(sys.argv[2], sys.argv[2:])
