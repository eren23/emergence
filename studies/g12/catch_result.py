"""The tables and the tests of README.md for the test files of catch.py. All of it comes from grades.json, with no container and no call."""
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
NAMES, ROUNDS = list(catch.TESTERS), 4000


def outcomes(grades):
    """For each task: the programs [(author, right, sha)], and for each tester and file (style, number) what the tests say:
    {'wrong tests': their names, 'tests': count, 'caught': the programs that fail a test that the reference passes, 'rejected': the programs that fail any test,
    'fooled': for each wrong program the share of the wrong tests that it passes}."""
    found = {}
    for task in catch.bank():
        programs = [(one['model'], one['right'], one['sha']) for one in catch.chosen(task)]
        files = {}
        for tester in NAMES:
            for style in catch.STYLES:
                for number in range(catch.SAMPLES):
                    result = grades.get(tester, {}).get(f'{task}-{style}-{number}', {})
                    reference = result.get('reference', {})
                    wrong = [name for name, passed in reference.items() if not passed]
                    caught, rejected, fooled = set(), set(), {}
                    for _, right, sha in programs:
                        own = result.get(sha, {})
                        caught |= {sha} if any(passed and not own.get(name) for name, passed in reference.items()) else set()
                        rejected |= {sha} if any(not own.get(name) for name in reference) else set()
                        if wrong and not right:
                            fooled[sha] = statistics.mean(bool(own.get(name)) for name in wrong)
                    files[tester, style, number] = {'tests': len(reference), 'wrong': len(wrong), 'caught': caught, 'rejected': rejected, 'fooled': fooled}
        found[task] = (programs, files)
    return found


def cells_of(found):
    """What each task says, before the mean over the tasks: {(measure, author, tester): {task: value}}. Each value is a mean over the programs of the author."""
    values = defaultdict(dict)
    pairs = [(style, number) for style in catch.STYLES for number in range(catch.SAMPLES)]
    for task, (programs, files) in found.items():
        for author in NAMES:
            bad, fine = ([sha for name, right, sha in programs if name == author and right is kind] for kind in (False, True))
            for tester in NAMES:
                own = [files[tester, *pair] for pair in pairs]
                if fine:
                    values['alarm', author, tester][task] = statistics.mean(sha in file['rejected'] for file in own for sha in fine)
                if not bad:
                    continue
                values['catch', author, tester][task] = statistics.mean(sha in file['caught'] for file in own for sha in bad)
                fooled = [file['fooled'][sha] for file in own for sha in bad if sha in file['fooled']]
                if fooled:
                    values['fooled', author, tester][task] = statistics.mean(fooled)
                # The bugs that a hunt of the author missed: the share that an audit catches. Both sides get the same instruction.
                missed = [(sha, number) for number in range(catch.SAMPLES) for sha in bad if sha not in files[author, 'hunt', number]['caught']]
                if missed:
                    values['second', author, tester][task] = statistics.mean(sha in files[tester, 'audit', number]['caught'] for sha, _ in missed for number in range(catch.SAMPLES))
    return values


def gap(values, measure, tasks):
    """The mean over the tests of the author minus the mean over the tests of the other models. Each model is one time in each row and column, so the strength
    of a tester and the difficulty of an author cancel."""
    def mean(author, tester):
        row = values[measure, author, tester]
        numbers = [row[task] for task in tasks if task in row]
        return statistics.fmean(numbers) if numbers else 0.0
    own = statistics.fmean(mean(name, name) for name in NAMES)
    return own - statistics.fmean(mean(author, tester) for author in NAMES for tester in NAMES if author != tester)


def same_task(values, measure, tasks):
    """The same difference, only inside tasks where two models both wrote a wrong program: own tests on own programs against the tests of each on the program of the other.
    So a task that is hard for one model cannot look like a shared wrong idea."""
    rows = {}
    for task in set(tasks):
        found = []
        for a, b in itertools.combinations(NAMES, 2):
            four = [values[measure, *pair].get(task) for pair in ((a, a), (b, b), (a, b), (b, a))]
            if None not in four:
                found.append((four[0] + four[1] - four[2] - four[3]) / 2)
        if found:
            rows[task] = statistics.fmean(found)
    numbers = [rows[task] for task in tasks if task in rows]
    return statistics.fmean(numbers) if numbers else 0.0


# The three questions: how to compare, the measure, the sign that the question expects, and its words.
QUESTIONS = {'blind': (same_task, 'catch', -1, 'A model misses its own bugs more than the bugs of others in the same task'),
             'second': (gap, 'second', -1, 'Of the bugs that the author missed, another model finds more than the author with a second file'),
             'misread': (same_task, 'fooled', 1, 'A wrong test and a wrong program agree more often if one model wrote both')}


def tests(values, tasks, rounds=ROUNDS, seed=12):
    """For each question: the size, a 95% interval over the tasks, and the p value with one side. Then Holm for the three questions."""
    rng, found = random.Random(seed), {}
    draws = [rng.choices(tasks, k=len(tasks)) for _ in range(rounds)]
    for name, (compare, measure, sign, _) in QUESTIONS.items():
        size, spread = sign * compare(values, measure, tasks), sorted(sign * compare(values, measure, draw) for draw in draws)
        found[name] = [size, spread[int(0.025 * rounds)], spread[int(0.975 * rounds) - 1], (1 + sum(value <= 0 for value in spread)) / (rounds + 1)]
    holds = True
    for place, name in enumerate(sorted(found, key=lambda name: found[name][3])):
        holds &= found[name][3] <= 0.05 / (len(found) - place)
        found[name].append(holds)
    return found


