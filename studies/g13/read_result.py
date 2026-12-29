"""The tables and the tests of README.md for the readings and the settled cases of read.py. All of it comes from the files in the folder, with no container and no call."""
import importlib
import itertools
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
read = importlib.import_module('read')
ROUNDS, SPLITS = 4000, 200
TRIPLES = list(itertools.combinations(range(read.SAMPLES), 3))
TWO = list(itertools.permutations(range(read.SAMPLES), 2))


class Text:
    """The readings of one text and the answers to its cases. A reading is the number of its class: 0 is right, and None is not clear."""

    def __init__(self, readings, cases, answers):
        self.readings, self.cases, self.answers = readings, cases, answers  # {model: [class]}, [[case, results]], {model: [number or None]}

    def vote(self, team):
        """(the chance that the result is right, the chance that it is wrong with no sign of it) for the most frequent class of some readings."""
        clear = Counter(one for one in team if one is not None)
        if not clear:
            return 0.0, 0.0
        best = [one for one, times in clear.items() if times == max(clear.values())]
        return (0 in best) / len(best), float(len(set(team)) == 1 and 0 not in best)

    def settle(self, one, two, judge):
        """The same for two readings. If they differ, the judge works out one case where the two have different results, and the reading with that result wins."""
        if one == two:
            return float(one == 0), float(one not in (0, None))
        if None in (one, two):
            return float(0 in (one, two)), 0.0
        place = next((place for place, (_, results) in enumerate(self.cases) if results[one] != results[two]), None)
        said = self.answers[judge][place] if place is not None else None
        fits = [reading for reading in (one, two) if place is not None and self.cases[place][1][reading] == said] or [one, two]
        return (0 in fits) / len(fits), 0.0

    def ways(self):
        """Each way to spend about three calls on this text: {(way, models): (right, wrong with no sign, the share that needs the judge)}. The last model of `settle` is the judge."""
        found, own = {}, self.readings
        for name, readings in own.items():
            found['one reading', (name,)] = [(float(one == 0), float(one not in (0, None)), 0.0) for one in readings]
            found['vote, one model', (name,) * 3] = [(*self.vote([readings[at] for at in three]), 0.0) for three in TRIPLES]
            found['settle, one model', (name,) * 3] = [(*self.settle(readings[a], readings[b], name), readings[a] != readings[b]) for a, b in TWO]
        for team in itertools.combinations(own, 3):
            found['vote, three models', team] = [(*self.vote(three), 0.0) for three in itertools.product(*(own[name] for name in team))]
            for judge in team:
                a, b = (name for name in team if name != judge)
                found['settle, three models', (a, b, judge)] = [(*self.settle(one, two, judge), one != two) for one in own[a] for two in own[b]]
        return {key: tuple(statistics.fmean(row[place] for row in rows) for place in range(3)) for key, rows in found.items()}

    def repeat(self):
        """Of two wrong readings, how much more often they are the same reading if one model wrote both. Only pairs of models with two wrong readings each count."""
        wrong = {name: [one for one in readings if one] for name, readings in self.readings.items()}
        own = {name: statistics.fmean(a == b for a, b in itertools.combinations(rows, 2)) for name, rows in wrong.items() if len(rows) > 1}
        gaps = [(own[a] + own[b]) / 2 - statistics.fmean(one == two for one in wrong[a] for two in wrong[b]) for a, b in itertools.combinations(own, 2)]
        return statistics.fmean(gaps) if gaps else None


# The three questions of README.md: their words, and the ways to compare. Each pair has the same way on both sides, except for the one thing that the question asks.
QUESTIONS = {'repeat': 'Two wrong readings are the same reading more often if one model wrote both',
             'mix': 'The best three calls to different models give more right rules than the best three calls to one model',
             'settle': 'The best two readings with one settled case give more right rules than the best vote of three readings'}
SIDES = {'mix': (('vote, three models', 'vote, one model'), ('settle, three models', 'settle, one model')),
         'settle': (('settle, one model', 'vote, one model'), ('settle, three models', 'vote, three models'))}


def halves(right, keys, way, weights, masks):
    """The best models of a way on one half of the texts, and its share of right rules on the other half: ([place of the choice for each mask], [share])."""
    own = np.array([place for place, key in enumerate(keys) if key[0] == way])
    choice = own[((masks * weights) @ right[:, own]).argmax(1)]
    rest = ~masks * weights
    return choice, (rest * right[:, choice].T).sum(1) / np.maximum(rest.sum(1), 1)


def tests(texts, rounds=ROUNDS, seed=13):
    """For each question: the size, a 95% interval over the texts, the p value with one side, and if it holds with Holm for the three questions.
    Each draw of the texts makes its choices again. Without this, the interval is too narrow, and a question says yes too often."""
    rng, count, answers = np.random.default_rng(seed), len(texts), {}
    rows = [text.ways() for text in texts]
    keys, repeat = list(rows[0]), [text.repeat() for text in texts]
    right = np.array([[row[key][0] for key in keys] for row in rows])
    masks = rng.random((SPLITS, count)).argsort(1) < count // 2
    used, values = np.array([value is not None for value in repeat]), np.array([value or 0.0 for value in repeat])

    def gap(name, weights, some):
        if name == 'repeat':
            return (values * used * weights).sum() / max((used * weights).sum(), 1)
        return statistics.fmean((halves(right, keys, more, weights, some)[1] - halves(right, keys, less, weights, some)[1]).mean() for more, less in SIDES[name])
    draws = [(np.bincount(rng.integers(0, count, count), minlength=count), masks[rng.integers(0, SPLITS, 20)]) for _ in range(rounds)]
    for name in QUESTIONS:
        spread = sorted(gap(name, *draw) for draw in draws)
        answers[name] = [float(gap(name, np.ones(count), masks)), *map(float, (spread[int(0.025 * rounds)], spread[int(0.975 * rounds) - 1])), (1 + sum(value <= 0 for value in spread)) / (rounds + 1)]
    holds = True
    for place, name in enumerate(sorted(answers, key=lambda name: answers[name][3])):
        holds &= answers[name][3] <= 0.05 / (len(answers) - place)
        answers[name].append(bool(holds))
    return answers


