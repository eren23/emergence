# Who should test the code?

A program can pass each test that its author sees and still be wrong. So somebody must write more tests. Should the model that wrote the program do this, or another model?

This study uses real programming tasks and different models. No model judges a result: a test runs, and it passes or fails.

## Why it matters

If a model reads a task in a wrong way, its program is wrong. If the same model then writes the tests, they can have the same wrong idea, and the tests pass.
A team of different models may not share this blind spot. But another model can also write worse tests, and it costs money too. This study measures both.

## The material

The tasks and the programs come from [CodeAssay](https://github.com/Code-Assay/CodeAssay) (MIT license, copyright 2025 Shahbaz Siddeeq). `data/LICENSE-CodeAssay.txt` has the license. It covers the tasks, the tests and the stored programs in `data/`.
Each task has a text, visible tests, hidden tests and a reference program. The repository also has the stored programs of 26 models.

`data/bank.jsonl.xz` has 136 tasks. In each of them, at least one of our four models wrote a program that passes all visible tests and fails a hidden test.
`bank.py` made this file. It ran each stored program again: 2,610 of 2,624 had the stored grade, and the other 14 are not in the bank.
Also 87 programs are not in the bank because they pass the hidden tests and fail the stronger suite that CodeAssay added later.

## Part 1: the map

Four models from four makers write tests: Gemma 4 31B, GPT-OSS 120B, DeepSeek V4 Flash and Qwen 3.6 35B. The same four models wrote the programs.
A tester sees the text of the task and the visible tests. It does not see a program.

Each model writes 4 test files for each task: 2 for the instruction "find a mistake that these tests miss" (hunt) and 2 for "go through the text rule by rule" (audit).
The second instruction is a control. A second instruction for the same model can be as good as a second model, and it is simpler.

Each test file then runs against the reference and against up to 5 programs of each author. This gives:

- **A caught bug:** a test that the reference passes and the wrong program fails.
- **A wrong test:** a test that the reference fails.
- **A rejected right program:** a program that passes the hidden tests and fails one of the new tests.

### The questions and my predictions

I wrote this part before the first paid call.

1. **Blind spot.** Does a model miss its own bugs more than the bugs of another model in the same task? I expect yes, by about 5 points.
   The comparison stays inside a task because a hard task can make a model both write a wrong program and write weak tests. That is no shared idea.
2. **Second file.** The author has one test file, and it missed a bug. Does a second file from another model catch this bug more often than a second file from the author?
   Both second files get the instruction "audit". I expect yes, by about 5 points.
3. **Same wrong idea.** Do a wrong test and a wrong program agree more often if one model wrote both? I expect yes, by about 5 points. This question has the least data.

Over all four models, the strength of a tester and the difficulty of an author cancel. The interval comes from 4,000 draws of the tasks.
The limit is 5% for the three questions together (Holm). In simulations with no effect, questions 1 and 2 said yes in 1% and 2% of the studies.
The spread of a result was 1.4 and 1.8 points, so an effect of 5 points has a good chance to show.

A review changed this part before the first call. The first version of question 1 said yes in 20 of 20 made-up studies with no shared idea.

### What comes next

Part 2 builds real teams in the lab: one agent writes, one tests, one repairs. It runs in one of two cases:

- Question 2 says yes, and the best pair of two models is at least as good as the best pair of one model.
- The best pair of two models is better than the best pair of one model by 5 points or more.

The value of a pair is the share of the bugs that it catches minus the share of the right programs that it rejects, on tasks that did not choose the pair.
In any other case the result is "use one good model with two instructions", and the study ends.

## Witnesses

I added this part after the result of part 1 and before I ran the check on new programs.

Part 1 shows that wrong tests are the larger problem: one test file rejects 36% to 60% of the right programs. A second tester makes this worse.
So the idea turns around. Other models do not write more tests. They write the same program, and their programs are witnesses:
**a failed test counts only if most of three other programs for the task pass it.** Nobody needs the right answer for this.

The three witnesses are three more programs of the author, or one program from each of three other models. Both cost the same.
In the results of part 1, other models looked much better as witnesses. But I found that after the fact, so it needs a check on programs that I did not look at.

The bank has programs of four more models: DeepSeek V4 Pro, GPT-OSS 20B, Llama 4 Maverick and Mistral Small 3.2. The check uses them as authors, with the test files of part 1.
The value is the balance: the share of the wrong programs that a test file rejects, minus the share of the right programs that it rejects. My predictions:

1. The balance with witnesses of other models is better than with witnesses of the author, by about 10 points.
2. It is better than with no witness, by about 10 points, because it rejects far fewer right programs.

The limit is 5% for both together (Holm), with 4,000 draws of the tasks.

## Run it

```
docker build -t emergence-g12:1 studies/g12           # Python with pytest
python studies/g12/catch.py plan                      # the calls and the price
python studies/g12/catch.py ask FOLDER --stop 1.5     # the calls. The same command resumes
python studies/g12/catch.py grade FOLDER              # run the tests in a container with no network
python studies/g12/catch.py result FOLDER             # the tables and the three answers
python studies/g12/witness.py grade FOLDER            # the check with witnesses, then `result`. No call
```

## Limits

- The stored programs come from November 2026 and from other endpoints of the same models, at temperature 0. The testers use temperature 0.7.
- The bank has only tasks where a model made a mistake that the visible tests miss. So the rates here are not the rates of all programming work.
- The tasks are small: one file, and a reference with a median of about 50 lines.
- The hidden tests can have mistakes too. The reference passes them, and that is all we know.
- The tasks are public since 2026. A model can know some of them.
