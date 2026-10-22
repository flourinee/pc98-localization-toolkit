from types import SimpleNamespace

import pytest

from ida_mcp import sync


def test_cancelled_main_thread_execution_is_not_reported_as_success(monkeypatch):
    monkeypatch.setattr(sync, "ida_kernwin", SimpleNamespace(
        MFF_READ=1, MFF_WRITE=2, execute_sync=lambda fn, flag: -1,
    ))

    with pytest.raises(RuntimeError, match="main.thread"):
        sync.run_in_main_thread(lambda: {"changed": True}, write=True)


@pytest.mark.parametrize("write", [False, True])
def test_main_thread_execution_preserves_none_return(monkeypatch, write):
    flags = []

    def execute_sync(fn, flag):
        flags.append(flag)
        return fn()

    monkeypatch.setattr(sync, "ida_kernwin", SimpleNamespace(
        MFF_READ=1, MFF_WRITE=2, execute_sync=execute_sync,
    ))

    assert sync.run_in_main_thread(lambda: None, write=write) is None
    assert flags == [2 if write else 1]


def test_main_thread_execution_preserves_callback_exception(monkeypatch):
    monkeypatch.setattr(sync, "ida_kernwin", SimpleNamespace(
        MFF_READ=1, MFF_WRITE=2, execute_sync=lambda fn, flag: fn(),
    ))
    error = ValueError("bad argument")

    def fail():
        raise error

    with pytest.raises(ValueError) as caught:
        sync.run_in_main_thread(fail)
    assert caught.value is error