def best(texts, usd, seed=13):
    """For each way, its best models on texts that did not choose them: {way: (right, wrong with no sign, USD for 1,000 texts, the most frequent choice, and the mean of all teams for the first two)}."""
    rows, table = [text.ways() for text in texts], {}
    keys, count = list(rows[0]), len(texts)
    masks = np.random.default_rng(seed).random((SPLITS, count)).argsort(1) < count // 2
    right, silent, judged = (np.array([[row[key][at] for key in keys] for row in rows]) for at in range(3))
    for way in dict.fromkeys(key[0] for key in keys):
        teams = [place for place, key in enumerate(keys) if key[0] == way]
        mean = float(right[:, teams].mean()), float(silent[:, teams].mean())
        choice, share = halves(right, keys, way, np.ones(count), masks)
        quiet, calls = ((~masks * what[:, choice].T).sum(1) / (~masks).sum(1) for what in (silent, judged))
        teams = [keys[at][1] for at in choice]
        price = [sum(usd[name] for name in team[:2]) + often * usd[team[2], 'case'] if way.startswith('settle') else sum(usd[name] for name in team) for team, often in zip(teams, calls, strict=True)]
        table[way] = (float(share.mean()), float(quiet.mean()), 1000 * statistics.fmean(price), Counter(teams).most_common(1)[0][0], *mean)
    return table


def load(folder):
    """The texts with all their readings, the mean price of each kind of call, and the number of missing calls."""
    study, found = json.loads((folder / 'chosen.json').read_text()), json.loads((folder / 'main/classes.json').read_text())
    usd, answers, missing = {}, {}, [0, 0]
    for endpoint in study['models']:
        name, rows, cases = read.ENDPOINTS[endpoint], read.atlas.rows(folder / 'main', endpoint), read.atlas.rows(folder / 'cases', endpoint)
        answers[name] = {row['id']: read.answer(row['text']) for row in cases}
        usd |= {name: statistics.fmean(row['cost'] for row in rows), (name, 'case'): statistics.fmean(row['cost'] for row in cases) if cases else 0.0}
        missing = [missing[0] + len(read.cells(study)) - len(rows), missing[1] + len(read.disputes(folder)) - len(cases)]
    texts = {rule: Text({name: [own.get(f"{rule}-{study['style']}-{number}") for number in range(read.SAMPLES)] for name, own in row['class'].items()}, row['cases'],
                        {name: [answers[name].get(read.key(rule, case)) for case, _ in row['cases']] for name in answers}) for rule, row in found.items()}
    return texts, usd, missing


def result(folder):
    texts, usd, missing = load(folder)
    rows, levels = list(texts.values()), sorted({read.RULES[rule]['level'] for rule in texts})
    print(f"{missing[0]} readings and {missing[1]} cases missing{'. INCOMPLETE: do not use the answers' if any(missing) else ''}")
    print(f"{len(texts)} texts, {sum(len(text.cases) for text in rows)} cases\n\n{'right readings':22}" + ''.join(f'{f"level {level}":>10}' for level in levels) + f"{'all':>8}{'cases right':>14}{'no number':>12}")
    for name in rows[0].readings:
        rates = [[one == 0 for rule, text in texts.items() if level in (None, read.RULES[rule]['level']) for one in text.readings[name]] for level in (*levels, None)]
        judged = [text.answers[name][place] == results[0] for text in rows for place, (_, results) in enumerate(text.cases)] or [False]
        silent = [said is None for text in rows for said in text.answers[name]] or [True]
        print(f'{name:22}' + ''.join(f'{statistics.fmean(rate):{width}.0%}' for rate, width in zip(rates, [10] * len(levels) + [8], strict=True)) + f'{statistics.fmean(judged):14.0%}{statistics.fmean(silent):12.0%}')
    print(f'\nThe questions of README.md. {sum(text.repeat() is not None for text in rows)} texts count for the first one:')
    for name, (size, low, high, p, holds) in tests(rows).items():
        print(f"  {'YES' if holds else 'no '}  {QUESTIONS[name]}: {100 * size:+.1f} points, 95% interval {100 * low:+.1f} to {100 * high:+.1f}, p = {p:.4f}")
    print(f"\nThe best models for each way, on texts that did not choose them\n{'':24}{'right':>8}{'wrong, no sign':>16}{'USD for 1,000 texts':>21}{'mean of all teams: right':>26}{'wrong, no sign':>16}")
    for way, (right, silent, price, team, *mean) in sorted(best(rows, usd).items(), key=lambda item: item[1][0]):
        print(f"{way:24}{right:8.1%}{silent:16.1%}{price:21.2f}{mean[0]:26.1%}{mean[1]:16.1%}   {', '.join(dict.fromkeys(team))}")
