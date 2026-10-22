import pytest

from ida_mcp.api_python import py_eval, py_exec_file


@pytest.mark.parametrize("code, expected", [
    ("x = 7\ndef f():\n    return x\nresult = f()", "7"),
    ("x = 7\ndef f():\n    return x\ny = f()\ny", "7"),
    ("x = 7\nresult = [x for _ in range(2)]", "[7, 7]"),
    ("import math\ndef f():\n    return math.sqrt(9)\nresult = f()", "3.0"),
    ("x = 7\nclass Example:\n    value = x\nresult = Example.value", "7"),
    ("1 + 2", "3"), ("x = 7", "7"), ("x = 7\nx + 1", "8"),
    ("pass", ""), ("", ""), ("result = 0", "0"),
])
def test_python_execution_uses_module_scope(code, expected):
    response = py_eval.__wrapped__(code)
    assert response == {"result": expected, "stdout": "", "stderr": ""}


def test_python_execution_keeps_output_before_failure():
    response = py_eval.__wrapped__("print('before')\nraise ValueError('failure')")
    assert response["stdout"] == "before\n"
    assert "ValueError: failure" in response["stderr"]


def test_python_calls_do_not_share_script_variables():
    py_eval.__wrapped__("private_value = 7")
    response = py_eval.__wrapped__("private_value")
    assert "NameError" in response["stderr"]


def test_python_file_uses_module_scope(tmp_path):
    script = tmp_path / "scope.py"
    script.write_text("x = 7\ndef f():\n    return x\nresult = f()", encoding="utf-8")
    response = py_exec_file.__wrapped__(str(script))
    assert response == {"result": "7", "stdout": "", "stderr": ""}
