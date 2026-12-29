"""The numbers of the pictures on the documentation site (site/data.js). They come from the published records of the studies G7, G9, G10, G12 and G13.

    python tests/test_site.py     writes site/data.js
"""
import importlib
import importlib.util
import json
import lzma
import math
import re
import statistics
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'site/data.js'
sys.path[:0] = [str(ROOT), str(ROOT / 'studies/g9'), str(ROOT / 'studies/g12'), str(ROOT / 'studies/g13')]
posthoc = importlib.import_module('posthoc')
study, tribes = posthoc.study, posthoc.tribes
naming, simulate = tribes.naming, study.simulate
SPEC = importlib.util.spec_from_file_location('study_g10', ROOT / 'studies/g10/study.py')  # G9 has a module with the name study too.
g10 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g10)
witness, agree = importlib.import_module('witness'), importlib.import_module('agree')
SIZES = {20: 'main', 50: 'n50', 100: 'n100', 200: 'n200'}  # The run of study G7 for each group size.


def partners(pairs, n):
    """The partner of each player of a round, as one letter for each player."""
    found = [''] * n
    for one, other in pairs:
        found[one], found[other] = chr(97 + other), chr(97 + one)
    return ''.join(found)


def data():
    worlds, g7 = posthoc.worlds(), [record for record in study.g7_records() if record['feedback'] is True]
    seed = {row['id']: row['task']['seed'] for row in [*tribes.ROWS, *naming.ROWS]}
    words = {row['id']: row['task']['words'] for row in [*tribes.ROWS, *naming.ROWS]}
    counts = study.count(worlds)
    return {
        'tribes': [[
            {'contact': contact(worlds, seed, world['home']), 'both': tribes.outcome(world) == 'two',
             'rounds': [plays if words[task][1] == 'kib' else plays.translate(str.maketrans('AB', 'BA')) for plays in world['rounds']],
             'partners': [partners(tribes.pairs(seed[task], round, 20, 10, world['home']), 20) for round in range(45)]}
            for world in worlds if world['task_id'] == task and world['home'] in (0, 70, 90)] for task in ('tribes-1-3-a', 'tribes-1-3-b')],
        'stubborn': [
            {'c': record['c'], 'changed': naming.flipped(record), 'rounds': record['rounds'],
             'partners': [partners(naming.schedule(seed['naming-3-a'], round, 20)[0], 20) for round in range(record['r'])]}
            for record in sorted(g7, key=lambda record: record['c']) if (record['run'], record['task_id']) == ('main', 'naming-3-a') and record['c'] in (2, 5)],
        'results': [{'contact': contact(worlds, seed, home), **{key: counts[home][key] for key in ('B', 'two', 'A', 'open')}} for home in counts],
        'likes': likes(),
        'pull': [{'words': pair, 'chance': [pulled(g10.player(model, 2), g10.PAIRS.index(pair)) for model in (GEMMA, g10.QWEN)]} for pair in g10.worlds.LISTS['lean'][0]],
        'games': expected(),
        'groups': four_groups(),
        'agree': [{'who': who, 'right': round(equal - wrong, 1), 'wrong': round(wrong, 1), 'differ': round(100 - equal, 1)} for who, equal, wrong in same_function()],
        'curve': [{'n': n, 'points': [[c, sum(group), len(group)] for c, group in sorted(groups(g7, run).items())]} for n, run in SIZES.items()],
    }


def contact(worlds, seed, home):
    """One in how many meetings is between the two groups, over all games of a home preference."""
    met = [(one < 10) != (other < 10) for world in worlds if world['home'] == home
           for round in range(world['r']) for one, other in tribes.pairs(seed[world['task_id']], round, 20, 10, home)]
    return round(len(met) / sum(met))


GEMMA = f'{g10.GEMMA}@primeintellect/fp8'  # The endpoint of the games.
MADE_UP = {'short', 'middle', 'long'}


def likes():
    """For each model of the map, how often it picks a common word, a rare word and a digit over a made-up word, in percent. No memory, temperature 1."""
    found = {}
    for model, rows in g10.load().items():
        shares = defaultdict(list)
        for row in rows:
            if row['kind'] == 'two':
                kinds = [g10.words.KIND[word] for word in row['shown']]
                for at in (0, 1):
                    if kinds[at] in ('common', 'rare', 'digit') and kinds[1 - at] in MADE_UP:
                        one, other = row['logs'][g10.T1][at], row['logs'][g10.T1][1 - at]
                        shares[kinds[at]].append(1 / (1 + math.exp(other - one)))
        if '@' not in model:  # The second endpoint of Gemma has its own complete map.
            found[model.split('/')[1]] = [round(100 * sum(shares[kind]) / len(shares[kind])) for kind in ('common', 'rare', 'digit')]
    return found


def pulled(two, at):
    """The chance in percent that a player changes to the first and to the second word of a pair. It played only the other word in its
    last 3 games. Its last two partners played this word, and the one before did not."""
    chance = two.chance[at].mean(1)
    return [round(100 * float(1 - chance[0b111010])), round(100 * float(chance[0b000101]))]


def four_groups():
    """One game with four groups for each setup of G10, as one string of plays for each player. An option is the number of the group that started with it."""
    chosen = {('c1', 'i0p'): 'worlds-own-5', ('c1', 'i80p'): 'worlds-own-5', ('c2', 'i80p'): 'worlds-own-4'}
    return [next([''.join(plays) for plays in zip(*row['rounds'], strict=True)] for row in g10.saved()
                 if (row['file'], row['task']) == (file, task) and row['arrangement'].endswith(home)) for (file, home), task in chosen.items()]


