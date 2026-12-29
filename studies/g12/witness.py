"""Witnesses against wrong tests: a failed test counts only if most of three other programs for the same task pass it (README.md, "Witnesses").

    python studies/g12/witness.py grade FOLDER     run one hunt file and one audit file of each tester against all programs of the bank. Writes FOLDER/witness.json
    python studies/g12/witness.py result FOLDER    the table and the two tests of README.md

There is no new model call. The programs come from the bank, and the test files come from the replies in FOLDER.
"""
import importlib
import itertools
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
catch = importlib.import_module('catch')
JURY, DRAWS, ROUNDS = 3, 10, 4000  # The witnesses for one program, the random choices of them, and the draws of the tasks.
KINDS = {'none': 'no witness', 'own': 'three programs of the author', 'others': 'three programs of three other models'}


def cases():
    """The tasks and authors with a fair comparison: {task: {author: [sha of each run]}}. The author has JURY more runs, and JURY other models have a program."""
    found = {}
    for task, row in catch.bank().items():
        runs = defaultdict(list)
        for one in row['programs']:
            runs[one['model']] += [one['sha']] * one['times']
        if len(runs) > JURY and any(len(own) > JURY for own in runs.values()):
            found[task] = dict(runs)
    return found


def files(folder):
    """The first hunt file and the first audit file of each tester: {(task, tester, style): text}."""
    found = {}
    for name, short in catch.ENDPOINTS.items():
        for row in catch.atlas.rows(folder, name):
            task, style, number = row['id'].split('-')
            text = catch.tests(row['text'], row['end'] == 'length')
            if number == '0' and text:
                found[task, short, style] = text
    return found


def grade(folder):
    """The result of each test: {task: {tester style: {'reference' or sha: {test: passed}}}}. It takes the results that `catch.py grade` already has."""
    known, jobs, places, found = json.loads((Path(folder) / 'grades.json').read_text()), [], [], {}
    chosen = cases()
    for (task, tester, style), text in files(folder).items():
        if task in chosen:
            own = found.setdefault(task, {})[f'{tester} {style}'] = dict(known[tester][f'{task}-{style}-0'])
            for one in catch.bank()[task]['programs']:
                if one['sha'] not in own:
                    jobs.append((one['code'], text))
                    places.append((own, one['sha']))
    print(f'{len(jobs)} pairs of a program and a test file', flush=True)
    for (own, sha), result in zip(places, catch.bench.run(jobs), strict=True):
        own[sha] = result
    (Path(folder) / 'witness.json').write_text(json.dumps(found))


def rejected(results, sha, jury):
    """True if the program fails a test that counts. With a jury, a test counts if most of these programs pass it."""
    failed = [name for name in results['reference'] if not results[sha].get(name)]
    return any(not jury or 2 * sum(bool(results[one].get(name)) for one in jury) > len(jury) for name in failed)


def shares(grades, seed=12):
    """How often each program is rejected: [(task, author, right, runs, {kind: share})], a mean over the test files and the choices of the witnesses."""
    rng, rows = random.Random(seed), []
    for task, runs in cases().items():
        right = {one['sha']: one['right'] for one in catch.bank()[task]['programs']}
        for author, own in runs.items():
            for sha in dict.fromkeys(own) if len(own) > JURY else ():
                rest, votes = own.copy(), defaultdict(list)
                rest.remove(sha)
                for results in grades[task].values():
                    votes['none'].append(rejected(results, sha, []))
                    for _ in range(DRAWS):
                        others = [rng.choice(runs[name]) for name in rng.sample(sorted(set(runs) - {author}), JURY)]
                        votes['own'].append(rejected(results, sha, rng.sample(rest, JURY)))
                        votes['others'].append(rejected(results, sha, others))
                rows.append((task, author, right[sha], own.count(sha), {kind: statistics.fmean(found) for kind, found in votes.items()}))
    return rows


