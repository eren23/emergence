# The studies before G7

Studies G4, G5 and G6 asked if a group of model agents does better than one agent on the same budget.
None of them shows a general gain. This file gives their results, because a negative result is a result.
The task families, the protocols and the records of these studies are not in this repository, so a reader cannot check these numbers.

The arrangements are S (one agent), I (two agents that cannot talk) and C (two agents that can talk).
Each arrangement has the same limit of calls and tokens in total: 8 calls and 36,000 tokens. In G4 and G5 a pair also got two runs of the tool, and one agent got one. The quality of a trial is 0 or 1.
C-I and C-S are the mean differences of the quality, for the same task, repeat and model.

## G4: does a pair beat one agent? (2026-11-23)

- 405 trials in each of two runs: fifteen tasks in five families, with three sizes of model.
- In the first run, 2 of 30 contrasts were positive. Each of the two had p = 0.125 alone, with no correction for the 30 tests.
- The second run asked the provider for JSON replies. All 30 contrasts were inconclusive.
- Result: no reliable gain of a pair that talks over one agent, or over two agents that cannot talk.

## G5: does a pair pass information? (2026-11-25)

Each agent of a pair holds only a part of the facts.

| Hypothesis | C-I | Verdict |
|---|---:|---|
| H1 `ledger_split`, the positive control | +0.85 | positive |
| H2 `constraint_split` | +0.30 | positive |
| H3 `crosscheck` | none | no test: the family failed two calibrations |

- The pair does pass information. But one agent with all the facts passes 51 of 60 trials of `constraint_split`, and the pair passes 20 of 60.
- The protocol asked for H1 and H3 before a claim of emergence. H3 has no test, so G5 makes no such claim.

## G6: does a limit on each prompt help a pair? (2026-11-26)

G6 limited each model call to 3,000 bytes. Its pilot fired three stop rules, and the main study did not run. G6 makes no claim.

## Two faults that an audit found (2026-11-26)

- **The selection favors a pair.** A pair gives two answers, and `lab.tasks.select` keeps the better one. One agent gives one answer. This changes each C-S contrast.
  It can explain the two weak positives of G4, which are C-S contrasts. Without the selection, C-S of `ledger_split` in G5 goes from inconclusive (-0.10) to negative (-0.26).
  The positive results of G5 (C-I) hold without it: +0.69 for H1 and +0.23 for H2.
- **The power of G5 was too low.** The power table had a weight reversed. The power of H2 was about 0.45, not 0.94.

## What came after

- Study G7 asks another question: can a small committed minority change the convention of a group? It has a positive result (`docs/study-report-g7.md`).
- Study G8 is the design of a fair test of cooperation, with no selection that favors a group. The design ends with a "no-go": one agent can play the part of each member of a group on the same budget (`studies/g8/protocol.md`).
