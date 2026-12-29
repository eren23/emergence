"""The numbers of the pictures (site/data.js) and of the pages of the documentation site. They come from the published records of the studies.

    python tests/test_site.py     writes site/data.js
"""
import contextlib
import importlib
import importlib.util
import io
import itertools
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
sys.path[:0] = [str(ROOT), *(str(ROOT / 'studies' / name) for name in ('g9', 'g12', 'g13', 'g14'))]
posthoc = importlib.import_module('posthoc')
study, tribes = posthoc.study, posthoc.tribes
naming, simulate = tribes.naming, study.simulate
SPEC = importlib.util.spec_from_file_location('study_g10', ROOT / 'studies/g10/study.py')  # G9 has a module with the name study too.
g10 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(g10)
witness, agree, team = (importlib.import_module(name) for name in ('witness', 'agree', 'team'))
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
        'pull': [{'words': pair, 'chance': [pulled(g10.player(model, 2), g10.PAIRS.index(pair)) for model in (GEMMA, g10.QWEN)]} for pair in g10.worlds.LISTS['lean'][0]],
        'groups': four_groups(),
        'agree': [{'who': who, 'right': round(equal - wrong, 1), 'wrong': round(wrong, 1), 'differ': round(100 - equal, 1)} for who, (equal, wrong) in same_function().items() if who in SHOWN],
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


READERS = {'gemma4-31b': 'Gemma', 'gpt-6-luna': 'GPT-6 Luna', 'deepseek-v4.1-flash': 'DeepSeek', 'hy4.1-flash': 'Hy'}  # The models of G13.
SHOWN = ('Gemma twice', 'GPT-6 Luna twice', 'Gemma and GPT-6 Luna')  # The rows of the picture.


def readings():
    """The readings of each text of G13: {model: [the class of each function]}. Class 0 is right, None is not clear."""
    rows = json.loads(lzma.open(ROOT / 'studies/g13/data/classes.json.xz').read()).values()
    return [agree.read_result.Text({name: list(own.values()) for name, own in row['class'].items()}, [], {}) for row in rows]


def same_function():
    """For two functions of one model or of two models of G13: in how many of 100 pairs they are equal, and in how many they are equal and wrong."""
    texts, found = readings(), {}
    for one, two in itertools.combinations_with_replacement(READERS, 2):
        wrong, equal, _ = (100 * statistics.fmean(column) for column in zip(*agree.pairs(texts, one, two), strict=True))
        found[f'{READERS[one]} twice' if one == two else f'{READERS[one]} and {READERS[two]}'] = equal, wrong
    return {who: found[who] for who in sorted(found, key=lambda who: (who not in SHOWN, 0 if who not in SHOWN else SHOWN.index(who)))}


