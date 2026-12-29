# The result: good inputs make a second opinion better, but the team does not beat chance for sure

No call to a model. The programs, their grades and the test files existed before. `team.py` prints the numbers here from the files in `data/`.

A second AI agent computed the numbers of points 1 to 5 again with its own code. They agree. It also found the simple rule of point 3, which I had missed.

## What it shows

**1. Two programs that do the same are not a proof. It depends on the inputs.** Take two programs of different models. Both pass the visible tests. How often do they do the same on all inputs?

| The inputs | Both wrong | One wrong, one right | Both right |
|---|---|---|---|
| The calls of the visible tests, with changed copies (300) | 74% | 53% | 90% |
| Six test files that the models wrote (72) | 43% | 37% | 89% |
| All 16 test files that the models wrote (140) | 36% | 29% | 84% |
| The hidden tests, with changed copies (300). Nobody has them in real work | 41% | 14% | 78%, or 88% without one task |

A low number is good in the first two columns, and a high number is good in the last one. For two programs of one model that are both wrong, the numbers are 88%, 75%, 71% and 74%.

**2. The models find much better inputs than my changed copies.** In the study [Who should test the code?](../g12/README.md), many expected results of these files were wrong.
So a cheap model often does not know the right result, but it knows where to look. The hidden tests are still better: they separate a wrong program from a right one more often.

**3. But for a team of three, the comparison adds nothing that I can show.** A much simpler rule is as good: three cheap models write the program, and if all three pass the visible tests, take the program of Gemma. If not, GPT-5.6 Sol writes it.
This rule needs no test files and compares nothing. It only uses that a task is probably easy if three models pass its visible tests.

| For 1,000 of the 85 new tasks | Right | Cost |
|---|---|---|
| Gemma 4 31B alone | 53.9% | 0.53 USD |
| Gemma, and Sol if a visible test fails | 67.1% | 5.63 USD |
| Gemma, and Sol for more tasks at random | about 75.5% | about 15.40 USD |
| Three cheap models with six test files, and Sol if no two do the same | 79.9% | 15.24 USD |
| **Three cheap models, and Sol if one of them fails a visible test** | **80.5%** | **15.63 USD** |
| GPT-5.6 Sol alone | 88.9% | 30.97 USD |

The three models are Gemma 4 31B, GPT-OSS 120B and DeepSeek V4 Flash. For the same money, the team with the comparison is 0.3 points below the simple rule (-3.0 to +2.5).
Both are better than chance, by 4.5 points (1.0 to 7.8) and 4.9 points (1.6 to 8.2). Nobody planned these two tests. They are the best of many looks, so I tested the simple rule again on tasks that did not choose it.

**On the 116 other new tasks, the simple rule is not better than chance for sure.** The lead is 2.2 points (-0.2 to +4.7), less than half of the first number. I had fixed the prediction (4 points) before.
There, the rule is right in 84.7% for 14.50 USD, and Sol alone in 90.0% for 30.97 USD. So a team of cheap models can save half of the money, but it loses 5 to 9 points, and most of this saving is also possible with a die.

**4. For a pair, the comparison does help.** Over the 12 pairs of two cheap models, six test files add 3.4 points to the rule "both pass the visible tests" (2.0 to 4.8). My first inputs add nothing (+0.0, -1.7 to +1.7).
This is on the 54 tasks with test files, and the price of the files is not in it. It is also a look after the answers.

**5. More test files are not better.** With all 16 files, the team is right in 80.9%, but the files cost 6.55 USD, and this removes the full gain. The four files of Qwen make two thirds of this price.

## The questions

| Question | Prediction | Result | Holds |
|---|---|---|---|
| 1. A second opinion is better than chance, with my first inputs | yes, 5 points | +1.1 points, -1.0 to +3.1 | **not shown** |
| 2. Another model is better than a second try of the same model | yes, 2 points | +0.2 points, -1.4 to +1.7 | **not shown** |
| 3. Gemma and DeepSeek lose less than 5 points and save more than 30% of the expensive work | a loss of 3 points, 45% saved | a loss of 7.7 points (3.5 to 12.8), 41% saved (33 to 50) | **no** |
| 4. The inputs of the models are better than my first inputs (the price of the files does not count) | yes, 3 points | +2.1 points, +0.6 to +3.7 | yes |
| 5. With them, another model is better than a second try of the same model | yes, 2 points, not sure | +1.3 points, -0.8 to +3.2 | **not shown** |
| 6. The simple rule is better than chance for the same money, on the 116 other new tasks | yes, 4 points | +2.2 points, -0.2 to +4.7 | **not shown** |

Questions 1 to 3 use the 85 new tasks. Questions 4 and 5 use the 54 of them that have test files. Question 6 uses the 116 new tasks that the others leave out. All intervals are 95% intervals from 4,000 draws of the tasks.

**Question 4 is about the inputs, and not about money.** With the price of all 16 files, this way is worse than my first inputs.

**Question 5 is open.** Another model finds more mistakes, but it also gives more false alarms. With all 16 files the two nearly cancel. With six files, another model is 2.6 points better (1.0 to 4.0), but I looked at this only after the answer.

## Limits

- Questions 4 and 5 came after three failed predictions on the same tasks. The programs were the same, only the inputs were new. A test on new tasks would be stronger.
- In each of the 54 tasks, a cheap model wrote a wrong program that passes the visible tests. For the other 31 tasks, the money table uses my first inputs. Five of these have such a program too.
- The costs are the means over all 386 tasks of CodeAssay, with a second call after a failed visible test. The study does not use the programs of these second calls. With them, Gemma alone is right in 58.1%.
- The limit "the same on all inputs" is strict, and one strange input is enough for a false alarm. In one task, a changed copy with the byte 0xE9 in a header makes all right programs of different models differ. This one task moves the last column of the hidden tests from 88% to 78%.
- One task makes a password hash with a random salt. There, no two programs can do the same, so the expensive model always works.
- The program that records the inputs is the most frequent one of all 26 models. With a program of a cheap model in its place, the numbers are nearly the same.
- The four testers are the same models as the four writers.
