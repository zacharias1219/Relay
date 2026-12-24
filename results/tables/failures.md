# Failure gallery

## Tasks every policy fails

- none

## P3 escalated and still failed (2 tasks, 2,599 tokens, $0.000572 wasted)

- HumanEvalFix/63: local-small > groq-small > groq-large, 1,218 tokens, the patch runs but still returns wrong answers
- HumanEvalFix/87: local-small > groq-small > groq-large, 1,381 tokens, the patch runs but still returns wrong answers

## A small model solved what the baseline did not

- HumanEvalFix/87: P1 (groq-small); baseline: the patch runs but still returns wrong answers
- HumanEvalFix/129: P1 (groq-small), P3 first attempt (local-small); baseline: the patch runs but still returns wrong answers

## Routing lost to the baseline (task level)

- P3 on HumanEvalFix/63: the patch runs but still returns wrong answers (path local-small > groq-small > groq-large)

## Passes the tests but plainly wrong

- dismissed by unknown: HumanEvalFix/111 (P0), 2/15 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by unknown: HumanEvalFix/111 (P2), 2/15 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by unknown: HumanEvalFix/111 (P1), 2/15 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed input has a leading space; spec says space-separated lowercase letters. The reference counts '' as a letter there; the patch is arguably more correct.
- dismissed by unknown: HumanEvalFix/129 (P1), 2/33 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by unknown: HumanEvalFix/129 (P3), 2/33 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by unknown: HumanEvalFix/129 (P2), 2/33 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed grid is 3x4; spec requires an N x N grid. Outside the domain.
- dismissed by unknown: HumanEvalFix/6 (P2), 3/9 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed strings have unbalanced parentheses; spec gives well-formed groups. Raising or returning other depths on malformed input is not a fix error.
- dismissed by unknown: HumanEvalFix/6 (P1), 9/9 perturbed inputs: Reviewed by Claude, 2026-11-12: perturbed strings have unbalanced parentheses; spec gives well-formed groups. Raising or returning other depths on malformed input is not a fix error.
