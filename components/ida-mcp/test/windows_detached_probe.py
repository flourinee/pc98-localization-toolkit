"""Windows integration check: a detached child must not hold the CLI's pipes.

Run with the project's Python: python test/windows_detached_probe.py
The probe only starts short-lived Python processes and uses a temporary folder.
"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def child(work):
    deadline = time.monotonic() + 10
    while not (work / "release").exists() and time.monotonic() < deadline:
        time.sleep(0.02)


def parent(work):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ida_mcp.registry import _spawn_detached

    pid = _spawn_detached(
        [sys.executable, str(Path(__file__).resolve()), "child", str(work)],
        str(work), str(work / "child.log"),
    )
    (work / "child.pid").write_text(str(pid), encoding="ascii")
    print(json.dumps({"pid": pid}), flush=True)


def check():
    if os.name != "nt":
        print("Windows-only detached handle probe skipped")
        return
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    with tempfile.TemporaryDirectory(prefix="ida-mcp-handles-") as directory:
        work = Path(directory)
        proc = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "parent", str(work)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        handle = None
        pipe_closed = False
        try:
            assert proc.wait(timeout=8) == 0
            pid = int((work / "child.pid").read_text(encoding="ascii"))
            handle = kernel.OpenProcess(0x100000, False, pid)
            assert handle and kernel.WaitForSingleObject(handle, 0) == 258
            try:
                proc.communicate(timeout=1)
                pipe_closed = True
            except subprocess.TimeoutExpired:
                pass
            assert kernel.WaitForSingleObject(handle, 0) == 258
        finally:
            (work / "release").touch()
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=8)
            if handle:
                assert kernel.WaitForSingleObject(handle, 5000) == 0
                kernel.CloseHandle(handle)
        print(json.dumps({"pipe_closed_while_child_alive": pipe_closed, "child_cleaned_up": True}))
        assert pipe_closed, "Detached child inherited CLI output pipe"


if __name__ == "__main__":
    if len(sys.argv) == 3:
        {"parent": parent, "child": child}[sys.argv[1]](Path(sys.argv[2]))
    else:
        check()
