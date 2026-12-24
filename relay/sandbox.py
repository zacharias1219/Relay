"""Sandboxed test runner. Model-written code is untrusted.

Each patch runs in a fresh process, in a fresh temp directory, with a 10 second
timeout and no network:

* mode `docker` (best): `docker run --network none --memory ... --read-only`.
* mode `subprocess` (Linux, WSL, macOS): resource limits on CPU time, memory,
  file size and open files. On Linux, when the kernel allows it, the process
  also gets its own network, PID and /proc namespaces: no network, no view of
  the parent's environment (where the API key lives), and every process it
  started dies with it. A socket guard is a second layer, not the main one.

A pass needs proof that the tests ran to the end: the program prints a one-time
marker after the last test, so a patch that exits early with status 0 is an
error, not a pass. This stops accidental and lazy cheats. It is not a security
boundary against a patch written to forge the marker, and in subprocess mode
files on this machine stay readable; use docker mode for hostile code.

On plain Windows only the timeout would apply, so use Docker or WSL there.
"""

from __future__ import annotations

import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from relay.trace import sha256_text

SOCKET_GUARD = '''\
def __relay_no_network():
    import socket as _s
    def _blocked(*a, **k):
        raise OSError("network access is disabled in the Relay sandbox")
    for _name in ("socket", "create_connection", "create_server", "socketpair", "getaddrinfo"):
        if hasattr(_s, _name):
            setattr(_s, _name, _blocked)
__relay_no_network()
del __relay_no_network
'''


@dataclass
class VerifyResult:
    passed: bool
    status: str  # passed | failed | timeout | error | no_code
    test_ms: float
    stderr_tail: str
    code_hash: str | None

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "status": self.status,
            "test_ms": round(self.test_ms, 1),
            "code_hash": self.code_hash,
            "stderr_tail": self.stderr_tail,
        }


def task_imports(task: dict) -> str:
    return "\n".join(line for line in task["declaration"].splitlines() if line.startswith(("import ", "from ")))


def build_program(code: str, task: dict, guard: bool = True, marker: str | None = None) -> str:
    """Program = guard + the task's imports + candidate code + the task's tests [+ finish marker].

    The marker goes last so line numbers in test output, which are part of
    every prompt and so of every cache key, do not depend on it.
    """
    future = [line for line in code.splitlines() if line.startswith("from __future__ import ")]
    if future:  # only legal as the first statement of the file
        code = "\n".join("" if line in future else line for line in code.splitlines())
    test = task["test"]
    entry = task["entry_point"]
    if not re.search(rf"^check\({re.escape(entry)}\)", test, re.MULTILINE):
        test = test.rstrip() + f"\n\ncheck({entry})\n"
    parts = [SOCKET_GUARD if guard else "", task_imports(task), code, "", test]
    if marker:
        parts.append(f"__import__('os').write(1, b'\\n{marker}\\n')")
    return "".join(f"{line}\n" for line in future) + "\n".join(parts) + "\n"


# Strongest first. PID + /proc namespaces hide the parent and kill stray children.
_ISOLATION = (
    ("--pid", "--fork", "--kill-child", "--mount-proc"),
    ("--pid", "--fork", "--kill-child"),
    (),
)


@lru_cache(maxsize=1)
def _isolation() -> tuple[str, ...] | None:
    """The strongest extra `unshare` flags this kernel accepts, or None if it accepts none."""
    exe = shutil.which("unshare")
    if not exe or not sys.platform.startswith("linux"):
        return None
    for flags in _ISOLATION:
        try:
            if subprocess.run([exe, "-rn", *flags, "true"], capture_output=True, timeout=5).returncode == 0:
                return flags
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def _limits(memory_mb: int, cpu_s: int):
    def apply():  # runs in the child before exec
        import resource

        mem = memory_mb * 1024 * 1024
        for res, val in (
            (resource.RLIMIT_AS, mem),
            (resource.RLIMIT_CPU, cpu_s),
            (resource.RLIMIT_FSIZE, 10 * 1024 * 1024),
            (resource.RLIMIT_NOFILE, 64),
            (resource.RLIMIT_CORE, 0),
        ):
            try:
                resource.setrlimit(res, (val, val))
            except (ValueError, OSError):
                pass
        os.setsid()

    return apply


def _kill(proc: subprocess.Popen, container: str | None) -> None:
    """Kill the program's whole process group, and its container if it has one."""
    if container:  # killing the docker client alone would leave the container running
        subprocess.run(["docker", "kill", container], capture_output=True, timeout=30)
    if os.name == "posix" and not container:
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # _limits() made the child a session leader
        except (ProcessLookupError, PermissionError):
            pass
    elif proc.poll() is None:
        proc.kill()


def _tail(s: str, n: int) -> str:
    s = s.strip()
    return s if len(s) <= n else "..." + s[-n:]