def plain(name):
    """The name of a model with no space and no hyphen, so that "Qwen 3.8 27B" is a part of "qwen/qwen3.8-27b"."""
    return re.sub(r'[ -]', '', name.lower())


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
            count = f'{half:g}' if half == int(half) else f'between {math.floor(half)} and {math.ceil(half)}'
            self.assertIn(f"| {line['n']} | {count} | {100 * half / line['n']:.0f}% |", page)
        short = groups((record | {'r': 20} for record in study.g7_records() if record['feedback'] is True), 'main')
        self.assertIn(f'With 20 agents, it is {5 * simulate.c50({c: sum(group) / len(group) for c, group in short.items()}):.0f}% within 20 rounds', page)
        for row in data()['results']:
            self.assertRegex(page, rf"\| 1 in {row['contact']} \| {row['B']} \| {row['A']} \| {row['two']} \| {row['open']} \|")
        for row in data()['pull'][:1]:
            (back, there), (qwen_back, qwen_there) = row['chance']
            self.assertIn(f'| Gemma | {there}% | {back}% |\n| Qwen | {qwen_there}% | {qwen_back}% |', page)
        part = page.split('\n## Which word wins')[1].split('\n## ')[0]
        won = {name: f'{real} of {games}' for name, games, _, _, _, real in expected()}
        for name, form in (('A-lean', 'They won {} games'), ('B4', 'They agreed in {} games')):
            self.assertIn(form.format(won[name]), part)
        for name, form in (('C-mixed-open', 'free mixing | The word of Granite won {} |'), ('C-mixed-home', 'mostly at home | All groups agreed in {}. In 6'),
                           ('C-same-home', 'of Qwen, mostly at home | All groups agreed in {} |')):
            self.assertIn(form.format(won[name].removesuffix(' of 8')), part)
        _, games, _, low, high, _ = expected()[0]
        self.assertIn(f'a range for 12 results, such as {low} to {high} wins of {games}. All 12 are in their range', part)
        self.assertEqual([low <= real <= high for _, _, _, low, high, real in expected()], [True] * 12)
        table = re.findall(r'^\| ([\w.-]+) \| (\d+)% \| (\d+)% \| (\d+)% \|$', (ROOT / 'studies/g10/result.md').read_text(), re.M)
        self.assertEqual({name: [*map(int, shares)] for name, *shares in table}, likes())

    def test_site_the_winner_gives_up_its_word_less_often(self):
        """Fault: the page names another winner, provider or share than the games and the word map of G10, or its reason is wrong. Witness: the experiment files, the
        saved games and the map. Verdict: each row of the table is theirs, and in each row and for each word the winning side is the one that changes its word less often."""
        part = (ROOT / 'site/src/experiments.md').read_text().split('\n## Which word wins')[1].split('\n## ')[0]
        rows = re.findall(r'^\| (.+) \((\w+)\) \| (.+) \((\w+)\) \| (\d+ of \d+) \| (\d+)%, (\d+)% \|$', part, re.M)
        won, files = {name: f'{real} of {games}' for name, games, _, _, _, real in expected()}, {path.stem: config for path, config in g10.games()}
        self.assertEqual(len(rows), 6)
        for name, (winner, at, loser, by, games, less, more) in zip(('a-own', 'b1', 'b2', 'b3', 'd1', 'd2'), rows, strict=True):
            config = files[f'game-{name}']
            ends, pin = g10.endpoints(config, 2), config['pin']
            places = [pin.get('providers', {}).get(label, pin['provider']).split('/')[0].split('-')[0] for label in g10.worlds.LABELS[:2]]
            shares = [100 * g10.gives_in(g10.of_endpoint(end, 2))[2] for end in ends]
            self.assertTrue(plain(winner) in plain(ends[1]) and plain(loser) in plain(ends[0]), name)
            self.assertEqual((games, [by.lower(), at.lower()], [f'{share:.0f}' for share in shares]), (won[name.capitalize()], places, [more, less]), name)
            self.assertLess(shares[1], shares[0])
        gemma, qwen, *firm = (g10.gives_in(g10.player(model, 2)) for model in (GEMMA, g10.QWEN, 'openai/gpt-4o-mini', 'ibm-granite/granite-4.2-8b'))
        self.assertEqual((f'{100 * gemma[1]:.0f}', f'{100 * qwen[1]:.0f}', *(f'{100 * one[2]:.0f}' for one in firm)), ('0', '15', '2', '1'))
        for text in ('Gemma never changes its word, and Qwen does in 15% of the cases', 'gpt-4o-mini (2%) and Granite 4.2 8B (1%)'):
            self.assertIn(text, part)
        tastes = [g10.tastes(g10.load()[model])[0] for model in (GEMMA, g10.QWEN)]
        for row in data()['pull']:
            loser, winner = row['words']
            self.assertLess(sum(back for back, _ in row['chance']), sum(there for _, there in row['chance']))
            self.assertLess(sum(taste[winner] - taste[loser] for taste in tastes), 0)

    def test_site_the_checks_of_the_page_show_the_published_records(self):
        """Fault: the page shows other numbers than the studies G12 and G13. Witness: the saved grades. Verdict: each number of the tables and of the password example is what the records give."""
        page = (ROOT / 'site/src/experiments.md').read_text()
        same = same_function()
        share = {who: 100 * wrong / equal for who, (equal, wrong) in same.items()}
        for who, (equal, wrong) in same.items():
            self.assertIn(f'| {who} | {equal:.0f}% | {share[who]:.1f}% (', page)
            if who in SHOWN:
                self.assertIn(f'| {who} | {equal - wrong:.0f} | {wrong:.0f} | {100 - equal:.0f} |', page)
        texts, gemma = readings(), next(iter(READERS))
        single = [one for text in texts for one in text.readings[gemma]]
        mistakes = sum(row[0] > 0 for row in agree.pairs(texts, gemma, 'gpt-6-luna'))
        two, one = ([value for who, value in share.items() if ('twice' in who) == twice] for twice in (False, True))
        for form in (f'Of the functions of Gemma, {100 * sum(one not in (0, None) for one in single) / len(single):.1f}% are wrong',
                     f'If two functions of Gemma are equal, which a solver can prove, both are wrong in {share[SHOWN[0]]:.1f}% of the pairs', f'are equal, it is {share[SHOWN[2]]:.1f}%',
                     f'Gemma and GPT-6 Luna differ in {100 - same[SHOWN[2]][0]:.0f} of 100 pairs', f'mistakes in only {mistakes} of the {len(texts)} texts',
                     f'in {min(two):.0f} to {max(two):.0f}% of the pairs from two models, and in {min(one):.0f} to {max(one):.0f}% of the pairs from one model'):
            self.assertIn(form, page)
        rows, ends = re.findall(r'^  (\S+) +(\S+) +(\d+)% +([\d.]+)% +95% interval ([\d.]+)% to ([\d.]+)%,', (ROOT / 'studies/g13/data/result.txt').read_text(), re.M), {}
        for first, second, equal, wrong, low, high in rows:
            who = f'{READERS[first]} twice' if first == second else f'{READERS[first]} and {READERS[second]}'
            self.assertIn(f'| {who} | {equal}% | {wrong}% ({low} to {high}) |', page)
            ends[who] = float(low), float(high)
        clear = [who for who in ends if ' and ' in who and ends[who][1] < min(ends[f'{name} twice'] for name in who.split(' and '))[0]]
        self.assertEqual((len(rows), clear), (10, ['Gemma and GPT-6 Luna', 'Gemma and DeepSeek']))
        self.assertIn('Only the mixes of Gemma with GPT-6 Luna and with DeepSeek are clearly better than the better model alone.', page)
        for who, value in share.items():
            if ' and ' in who:
                self.assertLess(value, min(share[f'{name} twice'] for name in who.split(' and ')), who)
        grades = {name: json.loads(lzma.open(ROOT / f'studies/g12/data/{name}.json.xz').read()) for name in ('grades', 'witness')}
        tests = [passed for files in grades['grades'].values() for own in files.values() for passed in own['reference'].values()]
        self.assertEqual(round(len(tests) / tests.count(False)), 8)
        rows = witness.shares(grades['witness'])
        for who, wrote in (('Of the four models that wrote the tests', True), ('Of four other models', False)):
            own = [row for row in rows if (row[1] in witness.catch.TESTERS) is wrote]
            who += f' ({len({row[0] for row in own})} tasks)'
            self.assertIn('| {} | All | {:.0%} | {:.0%} |\n| | Only tests that most of the three programs pass | {:.0%} | {:.0%} |'.format(who, *witness.rates(own, 'none'), *witness.rates(own, 'others')), page)
        right = [one['sha'] for one in witness.catch.bank()['task048']['programs'] if one['right']]
        passed = [grades['witness']['task048']['deepseek-v4-flash audit'][sha]['test_digit_and_special_combined'] for sha in right]
        self.assertIn(f'All {passed.count(False)} right programs', page)
        self.assertNotIn(True, passed)

    def test_site_the_money_table_is_what_the_study_prints(self):
        """Fault: the page shows another share, price or interval than G14. Witness: the output of team.py on the saved grades. Verdict: each number of the page is in it."""
        page, saved = (ROOT / 'site/src/experiments.md').read_text(), ROOT / 'studies/g14/data'
        new = team.load(saved / 'new.json.xz')
        right, calls = (statistics.fmean(column) for column in zip(*(task.simple(team.CHEAP[:1]) for task in new.values()), strict=True))
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            team.money(new, str(saved / 'new-six.json.xz'))
            team.rest(team.load(saved / 'new-grades.json.xz'))
        self.assertIn(f"| Gemma, and the expensive model if a visible test fails | {right:.1%} | {team.COST[team.CHEAP[0]] + calls * team.COST[team.STRONG]:.2f} USD |", page)
        for said, shown in (('gemma4-31b 53.9% for 0.53 USD', '| Gemma for every task | 53.9% | 0.53 USD |'),
                            ('gpt56sol 88.9% for 30.97 USD', '| The expensive model for every task | 88.9% | 30.97 USD |'),
                            ('79.9% right for 15.24 USD, against chance for the same money +4.5', '| The comparison of three programs | 79.9% | 15.24 USD |'),
                            ('80.5% right for 15.63 USD, against chance for the same money +4.9', '| The simpler rule | 80.5% | 15.63 USD |'),
                            ('only the visible tests +3.4 points, 95% interval +2.0 to +4.8', 'adds 3.4 points to the simpler rule at the same use of the expensive model (95% interval: 2.0 to 4.8, on 54 tasks)'), ('on 54 tasks', 'For 54 tasks'),
                            ('79.9% right', 'but 80% of the programs are right, not 89%'), ('gpt56sol 88.9%', 'but 80% of the programs are right, not 89%'),
                            ('116 tasks', 'On 116 other tasks'), ('+2.2 points, 95% interval -0.2 to +4.7', '+2.2 points (95% interval: −0.2 to +4.7)')):
            self.assertIn(said, printed.getvalue())
            self.assertIn(shown, page)

    def test_site_the_code_of_the_guide_is_the_code_of_the_examples(self):
        """Fault: the guide shows code that no example has. Witness: my_tasks.py and two_writers.py. Verdict: each part of a Python block is a part of one of them, and `...` marks a gap."""
        code = [re.sub(r'\n\n+', '\n\n', path.read_text()) for path in (ROOT / 'examples/external/my_tasks.py', ROOT / 'examples/two_writers/two_writers.py')]
        parts = [part.strip('\n') for block in re.findall(r'^```python\n(.+?)^```$', (ROOT / 'site/src/your-own.md').read_text(), re.M | re.S) for part in re.split(r'^ +\.\.\.\n|\n\n', block, flags=re.M)]
        self.assertGreater(len(parts), 5)
        for part in parts:
            self.assertTrue(any(part in text for text in code), part)

    def test_site_the_pages_have_each_study_no_talk_and_no_dead_link(self):
        """Fault: a study has no entry, a page talks about itself or about the work of its authors, or a link has no target. Witness: the folders and the
        headings of the repository. Verdict: the table of the Experiments page links to each study, no page has a word of the list, and each link has its file and its heading."""
        pages = {path.name: path.read_text() for path in (ROOT / 'site/src').glob('*.md')}
        for folder in (ROOT / 'studies').glob('g*'):
            self.assertIn(f'emergence/tree/main/studies/{folder.name})', pages['experiments.md'].split('\n## ')[0])
        for name, page in pages.items():
            self.assertEqual(re.findall(r"\b(?:we|our|ours|us|this page|next page|next section|next experiment|short version|click)\b", page, re.I), [], name)
            links = [(ROOT / path, place) for path, place in re.findall(r'github\.com/eren23/emergence/(?:tree|blob)/main/([^)"#\s]+)(?:#([\w-]+))?', page)]
            links += [(ROOT / 'site/src' / path, place) for path, place in re.findall(r'\]\((\w[\w-]*\.md)(?:#([\w-]+))?\)', page)]
            links += [(ROOT / path, place) for path, place in [('README.md', place) for place in re.findall(r'github\.com/eren23/emergence#([\w-]+)', page)]]
            links += [(ROOT / 'site/src' / name, place) for place in re.findall(r'\]\(#([\w-]+)\)', page)]
            for path, place in links:
                self.assertTrue(path.exists(), f'{name}: {path}')
                if place:
                    self.assertIn(place, [re.sub(r'[^\w -]', '', line.lstrip('# ').lower()).replace(' ', '-') for line in path.read_text().splitlines() if line.startswith('#')], name)


if __name__ == '__main__':
    FILE.write_text(text())
    print(FILE.stat().st_size, 'bytes', Counter(len(world['rounds']) for world in data()['tribes'][0]))
