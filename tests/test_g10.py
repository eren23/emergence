"""Check the folder of study G10 (studies/g10/README.md) with stub models only: the words, the cells of the word map and their chances,
the checks, the stop at the spend limit, and the game with any number of groups and words."""
import asyncio
import contextlib
import hashlib
import importlib
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lab import drive as driver, glue, tasks
from lab.local import stub

ROOT = Path(__file__).resolve().parents[1]
sys.path[len(sys.path):] = [str(ROOT / 'studies/g10'), str(ROOT / 'studies/g9')]
atlas, tribes = importlib.import_module('atlas'), importlib.import_module('tribes')
study = importlib.import_module('study')
del sys.modules['study']  # Study G9 has a module with this name too, and its tests can run in the same process.
worlds, words, naming = atlas.worlds, atlas.words, atlas.naming
MODEL = 'mistralai/mistral-nemo'


def task(options, seed=1):
    return {'id': f'worlds-test-{seed}', 'words': options, 'seed': seed}


def trial(name, row, model, rounds):
    """Run one trial of the lab driver with a function of (agent, prompt) as the model. Return the selected answer."""
    n = int(re.search(r'n(\d+)', name)[1])
    with patch.dict(tasks.EXTRA, {'worlds': worlds}), patch.object(worlds, 'ROWS', [{'id': row['id'], 'family': 'worlds', 'prompt': json.dumps(row), 'task': row}]):
        chosen = next(t for t in tasks.load('worlds') if t.id == row['id'])
        made = getattr(worlds, name)(calls=n * rounds, tokens=n * rounds * 2400)
        return json.loads(tasks.select(chosen, asyncio.run(driver.drive(made, chosen, stub(model), None, lambda row: None))))


def taste(word):
    return hashlib.sha256(word.encode()).digest()[0] / 255


def fond(agent, prompt):
    """A player that likes some words more than others. It adds this taste to the count of each word in its memory."""
    shown = re.search(r'list: (.*)\.', prompt)[1].split(', ')
    plays = Counter(re.findall(r'(?:You|Partner): (\w+)\.', prompt))
    return max(shown, key=lambda word: 0.9 * plays[word] + 2 * taste(word))


