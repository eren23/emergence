# Who reads the rules right?

The result is in [result.md](result.md). The rest of this page is from before the run.

Many programs follow rules that somebody wrote in English: a price list, a refund policy, a permit rule. A model can turn such a text into a function.
But how do you know that the function has the meaning of the text? The function runs, it looks right, and one missed exception stays hidden until a customer finds it.

## The idea

Ask for two or more readings of the same text. Then a solver compares them. Z3 is a program that proves facts about formulas. It does not guess and it does not use a model.
For two readings, Z3 gives one of two answers:

- **They are equal for each possible case.** This is a proof and not a sample of cases.
- **They differ, and here is a case.** For example: a member of 26 years pays 6 euros in one reading and 4 euros in the other one.

The second answer turns an unclear question ("is this function right?") into a small one ("what does this one visitor pay?"). A model or a person can settle that.

So the models read and the solver compares. The study measures if this finds mistakes that one model does not see, and if different models help.

## The material

`data/rules.jsonl` has 276 rule texts for four settings: a museum, a library, a parking zone and a delivery service. There are six levels with 46 texts each.
A text has numbered sections, like a real price list:

- categories, where a later category can use an earlier one
- an amount for each category, and the order for a case in more than one category
- reductions and extra charges with exceptions, and sometimes "only the first one that applies"
- limits, and rules that come before all others
- amendments that change a number, delete an item, or make a category smaller

A text of level 1 has about 270 words, a text of level 4 has about 700, and a text of level 6 has about 940.

`rules.py` makes a text and its exact meaning in the same step, so the right answer is known. Z3 checked each text: at most one tenth of its conditions can never change a result.
Without this limit, long texts would have many parts that do not matter, and a reader could miss them with no harm.

Two AI agents read 20 texts without the meaning and wrote the functions by hand: 14 of levels 2 to 4 from an earlier draw of the generator, and 6 of levels 5 and 6.
All 20 were equal to the intended meaning, and no wording made the agents guess.

## The steps

1. **Choose.** Eight models of eight makers read the first 36 texts, 6 of each level, with two instructions: "only code" (direct) and "first go through the sections" (steps).
   Fixed rules then choose four models, one instruction, four levels and the number of texts. The other texts are only for the study.
2. **Read.** Each of the four models turns each text of the study into a function, 3 times.
3. **Compare.** Z3 puts the readings of a text into classes of equal readings. It picks up to 4 cases that tell the classes apart.
4. **Settle.** Each model works out each of these cases one time. It sees the text and the case. It does not see a function, and it does not know that there is a difference.

The rules of step 1 are:

- **Models.** For each instruction, a model fits if at least 95% of its replies came, at least 85% are a clear rule, at most 5% are cut, at most 5% have reasoning tokens, and the provider and the price are the agreed ones.
  The four models with the most right readings go on.
- **Instruction.** The one where these four models have more right readings.
- **Levels.** Four levels in a row: 1 to 4, 2 to 5, or 3 to 6. They are too easy if the four models are right in more than 80% of the readings, or if one model is right in all of them.
  Of the others, the study takes the ones where the four models are nearest to 60% right.
- **Texts.** 40 texts of each level, or fewer if the limit in USD is too low for that.
- **Stop.** The study stops here if fewer than four models fit, if all levels are too easy, if the four models are right in less than 25% of the readings, or if the limit is too low for 25 texts of each level.

Above 80% there are too few wrong readings to answer the questions. And with one perfect model, question 2 has its answer before the study starts.

From these replies the study computes each team without a new call. A team has three calls:

| Way | The three calls |
|---|---|
| vote, one model | Three readings of one model. The most frequent class wins. |
| vote, three models | One reading from each of three models. The most frequent class wins. |
| settle, one model | Two readings of one model. If they differ, the same model works out one case, and the reading with that result wins. |
| settle, three models | Two readings of two models. If they differ, a third model works out the case. |

If the worked out result fits neither reading, each one wins with a chance of one half. If one reading is not a clear rule, the other one wins with no case.

One reading alone is the baseline. A result also counts how often a way is **wrong with no sign**: all its readings agree, and they are wrong. That is the mistake that nobody looks for.

## The questions and my predictions

I wrote this part before the first paid call of this version.

1. **Own mistakes.** Take two wrong readings of one text. Are they the same reading more often if one model wrote both? I expect yes, by 10 to 30 points.
   If so, a second reading by the same model hides a mistake that another model shows.
