# Failure gallery

> **The P0 comparison is provisional.** A bug in Relay's streaming client decoded Groq's UTF-8 replies as Latin-1, so characters such as a narrow space or a non-breaking hyphen turned into garbage. Garbled diagnoses were then pasted into patch prompts: 45 of P0's 91 calls were affected, against 21 of 89 for P1, 22 of 88 for P2 and none of P3's 56. No stored verdict is wrong (every garbled patch was repaired and re-tested, with the same result), but the baseline had the most damaged prompts, so differences from P0 in this run may partly reflect the bug. The bug is fixed. In a clean rerun, P1 and P2 are complete and solve 38 tasks each, as here; P0 is in progress.

## Tasks every policy fails

- none

## P3 escalated and still failed (2 tasks, 2,599 tokens, $0.000572 wasted)

- HumanEvalFix/63: local-small > groq-small > groq-large, 1,218 tokens, P3's 20B fixed the base cases but dropped the third term of the recurrence; the 120B, shown that failed patch, kept the two-term version, which returns 0 for every n
- HumanEvalFix/87: local-small > groq-small > groq-large, 1,381 tokens, every 120B patch blamed the sort order and kept the injected bug, coordinates built as (column, row) instead of (row, column)

## A small model solved what the baseline did not

- HumanEvalFix/87: P1 (groq-small); baseline: every 120B patch blamed the sort order and kept the injected bug, coordinates built as (column, row) instead of (row, column)
- HumanEvalFix/129: P1 (groq-small), P3 first attempt (local-small); baseline: the diagnosis was right (it never looks at neighbouring cells) but the patches replaced the algorithm with a formula fitted to the one visible example

## Routing lost to the baseline (task level)

- P3 on HumanEvalFix/63: P3's 20B fixed the base cases but dropped the third term of the recurrence; the 120B, shown that failed patch, kept the two-term version, which returns 0 for every n (path local-small > groq-small > groq-large)

## Passes the tests but plainly wrong

- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/111 (P0), 2/15 perturbed inputs: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/111 (P2), 2/15 perturbed inputs: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/111 (P1), 2/15 perturbed inputs: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/129 (P1), 2/33 perturbed inputs: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/129 (P3), 2/33 perturbed inputs: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/129 (P2), 2/33 perturbed inputs: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/6 (P2), 3/9 perturbed inputs: perturbed strings have unbalanced parentheses; spec gives well-formed groups. Raising or returning other depths on malformed input is not a fix error.
- dismissed by Claude, 2026-11-12, awaiting human confirmation: HumanEvalFix/6 (P1), 9/9 perturbed inputs: perturbed strings have unbalanced parentheses; spec gives well-formed groups. Raising or returning other depths on malformed input is not a fix error.