class WordMapTests(unittest.TestCase):
    def test_G10_each_list_has_different_first_letters(self):
        """Fault: two words of one list share the first letter, so a first token does not name its word. Or a word comes less often than
        the others. Witness: all cells and the private words of 200 players. Verdict: no shared first letter, and each word is in 24 lists of two."""
        found = atlas.cells()
        for shown in [cell[1] for cell in found.values()] + [worlds.private(seed, index, 8) for seed in range(10) for index in range(20)]:
            self.assertEqual(len({word[0].lower() for word in shown}), len(shown), shown)
        two = [cell[1] for cell in found.values() if cell[0] == 'two']
        self.assertEqual(set(Counter(word for shown in two for word in shown).values()), {24})
        self.assertEqual(Counter(two), Counter(shown[::-1] for shown in two))
        self.assertEqual(found, atlas.cells())

    def test_G10_the_patterns_are_all_ways_to_repeat_words(self):
        """Fault: a pattern is missing, so the simulation has no chance for a memory. Witness: the Bell and the Stirling numbers for 6 plays."""
        self.assertEqual((len(atlas.patterns(6, 2)), len(atlas.patterns(6, 4)), len(atlas.patterns(6, 8))), (32, 187, 203))
        self.assertEqual(len(set(atlas.patterns(6, 8))), 203)

    def test_G10_known_answers_of_the_chances(self):
        """Fault: a token with a space or a capital goes to no word, two tokens of one word do not add up, or the temperature is wrong.
        Witness: a list of tokens with known chances. Verdict: the chances of the words, the rest, and the squares at temperature 0.5."""
        top = [['k', math.log(0.4)], [' K', math.log(0.2)], ['rop', math.log(0.2)], ['**', math.log(0.1)], ['', math.log(0.05)]]
        named, rest = atlas.chances(['kib', 'rop'], top)
        self.assertAlmostEqual(named['kib'], 0.75)
        self.assertAlmostEqual(rest, 0.15 / 0.95)
        named, _ = atlas.chances(['kib', 'rop'], top, 0.5)
        self.assertAlmostEqual(named['kib'], 0.20 / 0.24)
        self.assertAlmostEqual(atlas.chances(['kib', 'zav'], top)[0]['zav'], 0.05 / 0.65)  # Not in the list: the last chance is its limit.

    def test_G10_the_map_stops_at_the_spend_and_resumes(self):
        """Fault: the map goes on over its spend limit, a cut last line breaks the resume, or a call runs two times. Witness: a dry run
        with a limit, a cut line, and a second run. Verdict: the first run ends early, and then each cell has one row."""
        found, one = atlas.cells(), {}
        one[MODEL] = dict(list(found.items())[:600])

        async def call(model, cell):
            return atlas.stub(model, cell)
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            ends = asyncio.run(atlas.measure(folder, one, 300 * 80 * 0.03e-6, call))
            self.assertIn('is at the limit', ends['all'])
            self.assertLessEqual(len(atlas.rows(folder, MODEL)), 300 + atlas.WIDTH)
            with atlas.path(folder, MODEL).open('a') as file:
                file.write('{"id": "cut')
            done = {row['id'] for row in atlas.rows(folder, MODEL)}
            self.assertEqual(asyncio.run(atlas.measure(folder, {MODEL: {key: cell for key, cell in one[MODEL].items() if key not in done}}, 1, call)), {})
            kept = atlas.rows(folder, MODEL)
            self.assertEqual(Counter(row['id'] for row in kept), Counter(list(one[MODEL])))
            self.assertTrue(all(holds for _, holds in atlas.checks(kept, MODEL).values()), atlas.checks(kept, MODEL))
            unsure = [{**row, 'top': [[token, max(value, -4)] for token, value in row['top'] if not token.startswith(row['shown'][-1][:2])]} for row in kept]
            self.assertFalse(atlas.checks(unsure, MODEL)['all chances known with no memory'][1])
            for change, rule in (({'provider': 'Other'}, 'provider'), ({'reasoning': 9}, 'no reasoning'), ({'cost': 1}, 'price'), ({'text': 'hello'}, 'valid replies')):
                failed = [name for name, (_, holds) in atlas.checks([{**row, **change} for row in kept], MODEL).items() if not holds]
                self.assertIn(rule, failed)
            swapped = [{**row, 'text': next(word for word in row['shown'] if word != row['text'])} for row in kept]
            self.assertFalse(atlas.checks(swapped, MODEL)['replies against chances (z)'][1])


    def test_G10_one_model_at_many_providers(self):
        """Fault: two providers share a file, or a call goes to the wrong endpoint. Witness: the request and the file of each endpoint.
        Verdict: each request names the model of the map and its own endpoint, and each file is different."""
        self.assertEqual(len({atlas.path('x', name) for name in atlas.ENDPOINTS}), len(atlas.ENDPOINTS))
        for name, (tag, *_) in atlas.OTHERS.items():
            sent, found = atlas.request(name, ('two', ('kib', 'rop'), ())), atlas.place_cells(name)
            self.assertIn(sent['model'], atlas.MODELS)
            self.assertEqual(sent['extra_body']['provider']['order'], [tag])
            self.assertEqual(len(found), len(atlas.cells()) if name in atlas.WHOLE else 640)


    def test_G10_a_bad_endpoint_or_connection_does_not_stop_the_others(self):
        """Fault: too many open connections, no retry of a dropped one, or the refusal of one provider ends all calls. This stopped the first
        paid start. Witness: a local HTTP server that drops each fifth call, sends 429, and refuses one endpoint with a plain 403.
        Verdict: all other cells have one row, and at most OPEN connections. A 403 for a spent budget stops everything."""
        good, bad = list(atlas.OTHERS)[:2]
        live, peak, count, budget = [0], [0], [0], [False]

        async def handle(reader, writer):
            live[0] += 1
            peak[0] = max(peak[0], live[0])
            with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
                while True:
                    head = (await reader.readuntil(b'\r\n\r\n')).decode().lower()
                    sent = json.loads(await reader.readexactly(int(re.search(r'content-length: (\d+)', head)[1])))
                    count[0] += 1
                    if count[0] % 5 == 0:
                        break
                    code, reply = 200, {'id': 'x', 'object': 'chat.completion', 'created': 1, 'model': sent['model'], **atlas.stub(good, ('two', ('kib', 'rop'), ()))}
                    if budget[0]:
                        code, reply = 403, {'error': {'code': 403, 'message': 'spent', 'metadata': {'limit_source': 'openrouter_key_limit'}}}
                    elif sent['provider']['order'] == [atlas.OTHERS[bad][0]]:
                        code, reply = 403, {'error': {'code': 403, 'message': 'not in this region'}}
                    elif count[0] % 7 == 0:
                        code, reply = 429, {'error': {'code': 429, 'message': 'slow down'}}
                    text = json.dumps(reply).encode()
                    writer.write(f'HTTP/1.1 {code} X\r\nContent-Type: application/json\r\nContent-Length: {len(text)}\r\n\r\n'.encode() + text)
                    await writer.drain()
            live[0] -= 1
            writer.close()

        async def run(folder, todo):
            server = await asyncio.start_server(handle, '127.0.0.1', 0)
            address = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/api/v1'
            with patch.dict(os.environ, {'G10_URL': address, 'OPENROUTER_API_KEY': 'none'}), patch.object(atlas, 'OPEN', 6), \
                    patch.object(atlas.random, 'random', lambda: -0.5):  # No wait before a new try.
                return await atlas.passes(folder, todo, 1, atlas.live(), lambda name: {key: cell for key, cell in todo[name].items() if key not in {row['id'] for row in atlas.rows(folder, name)}})
        with tempfile.TemporaryDirectory() as folder:
            cells = {f'two-{number}': ('two', ('kib', 'rop'), ()) for number in range(60)}
            ends = asyncio.run(run(folder, {good: cells, bad: cells}))
            self.assertEqual(sorted(row['id'] for row in atlas.rows(folder, good)), sorted(cells), ends)
            self.assertEqual(list(ends), [bad])
            self.assertIn('not in this region', ends[bad])
            self.assertLessEqual(peak[0], 7)
            budget[0] = True
            self.assertIn('spent', asyncio.run(run(folder, {good: {'more': cells['two-0']}}))['all'])
        for status, body, means in ((401, {}, 'stop'), (402, {}, 'stop'), (402, {'metadata': {'limit_source': 'openrouter_in_flight_budget'}}, 'again'),
                                    (403, None, 'refused'), (400, {}, 'refused'), (404, {}, 'refused'), (429, {}, 'again'), (502, {}, 'again')):
            self.assertEqual(atlas.verdict(status, body), means, status)


