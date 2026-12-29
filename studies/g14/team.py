"""How good is a team of cheap models with an expensive model behind it? The questions of README.md, worked out from stored programs, with no call.

    python studies/g14/team.py settings OLD    the tables for the older tasks, to choose the limit for "the same" and the team
    python studies/g14/team.py result NEW      the tables and the three answers for the new tasks
    python studies/g14/team.py inputs NEW OTHER   the second round: the inputs of OTHER against the inputs of NEW, on the tasks of OTHER
    python studies/g14/team.py money NEW OTHER    a look after the answers: the teams against chance for the same money, with the price of the test files
    python studies/g14/team.py rest REST       the third round: the rule with no comparison on the tasks that the other rounds left out

A team has two to four programs. Programs that fail a visible test drop out. If two or more of the others do the same on the inputs, the largest group wins. In any other case the expensive model writes the program.
"""
import functools
import itertools
import json
import lzma
import statistics
import sys
from collections import Counter

import numpy as np

CHEAP = ['gemma4-31b', 'gpt-oss-120b', 'deepseek-v4-flash', 'qwen36-35b']  # The four models of study G12, from four makers.
STRONG = 'gpt56sol'
SAME, TEAM = 1.0, ('gemma4-31b', 'deepseek-v4-flash')  # The share of the inputs with the same result, chosen with the older tasks, and the team of question 3.
# USD for 1,000 tasks, from the records of CodeAssay (all 386 tasks, with a second call after a failed visible test). All models that are right in 40% of the new tasks or more.
COST = {'gemma4-31b': 0.53, 'gpt-oss-120b': 0.22, 'deepseek-v4-flash': 0.25, 'qwen36-35b': 1.32, 'deepseek-v4-pro': 2.98, 'qwen35-397b': 4.54, 'sonnet45': 21.43, 'sonnet5': 29.18, STRONG: 30.97}
FILES = {'two': 0.36, 'six': 1.19, 'models': 6.55}  # USD for 1,000 tasks, from study G12: the test files of pool.py.
TRIO = ('gemma4-31b', 'gpt-oss-120b', 'deepseek-v4-flash')  # The three cheapest models.
LIMITS, ROUNDS = (0.0, 0.5, 0.8, 0.9, 0.95, 0.99, 1.0), 4000


class Task:
    """The runs of all models for one task, and how much two programs do the same."""

    def __init__(self, row):
        self.runs, self.marks = row['runs'], row['marks']
        self.strong = statistics.fmean(right for *_, right in row['runs'][STRONG])
        self.alike = functools.cache(self._alike)

    def _alike(self, one, two):
        a, b = self.marks[one], self.marks[two]
        return float(one == two) if not a or not b else statistics.fmean(x == y for x, y in zip(a, b, strict=True))

    def draws(self, team):
        """Each way to take one run for each place of the team. A model with two places gives two different runs."""
        for places in itertools.product(*(itertools.combinations(self.runs[model], count) for model, count in Counter(team).items())):
            yield [run for place in places for run in place]

    def winner(self, draw, same):
        """The run that the team accepts, or None."""
        good = [run for run in draw if run[1]]
        votes = [sum(self.alike(*sorted((one[0], two[0]))) >= same for two in good) for one in good]
        return good[votes.index(max(votes))] if votes and max(votes) > 1 else None

    def play(self, team, same):
        """(the chance of a right program, the chance that the expensive model works) for a team. One model alone accepts each program that passes the visible tests."""
        if len(team) == 1:
            won = [run if run[1] else None for run in self.runs[team[0]]]
        else:
            won = [self.winner(draw, same) for draw in self.draws(team)]
        return self.score(won)

    def simple(self, team):
        """The same for a rule with no comparison: take the first program if all programs of the team pass the visible tests."""
        return self.score([draw[0] if all(run[1] for run in draw) else None for draw in self.draws(team)])

    def score(self, won):
        return statistics.fmean(self.strong if run is None else float(run[2]) for run in won), statistics.fmean(run is None for run in won)


def load(path):
    with lzma.open(path, 'rt') as file:
        return {name: Task(row) for name, row in json.load(file).items()}


def gains(tasks, teams, same, weights):
    """For each team, the points above chance: its share of right programs, minus the share if the same number of programs goes to the expensive model at random.
    The start is the first model of the team with only the visible tests. weights has one row for each draw of the tasks."""
    def mean(values):
        return weights @ np.array(values) / weights.sum(1)
    top, table = mean([task.strong for task in tasks]), {}
    for team in teams:
        alone, played = (np.array([task.play(own, same) for task in tasks]) for own in (team[:1], team))
        base, calls = mean(alone[:, 0]), mean(alone[:, 1])
        right, more = mean(played[:, 0]), mean(played[:, 1])
        table[team] = right - base - (more - calls) / (1 - calls) * (top - base), right, more
    return table, top


