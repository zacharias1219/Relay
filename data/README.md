# Data

`humanevalfix_python.jsonl` is the Python split of HumanEvalPack
(HumanEvalFix), from Muennighoff et al., "OctoPack: Instruction Tuning Code
Large Language Models" (2023), released under the MIT licence. `SOURCE.json` records the URL it was downloaded from and its
sha256. `tasks.json` is the seeded 40-task sample, plus the eligibility check
(the buggy code must fail its tests and the reference must pass them in the
Relay sandbox).

Regenerate with `make data` (add `--force` via `python -m relay data --force`
to re-download).

The dataset builds on OpenAI's HumanEval. Both are MIT-licensed; `LICENSE` has
both licence texts.
