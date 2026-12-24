import os
import subprocess
import sys
import time

import pytest

from relay.sandbox import Sandbox

T = {"declaration": "", "test": "def check(f):\n    assert f(2) == 4\n", "entry_point": "f"}


def test_known_good_and_known_bad_on_real_tasks(tasks):
    sbx = Sandbox(timeout_s=10)
    for t in list(tasks.values())[:5]:
        assert not sbx.run(t["declaration"] + t["buggy_solution"], t).passed
        assert sbx.run(t["declaration"] + t["canonical_solution"], t).passed


def test_statuses():
    sbx = Sandbox(timeout_s=2)
    assert sbx.run("def f(x):\n    return x * 2\n", T).status == "passed"
    r = sbx.run("def f(x):\n    return x + 3\n", T)
    assert r.status == "failed" and "AssertionError" in r.stderr_tail
    assert sbx.run("def f(x:\n", T).status == "error"
    assert sbx.run("def f(x):\n    while True: pass\n", T).status == "timeout"
    assert sbx.run(None, T).status == "no_code"


def test_check_call_is_appended_when_missing():
    # 'def check(f)' contains the text 'check(f)'; the call must still be appended
    assert Sandbox().run("def f(x):\n    return 0\n", T).status == "failed"


def test_network_is_blocked():
    code = "import socket\ndef f(x):\n    socket.create_connection(('1.1.1.1', 53), timeout=2)\n    return x * 2\n"
    r = Sandbox(timeout_s=5).run(code, T)
    assert not r.passed


def test_yaml_off_means_off():
    assert Sandbox(network=False).network == "off"
    assert Sandbox(network="off").network == "off"


@pytest.mark.parametrize("early_exit", [
    "import sys\nsys.exit(0)",
    "import os\nos._exit(0)",
    "raise SystemExit(0)",
    "raise SystemExit",
])
def test_exiting_before_the_tests_is_not_a_pass(early_exit):
    r = Sandbox(timeout_s=5).run(f"def f(x):\n    return 0\n{early_exit}\n", T)
    assert not r.passed and r.status == "error"
    assert "before the tests finished" in r.stderr_tail


def test_exiting_from_inside_the_function_is_not_a_pass():
    r = Sandbox(timeout_s=5).run("def f(x):\n    raise SystemExit(0)\n", T)
    assert not r.passed


def test_no_process_outlives_the_run(tmp_path):
    marker = tmp_path / "alive"
    code = ("import subprocess, sys\n"
            f"subprocess.Popen([sys.executable, '-c', \"import time; time.sleep(1.5); open({str(marker)!r}, 'w')\"],"
            " start_new_session=True)\n"
            "def f(x):\n    while True: pass\n")
    assert Sandbox(timeout_s=0.8).run(code, T).status == "timeout"
    time.sleep(1.8)
    assert not marker.exists()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="needs Linux namespaces")
def test_parent_environment_is_not_readable(monkeypatch):
    code = ("import os\nleak = b''\n"
            "for p in os.listdir('/proc'):\n"
            "    if p.isdigit():\n"
            "        try: leak += open(f'/proc/{p}/environ', 'rb').read()\n"
            "        except OSError: pass\n"
            "def f(x):\n    return 0 if b'RELAY_SECRET_PROBE' in leak else 4\n")
    env = {**os.environ, "RELAY_SECRET_PROBE": "leaked"}
    prog = ("from relay.sandbox import Sandbox\n"
            f"r = Sandbox().run({code!r}, {T!r})\nprint(r.passed, Sandbox().describe())")
    out = subprocess.run([sys.executable, "-c", prog], env=env, capture_output=True, text=True).stdout
    if "'pid_namespace': True" not in out:
        pytest.skip("PID namespaces unavailable here")
    assert out.startswith("True")


def test_future_import_is_legal():
    assert Sandbox().run("from __future__ import annotations\ndef f(x):\n    return x * 2\n", T).passed


def test_endless_output_is_capped():
    r = Sandbox(timeout_s=5).run("def f(x):\n    while True: print('x' * 10000)\n", T)
    assert not r.passed and len(r.stderr_tail) < 2000


def test_leftover_child_does_not_turn_a_pass_into_a_timeout():
    code = ("import subprocess, sys\nsubprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "def f(x):\n    return x * 2\n")
    assert Sandbox(timeout_s=5).run(code, T).passed
