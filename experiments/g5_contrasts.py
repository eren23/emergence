"""The pre-registered analysis of study G5 (docs/study-protocol-g5.md). It reads the trial records and calls no model.

    .venv/bin/python experiments/g5_contrasts.py MID_RUN LARGE_RUN

A pair is C and I (or C and S) of one task, repeat and rung. A trial that is not `scored` has quality 0, as in `lab report`.
The primary tests pool the pairs of both rungs and use the bootstrap over tasks. The pair bootstrap is a secondary result.
`lab report RUN` gives the classes, tokens and cost of each run.
"""
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab.__main__ import bootstrap, manifest, records  # noqa: E402

FAMILIES = ('ledger_split', 'constraint_split', 'crosscheck')
TESTS = 3  # The primary tests: C-I of each family. Each tail is 5% / 3.


def pairs(folders):
    """Return {(rung, family, contrast): {task: [paired differences]}}."""
    out = defaultdict(lambda: defaultdict(list))
    for rung, folder in folders.items():
        name = manifest(Path(folder)).get('experiment', {}).get('name')
        if name != f'g5-{rung}':
            raise ValueError(f'{folder} has the experiment {name!r}, and the {rung} rung needs g5-{rung}')
        quality = {(t['task'], t['repeat'], t['arrangement']): end.get('quality', 0) if end['class'] == 'scored' else 0
                   for t, end in records(Path(folder)) if end}
        for (task, repeat, arrangement), value in sorted(quality.items()):
            for other, name in (('independent', 'C-I'), ('single', 'C-S')):
                if arrangement == 'cooperative' and (task, repeat, other) in quality:
                    out[(rung, task.rsplit('-', 1)[0], name)][task].append(value - quality[(task, repeat, other)])
    return out


def over_tasks(by_task, tests, seed=0, resamples=10_000):
    """The primary test. Each resample draws the tasks with replacement, then the pairs of each drawn task with replacement.
    The pairs of one task are not independent, so a task is one cluster."""
    draw, tasks, means = random.Random(seed).choices, sorted(by_task), []
    for _ in range(resamples):
        values = [d for task in draw(tasks, k=len(tasks)) for d in draw(by_task[task], k=len(by_task[task]))]
        means.append(sum(values) / len(values))
    means.sort()
    cut = resamples // (20 * tests)
    low, high = means[cut], means[-1 - cut]
    return f'interval=[{low:g}, {high:g}] ' + ('positive' if low > 0 else 'negative' if high < 0 else 'inconclusive')


def line(label, by_task, tests):
    differences = [d for values in by_task.values() for d in values]
    if not differences:
        return f'{label}: pairs=0 inconclusive', 'inconclusive'
    primary = over_tasks(by_task, tests)
    return (f'{label}: pairs={len(differences)} tasks={len(by_task)} mean={sum(differences) / len(differences):g} '
            f'tasks: {primary} pairs: {bootstrap(differences, tests=tests)}'), primary.rsplit(' ', 1)[1]


def main(mid, large):
    data = pairs({'mid': mid, 'large': large})
    verdicts = {}
    print('Primary tests: bootstrap over tasks, one-sided 5%/3, pooled over the rungs. The pair bootstrap and C-S are description only:')
    for name in ('C-I', 'C-S'):
        for family in FAMILIES:
            pooled = defaultdict(list)
            for rung in ('mid', 'large'):
                for task, differences in data[(rung, family, name)].items():
                    pooled[task] += differences  # A task is one cluster of the bootstrap over tasks at both rungs.
            text, verdicts[(family, name)] = line(f'{family} {name} pooled', pooled, TESTS)
            print(text)
    print('Description only, each rung at one-sided 5%. The pair bootstrap of these lines is the rule of G4:')
    for rung in ('mid', 'large'):
        for name in ('C-I', 'C-S'):
            for family in FAMILIES:
                print(line(f'{family} {name} {rung}', data[(rung, family, name)], 1)[0])
    for number, family in enumerate(FAMILIES, 1):
        print(f'H{number} {family} C-I > 0: {verdicts[(family, "C-I")]}')
    if verdicts[('ledger_split', 'C-I')] != 'positive':
        print('The positive control failed. The report does not interpret H2 and H3.')
    else:
        claim = verdicts[('crosscheck', 'C-I')] == 'positive'
        print(f'Claim of emergence (H1 and H3 positive): {"yes" if claim else "no"}')


if __name__ == '__main__':
    main(*sys.argv[1:])
