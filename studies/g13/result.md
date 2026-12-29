# The result: two models that agree are a good check, but a team is not a better reader

3,720 calls, no call missing. The rules of step 1 picked Gemma 4 31B, GPT-6 Luna, DeepSeek V4.1 Flash and Hy 4.1 Flash, the instruction "steps", and levels 3 to 6 with 40 texts each.
`data/result.txt` has the full output, and `data/replies.jsonl.xz` has each reply.

A second AI agent computed all numbers again with its own code. They agree.
A third one read 25 wrong functions against their texts. All 25 have a real mistake, and no text was unfair.

## What it shows

**A cheap model reads hard rules well, but not well enough to trust it alone.** The texts have 500 to 940 words. With no reasoning, Gemma is right in 83% of its readings. In 13% it is wrong, and the function runs with no sign of it.

| Right readings | Level 3 | Level 4 | Level 5 | Level 6 | All |
|---|---|---|---|---|---|
| Gemma 4 31B | 81% | 89% | 78% | 84% | 83% |
| GPT-6 Luna | 83% | 71% | 68% | 57% | 70% |
| DeepSeek V4.1 Flash | 70% | 57% | 61% | 55% | 61% |
| Hy 4.1 Flash | 57% | 48% | 38% | 33% | 44% |

**A second model does not give more right functions. It gives a warning.** Ask for two functions, and let Z3 prove if they are equal. If they are, how often are both wrong?

| Two functions from | Equal | Wrong if equal | Texts with such a mistake |
|---|---|---|---|
| Nobody: one function of Gemma | - | 13.3% | |
| Gemma and Gemma | 81% | 6.9% (3.3 to 11.1) | 15 |
| Gemma and GPT-6 Luna | 59% | 1.3% (0.1 to 3.0) | 4 |
| Gemma and DeepSeek | 52% | 1.3% (0.4 to 2.6) | 6 |

- In all six pairs of different models, equal functions are wrong less often than in both pairs of one model.
- The price is more alarms. Gemma and Luna differ in 41% of the pairs, and somebody must look at these. Two functions of Gemma differ in 19%.
- **It is not only that a mixed pair is stricter.** If Luna repeated a mistake of Gemma as often as Gemma itself does, 5.3% of the equal pairs would be wrong, and not 1.3%.
- The 1.3% comes from four texts, so the real number can be two or three times as large.

**The models are bad at the small question.** I expected that it is easier to work out one case than to write the full function. For these models it is the other way around.
For the same cases, this is how often each way gives the right amount:

| | The function | Worked out in words |
|---|---|---|
| Gemma 4 31B | 87% | 64% |
| GPT-6 Luna | 78% | 19% |
| DeepSeek V4.1 Flash | 73% | 62% |
| Hy 4.1 Flash | 60% | 37% |

These are cases where some functions differ, so they are hard for the functions too. The models had no reasoning, and they had to use one short sentence for each section.
With more room to think, the words can become better. The study did not test this.

**Most mistakes turn a fact around.** In 14 of the 25 wrong functions, the main mistake is a condition with the opposite meaning. Most of them come from "does not apply if A, unless B".
In one reply, the text says "unless the library was open", and the comment of the model says "unless closed". The next kind is an amendment that adds a condition: the model replaced the old one.

## The questions

| Question | Prediction | Result | Holds |
|---|---|---|---|
| 1. Two wrong readings are the same reading more often if one model wrote both | yes, 10 to 30 points | +23.4 points, +16.9 to +30.3, p = 0.0002 | yes |
| 2. The best three calls to different models beat the best three calls to one model | no | -3.3 points, -8.6 to +2.6, p = 0.88 | not shown, as predicted |
| 3. Two readings with one settled case beat the best vote of three | yes, 4 points | +0.9 points, -1.6 to +4.1, p = 0.22 | **not shown** |

**Question 2 does not say that a mix is worse.** The interval has both signs. The best vote of three models is right in 83.4% of the texts, and one reading of Gemma in 82.8%.

**Question 3 depends on the judge.** Two functions of Gemma with one settled case are as good as three functions of Gemma (87.6% and 87.1%), and they cost 30% less.
But a weak judge makes it worse. Over all teams of three models, settling is right in 71.7% of the texts, and a vote in 77.7%.

## What I would do with it

1. Let the best cheap model write the function. Do not ask a model for the amount of a single case if it has no reasoning.
2. Let a second model from another maker write it too, and let Z3 compare them.
3. If they are equal, use the function. If they differ, Z3 gives a case. Show this case to a person or to a stronger model, and not to the same small models.

Step 3 with a stronger model is an idea. This study did not test it.

## The weak points

- The numbers in "What it shows" come from a second look after the run, with no prediction before it. Only the three questions are tests.
- The texts come from templates. They have one meaning each, and real rules are often less clear.
- 18 of the 480 functions of Gemma were not clear for the solver. 13 of them are right, 2 are wrong, and 3 are cut. With them, Gemma is right in 86%, and the three answers do not change.
  Gemma and Luna are then equal in 61% of the pairs, with 1.2% wrong.
- Question 1 counts only texts with two wrong readings of two models. There are 67. Gemma has few wrong readings, so pairs with Gemma have only 6 to 14 texts.
- One text looks like it has a typing mistake: a category needs a car that is not electric, and an amendment also needs an electric car. The words are clear, but a careful reader could stop there.
- Four models, one provider for each, no reasoning. Another model or provider can give other numbers.