def expected():
    """Each registered count of G10 as [name, games, the expected count, the low and the high end of the band, the real count or None]."""
    known, played = json.loads((g10.DATA / 'predictions.json').read_text())['counts'], {(row['file'], row['arrangement'], row['task']): row['outcome'] for row in g10.saved()}
    counts, files = g10.tally(played), {file for file, *_ in played}
    return [[name, known[name]['games'], known[name]['mean'], *known[name]['band'], counts[name][0] if g10.COUNTS[name][0] in files else None] for name in g10.COUNTS]


def same_function():
    """For two functions of one model or of two models of G13: [the models, in how many of 100 texts they are the same, and in how many they are the same and wrong]."""
    rows = json.loads(lzma.open(ROOT / 'studies/g13/data/classes.json.xz').read()).values()
    texts, found = [agree.read_result.Text({name: list(own.values()) for name, own in row['class'].items()}, [], {}) for row in rows], []
    for who, one, two in (('gemma and gemma', 'gemma4-31b', 'gemma4-31b'), ('luna and luna', 'gpt-6-luna', 'gpt-6-luna'), ('gemma and luna', 'gemma4-31b', 'gpt-6-luna')):
        wrong, equal, _ = (100 * statistics.fmean(column) for column in zip(*agree.pairs(texts, one, two), strict=True))
        found.append([who, equal, wrong])
    return found


def groups(records, run):
    """For each count of stubborn players of a run, if each group changed its word."""
    found = {}
    for record in records:
        if record['run'] == run:
            found.setdefault(record['c'], []).append(naming.flipped(record))
    return found


def text():
    return '// tests/test_site.py writes this file from the published records. Do not edit it.\nconst LAB = ' + json.dumps(data(), separators=(',', ':')) + ';\n'


class SiteTests(unittest.TestCase):
    def test_site_the_pictures_show_the_published_records(self):
        """Fault: a picture shows other numbers than the studies. Witness: site/data.js against the records. Verdict: the file is what the
        records give, and half of the groups change at the published counts of the page."""
        self.assertEqual(FILE.read_text(), text())
        page = (ROOT / 'site/src/experiments.md').read_text()
        for line in data()['curve']:
            half = simulate.c50({c: changed / total for c, changed, total in line['points']})
            self.assertIn(f"| {line['n']} | {round(half, 1):g} | {100 * half / line['n']:.0f}% |", page)
        for row in data()['results']:
            self.assertRegex(page, rf"\| 1 in {row['contact']} \| {row['B']} \| {row['A']} \| {row['two']} \| {row['open']} \|")
        table = re.findall(r'^\| [^|]+ \| [^|]+ \| ([\d.]+) of (\d+) \| (\d+) to (\d+) \| (.+) \|$', page, re.M)
        self.assertEqual(sorted(table), sorted((f'{mean:g}', str(games), str(low), str(high), 'not played yet' if real is None else str(real)) for _, games, mean, low, high, real in expected()))
        for row in data()['pull'][:1]:
            (back, there), (qwen_back, qwen_there) = row['chance']
            self.assertIn(f'| gemma | {there}% | {back}% |\n| qwen | {qwen_there}% | {qwen_back}% |', page)
        liked, moved = dict(re.findall(r'^\| ([\w.-]+) \| (\d+)% \|$', page, re.M)), re.findall(r'^\| ([\w.-]+) \| (\d+)% \| (\d+)% \|$', page.split('### Is it true')[1], re.M)
        self.assertEqual((len(liked), len(moved)), (6, 6))
        for name, share in liked.items():
            self.assertIn(int(share), [shares[0] for model, shares in likes().items() if model.startswith(name)])
        for name, *shares in moved:
            model = GEMMA if name == 'gemma' else g10.QWEN if name == 'qwen' else next(model for model in g10.load() if name in model)
            self.assertEqual([f'{100 * chance:.0f}' for chance in g10.gives_in(g10.player(model, 2))[1:3]], shares, name)

    def test_site_the_checks_of_the_page_show_the_published_records(self):
        """Fault: the page shows other numbers than the studies G12 and G13. Witness: the saved grades. Verdict: each number of the tables and of the password example is what the records give."""
        page = (ROOT / 'site/src/experiments.md').read_text().split('## 5. ')[1]
        for who, equal, wrong in same_function():
            self.assertIn(f'| {who} | {equal - wrong:.0f} | {wrong:.0f} | {100 - equal:.0f} |', page)
            self.assertIn(f"| {who.replace('luna', 'gpt-6-luna')} | {equal:.0f}% | {100 * wrong / equal:.1f}% (", page)
        self.assertIn(f'In {100 - same_function()[2][1]:.0f} of 100 pairs the two functions differ', page)
        grades = {name: json.loads(lzma.open(ROOT / f'studies/g12/data/{name}.json.xz').read()) for name in ('grades', 'witness')}
        tests = [passed for files in grades['grades'].values() for own in files.values() for passed in own['reference'].values()]
        self.assertEqual(round(len(tests) / tests.count(False)), 8)
        rows = [row for row in witness.shares(grades['witness']) if row[1] not in witness.catch.TESTERS]
        for name, kind in (('all of them', 'none'), ('only tests that most of the other programs pass', 'others')):
            self.assertIn('| {} | {:.0%} | {:.0%} |'.format(name, *witness.rates(rows, kind)), page)
        right = [one['sha'] for one in witness.catch.bank()['task048']['programs'] if one['right']]
        passed = [grades['witness']['task048']['deepseek-v4-flash audit'][sha]['test_digit_and_special_combined'] for sha in right]
        self.assertIn(f'All {passed.count(False)} right programs', page)
        self.assertNotIn(True, passed)


if __name__ == '__main__':
    FILE.write_text(text())
    print(FILE.stat().st_size, 'bytes', Counter(len(world['rounds']) for world in data()['tribes'][0]))
