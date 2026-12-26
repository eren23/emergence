"""Study G8: simulate the arms with a noisy planner, and get the power of the tests (protocol.md). It calls no model.

    python3 studies/g8/simulate.py table     the mean quality of each arm for each planner, and the calls that one agent needs to match C
    python3 studies/g8/simulate.py power     the chance that each test passes, for each planner and number of tasks

Each result repeats from fixed seeds. Two worker processes, less than one minute.

A task is a rota. 40 shifts in 4 teams each need one of 8 people. A ban says that a person cannot take a shift. A pair rule says that two
shifts need different people. The quality of a plan is the share of the shifts that have a person and break no rule.

The planner goes through its shifts one time in each call. It sees each rule of a shift with the probability `see`. It keeps a person if it
sees no broken rule, and else it takes a person with the fewest broken rules that it sees. Three numbers are unknown before a pilot:
    see      the chance to see one rule in a call for one team (10 shifts)
    spread   how the effort of a call divides when it covers all 40 shifts: 0 = no loss, 1 = each shift gets a quarter of the effort
    fail     the chance that a call gives no usable plan
"""
import itertools
import random
import statistics as st
import sys
from concurrent.futures import ProcessPoolExecutor

TEAMS, SIZE, PEOPLE, ROUNDS = 4, 10, 8, 3
SHIFTS = range(TEAMS * SIZE)
EMPTY = [None] * len(SHIFTS)
MARGIN = 0.05  # Two of the 40 shifts: the smallest gain that counts (H1) and the largest loss that we accept (H2).
TASKS = 400
ARMS = ('S-parts', 'S-whole', 'I-parts', 'I-whole', 'C')


