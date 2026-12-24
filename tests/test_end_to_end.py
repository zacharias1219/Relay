"""Runner -> traces -> replay -> analysis on the offline simulator."""

import json
import shutil

import pytest

from relay.cache import CacheMiss
from relay.runner import run_policy
from relay.trace import read_traces


def _subset(tasks, n=4):
    return dict(list(tasks.items())[:n])


def test_run_trace_replay_analyse(demo_config, tasks):
    sub = _subset(tasks)
    for pid in ("P0", "P1", "P2", "P3"):
        res = run_policy(demo_config, pid, sub, quiet=True)
        assert res["status"] == "complete" and res["completed"] == len(sub)

    traces = sorted(demo_config.path("traces_dir").glob("r*.jsonl"))
    assert len(traces) == 4
    for p in traces:
        recs = list(read_traces(p))  # every line validates
        assert recs[0]["record"] == "run_meta" and recs[0]["synthetic"] is True
        ends = [r for r in recs if r["record"] == "task_end"]
        assert len(ends) == len(sub) and all(e["model_calls"] <= 4 for e in ends)
        assert any(r["record"] == "verify" and r["attempt"] == 0 for r in recs)

    # resume: rerunning a complete run does nothing
    res = run_policy(demo_config, "P3", sub, run_id="r004", quiet=True)
    assert res["cache_misses"] == 0

    # replay reproduces the exact call sequence with zero backend calls
    from analysis.data import load_run
    from relay.cli import compare_runs
    out = demo_config.path("repro_dir")
    run_policy(demo_config, "P3", sub, run_id="r004", replay=True, out_dir=out, quiet=True)
    assert compare_runs(load_run(demo_config.path("traces_dir") / "r004.jsonl"), load_run(out / "r004.jsonl")) == []

    from analysis.build import build_all
    r = build_all(demo_config, quiet=True)
    assert r["synthetic"] is True
    assert [p["id"] for p in r["policies"]] == ["P0", "P1", "P2", "P3"]
    assert {d["policy"] for d in r["paired"]} == {"P1", "P2", "P3"}
    for p in r["policies"]:
        assert p["n"] == len(sub) and p["pass_rate"]["display"].endswith("%")
    assert json.loads(demo_config.path("results_json").read_text())["policies"]
    assert (demo_config.path("tables_dir") / "policies.md").exists()
    assert (demo_config.path("figures_dir") / "pass_vs_cost.svg").read_text().startswith("<svg")


def test_replay_miss_fails_loudly(demo_config, tasks):
    sub = _subset(tasks, 2)
    run_policy(demo_config, "P1", sub, quiet=True)
    shutil.rmtree(demo_config.path("cache_dir"))
    with pytest.raises(CacheMiss):
        run_policy(demo_config, "P1", sub, run_id="r001", replay=True,
                   out_dir=demo_config.path("repro_dir"), quiet=True)


def test_interrupted_task_is_rerun_and_partial_lines_ignored(demo_config, tasks):
    from analysis.data import load_run
    from relay.trace import TraceWriter

    sub = _subset(tasks, 2)
    run_policy(demo_config, "P0", sub, quiet=True)
    path = demo_config.path("traces_dir") / "r001.jsonl"
    # simulate a crash mid-task: a stray call line from an execution that never ended
    recs = list(read_traces(path))
    stray = dict(next(r for r in recs if r["record"] == "call"))
    stray["task_run_uid"] = "crashed"
    stray.pop("schema"), stray.pop("ts")
    TraceWriter(path).write(stray)
    run = load_run(path)
    assert run.discarded_partial == 1 and len(run.tasks) == 2


@pytest.fixture
def repro(demo_config, tasks):
    """Run P1 on two tasks, let the test edit its trace, then run the real `repro` command."""
    run_policy(demo_config, "P1", _subset(tasks, 2), quiet=True)
    path = demo_config.path("traces_dir") / "r001.jsonl"

    def go(change=lambda recs: recs):
        recs = change([json.loads(line) for line in path.read_text().splitlines()])
        path.write_text("".join(json.dumps(r) + "\n" for r in recs))
        from relay.cli import cmd_repro
        return cmd_repro(None, demo_config)

    return go


def test_repro_accepts_an_honest_trace(repro):
    assert repro() == 0


def test_repro_does_not_depend_on_this_pythons_traceback_format(repro, monkeypatch):
    from relay.sandbox import Sandbox
    real = Sandbox.run

    def other_python(self, code, task):
        r = real(self, code, task)
        r.stderr_tail = r.stderr_tail.replace("^", "").replace("~", "")
        return r

    monkeypatch.setattr(Sandbox, "run", other_python)
    assert repro() == 0


@pytest.mark.parametrize("tamper", ["tokens", "time", "verdict", "missing"])
def test_repro_rejects_an_edited_trace(repro, tamper):
    def change(recs):
        call = next(r for r in recs if r["record"] == "call" and r["stage"] == "patch")
        end = next(r for r in recs if r["record"] == "task_end" and r["task_id"] == call["task_id"])
        last = [r for r in recs if r["record"] == "call" and r["task_id"] == call["task_id"]][-1]
        if tamper == "tokens":
            call["completion_tokens"] *= 2
        elif tamper == "time":
            call["total_ms"] += 1000
        elif tamper == "verdict":
            last["verify"]["passed"] = end["passed"] = not end["passed"]
        else:
            recs = [r for r in recs if r.get("task_id") != call["task_id"]]
        return recs

    assert repro(change) == 1


def test_runs_started_together_get_their_own_ids(tmp_path):
    from relay.runner import claim_run_id
    assert [claim_run_id(tmp_path) for _ in range(3)] == ["r001", "r002", "r003"]