def swapped(grades, seed=12):
    """A control for the strength of the witnesses. Two models that both have more than JURY runs judge the programs of each other and their own programs, so a strong
    model is one time on each side. The same rows as `shares`, and the author is (the author, the other model)."""
    rng, rows = random.Random(seed), []
    for task, runs in cases().items():
        right = {one['sha']: one['right'] for one in catch.bank()[task]['programs']}
        for author, other in itertools.permutations([name for name, own in runs.items() if len(own) > JURY], 2):
            for sha in dict.fromkeys(runs[author]):
                rest, votes = runs[author].copy(), defaultdict(list)
                rest.remove(sha)
                for results, _ in itertools.product(grades[task].values(), range(DRAWS)):
                    votes['own'].append(rejected(results, sha, rng.sample(rest, JURY)))
                    votes['others'].append(rejected(results, sha, rng.sample(runs[other], JURY)))
                rows.append((task, (author, other), right[sha], runs[author].count(sha), {kind: statistics.fmean(found) for kind, found in votes.items()}))
    return rows


def rates(rows, kind):
    """(the share of the wrong runs that are rejected, the share of the right runs that are rejected)."""
    return tuple(sum(runs * share[kind] for _, _, right, runs, share in rows if right is what) / max(sum(runs for _, _, right, runs, _ in rows if right is what), 1) for what in (False, True))


def gap(rows, against, each=False):
    """The balance (wrong rejected minus right rejected) with witnesses of other models, minus the balance of the other side. With `each`, the mean over the authors."""
    groups = defaultdict(list)
    for row in rows:
        groups[row[1] if each else None].append(row)
    found = [(rates(some, 'others'), rates(some, against)) for some in groups.values()]
    return statistics.fmean((caught - alarm) - (less - more) for (caught, alarm), (less, more) in found)


def tests(rows, sides=('own', 'none'), each=False, rounds=ROUNDS, seed=12):
    """Is the balance better with witnesses of other models? {the other side: (size, low, high, p, holds with Holm)}. The interval comes from draws of the tasks."""
    rng, tasks, answers = random.Random(seed), defaultdict(list), {}
    for row in rows:
        tasks[row[0]].append(row)
    draws = [[row for name in rng.choices(list(tasks), k=len(tasks)) for row in tasks[name]] for _ in range(rounds)]
    for against in sides:
        spread = sorted(gap(draw, against, each) for draw in draws)
        answers[against] = [gap(rows, against, each), spread[int(0.025 * rounds)], spread[int(0.975 * rounds) - 1], (1 + sum(value <= 0 for value in spread)) / (rounds + 1)]
    holds = True
    for place, name in enumerate(sorted(answers, key=lambda name: answers[name][3])):
        holds &= answers[name][3] <= 0.05 / (len(answers) - place)
        answers[name].append(holds)
    return answers


def result(folder):
    grades = json.loads((Path(folder) / 'witness.json').read_text())
    rows, swaps = shares(grades), swapped(grades)
    for title, new in (('The four models of part 1, where I found the effect', False), ('Four new authors, with the same tasks and test files', True)):
        some = [row for row in rows if (row[1] not in catch.TESTERS) is new]
        print(f"{title}: {sum(row[3] for row in some if not row[2])} wrong and {sum(row[3] for row in some if row[2])} right runs in {len({row[0] for row in some})} tasks")
        for kind, words in KINDS.items():
            caught, alarm = rates(some, kind)
            print(f'  {words:40} wrong rejected {caught:4.0%}   right rejected {alarm:4.0%}   balance {100 * (caught - alarm):+5.1f}')
        for against, (size, low, high, p, holds) in tests(some).items():
            print(f"  {'YES' if holds else 'no '} other models against {KINDS[against]}: {100 * size:+.1f} points, 95% interval {100 * low:+.1f} to {100 * high:+.1f}, p = {p:.4f}")
        for author in sorted({row[1] for row in some}):
            print(f'    {author:20}' + '   '.join('{}: {:.0%} / {:.0%}'.format(kind, *rates([row for row in some if row[1] == author], kind)) for kind in KINDS))
    print('The same strength on both sides: two models judge their own programs and the programs of each other')
    for title, out in (('all eight models', ()), ('without the two models with many copies', ('llama4-maverick', 'mistral-small-32'))):
        size, low, high, p, _ = tests([row for row in swaps if not {*row[1]} & {*out}], sides=('own',), each=True, rounds=1000)['own']
        print(f'  {title:40} {100 * size:+.1f} points, 95% interval {100 * low:+.1f} to {100 * high:+.1f}, p = {p:.4f}')


if __name__ == '__main__':
    {'grade': grade, 'result': result}[sys.argv[1]](Path(sys.argv[2]))
