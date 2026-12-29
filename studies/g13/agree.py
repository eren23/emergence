"""A second look at the replies of study G13, after the result. No prediction came before it, and it makes no call.

    python studies/g13/agree.py FOLDER

It answers two things. Is a model better if it writes the function, or if it works out one case in words? And if Z3 proves that two readings are equal, how often are they wrong?
"""
import importlib
import itertools
import statistics
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
read_result = importlib.import_module('read_result')


def ratio(rows, rounds=4000, seed=13):
    """The sum of the first column over the sum of the second one, with a 95% interval over the texts."""
    rows, rng = np.array(rows, float), np.random.default_rng(seed)
    draws = rows[rng.integers(0, len(rows), (rounds, len(rows)))].sum(1)
    low, high = np.quantile(draws[:, 0] / np.maximum(draws[:, 1], 1e-9), (0.025, 0.975))
    return rows[:, 0].sum() / rows[:, 1].sum(), low, high


def cases(texts, name):
    """For each text with cases: how many cases the functions of a model get right (the mean of its readings), how many its worked out answers get right, and the number of cases."""
    return [(sum(statistics.fmean(one is not None and results[one] == results[0] for one in text.readings[name]) for _, results in text.cases),
             sum(said == results[0] for said, (_, results) in zip(text.answers[name], text.cases, strict=True)), len(text.cases)) for text in texts if text.cases]


def pairs(texts, one, two):
    """For each text, the shares of its pairs of readings: (equal and wrong, equal, both wrong). A reading that is not clear is equal to nothing."""
    found = []
    for text in texts:
        rows = [(a, b) for (i, a), (j, b) in itertools.product(enumerate(text.readings[one]), enumerate(text.readings[two])) if one != two or i != j]
        found.append([statistics.fmean(row) for row in zip(*((a == b and a not in (0, None), a == b and a is not None, 0 not in (a, b) and None not in (a, b)) for a, b in rows), strict=True)])
    return found


def main():
    texts = list(read_result.load(Path(sys.argv[1]))[0].values())
    names = list(texts[0].readings)
    print('The cases where some readings differ: right with the own function, and right if worked out in words')
    for name in names:
        rows = cases(texts, name)
        gap = ratio([(code - words, count) for code, words, count in rows])
        print(f'  {name:22}{ratio([row[::2] for row in rows])[0]:6.0%}{ratio([row[1:] for row in rows])[0]:6.0%}   {100 * gap[0]:+.0f} points, 95% interval {100 * gap[1]:+.0f} to {100 * gap[2]:+.0f}')
    print('\nTwo readings that Z3 proves equal: how often, and how often they are wrong')
    for one, two in itertools.combinations_with_replacement(names, 2):
        rows = pairs(texts, one, two)
        share, low, high = ratio([row[:2] for row in rows])
        print(f"  {one:22}{two:22}{statistics.fmean(row[1] for row in rows):6.0%}{share:8.1%}   95% interval {low:.1%} to {high:.1%}, {sum(row[0] > 0 for row in rows)} texts")
    print('\nThe same for the best model and another one, if the other one repeated a mistake as often as the best model does itself')
    best = max(names, key=lambda name: sum(text.readings[name].count(0) for text in texts))
    wrong, equal, both = np.mean(pairs(texts, best, best), 0)
    for name in names:
        if name != best:
            same, some, two = np.mean(pairs(texts, best, name), 0)
            print(f'  {best} + {name}: {two * wrong / both / (some - same + two * wrong / both):.1%}, and really {same / some:.1%}. The best model two times: {wrong / equal:.1%}')


if __name__ == '__main__':
    main()