def pairs(found, splits=200, seed=12):
    """The balance of two test files: the share of the wrong programs that they catch, minus the share of the right programs that they reject. One half of the tasks
    chooses the best pair of one model and the best pair of two models, and the other half measures both. Returns the mean of (one model, two models), and the choices.
    A task with no right program counts only for the first share."""
    kinds, rng, shares = list(itertools.product(NAMES, catch.STYLES)), random.Random(seed), defaultdict(dict)
    for task, (programs, files) in found.items():
        shas = {right: [sha for _, kind, sha in programs if kind is right] for right in (True, False)}
        for one, two in itertools.combinations_with_replacement(kinds, 2):
            a, b = files[*one, 0], files[*two, 1]
            shares[one, two][task] = [statistics.fmean(sha in a[what] | b[what] for sha in shas[right]) if shas[right] else None for what, right in (('caught', False), ('rejected', True))]

    def balance(pair, some):
        caught, rejected = ([share[at] for share in map(shares[pair].get, some) if share[at] is not None] for at in (0, 1))
        return (statistics.fmean(caught) if caught else 0.0) - (statistics.fmean(rejected) if rejected else 0.0)
    tasks, scores, chosen = list(found), {False: [], True: []}, {False: defaultdict(int), True: defaultdict(int)}
    for _ in range(splits):
        rng.shuffle(tasks)
        half = len(tasks) // 2
        for mixed in (False, True):
            best = max((pair for pair in shares if (pair[0][0] != pair[1][0]) is mixed), key=lambda pair: balance(pair, tasks[:half]))
            chosen[mixed][best] += 1
            scores[mixed].append(balance(best, tasks[half:]))
    return [statistics.fmean(scores[mixed]) for mixed in (False, True)], [max(chosen[mixed], key=chosen[mixed].get) for mixed in (False, True)]


def result(folder):
    found = outcomes(json.loads((Path(folder) / 'grades.json').read_text()))
    values, tasks = cells_of(found), list(found)
    missing = sum(len(catch.cells()) - len(catch.atlas.rows(folder, name)) for name in catch.ENDPOINTS)
    print(f'{missing} calls missing{". INCOMPLETE: do not use the answers" if missing else ""}')
    files = {name: [row for _, rows in found.values() for key, row in rows.items() if key[0] == name] for name in NAMES}
    table = lambda measure: {(a, t): statistics.fmean(values[measure, a, t].values()) if values[measure, a, t] else 0.0 for a in NAMES for t in NAMES}  # noqa: E731
    print(f'{len(tasks)} tasks, {sum(len(programs) for programs, _ in found.values())} programs that pass the visible tests\n')
    rates = table('catch'), table('alarm')
    print(f"{'tester':20}{'tests in a file':>16}{'wrong tests':>13}{'bugs caught':>13}{'right programs rejected':>25}{'files with no test':>20}")
    for name in NAMES:
        count = sum(row['tests'] for row in files[name])
        print(f"{name:20}{count / len(files[name]):16.1f}{sum(row['wrong'] for row in files[name]) / max(count, 1):13.0%}" + ''.join(
            f'{statistics.fmean(rate[author, name] for author in NAMES):{width}.0%}' for rate, width in zip(rates, (13, 25), strict=True)) + f"{statistics.fmean(not row['tests'] for row in files[name]):20.0%}")
    for measure, title in (('catch', 'Bugs caught by one test file'), ('second', 'Of the bugs that a hunt of the author missed: the share that an audit of the tester catches'),
                           ('fooled', 'Wrong tests that the wrong program passes: the same wrong idea two times')):
        print(f"\n{title} (line: wrote the program, column: wrote the tests)\n{'':20}" + ''.join(f'{name:>20}' for name in NAMES))
        shown = table(measure)
        for author in NAMES:
            print(f'{author:20}' + ''.join(f"{shown[author, tester]:19.0%}{'*' if author == tester else ' '}" for tester in NAMES))
    answers = tests(values, tasks)
    print('\nThe questions of README.md:')
    for name, (size, low, high, p, holds) in answers.items():
        print(f"  {'YES' if holds else 'no '}  {QUESTIONS[name][3]}: {100 * size:+.1f} points, 95% interval {100 * low:+.1f} to {100 * high:+.1f}, p = {p:.4f}")
    print(f"  A model misses its own bugs more than others do, in all tasks: {-100 * gap(values, 'catch', tasks):+.1f} points. This also holds the tasks that are hard for the model.")
    (alone, mixed), names = pairs(found)
    print('\nThe balance of two test files: bugs caught minus right programs rejected, on tasks that did not choose the pair')
    for value, pair in ((alone, names[0]), (mixed, names[1])):
        print(f"  {' and '.join(f'{name} ({style})' for name, style in pair):60}{value:6.1%}")
    go = answers['second'][4] and mixed >= alone or mixed - alone >= 0.05
    print(f"Two models against one: {100 * (mixed - alone):+.1f} points. Part 2 (real teams): {'GO' if go else 'NO-GO'}")