def spread(values):
    low, high = np.quantile(values[1:], (0.025, 0.975))
    return f'{100 * values[0]:+.1f} points, 95% interval {100 * low:+.1f} to {100 * high:+.1f}'


def weights(count, rounds=ROUNDS, seed=14):
    """The first row has each task one time. The others are draws of the tasks."""
    rng = np.random.default_rng(seed)
    return np.vstack([np.ones(count), *(np.bincount(rng.integers(0, count, count), minlength=count) for _ in range(rounds))])


OTHERS = [(one, two) for one, two in itertools.permutations(CHEAP, 2)]
OWN = [(one, one) for one in CHEAP]
TEAMS = [(one,) for one in CHEAP] + OWN + list(itertools.combinations(CHEAP, 2)) + [(one,) * 3 for one in CHEAP] + list(itertools.combinations(CHEAP, 3)) + [(one,) * 4 for one in CHEAP] + [tuple(CHEAP)]


def show(tasks, same):
    table, top = gains(tasks, TEAMS, same, np.ones((1, len(tasks))))
    print(f"{len(tasks)} tasks. {STRONG} alone: {top[0]:.1%} right. Two programs are the same if they agree on {same:.0%} of the inputs\n{'':76}{'right':>7}{'expensive':>11}{'above chance':>14}")
    for team, (gain, right, calls) in table.items():
        print(f"  {' + '.join(team) if len(set(team)) > 1 else f'{team[0]} x {len(team)}':74}{right[0]:7.1%}{calls[0]:11.0%}{100 * gain[0]:+14.1f}")


def settings(old):
    """The older tasks are easy, so the cheap models have few wrong programs. The limit comes from the pairs of all models."""
    tasks = list(old.values())
    names = [name for name in tasks[0].runs if name != STRONG]
    pairs = [*itertools.permutations(names, 2), *((name, name) for name in names)]
    print(f'The mean points above chance for each limit, over {len(names)} models: pairs of two models, and pairs of one model')
    for same in LIMITS:
        table, _ = gains(tasks, pairs, same, np.ones((1, len(tasks))))
        print(f"  {same:5.0%}" + ''.join(f'{100 * statistics.fmean(values[0][0] for team, values in table.items() if len(set(team)) == count):+8.1f}' for count in (2, 1)))
    show(tasks, SAME)


def answers(tasks, rounds=ROUNDS):
    """The three questions of README.md: {question: the values, the first one for the tasks and the others for the draws}."""
    drawn = weights(len(tasks), rounds)
    table, top = gains(tasks, [*OTHERS, *OWN, TEAM], SAME, drawn)
    other, own = (np.mean([table[team][0] for team in some], 0) for some in (OTHERS, OWN))
    return {'above chance': other, 'more than its own second program': other - own, 'loss against the expensive model': table[TEAM][1] - top, 'expensive calls': table[TEAM][2]}


def result(new):
    tasks = list(new.values())
    show(tasks, SAME)
    found = answers(tasks)
    print('\nThe questions of README.md')
    for name, values in found.items():
        print(f'  {name}: {spread(values)}')
    low = np.quantile(found['loss against the expensive model'][1:], 0.025), np.quantile(1 - found['expensive calls'][1:], 0.025)
    print('  1.', 'YES' if np.quantile(found['above chance'][1:], 0.025 / 3) > 0 else 'no', ' 2.', 'YES' if np.quantile(found['more than its own second program'][1:], 0.025 / 3) > 0 else 'no',
          ' 3.', 'YES' if low[0] > -0.05 and low[1] > 0.30 else 'no')


def second(new, other, rounds=ROUNDS):
    """The two questions of the second round, on the tasks that both have."""
    names = sorted(new.keys() & other.keys())
    before, after = (answers([some[name] for name in names], rounds) for some in (new, other))
    return {'better than the first inputs': after['above chance'] - before['above chance'], 'more than its own second program': after['more than its own second program'],
            'above chance, first inputs': before['above chance'], 'above chance, new inputs': after['above chance']}


def inputs(new, other):
    show(list(other.values()), SAME)
    found = second(new, other)
    print('\nThe second round of README.md')
    for name, values in found.items():
        print(f'  {name}: {spread(values)}')
    print(' ', *(f"{number}. {'YES' if np.quantile(found[name][1:], 0.025 / 2) > 0 else 'no'}" for number, name in ((4, 'better than the first inputs'), (5, 'more than its own second program'))))


