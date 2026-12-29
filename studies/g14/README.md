# When is a second opinion worth it?

You want a program. A cheap model writes it for a part of a cent, and it is often wrong. An expensive model is right more often, and it costs about 60 times more.
So you want to pay the expensive model only when it is needed. How do you know when that is?

## The idea

1. Two or more cheap models write the program. They do not see each other.
2. All programs run on the same inputs. Nobody needs the right results for this. We only look if two programs do the same.
3. If they do the same, take the program. If not, the expensive model writes it.

The visible tests come first: a program that fails one of them drops out. So the question is only about programs that look right.

Two things can go wrong. Two programs can have the same mistake, and then a wrong program is accepted. Or two programs differ, although the first one is right, and then the expensive model works for nothing.

## Why this is not answered yet

[A public study](https://github.com/hruthik25/test-verified-cascades) from December 2026 has nearly the same design. A model of another maker found many more mistakes than a second try of the same model.
But the full system did not become better, because most of the programs that it sent to the expensive model were right.

That study used old and easy tasks. There, almost each program that passes the visible tests is right, so a second opinion has little to find.
This study uses new and harder tasks. For them, 23% of the programs of Gemma 4 31B pass all visible tests and are wrong. If a checker finds all of these, the share of right programs goes from 74% to 91%.
(These three numbers are for all 201 new tasks. For the 85 tasks of this study they are 30%, 67% and 90%.)

## The material

The tasks and the programs come from [CodeAssay](https://github.com/Code-Assay/CodeAssay) (MIT license, copyright 2025 Shahbaz Siddeeq, see `studies/g12/data/LICENSE-CodeAssay.txt`). A task is a text such as "parse the Accept header of HTTP", with visible and hidden tests.
The repository has stored programs of 26 models, five of each model for each task, and their grades. So this study makes no call to a model.

- **The older tasks** (114 before number 200) are easy. They choose the limit for "the same" (below), and nothing else.
- **The new tasks** (85 from number 200 on) give the result.

Only tasks with plain functions count, and only if the work of the function is its result. Two objects of a class are hard to compare, and so are files and databases. A program is right if it passes the hidden tests and the stronger tests that CodeAssay added later.

`behave.py` makes the inputs. It runs the visible tests, keeps each call to the program, and makes changed copies of these calls: another number, a missing character, a list in another order. A task has up to 300 inputs.
An input can be outside the rules of the task, and then two right programs can differ. This is a real cost of the method, and it stays in the numbers. All programs run in a container with no network.

## The teams

The cheap models are the four from the study [Who should test the code?](../g12/README.md): Gemma 4 31B, GPT-OSS 120B, DeepSeek V4 Flash and Qwen 3.6 35B. The expensive model is GPT-5.6 Sol, the best of the 26 models on these tasks.

A team has two to four programs, from one model or from several. If two or more programs do the same, the largest group wins. In any other case the expensive model writes the program.

**Points above chance.** A team can look good only because it asks the expensive model often. So each team is compared with chance: the same number of programs goes to the expensive model, but a die picks them.
This also makes a fair comparison between a second program of the same model and a program of another model, because they ask the expensive model with a different frequency.

## The settings from the older tasks

When do two programs do the same? On the older tasks, over the pairs of all 25 other models, the strictest limit is the best one:

| Two programs are the same if they agree on | Pairs of two models | Pairs of one model |
|---|---|---|
| any number of inputs (the second program only has to pass the visible tests) | +0.7 points above chance | +0.2 |
| 90% of the inputs | +1.3 | +0.3 |
| 99% of the inputs | +2.2 | +0.6 |
| all inputs | +2.5 | +0.8 |

So two programs are the same only if they agree on each input.

The older tasks cannot choose the team, because 98% of the programs of Gemma that pass the visible tests are right. For question 3, I choose the best cheap model as the writer (Gemma 4 31B), and a cheaper model of another maker as the second one (DeepSeek V4 Flash).

## The questions and my predictions

I wrote this part before any program of the new tasks ran on the inputs. I had seen the stored grades: how often each model is right, and the 74% and 91% above.

1. **Is a second opinion better than chance?** The mean over the 12 pairs of two different cheap models. I expect yes, by about 5 points.
2. **Is another model better than a second try of the same model?** The mean over the 12 pairs, minus the mean over the 4 pairs of one model. I expect yes, by about 2 points.
3. **Is the team good enough?** The team is Gemma 4 31B and DeepSeek V4 Flash. I expect that it loses about 3 points against the expensive model alone, and that it saves about 45% of its work.
   The answer is yes if two things are sure: it loses less than 5 points, and it saves more than 30%.

The intervals come from 4,000 draws of the tasks. The limit is 5% for the three questions together: questions 1 and 2 must hold at one third of it (Bonferroni), and question 3 uses the 95% intervals.

## The second round: better inputs

All three answers were no ([result](result.md)). The reason is in the inputs. Two wrong programs of different models did the same on all inputs in 74% of the cases.
With inputs from the hidden tests, this is only 41%, and a second opinion is 4.1 points better than chance and not 1.1. But in real work nobody has the hidden tests.

So who can find good inputs? The models. For the study [Who should test the code?](../g12/README.md), the four cheap models read each task and wrote test files: 16 for each task.
Many of their expected results are wrong. This does not matter here, because only the inputs count.

These files exist for 54 of the 85 new tasks. In each of them, one of the four cheap models wrote a wrong program that passes the visible tests.
So the numbers of this round are only for such tasks, and they are higher than for all tasks. The comparison is fair, because both kinds of inputs have the same tasks and the same programs.

**One setting is open:** with or without changed copies of the calls. The 14 older tasks that have test files choose it: the way with more points above chance for the pairs of two models.
The result is +3.0 points without copies and +2.5 with copies. So this round has no changed copies, and a task has about 130 inputs.

I wrote this part before any program ran on the new inputs.

4. **Are the inputs from the models better than my first inputs?** The mean points above chance over the 12 pairs of two different cheap models, with the new inputs minus with the first inputs. I expect yes, by about 3 points.
5. **With these inputs, is another model better than a second try of the same model?** The same difference as in question 2. I expect about 2 points, and I am not sure that it is enough for a yes.

Each of the two must hold at one half of the 5% limit. They come after three failed predictions on the same tasks, so a yes is weaker than a yes on new tasks.

## The third round: is the simple rule real?

After the two rounds, a review found a rule with no comparison that is as good as the team: take the program of Gemma if all three cheap models pass the visible tests, or else ask the expensive model.
On the 85 tasks it is 4.9 points better than chance for the same money. But it was chosen on these tasks.

The rule needs no inputs, so it also works for the new tasks that this study left out: classes, files, output and so on. I wrote this part before I looked at the rule on these tasks. I had seen the grades of single models on all new tasks.

6. **Is the simple rule better than chance for the same money, on these other tasks?** The three models, the order and the costs stay the same. I expect yes, by about 4 points. The 95% interval must be above zero.

## Run it

```
python studies/g14/pool.py CODEASSAY ARCHIVE old OUT    # run the stored programs of the older tasks. It uses the container of studies/g12
python studies/g14/team.py settings OUT                 # the tables that choose the settings
python studies/g14/pool.py CODEASSAY ARCHIVE new OUT    # the same for the new tasks
python studies/g14/team.py result OUT                   # the tables and the three answers
python studies/g14/pool.py CODEASSAY ARCHIVE new OUT2 models    # the second round: the inputs from the test files of the models ("both" has changed copies too)
python studies/g14/team.py inputs OUT OUT2              # the two answers
python studies/g14/pool.py CODEASSAY ARCHIVE new OUT3 grades    # the third round: only the grades, for the tasks that the others leave out
python studies/g14/team.py rest OUT3                    # its answer
python studies/g14/team.py money OUT OUT2 ...           # a look after the answers: the teams against chance for the same money
```

`data/` has the files that `pool.py` wrote. `old` and `new` are the first inputs, and the second part of a name is the last word of the command. So `team.py` runs without the container.

## Limits

- The stored programs of one cheap model come from five runs with temperature 0. They differ, but a higher temperature could make them differ more, and then a second try of the same model is a better check.
- The models are from 2025 and 2026, and the newest cheap models are better. The result is about the method and not about one model.
- The expensive model gets only the task. This study does not test if it is better when it also sees the programs and an input where they differ.
- The tasks are small: one file, only the standard library.