class WorldsTests(unittest.TestCase):
    def test_G10_two_groups_and_two_words_are_the_game_of_G9(self):
        """Fault: the larger game is another game, so its results do not compare with G9. Witness: the pairs and the prompts of G9.
        Verdict: the same pairs for each home preference, and the same text of a call."""
        for home in (0, 60, 90, 100):
            for round in range(30):
                self.assertEqual(worlds.pairs(5, round, 20, 2, home), tribes.pairs(5, round, 20, 10, home))
        memory = [['kib', 'rop'], ['rop', 'rop'], ['kib', 'kib']]
        self.assertEqual(worlds.prompt(['rop', 'kib'], memory), naming.prompt(['rop', 'kib'], memory))
        self.assertIn('from this list: a, b, c, d.\n', worlds.prompt(['a', 'b', 'c', 'd'], memory))

    def test_G10_each_player_starts_on_the_word_of_its_group(self):
        """Fault: a group starts on another option or uses another model, or a private word reaches another player. Witness: the prompts of
        round 1 and of round 2. Verdict: the start word fills the memory, and the partner word is a word of the player."""
        for name in ('g4n8w5h3i0', 'g4n8w5h3i0p'):
            prompts, row = {}, task(['rop', 'kib', 'zav', 'mep', 'dax'])
            trial(name, row, lambda agent, prompt: prompts.setdefault(agent, []).append(prompt) or re.search(r'list: (\w+)', prompt)[1], 3)
            agents = getattr(worlds, name)(calls=24, tokens=24 * 2400).agents
            self.assertEqual([agents[f'p{index:02d}'].model for index in range(8)], ['', '', 'b', 'b', 'c', 'c', 'd', 'd'])
            for index in range(8):
                own = worlds.private(1, index, 5) if name.endswith('p') else row['words']
                first, second = prompts[f'p{index:02d}'][:2]
                self.assertEqual(first.count(f'You: {own[index // 2]}. Partner: {own[index // 2]}. Score.'), 3)
                self.assertEqual(set(re.search(r'list: (.*)\.', second)[1].split(', ')), set(own))
                self.assertLessEqual(set(re.findall(r'Partner: (\w+)', second)), set(own))
        self.assertGreater(len({tuple(worlds.private(1, index, 5)) for index in range(8)}), 6)

    def test_G10_a_taste_for_a_word_helps_only_a_shared_word(self):
        """Fault: with private words a taste still helps one option. Witness: 40 games of players that like some words more, with shared
        and with private words, and each option starts each group equally often. Verdict: shared, the liked word has most plays in
        each game. Private, no option wins more than its luck allows."""
        options, wins = ['kib', 'rop'], {False: Counter(), True: Counter()}
        liked = max(options, key=taste)
        for seed in range(40):
            row = task(options[::1 if seed % 2 else -1], seed)
            for own in (False, True):
                last = trial('g2n20w2h3i0' + 'p' * own, row, fond, 15)['rounds'][-1]
                wins[own][row['words'][last.count('1') > 10] if last.count('1') != 10 else 'even'] += 1
        self.assertEqual(wins[False], {liked: 40})
        self.assertLess(abs(wins[True]['kib'] - wins[True]['rop']), 3.5 * 40 ** 0.5, wins)
        self.assertGreater(min(wins[True]['kib'], wins[True]['rop']), 3, wins)

    def test_G10_known_answers_of_the_outcome(self):
        """Fault: a group with no clear word counts as decided, or an invalid play as another word. Witness: records with known shares."""
        def record(*rounds):
            return {'task_id': 'x', 'g': 2, 'n': 20, 'w': 3, 'h': 3, 'home': 0, 'private': False, 'r': 3, 'rounds': list(rounds)}
        for plays, outcome in (('0' * 10 + '1' * 10, '01'), ('2' * 20, '22'), ('0' * 8 + '22' + '1' * 7 + '000', '0-'), ('x' * 20, '01')):
            self.assertEqual(worlds.outcome(record(plays, plays, plays)), outcome)
        self.assertEqual(worlds.evaluate({'id': 'x'}, record(*['2' * 20] * 3)), {'passed': True, 'outcome': '22', 'invalid': 0})
        self.assertRaisesRegex(ValueError, 'a cut record: 2 of 3', worlds.validate, {'id': 'x'}, record('0' * 20, '0' * 20))
        self.assertRaisesRegex(ValueError, 'n plays', worlds.validate, {'id': 'x'}, record('3' * 20, '0' * 20, '0' * 20))


