# Results

First live run, 2026-11-12: four policies, the same 40 HumanEvalFix tasks,
temperature 0, one run each. The tables come from `replay/results.json`, which
`make repro` rebuilds from the committed traces with no API calls. For the full
page, run `make serve` and open http://localhost:8000/replay/

> **The comparison with P0 is provisional.** A bug in Relay's streaming client
> garbled non-ASCII characters in Groq's replies. Garbled diagnoses were pasted
> into patch prompts: 45 of P0's 91 calls, 21 of 89 for P1, 22 of 88 for P2,
> none for P3. No stored verdict is wrong, but the baseline was hit hardest.
> The bug is fixed and a clean rerun is under way in `rerun/`. P1 and P2 are
> done and match this run: 38/40 each. P0 has solved 27 of its first 28
> tasks and is waiting for Groq's request quota to refill.

## Findings

| Policy | Solved | Pass rate (95% CI) | Cost per solved task (95% CI) | Latency p50 | Wall clock p50 |
|---|---|---|---|---|---|
| P0 all-large | 36/40 | 90.0% [80.0%, 97.5%] | $0.000361 [$0.000274, $0.000495] | 1.50 s | 7.66 s |
| P1 all-small | 38/40 | 95.0% [87.5%, 100.0%] | $0.000148 [$0.000126, $0.000177] | 1.25 s | 7.57 s |
| P2 by stage | 38/40 | 95.0% [87.5%, 100.0%] | $0.000235 [$0.000189, $0.000295] | 1.42 s | 4.79 s |
| P3 cheap-then-verify | 38/40 | 95.0% [87.5%, 100.0%] | $0.0000593 [$0.0000269, $0.000103] | 17.31 s | 17.31 s |

Paired against P0 on the same tasks:

- **Pass rate: no detectable difference at n = 40.** Each routed policy solved
  two more tasks, but every interval touches or crosses zero. This is not proof
  that they are equal: P3's interval allows a loss of 5 points. The policies
  also solved different tasks. P3 solved 126, 129 and 144, which P0 missed, and
  missed 63, which P0 solved.
- **Cost per solved task: every routed policy is cheaper**, by $0.000212 (P1),
  $0.000126 (P2) and $0.000301 (P3). P3 costs about a sixth of P0, because the
  free local model solved 27 of 40 tasks on its first try. 13 tasks went on to
  the 20B and 3 to the 120B.
- **Latency: P3 is slower**, by 15.81 s at the median [+13.59, +19.97]. P1 and
  P2 show no detectable difference. P2's wall clock is better than P0's
  (−2.87 s [−4.92, −2.11]), but see "Wall clock" below.

**At today's prices the ranking holds.** Groq raised the prices of both models
around 1 December 2026. The same tokens at the new prices cost $0.000556 (P0),
$0.000237 (P1), $0.000370 (P2) and $0.0000879 (P3) per solved task, and all
three differences from P0 still exclude zero (`results/tables/repricing.md`).

## Why tasks failed

Prompts carry the buggy code and the first failing assertion. They never
include the task's description, so a model often has to guess what the function
is for. Most failures are wrong guesses or misread bugs, not broken code:

| Task | Failed under | What happened |
|---|---|---|
| 63 `fibfib` | P3 | The 20B fixed the base cases but dropped a term of the recurrence. The 120B was shown that patch and kept the two-term version. This is consistent with being anchored by a weaker model's mistake, but one sample cannot show it. |
| 87 `get_row` | P0, P2, P3 | Every 120B patch blamed the sort order and kept the real bug, swapped (column, row) coordinates. P1 solved it on its retry. |
| 126 `is_sorted` | P0, P1 | Guessed "strictly increasing". The rule is "no value more than twice". |
| 129 `minPath` | P0 | The diagnosis was right, but the patches replaced the algorithm with a formula fitted to the visible example. The same model solved it in P2, given the 20B's diagnosis. |
| 144 `simplify` | P0, P1, P2 | Guessed that the fractions must be equal or reciprocal. The rule is a whole-number product. P3's 20B got it without a diagnosis. |

- **Routing lost to the baseline on one task**, 63.
- **P3 escalated and still failed on two** (63 and 87), spending 2,599 tokens
  ($0.000572) for nothing.
- **No task defeated every policy.**
- **Passing but wrong:** none confirmed. A probe compared the 96 distinct
  passing patches with the reference on altered inputs and flagged 8, on tasks
  6, 111 and 129. All 8 differ only on inputs that break the task's own rules,
  and all 8 agreed with the reference on 2,000 random valid inputs. Claude
  reviewed them; a person has not yet. For task 6 every altered input was
  invalid, so the probe itself says nothing about that task.

## Limits of this run

1. **"Local" was a cloud CPU**, not a laptop: 4 vCPU Intel Xeon at 2.10 GHz,
   15.7 GB RAM, no GPU, llama-cpp-python 0.3.36, Qwen2.5-Coder-7B-Instruct
   Q4_K_M. P3 would be faster on Apple silicon or a GPU. A different build or
   device can also change the model's output, so its other results could move.
2. **Local token counts are estimates**, because that server does not report
   usage while streaming. The model's own tokenizer gives 8,963 prompt and
   2,480 completion tokens for P3, against estimates of 6,844 and 2,057. Local
   cost is $0 either way. Generation speed is 4.2 tokens/s with exact counts.
3. **Wall clock mostly measures the free tier.** Groq calls waited 294 s (P0),
   223 s (P1) and 143 s (P2) in Relay's own rate limiter, against 57 to 70 s of
   model time. It also depends on run order, because each run inherits the
   token budget the previous one left. Compare policies on latency.
4. **Runs overlapped.** The local model's 20-prompt profile ran during the end
   of P1 and all of P2, and llama.cpp was compiled during P0 and P1, on the
   same machine. Groq's model time is unaffected; test time (about 0.1 s a
   task) and the local speed profile may be slightly inflated.
5. **P1 and P2 are not independent.** P2 asks the 20B the same 40 diagnosis
   questions as P1, so it reuses P1's cached answers. It is still charged their
   tokens and time.
6. **n = 40, one run each.** The two extra runs per policy at a small
   temperature were optional in the plan and were not made. At Groq's current
   limit of 100 requests a day per model they would take about three days.
7. **The tasks are public**, so the models have probably seen them. Compare the
   policies with each other, not with published scores.

## Rate limiter

The first run reserved a call's prompt plus its whole `max_tokens` before
sending it. Relay now reserves what similar calls really used. Replaying the
recorded calls on a simulated clock (`make limiter-sim`):

| Run | Recorded wait | Old rule | Observed usage | Observed usage, no 15% margin |
|---|---|---|---|---|
| P0 | 293.8 s | 285.3 s | 262.6 s | 203.3 s |
| P1 | 222.9 s | 257.1 s | 233.6 s | 180.6 s |
| P2 | 142.7 s | 143.1 s | 119.2 s | 87.1 s |

In simulation the new rule saves about 23 s a run. Most of the wait is the
limit itself: 8,000 tokens a minute, at about 450 to 490 tokens a call.

## Budget

M0 to M3 used 58,534 tokens on gpt-oss-20b and 82,360 on gpt-oss-120b, within
one day of the free tier. The four policy runs cost about $0.03 at list price.
