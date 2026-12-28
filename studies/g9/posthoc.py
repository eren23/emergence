"""Looks at study G9 after its result was known (result.md). They are not tests of the plan, and no published verdict uses them.

    python studies/g9/posthoc.py     about half a minute, no model call

1. H1 without one word pair. 2. The favorite word of each pair: the word that wins the most with random pairs in the simulation of the
plan, so it comes from G7 and not from this run. 3. How often the ten bands also hold with one model in both tribes.
"""
import json
import lzma
import random
from collections import Counter

import study
from study import tribes

WORDS = {row['id']: row['task']['words'] for row in tribes.ROWS}


def worlds():
    with lzma.open(study.HERE / 'data/worlds.jsonl.xz', 'rt') as lines:
        return [json.loads(line) for line in lines]


def wins(records):
    """The decided worlds as {(word pair, partly closed, winner, winning word): count}."""
    found = Counter()
    for record in records:
        if (winner := tribes.outcome(record)) in ('A', 'B'):
            found[record['task_id'].split('-')[2], record['home'] > 0, winner, WORDS[record['task_id']][winner == 'B']] += 1
    return found


def total(found, *want):
    """The count of the keys that have each wanted value. None fits each value."""
    return sum(count for key, count in found.items() if all(value in (None, part) for value, part in zip(want, key, strict=True)))


def favorites(found):
    """The word of each pair that wins the most with random pairs."""
    return {pair: max({key[3] for key in found if key[0] == pair}, key=lambda word: total(found, pair, False, None, word)) for pair in sorted({key[0] for key in found})}


def starts(found, favorite, closed, side):
    """The decided worlds in which this tribe (B: gemma, A: qwen) started with the favorite word: (the favorite won, it lost)."""
    won = sum(total(found, pair, closed, side, word) for pair, word in favorite.items())
    other = 'AB'[side == 'A']
    return won, total(found, None, closed, other, None) - sum(total(found, pair, closed, other, word) for pair, word in favorite.items())


def main(studies=400):
    rng, seen, cells = random.Random(0), wins(worlds()), study.cells()
    simulated = []
    for _ in range(studies):
        g = study.policies(rng)
        simulated.append(wins(study.play(g, *cell, rng) for cell in cells))
    favorite = favorites(sum(simulated, Counter()))
    for pair, word in favorite.items():
        b, a = (total(seen, None, True, side, None) - total(seen, pair, True, side, None) for side in 'BA')
        means = [sum(total(found, pair, True, side, None) for found in simulated) / studies for side in 'BA']
        print(f'pair {pair}, favorite {word}: gemma {total(seen, pair, True, "B", None)} and qwen {total(seen, pair, True, "A", None)}, '
              f'simulated {means[0]:.1f} and {means[1]:.1f}. H1 without the pair: {b} to {a}, p {study.sign(b, a):.4f}')
    for closed, name in ((False, 'random pairs'), (True, 'partly closed')):
        def share(found, closed=closed):
            return sum(total(found, pair, closed, None, word) for pair, word in favorite.items()) / total(found, None, closed, None, None)
        low, high = study.band([share(found) for found in simulated], 0.05)
        print(f'{name}: the favorite word won {share(seen):.0%} of {total(seen, None, closed, None, None)} decided worlds, '
              f'simulated {sum(map(share, simulated)) / studies:.0%} ({low:.0%} to {high:.0%})')
        for side, tribe in (('B', 'gemma'), ('A', 'qwen')):
            won, lost = starts(sum(simulated, Counter()), favorite, closed, side)
            print('  {} to {} when {} started with it, simulated {:.0%}'.format(*starts(seen, favorite, closed, side), tribe, won / (won + lost)))
    for label, name in (('', 'qwen'), ('b', 'gemma')):
        found = study.predict(cells, studies, rng, same=label)
        print(f'{name} in both tribes: all ten bands hold in {sum(all(inside for _, inside in study.holds(one["found"]).values()) for one in found) / studies:.0%}')


if __name__ == '__main__':
    main()
