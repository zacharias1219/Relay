"""Pricing and failure-gallery behaviour, through the public build."""

import copy

import pytest
import yaml

from analysis.build import build_all
from relay.config import Config
from relay.runner import run_policy


@pytest.fixture
def ran(demo_config, tasks):
    sub = dict(list(tasks.items())[:6])
    for pid in ("P0", "P3"):
        run_policy(demo_config, pid, sub, quiet=True)
    return demo_config


def _policy(results, pid):
    return next(p for p in results["policies"] if p["id"] == pid)


def test_costs_follow_the_configured_price_list(ran):
    before = _policy(build_all(ran, quiet=True), "P0")["total_cost"]
    dearer = Config(copy.deepcopy(ran.raw))
    p = dearer.raw["backends"]["groq-large"]["price_per_mtok"]
    dearer.raw["backends"]["groq-large"]["price_per_mtok"] = {k: v * 10 for k, v in p.items()}
    assert _policy(build_all(dearer, quiet=True), "P0")["total_cost"] == pytest.approx(before * 10)


def test_repricing_reports_every_policy_under_each_price_list(ran):
    ran.raw["pricing"] = {"as_of": "2026-11-12", "scenarios": [
        {"as_of": "2026-12-01", "source": "x", "price_per_mtok": {"groq-large": {"input": 1.0, "output": 1.0}}}]}
    r = build_all(ran, quiet=True)
    sc = r["repricing"][0]
    assert [p["id"] for p in sc["policies"]] == ["P0", "P3"]
    big = _policy(r, "P0")["tokens_by_backend"]["groq-large"]["total"]
    assert sc["policies"][0]["total_cost"] == pytest.approx(big / 1e6)
    assert sc["paired"][0]["policy"] == "P3" and sc["paired"][0]["verdict"]


def test_dismissed_candidates_stay_visible(ran, monkeypatch):
    probes = {}

    def flag_all(sandbox, task, code, seed):
        return {"checked": 9, "disagreements": 2, "examples": []}

    monkeypatch.setattr("analysis.overfit.probe", flag_all)
    r = build_all(ran, quiet=True)
    cands = r["failures"]["plainly_wrong"]["candidates"]
    assert cands
    first = cands[0]
    ran.path("annotations").write_text(yaml.safe_dump({"dismissed": [
        {"task_id": first["task_id"], "code_hash": first["code_hash"], "reviewer": "someone", "note": "invalid input"}]}))
    r = build_all(ran, quiet=True)
    d = r["failures"]["plainly_wrong"]["dismissed"]
    assert [(x["task_id"], x["note"], x["reviewer"]) for x in d] == [(first["task_id"], "invalid input", "someone")]
    assert first["code_hash"] not in {c["code_hash"] for c in r["failures"]["plainly_wrong"]["candidates"]
                                      if c["task_id"] == first["task_id"]}
    assert "invalid input" in (ran.path("tables_dir") / "failures.md").read_text()
