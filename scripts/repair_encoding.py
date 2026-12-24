"""One-off migration: undo the reply-encoding bug of the 2026-11-12 runs.

The streaming client decoded Groq's UTF-8 replies as Latin-1, so characters
such as a narrow no-break space reached the traces as mojibake, and garbled
diagnoses were pasted into later patch prompts. The damage is lossless:
`text.encode("latin-1").decode("utf-8")` restores the model's exact reply.

The published run stays untouched until its replacement is complete:

  stage    build rerun/cache from the affected runs' cache: diagnose replies are
           repaired (and marked), patch calls whose prompt was garbled are left
           out. Then `python -m relay --config config.rerun.yaml run --policy P0`
           (P1, P2) makes only the patch calls whose prompts change.
  finish   once every staged run is complete, archive the affected runs and
           their cache entries, unchanged, under archive/, and move the staged
           runs and cache into place.

    python -m scripts.repair_encoding stage
    python -m scripts.repair_encoding finish
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from analysis.data import load_runs
from relay.cache import Cache
from relay.config import Config
from relay.trace import read_traces, sha256_text


def repaired(text: str) -> str | None:
    """The reply as the model wrote it, or None if this text was not garbled."""
    if text.isascii():
        return None
    try:
        return text.encode("latin-1").decode("utf-8")
    except UnicodeError:
        return None


AFFECTED = ("r001", "r002", "r003")
ARCHIVE = "archive/2026-11-12-encoding-bug"


def used_entries(cache: Cache, traces: Path) -> list[dict]:
    used = {(r["model_id"], r["prompt_hash"]) for run in AFFECTED
            for r in read_traces(traces / f"{run}.jsonl") if r["record"] == "call"}
    return [e for e in cache.iter_entries()
            if (e["request"]["model_id"], sha256_text(e["request"]["prompt"])) in used]


def stage(cfg: Config, rerun: Config) -> None:
    kept = fixed = dropped = 0
    target = Cache(rerun.path("cache_dir"))
    for e in used_entries(Cache(cfg.path("cache_dir")), cfg.path("traces_dir")):
        if repaired(e["request"]["prompt"]) is not None:
            dropped += 1
            continue
        text = repaired(e["response"]["text"])
        if text is not None:
            e["response"]["text"] = text
            e["repaired"] = "reply re-decoded from latin-1 to utf-8; see scripts/repair_encoding.py"
            fixed += 1
        else:
            kept += 1
        dst = target.path(e["key"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"staged {rerun.path('cache_dir')}: {kept} replies kept, {fixed} repaired; "
          f"{dropped} calls with garbled prompts left out, to be made again")


def finish(cfg: Config, rerun: Config) -> None:
    runs = load_runs(rerun.path("traces_dir"))
    if {r.policy for r in runs if r.complete} != {"P0", "P1", "P2"}:
        raise SystemExit("not finished: " + ", ".join(f"{r.run_id} {r.policy} {len(r.tasks)} tasks" for r in runs))
    archive, cache = cfg.root / ARCHIVE, Cache(cfg.path("cache_dir"))
    for e in used_entries(cache, cfg.path("traces_dir")):
        src = cache.path(e["key"])
        dst = archive / "cache" / src.relative_to(cache.root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(src, dst)
    (archive / "traces").mkdir(parents=True, exist_ok=True)
    for run in AFFECTED:
        shutil.move(cfg.path("traces_dir") / f"{run}.jsonl", archive / "traces" / f"{run}.jsonl")
    for r in runs:
        shutil.move(r.path, cfg.path("traces_dir") / r.path.name)
    shutil.copytree(rerun.path("cache_dir"), cache.root, dirs_exist_ok=True)
    shutil.rmtree(rerun.path("cache_dir").parent)
    print(f"archived {', '.join(AFFECTED)} to {archive}; {', '.join(r.run_id for r in runs)} are now the primary runs")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["stage", "finish"])
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--rerun-config", default="config.rerun.yaml")
    args = ap.parse_args(argv)
    {"stage": stage, "finish": finish}[args.step](Config.load(args.config), Config.load(args.rerun_config))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