def task(rng, pairs, across, bans=3):
    """Hide one plan that obeys all rules. Take only rules that it obeys. `across` is the share of the pair rules between two teams."""
    hidden = [rng.randrange(PEOPLE) for _ in SHIFTS]
    banned = [set(rng.sample([p for p in range(PEOPLE) if p != hidden[s]], bans)) for s in SHIFTS]
    near = [set() for _ in SHIFTS]
    for number in range(pairs):
        while True:
            s, t = rng.sample(SHIFTS, 2)
            if hidden[s] != hidden[t] and t not in near[s] and (s // SIZE != t // SIZE) == (number < pairs * across):
                break
        near[s].add(t)
        near[t].add(s)
    return banned, [sorted(n) for n in near]


def quality(rota, plan):
    banned, near = rota
    good = [p is not None and p not in banned[s] and all(plan[o] != p for o in near[s]) for s, p in enumerate(plan)]
    return sum(good) / len(good)


def call(rng, rota, plan, shifts, planner, *, first=None):
    """One model call. `first` is the team of the caller in a group: in a conflict of two teams, the later team changes its plan."""
    see, spread, fail = planner
    if rng.random() < fail:
        return plan
    see = 1 - (1 - see) ** ((SIZE / len(shifts)) ** spread)
    banned, near = rota
    plan, seen = list(plan), {}  # One draw for each pair rule in a call, also when both of its shifts are in the area.
    for s in shifts:
        for o in near[s]:
            seen.setdefault((min(s, o), max(s, o)), rng.random() < see)
        bans = {p for p in banned[s] if rng.random() < see}
        others = [plan[o] for o in near[s] if plan[o] is not None and seen[min(s, o), max(s, o)] and (first is None or o // SIZE <= first)]
        broken = [(p in bans) + others.count(p) for p in range(PEOPLE)]
        if plan[s] is None or broken[plan[s]]:
            plan[s] = rng.choice([p for p in range(PEOPLE) if broken[p] == min(broken)])
    return plan


def team(k):
    return range(k * SIZE, (k + 1) * SIZE)


def line(rng, rota, planner, areas):
    """One agent makes the calls one after the other. Return each plan."""
    return list(itertools.accumulate(areas, lambda plan, area: call(rng, rota, plan, area, planner), initial=EMPTY))


def group(rng, rota, planner, talk):
    """Four agents, one for each team, at the same time. With `talk`, each agent gets the last plan of each other agent after a round."""
    plans = [EMPTY]
    for _ in range(ROUNDS):
        views = [[p if talk or s in team(k) else None for s, p in enumerate(plans[-1])] for k in range(TEAMS)]
        plans.append([p for k in range(TEAMS) for p in call(rng, rota, views[k], team(k), planner, first=k)[k * SIZE:(k + 1) * SIZE]])
    return plans


def trial(arm, rng, rota, planner):
    """Each arm makes 12 calls and gives one answer: the best of its plans by the public rules. Return the best quality after each
    step. A step is a call of a single agent, or a round of C and I-parts. The last value is the quality of the arm."""
    calls = TEAMS * ROUNDS
    plans = {'S-parts': lambda: line(rng, rota, planner, [team(n % TEAMS) for n in range(calls)]),
             'S-whole': lambda: line(rng, rota, planner, [SHIFTS] * calls),
             'I-parts': lambda: group(rng, rota, planner, False),
             'I-whole': lambda: [plan for _ in range(TEAMS) for plan in line(rng, rota, planner, [SHIFTS] * ROUNDS)],
             'C': lambda: group(rng, rota, planner, True)}[arm]()
    return list(itertools.accumulate((quality(rota, plan) for plan in plans), max))


def scores(args):
    """One row for each task: the curve of each arm."""
    shape, planner, tasks = args
    rows = []
    for number in range(tasks):
        rota = task(random.Random(f'rota {shape} {number}'), *shape)
        rows.append([trial(arm, random.Random(f'{arm} {planner} {number}'), rota, planner) for arm in ARMS])
    return rows


def bound(values, level=0.05):
    """The one-sided lower bound of the mean. ponytail: normal quantile plus the first t correction, exact enough above 20 tasks."""
    z = st.NormalDist().inv_cdf(1 - level)
    n = len(values)
    return st.mean(values) - (z + (z ** 3 + z) / (4 * (n - 1))) * st.stdev(values) / n ** 0.5


def verdict(rows):
    """H1: C beats both groups that do not talk, by the margin or more in the mean. H2, only after H1: C is not worse than both single
    agents by the margin. All parts of a test must pass, so no part needs a correction for the number of tests."""
    def gain(arm):
        return [row[4] - row[ARMS.index(arm)] for row in rows]
    talk = all(bound(gain(arm)) > 0 for arm in ('I-parts', 'I-whole'))
    enough = all(st.mean(gain(arm)) >= MARGIN - 1e-9 for arm in ('I-parts', 'I-whole'))
    talk = talk and enough
    return talk, talk and all(bound(gain(arm)) > -MARGIN for arm in ('S-parts', 'S-whole'))


SHAPES = {'100 pair rules, 35% between teams': (100, 0.35), '130 pair rules, 35%': (130, 0.35), '100 pair rules, 60%': (100, 0.6)}
PLANNERS = [(see, spread, fail) for spread in (0, 0.5, 1) for see in (0.6, 0.75, 0.9, 0.97) for fail in (0.05,)]


def match(rows):
    """The calls that the faster single agent needs to reach the mean quality of C, or None within its 12 calls."""
    goal = st.mean(row[4][-1] for row in rows)
    curves = [[st.mean(row[arm][step] for row in rows) for step in range(TEAMS * ROUNDS + 1)] for arm in (0, 1)]
    return next((step for step, pair in enumerate(zip(*curves)) if max(pair) >= goal), None)


def main(mode):
    jobs = [(shape, planner, TASKS) for shape in SHAPES.values() for planner in PLANNERS]
    with ProcessPoolExecutor(2) as pool:
        results = dict(zip(jobs, pool.map(scores, jobs)))
    for name, shape in SHAPES.items():
        print(f'\n{name}')
        for planner in PLANNERS:
            curves = results[shape, planner, TASKS]
            rows = [[curve[-1] for curve in row] for row in curves]
            head = 'see {:<4} spread {:<3} fail {} '.format(*planner)
            if mode == 'table':
                print(head, *(f'{arm} {st.mean(column):.3f} ' for arm, column in zip(ARMS, zip(*rows))), f'calls to match C: {match(curves)}')
                continue
            rng = random.Random(f'power {shape} {planner}')
            wins = {size: [verdict(rng.sample(rows, size)) for _ in range(500)] for size in (24, 40)}
            print(head, *(f'{size} tasks: H1 {st.mean(w[0] for w in won):.2f}, H1 and H2 {st.mean(w[1] for w in won):.2f} ' for size, won in wins.items()))


def check():
    """A planner that sees each rule solves each task, and a planner that sees none does not."""
    rota = task(random.Random(1), 100, 0.35)
    assert trial('S-whole', random.Random(2), rota, (1, 0, 0))[-1] == 1
    assert trial('S-whole', random.Random(2), rota, (0, 0, 0))[-1] < 0.5
    assert trial('C', random.Random(2), rota, (1, 0, 1)) == [0] * 4


if __name__ == '__main__':
    check()
    main(sys.argv[1])
