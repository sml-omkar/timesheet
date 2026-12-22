"""Start the local PGlite socket process for Django commands and WSGI."""
import atexit
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import time

ROOT = Path(__file__).resolve().parent.parent


@contextmanager
def startup_lock(path):
    """Serialize startup across processes on Windows and Unix."""
    with path.open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            deadline = time.monotonic() + 60
            while True:
                try:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Timed out waiting for PGlite startup.")
                    time.sleep(0.1)
            try:
                yield
            finally:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)


def start_pglite():
    if os.environ.get("TIMESHEET_PGLITE_MANAGED") == "1":
        return
    state_dir = Path(os.environ.get("PGLITE_STATE_DIR", ROOT / ".pglite")).resolve()
    state_dir.mkdir(parents=True, exist_ok=True)
    marker = state_dir / "server.json"
    port = int(os.environ.get("PGLITE_PORT", "55432"))
    data_dir = Path(os.environ.get("PGLITE_DATA_DIR", state_dir / "data")).resolve()
    with startup_lock(state_dir / "startup.lock"):
        if marker.exists():
            try:
                info = json.loads(marker.read_text())
                if info["port"] != port:
                    raise RuntimeError("PGlite is running on a different port.")
                with socket.create_connection(("127.0.0.1", port), timeout=2):
                    pass
                os.environ["TIMESHEET_PGLITE_MANAGED"] = "1"
                return
            except (ConnectionError, TimeoutError, FileNotFoundError, ValueError, KeyError):
                marker.unlink(missing_ok=True)
        with (state_dir / "server.log").open("a") as log:
            process = subprocess.Popen(
                ["node", str(ROOT / "database/pglite-server.mjs"), str(data_dir), str(port), str(marker)],
                stdin=subprocess.PIPE, stdout=log, stderr=log,
            )

        def stop():
            if process.poll() is None:
                try:
                    process.stdin.close()
                    process.wait(timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    process.kill()
                    process.wait()

        atexit.register(stop)
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"PGlite failed to start. See {state_dir / 'server.log'}")
            if marker.exists():
                os.environ["TIMESHEET_PGLITE_MANAGED"] = "1"
                return
            time.sleep(0.1)
        stop()
        raise RuntimeError(f"PGlite startup timed out. See {state_dir / 'server.log'}")
