"""The numbers of the pictures on the documentation site (site/data.js). They come from the published records of the studies G7, G9 and G10.

    python tests/test_site.py     writes site/data.js
"""
import importlib
import importlib.util
import json
import math
import re
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'site/data.js'
sys.path[:0] = [str(ROOT), str(ROOT / 'studies/g9')]
posthoc = importlib.import_module('posthoc')
study, tribes = posthoc.study, posthoc.tribes
naming, simulate = tribes.naming, study.simulate
SPEC = importlib.util.spec_from_file_location('study_g10', ROOT / 'studies/g10/study.py')  # G9 has a module with the name study too.
g10 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g10)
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


if __name__ == '__main__':
    FILE.write_text(text())
    print(FILE.stat().st_size, 'bytes', Counter(len(world['rounds']) for world in data()['tribes'][0]))