def same(tasks, right, count):
    """How often do two runs that pass the visible tests do the same on all inputs, if both are right both are wrong, or only one is right (None)? count: 1 for two runs of one model, 2 for two models."""
    pairs = ((task, *draw) for task in tasks for team in (OWN if count == 1 else itertools.combinations(CHEAP, 2)) for draw in task.draws(team))
    return statistics.fmean(task.alike(*sorted((one[0], two[0]))) >= SAME for task, one, two in pairs if one[1] and two[1] and (bool(one[2]) != bool(two[2]) if right is None else bool(one[2]) == right == bool(two[2])))


def line(tasks, teams, files, rule=lambda task, team: task.play(team, SAME), rounds=ROUNDS):
    """{team: (its points above chance for the same money, its share of right programs, its cost)}. Chance: the first cheap model with the visible tests, and the expensive model for more tasks at random."""
    drawn = weights(len(tasks), rounds)
    def played(team, rule=rule):
        right, calls = (drawn @ np.array([rule(task, team) for task in tasks]) / len(tasks)).T
        return right, sum(COST[model] for model in team) + COST[STRONG] * calls
    (base, low), top, table = played(CHEAP[:1], Task.simple), drawn @ np.array([task.strong for task in tasks]) / len(tasks), {}
    for team in teams:
        right, cost = played(team)
        table[team] = right - base - (cost + files - low) / (COST[STRONG] - low) * (top - base), right, cost + files
    return table


def rest(tasks):
    """The third round: the rule with no comparison on the tasks that chose nothing."""
    (gain, right, cost), = line(list(tasks.values()), [TRIO], 0, Task.simple).values()
    low, sol = Task.simple, statistics.fmean(task.strong for task in tasks.values())
    base = [statistics.fmean(values) for values in zip(*(low(task, TRIO[:1]) for task in tasks.values()))]
    print(f'{len(tasks)} tasks. {STRONG} alone {sol:.1%}. {TRIO[0]}, and {STRONG} if a visible test fails: {base[0]:.1%} for {COST[TRIO[0]] + COST[STRONG] * base[1]:.2f} USD')
    print(f"All three pass the visible tests, else {STRONG}: {right[0]:.1%} for {cost[0]:.2f} USD, against chance for the same money {spread(gain)}\n  6. {'YES' if np.quantile(gain[1:], 0.025) > 0 else 'no'}")


def money(new, *others):
    print('One model alone: ' + ', '.join(f'{model} {statistics.fmean(run[2] for task in new.values() for run in task.runs[model]):.1%} for {cost:.2f} USD' for model, cost in COST.items()))
    (gain0, right, cost), = line(list(new.values()), [TRIO], 0, Task.simple).values()
    print(f"No comparison, take the first program if all three pass the visible tests: {right[0]:.1%} right for {cost[0]:.2f} USD, against chance for the same money {spread(gain0)}: {' + '.join(TRIO)}")
    for path in [None, *others]:
        way, other = ('visible', {}) if path is None else (path.split('-')[-1].split('.')[0], load(path))
        tasks, both = [other.get(name) or task for name, task in new.items()], [other.get(name) or new[name] for name in load(others[0])]
        shares = ', '.join(f"{name} of {'two models' if count == 2 else 'one model'} {same(both, right, count):.0%}" for name, right in (('two wrong programs', False), ('two right programs', True), ('one of each', None)) for count in (2, 1))
        print(f'\n{way}: the same on all inputs, on {len(both)} tasks: {shares}')
        drawn, found = weights(len(both)), answers(both)
        passed = np.mean([row[0] for row in gains(both, OTHERS, 0.0, drawn)[0].values()], 0)
        print(f"  the 12 pairs of two models: above chance {spread(found['above chance'])}; more than with only the visible tests {spread(found['above chance'] - passed)}; more than its own second program {spread(found['more than its own second program'])}")
        table = line(tasks, [team for team in TEAMS if len(team) > 1], FILES.get(way, 0))
        for team, (gain, right, cost) in sorted(table.items(), key=lambda row: -row[1][0][0])[:3]:
            print(f"  {right[0]:.1%} right for {cost[0]:.2f} USD, against chance for the same money {spread(gain)}: {' + '.join(team)}")
        print(f'  {" + ".join(TRIO)} minus the rule with no comparison: {spread(table[TRIO][0] - gain0)}')


if __name__ == '__main__':
    if sys.argv[1] == 'money':
        sys.exit(money(load(sys.argv[2]), *sys.argv[3:]))
    {'settings': settings, 'result': result, 'inputs': inputs, 'rest': rest}[sys.argv[1]](*map(load, sys.argv[2:]))