class StudyTests(unittest.TestCase):
    def test_G10_the_simulation_plays_the_game_of_the_lab(self):
        """Fault: the simulation and the lab disagree about the pairs, the orders, the private words, the memory or the outcome. Then the
        predictions are about another game. Witness: the games of three arrangements, played by the driver with replies from the chances
        of the map, and simulated. Verdict: the share of each option in each round is the same, and the outcomes are as frequent."""
        for name, models, rounds, copies in (('g2n20w2h3i60', [study.QWEN, f'{study.GEMMA}@primeintellect/fp8'], 12, 60), ('g2n20w2h3i0p', [study.QWEN, 'minimax/minimax-m3'], 12, 60),
                                             ('g4n8w4h3i80p', [study.QWEN, study.GEMMA, 'ibm-granite/granite-4.2-8b', 'openai/gpt-4o-mini'], 12, 60)):
            g, n, w, _, home, own = study.shape('worlds:' + name)
            row, rng = task(['rop', 'kib'], 7), study.np.random.default_rng(1)
            real = [trial(name, row, lambda agent, prompt: study.said(models[int(agent[1:]) * g // n], prompt, rng), rounds)['rounds'] for _ in range(copies)]
            real = study.np.array([[list(map(int, plays)) for plays in game] for game in real])
            made = study.simulate([study.of_endpoint(model, w) for model in models], row, n, w, home, rounds, own, 1500, rng, spread=False)
            for option in range(w):
                one, other = (real == option).mean(0), (made == option).mean(0)
                z = (one - other) / study.np.sqrt(study.np.maximum(other * (1 - other), 0.01) / copies)
                self.assertLess(abs(z.mean()), 0.35, (name, option))  # Each player and round.
                self.assertLess((z ** 2).mean(), 1.5, (name, option))

    def test_G10_the_lab_accepts_each_game_file(self):
        """Fault: the lab refuses a game file, so the paid run ends before its first game, or a group gets another endpoint than in the
        predictions. Witness: the plan of the lab for each file. Verdict: the games of the study, and for each group the model and the provider."""
        for path, config in study.games():
            plan, chosen, _ = glue.read_plan(path, 'docker')
            self.assertEqual([(name, row.id) for name in config['arrangements'] for row in chosen], [(name, row['id']) for name, row in study.trials(config)])
            groups = study.shape(config['arrangements'][0])[0]
            for label, name in zip(worlds.LABELS, study.endpoints(config, groups), strict=False):
                seen = glue.of_label(plan, label)
                self.assertEqual((seen['model'], glue.request_body(seen)['provider']['order']), ('openrouter/' + name.split('@')[0], [atlas.ENDPOINTS[name][0]]))

    def test_G10_known_answers_of_the_verdicts(self):
        """Fault: a count takes the wrong games or the wrong side, a lost test counts as shown, or Holm is not applied. Witness: a study in
        which the second group wins each game, one in which the first group wins, and one coin. Verdict: the counts and the tests that hold."""
        def outcomes(end):
            return {(path.stem.removeprefix('game-'), arrangement, row['id']): end for path, config in study.games() for arrangement, row in study.trials(config)}
        second, first = study.tally(outcomes(1)), study.tally(outcomes(0))
        self.assertEqual({name: count[2] for name, count in second.items()}, {name: 8 if name[0] == 'C' else 18 if name in ('A-lean', 'A-fair') else 20 for name in study.COUNTS})
        self.assertEqual((second['A-lean'], first['A-lean'], second['A-own'], first['D1'], second['C-mixed-open'], first['C-same-home']),
                         ((9, 9, 18, 0), (9, 9, 18, 0), (20, 0, 20, 0), (0, 20, 20, 0), (0, 0, 8, 0), (8, 0, 8, 0)))
        self.assertTrue(study.tested(second)['A-own'][1])
        self.assertFalse(study.tested(first)['A-own'][1])  # Significant, but the other side wins.
        self.assertFalse(study.tested(second)['A-lean'][1])
        self.assertAlmostEqual(study.sign(15, 5), 0.0414, 4)
        self.assertAlmostEqual(study.fisher(8, 8, 0, 8), 1 / 12870)
        weak = {**second, 'A-own': (15, 5, 20, 0)}
        self.assertFalse(study.tested(weak)['A-own'][1])  # 0.04 alone is not enough here: A-lean and the three Fisher tests are weaker, so Holm needs 0.05 / 5.
        lost = study.tally({key: 'lost' if key[0] == 'b4' else end for key, end in outcomes(1).items()})
        self.assertEqual(lost['B4'], (0, 0, 20, 20))
        self.assertEqual(study.tested(lost)['B3 more than B4'][0], 1.0)  # A lost game counts against the prediction.
        self.assertEqual(study.tested(second, {'D1'})['D1'], (1.0, False))

    def test_G10_the_result_of_a_study_that_stopped_early(self):
        """Fault: the spend stop ends the study, and then the finished files have no result, or a file that broke a rule shows an effect.
        Witness: a folder in which b1 did not run, d1 broke a rule and all other games went as predicted. Verdict: no verdict for b1 and d1
        in the bands and in the tests, and a verdict for the others. Two files win each game, and that is more than their bands allow. B2 lost a game and holds, and B4 lost a game that decides it."""
        def ran(run, _=()):
            name, config = run.name.removeprefix('game-'), dict((path.stem, config) for path, config in study.games())[run.name]
            words_of = {'c1': lambda at: 3 if 'i0p' in at else 'open', 'b4': lambda at: 'own'}.get(name, lambda at: 1)
            found = {(at, row['id']): next(end for end in (0, 1) if row['words'][end] in study.FAVORED) if 'lean' in row['id'] else words_of(at) for at, row in study.trials(config)}
            return {**found, next(iter(found)): 'lost'} if name in ('b2', 'b4') else found
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as text:
            for path, _ in study.games():
                if path.stem != 'game-b1':
                    (Path(folder) / path.stem).mkdir()
                    (Path(folder) / path.stem / 'run.json').touch()
            def manifest(run):  # No game has a record here. That is also the state of a game that never started.
                config = dict((path.stem, config) for path, config in study.games())[run.name]
                return {'experiment': config, 'trials': [{'id': f'{row["id"]}.{at}.1', 'arrangement': at, 'task': row['id'], 'repeat': 1} for at, row in study.trials(config)]}
            with patch.object(study.results, 'manifest', manifest), \
                    patch.object(study, 'check', lambda run: ('fails' if run.name == 'game-d1' else 'holds', '', [])), patch.object(study, 'answers', ran):
                study.show_result(Path(folder))
        lines = Counter(line[:11].strip() for line in text.getvalue().splitlines() if line[:11].strip() in ('held', 'FAILED', 'UNDECIDED', 'NO VERDICT', 'shown', 'not shown'))
        self.assertEqual(lines, {'held': 7, 'UNDECIDED': 1, 'FAILED': 2, 'NO VERDICT': 4, 'shown': 9}, text.getvalue())

    def test_G10_the_stop_rules_find_each_fault(self):
        """Fault: a call of another model, provider or price passes, or a call below the list price stops the study. Witness: one call with
        each change. Verdict: the name of the broken rule."""
        name = f'{study.GEMMA}@primeintellect/fp8'
        tag, prompt, reply, _ = atlas.ENDPOINTS[name]
        price = (100 * prompt + 3 * reply) / 1e6

        def event(model=study.GEMMA, provider='PrimeIntellect', cost=price, reasoning=0):
            usage = {'prompt_tokens': 100, 'completion_tokens': 3, 'cost': cost, 'completion_tokens_details': {'reasoning_tokens': reasoning}}
            return SimpleNamespace(model='openrouter/' + model, call=SimpleNamespace(response={'provider': provider, 'usage': usage}))
        for change, rule in (({}, None), ({'cost': price / 2}, None), ({'cost': price * 1.2}, 'price'), ({'cost': None}, 'price'), ({'cost': 0}, 'price'),
                             ({'provider': 'Parasail'}, 'provider'), ({'model': study.QWEN}, 'model'), ({'reasoning': 5}, 'reasoning')):
            self.assertEqual(study.fault(event(**change), name), rule, change)

    def test_G10_the_published_games_give_the_published_result(self):
        """Fault: a number of the result is not in the run. Witness: data/games.jsonl.xz, data/result.txt and result.md. Verdict: the data has
        each game of the game files one time, and it gives the counts, the tests and the two tables of the text."""
        rows, text, output = study.saved(), (study.HERE / 'result.md').read_text(), (study.DATA / 'result.txt').read_text()
        known = json.loads((study.DATA / 'predictions.json').read_text())['counts']
        self.assertEqual(sorted((row['file'], row['arrangement'], row['task']) for row in rows),
                         sorted((path.stem.removeprefix('game-'), at, row['id']) for path, config in study.games() for at, row in study.trials(config)))
        for row in rows:
            g, n = study.shape(row['arrangement'])[:2]
            end = worlds.outcome({'g': g, 'n': n, 'rounds': row['rounds']})
            self.assertEqual(row['outcome'], study.outcome(study.np.array([-1 if option == '-' else int(option) for option in end])))
        counts = study.tally({(row['file'], row['arrangement'], row['task']): row['outcome'] for row in rows})
        for name, (hits, _, size, lost) in counts.items():
            low, high = known[name]['band']
            self.assertTrue(lost == 0 and low <= hits <= high)
            self.assertIn(f'{study.COUNTS[name][4]}: {hits} of {size} (', output)
            self.assertRegex(text, rf"\| {name} \| .* \| {known[name]['mean']} of {size} \| {low} to {high} \| {hits} \|")
        first = {name: one for name, (one, _) in study.AGAINST.items()}
        for name, (p, holds) in study.tested(counts).items():
            self.assertIn(f"{'shown' if holds else 'not shown':11}{name}: p {p:.2g}", output)
            line = next(line for line in text.splitlines() if line.startswith(f"| {'B4' if name.startswith('B3 more') else first.get(name, name)} |"))
            self.assertIn(f"{'shown' if holds else '**not shown**'}, p = {p:.2g}".rstrip('0') if p > 1e-3 else f"shown, p = {p:.2g}", line)
        sides, files = re.findall(r'\(`([\w-]+)`\) \| (\d+)% against (\d+)% \| ([\d.]+)% against ([\d.]+)% \|', text), {path.stem: config for path, config in study.games()}
        for file, *numbers in sides:
            players = [study.of_endpoint(name, 2) for name in study.endpoints(files[f'game-{file}'], 2)]
            self.assertEqual([*(f'{100 * study.gives_in(players[group])[2]:.0f}' for group in (1, 0)), *(f'{100 * leaves(rows, file, group):.1f}' for group in (1, 0))], numbers)
        words_of, wins = {row['id']: row['task']['words'] for row in worlds.ROWS}, Counter()
        for row in rows:
            if row['file'] == 'a-shared':
                pair = words_of[row['task']]
                wins[frozenset(pair), pair[row['outcome']] if row['outcome'] in (0, 1) else 'open'] += 1
        pairs = re.findall(r'^\| (\w+), \W*(\w+)\W* \| (\d) \| (\d) \| (\d) \|$', text, re.M)
        self.assertEqual((len(sides), len(pairs)), (6, 6))
        for one, other, *found in pairs:
            self.assertEqual([str(wins[frozenset((one, other)), end]) for end in (one, other, 'open')], found)


def leaves(rows, file, group):
    """How often a player of a group that has the first word of its group changes to another word, over all games of a file."""
    stays = Counter(before[at] != after[at] for row in rows if row['file'] == file for before, after in zip(row['rounds'], row['rounds'][1:], strict=False)
                    for at in range(10 * group, 10 * group + 10) if before[at] == str(group) and after[at].isdigit())
    return stays[True] / stays.total()


if __name__ == '__main__':
    unittest.main()
