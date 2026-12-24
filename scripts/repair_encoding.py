"""One-off migration: undo the reply-encoding bug of the 2026-11-12 runs.

The streaming client decoded Groq's UTF-8 replies as Latin-1, so characters
such as a narrow no-break space reached the traces as mojibake, and garbled
diagnoses were pasted into later patch prompts. The damage is lossless:
`text.encode("latin-1").decode("utf-8")` restores the model's exact reply.

This script
  1. archives the affected runs, with every cache entry they used, unchanged,
     under archive/<date>-encoding-bug/ (they still replay from there);
  2. repairs the diagnose replies in the main cache, marking each one, so a
     rerun starts from exactly what the models said, with no new diagnose call;
  3. drops cached patch calls whose prompt contained mojibake.

After it, `python -m relay run --policy P0` (then P1, P2) makes only the patch
calls whose prompts change. Run with --dry-run to see the counts first.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--runs", nargs="+", default=["r001", "r002", "r003"])
    ap.add_argument("--archive", default="archive/2026-11-12-encoding-bug")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    cfg = Config.load(args.config)
    traces, archive = cfg.path("traces_dir"), cfg.root / args.archive
    cache = Cache(cfg.path("cache_dir"))
    entries = list(cache.iter_entries())

    used: set[tuple[str, str]] = set()
    for run in args.runs:
        for r in read_traces(traces / f"{run}.jsonl"):
            if r["record"] == "call":
                used.add((r["model_id"], r["prompt_hash"]))

    archived, fixed, dropped = [], [], []
    for e in entries:
        if (e["request"]["model_id"], sha256_text(e["request"]["prompt"])) not in used:
            continue
        archived.append(e)
        if repaired(e["request"]["prompt"]) is not None:
            dropped.append(e)
        elif repaired(e["response"]["text"]) is not None:
            fixed.append(e)
    print(f"{len(archived)} cache entries used by {', '.join(args.runs)}: "
          f"{len(fixed)} replies to repair, {len(dropped)} calls with garbled prompts to drop")
    if args.dry_run:
        return 0

    for e in archived:
        src = cache.path(e["key"])
        dst = archive / "cache" / src.relative_to(cache.root)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    (archive / "traces").mkdir(parents=True, exist_ok=True)
    for run in args.runs:
        shutil.move(traces / f"{run}.jsonl", archive / "traces" / f"{run}.jsonl")
    for e in fixed:
        e["response"]["text"] = repaired(e["response"]["text"])
        e["repaired"] = "reply re-decoded from latin-1 to utf-8; see scripts/repair_encoding.py"
        cache.path(e["key"]).write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
    for e in dropped:
        cache.path(e["key"]).unlink()
    print(f"archived to {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