2. **Different models.** Do the best three calls to different models give more right rules than the best three calls to one model? I expect no.
   A strong model with three calls is hard to beat, because a weaker partner also brings its own mistakes.
3. **Settle or vote.** Do two readings with one settled case give more right rules than the best vote of three readings? I expect yes, by about 4 points.
   It is easier to work out one case than to write the full function.

Questions 2 and 3 compare like with like. Question 2 compares vote with vote and settle with settle, and takes the mean. Question 3 compares inside one model and inside three models.
One half of the texts chooses the best models for each side. The other half measures them, with 200 random halves.
The interval comes from 4,000 draws of the texts, and each draw makes its choices again. The limit is 5% for the three questions together (Holm).

I tested this with 100 made-up studies for each row, where I know the truth. All rows have 160 texts, except one:

| The models of the made-up study | Question 1 says yes | Question 2 | Question 3 |
|---|---|---|---|
| No own mistakes, 70% right | 0% | 0% (-4.2 points) | 45% (+2.7 points) |
| No own mistakes, a judge that is often wrong, 54% right | 2% | 0% (-6.0) | 3% (+0.9) |
| Own mistakes, 78% right | 99% | 3% (+0.3) | 57% (+2.3) |
| Own mistakes, 60% right | 100% | 2% (-2.6) | 90% (+4.7) |
| The same with 100 texts | 100% | 0% (-2.6) | 80% (+4.8) |
| Own mistakes, equally strong models, 60% right | 100% | 17% (+2.4) | 100% (+6.5) |
| Many own mistakes, equally strong models, 64% right | 100% | 83% (+5.6) | 97% (+4.5) |

So a "no" to question 2 or 3 does not prove that there is no effect. The size and the interval count.

The table of the result also gives the mean of all teams for each way. **Do not read this mean as an effect of different ideas.**
Two models of different strength have at least one right reading more often than the mean of the two alone, also if they have no ideas of their own.
A review found this before the first call: a fourth question about this mean said yes in up to 100% of made-up studies with no own mistakes. I removed the question.
The same review gave the limit of 80%, separate rules for each instruction, and three smaller corrections.

## The first version

The first version had shorter texts and four fixed models: Gemma 4 31B, GPT-OSS 120B, DeepSeek V4 Flash and Qwen 3.6 35B. It stopped after its first 24 texts and 576 replies, because of two of its own rules:

- Qwen 3.6 did not finish 14% of its replies. It wrote its thoughts into the comments of the code.
- Gemma read all 24 texts right, in 144 of 144 replies. The other three were right in 61% to 73%.

With one model at 100%, the question about different models has its answer before the study starts. So the new texts are longer, and the rules of step 1 look for four models and four levels with enough right and enough wrong readings.
The first version also counted some right functions as not clear, for example a function with `rows.count(True)`. The solver now reads these forms. No reply of the first version is a part of this study.

## Why not loops and proofs

The first design was another one: the models search for the invariant of a loop, and Z3 proves it. A plain program with no model did this for 31 of 32 easy loops and 21 of 32 hard ones.
So that task does not need a model, and I dropped it before any paid call.

## Run it

```
docker build -t emergence-g13:1 studies/g13          # Python with Z3
python studies/g13/rules.py studies/g13/data/rules.jsonl   # make the texts again. The result is the same file
python studies/g13/read.py plan                      # the calls and the price
python studies/g13/read.py choose FOLDER --stop 1.6  # eight models read 36 texts, and the rules choose. The same command resumes
python studies/g13/read.py ask FOLDER --stop 1.6     # the readings, and Z3 compares them in a container with no network
python studies/g13/read.py settle FOLDER --stop 1.6  # the cases
python studies/g13/read.py result FOLDER             # the tables and the three answers
python studies/g13/agree.py FOLDER                   # a second look, with no prediction before it
```

The function of a reply never runs. `logic.py` translates it into a formula, and only a few kinds of statements are allowed.

## Limits

- The texts come from templates, so they are more regular than a real price list. This gives a right answer that nobody can dispute, but a plain parser could read these texts too.
- The texts have one meaning. Real rules can be unclear, and then two readings can both be fair. This study does not measure that.
- All amounts are whole numbers. The rules have no dates and no lists.
- The models use the temperature of their provider, because two of the eight do not take another value. With another temperature, the readings of one model differ more or less.
- A right function in an unusual form can count as not clear, for example with a loop or with `/` and `int`. A model with more than 15% of such replies does not fit.
- The rule picks the four best models of a small round, so the study says nothing about weak models.
- The same replies give the results of all teams, so the rows of the table are not independent of each other.