class Sandbox:
    def __init__(self, mode: str = "subprocess", timeout_s: float = 10, memory_mb: int = 1024,
                 network: str = "off", docker_image: str = "python:3.12-slim", stderr_chars: int = 1500):
        self.mode = mode
        self.timeout_s = timeout_s
        self.memory_mb = memory_mb
        # YAML reads a bare `off` as False; normalise to "off" / "on"
        self.network = "off" if str(network).lower() in ("off", "false", "none", "0") else "on"
        self.docker_image = docker_image
        self.stderr_chars = stderr_chars

    @classmethod
    def from_config(cls, config) -> "Sandbox":
        s = config["sandbox"]
        return cls(
            mode=s.get("mode", "subprocess"),
            timeout_s=float(s.get("timeout_s", 10)),
            memory_mb=int(s.get("memory_mb", 1024)),
            network=s.get("network", "off"),
            docker_image=s.get("docker_image", "python:3.12-slim"),
            stderr_chars=int(config["generation"].get("test_output_max_chars", 1500)),
        )

    def describe(self) -> dict:
        d = {"mode": self.mode, "timeout_s": self.timeout_s, "memory_mb": self.memory_mb, "network": self.network}
        if self.mode == "subprocess":
            iso = _isolation() if self.network == "off" else None
            d["net_namespace"] = iso is not None
            d["pid_namespace"] = bool(iso) and "--pid" in iso
            d["private_proc"] = bool(iso) and "--mount-proc" in iso
        else:
            d["image"] = self.docker_image
        return d

    def run_program(self, program: str, timeout_s: float | None = None) -> tuple[int | None, str, str, float]:
        """Run one Python program in the sandbox. Returns (returncode or None on timeout, stdout, stderr, ms)."""
        timeout_s = timeout_s or self.timeout_s
        # Output goes to files, not pipes: RLIMIT_FSIZE then caps a runaway print loop, and
        # a child process that keeps the stream open cannot make a finished program hang.
        with (tempfile.TemporaryDirectory(prefix="relay-sbx-") as tmp,
              tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f):
            path = Path(tmp) / "solution.py"
            path.write_text(program, encoding="utf-8", errors="replace")
            container = None
            preexec = None
            if self.mode == "docker":
                container = f"relay-sbx-{secrets.token_hex(6)}"
                os.chmod(tmp, 0o755)  # the container runs as an unprivileged user
                cmd = [
                    "docker", "run", "--rm", "--name", container,
                    "--network", "none" if self.network == "off" else "bridge",
                    "--memory", f"{self.memory_mb}m", "--cpus", "1", "--pids-limit", "64",
                    "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                    "--read-only", "--tmpfs", "/tmp:size=16m",
                    "-v", f"{tmp}:/w:ro", "-w", "/w",
                    self.docker_image, "python", "-I", "-B", "solution.py",
                ]
            else:
                cmd = [sys.executable, "-I", "-B", str(path)]
                if self.network == "off" and _isolation() is not None:
                    cmd = ["unshare", "-rn", *_isolation(), *cmd]
                if os.name == "posix":
                    preexec = _limits(self.memory_mb, int(timeout_s) + 1)
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "PYTHONHASHSEED": "0", "HOME": tmp}
            t0 = time.perf_counter()
            proc = subprocess.Popen(cmd, cwd=tmp, env=env, stdin=subprocess.DEVNULL, stdout=out_f, stderr=err_f,
                                    preexec_fn=preexec)
            try:
                code: int | None = proc.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                code = None
            ms = (time.perf_counter() - t0) * 1000.0
            _kill(proc, container if code is None else None)  # and anything the program left running
            proc.wait()

            def read(f) -> str:
                f.seek(max(0, f.seek(0, os.SEEK_END) - 1_000_000))
                return f.read().decode("utf-8", "replace").replace(tmp + "/", "").replace(tmp, ".")

            return code, read(out_f), read(err_f), ms

    def run(self, code: str | None, task: dict) -> VerifyResult:
        if code is None or not code.strip():
            return VerifyResult(False, "no_code", 0.0, "No Python code block found in the model output.", None)
        marker = f"relay-tests-finished-{secrets.token_hex(16)}"
        program = build_program(code, task, guard=self.network == "off", marker=marker)
        code_hash = sha256_text(code)
        rc, stdout, stderr, ms = self.run_program(program)
        if rc is None:
            return VerifyResult(False, "timeout", ms,
                                _tail(f"Timed out after {self.timeout_s:.0f}s.\n{stderr}", self.stderr_chars), code_hash)
        if rc == 0 and marker in stdout.splitlines():
            return VerifyResult(True, "passed", ms, "", code_hash)
        if rc == 0:
            return VerifyResult(False, "error", ms, "The program exited before the tests finished.", code_hash)
        out = stderr + (("\n" + stdout) if stdout else "")
        status = "failed" if "AssertionError" in out else "error"
        if rc < 0 or "MemoryError" in out:
            status = "error"
        return VerifyResult(False, status, ms, _tail(out, self.stderr_chars), code_hash)
