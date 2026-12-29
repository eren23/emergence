# The result: programs of other models are better witnesses than programs of the author

2,176 calls to 4 models, no call missing. The rule in [README.md](README.md) says: **no part 2 with a second tester**.
`data/result.txt` has the full output, `data/replies.jsonl.xz` has each reply, and the two `json.xz` files have the result of each test.

A second AI agent computed all main numbers again with its own code. They agree.

## What it shows

**Wrong tests are the larger problem.** One test file has 7 to 8 tests, and 9% to 16% of them are wrong. So one file rejects 36% to 60% of the right programs.
It catches 31% to 42% of the bugs with a right test. A common mistake is to count lines or columns wrong. Others are a rule that the tester misreads, or a mistake in the test code.
The task text is rarely the cause: 88% of the wrong tests are passed by no program, right or wrong.

**A second test file does not help, from any model.** It finds more bugs, but it also brings its own wrong tests. The best pair of one model has a balance of 2 points (bugs caught minus right programs rejected).
The best pair of two models has -8 points. One file of Gemma alone is better than each pair.

**Programs help as witnesses.** A failed test counts only if most of three other programs for the same task pass it. Nobody needs the right answer for this. On four new authors:

| Who are the witnesses | Wrong programs rejected | Right programs rejected | Of the rejections, how many are wrong programs |
|---|---|---|---|
| Nobody: each test counts | 77% | 42% | 61% |
| Three programs of the author | 7% | 1% | 85% |
| Three programs of three other models | 40% | 3% | 92% |

The first line looks strong, but much of it is luck: a wrong test rejects right and wrong programs. Only 48% of the wrong programs fail a test that is right.
The witnesses of other models keep 82% of these real catches, and they drop almost all false alarms.

**The author is a bad witness for its own work.** Its other programs often have the same bug, so they fail the same right test, and the test does not count.
We did not show such a blind spot in the tests of a model. We see it in its programs.

**Use +13 points as the lead, and not the +31 of the table.** The large number has two other causes: the other models are often stronger than the author, and some authors wrote almost the same program again and again.
A control removes both. Two models judge their own programs and the programs of each other, so each model is one time on each side. Without the two models with many copies, the lead is +13 points (+9 to +18).

## The questions

| Question | Prediction | Result | Holds |
|---|---|---|---|
| 1. A model misses its own bugs more than others in the same task | yes, 5 points | +2.4 points, -1.1 to +6.0, p = 0.078 | not shown |
| 2. Of the bugs that the author missed, another model finds more | yes, 5 points | +6.1 points, +2.2 to +10.2, p = 0.001 | yes |
| 3. A wrong test and a wrong program agree more if one model wrote both | yes, 5 points | -0.2 points, -3.3 to +2.9, p = 0.54 | not shown |
| Witnesses 1. Other models are better witnesses than the author | yes, 10 points | +31.4 points, +23.3 to +39.5, p = 0.0002. With the control: +13.3 | yes |
| Witnesses 2. They have a better balance than no witness | yes, 10 points | +2.0 points, -6.1 to +10.0, p = 0.29 | **no** |

**Question 2 is mostly not about the author.** If a file of one model missed the bug of a third model, a new tester also finds more than the same tester again, by 3.6 points.
So more than half of the 6.1 points is "a new tester is better than the same tester two times".

**The last line depends on how many programs are wrong.** The balance compares shares. Of 100 right programs, witnesses save 39 from a false alarm. Of 100 wrong programs, they miss 37 more.
If a false alarm and a missed bug cost the same, witnesses win when less than about half of the programs are wrong.

## How strong it is

- **The "no part 2" depends on Gemma.** Without Gemma, all pairs are bad (-21 points for one model, -18 for two), and the best pair of two models is a little better. Then the rule would say "go".
  Without any one of the other three testers, the answer stays the same.
- **Question 2** stays between +5.1 and +7.2 points without any one tester.
- **The witness result** stays between +26 and +40 points without any one of the four new authors. For Gemma and Qwen as authors, the lead is small and not clear.
- **The check with witnesses** has new authors, and I wrote its predictions before the run. But the tasks and the test files are the same as in part 1.

## The weak points

- The tasks are hard ones: in each of them, at least one of four models wrote a wrong program that passes the visible tests. The shares are not the shares of normal work.
- The stored programs come from temperature 0. With a higher temperature, the programs of one author would differ more, and the author could be a better witness.
- The witnesses passed the visible tests too. If a project has no visible tests, the witnesses are weaker.
- Three witnesses are three more programs to pay for. The study did not measure this price, because the programs were stored.
- The idea is not new. CodeT (2022) lets tests and programs of one model vote for each other. New here is the comparison of witnesses from the same model and from other models, at the same number of programs.
- The first version of `pairs` counted a task with no right program as "no false alarm". This made all balances of the pairs too high. The correction does not change the answer of the rule.
