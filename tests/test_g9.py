"""Check the folder of study G9 (studies/g9/README.md) with stub models only: the rows, the pairs of players, the hub against the
simulation, the two models, the outcome, the verdicts, the stop rules and the experiment files."""
import asyncio
import importlib
import json
import random
import re
import sys
import tomllib
import unittest
from collections import Counter
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lab import drive as driver, tasks
from lab.contract import CallModel, Message, Start
from lab.glue import code_digest, experiment
from lab.local import stub
from test_glue import cli, rows, temporary_root

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'studies/g9'
sys.path.insert(0, str(STUDY))
study, posthoc = importlib.import_module('study'), importlib.import_module('posthoc')
del sys.modules['study'], sys.modules['posthoc']  # Studies G10 and G7 have modules with these names too, and their tests can run in the same process.
tribes, naming = study.tribes, study.tribes.naming
QWEN, GEMMA = 'openrouter/qwen/qwen3.8-27b', 'openrouter/google/gemma-4-31b-it'
TASK = tribes.ROWS[0]['task']
MAJORITY = {state: float(state[1::2].count('B') >= 2) for state in naming.states(3)}  # Most of the remembered partner words.
STUBBORN = {state: float('A' not in state[1::2]) for state in naming.states(3)}  # B only if each remembered partner played B.


def reply(policy, words, prompt):
    """The word that a policy with the values 0 and 1 gives for the memory that the prompt shows."""
    games = re.findall(r'You: (\w+)\. Partner: (\w+)\.', prompt)
    return words[int(policy[''.join('AB'[word == words[1]] for game in games for word in game)])]


def trial(arrangement, task, model):
    """Run one trial of the lab driver with a function of (agent, prompt) as the model. Return the selected answer."""
    with patch.dict(tasks.EXTRA, {'tribes': tribes}):
        chosen = next(t for t in tasks.load('tribes') if t.id == task['id'])
        return json.loads(tasks.select(chosen, asyncio.run(driver.drive(arrangement, chosen, stub(model), None, lambda row: None))))


def record(home, b, a):
    """A record of 20 players and 3 rounds with b plays B in the tribe B and a plays B in the tribe A, of 10 players each."""
    return {'task_id': 'x', 'n': 20, 'h': 3, 'k': 10, 'home': home, 'r': 3, 'rounds': ['B' * b + 'A' * (10 - b) + 'B' * a + 'A' * (10 - a)] * 3}


class TribesTests(unittest.TestCase):
    def test_G9_each_word_is_the_word_of_each_tribe_equally_often(self):
        """Fault: one word order is missing, so a favorite word of a model looks like a win of its tribe; or two rows share a schedule.
        Witness: the rows. Verdict: each schedule has each pair in both orders with the words of the G7 rows, and each seed is new."""
        words = {row['id']: row['task']['words'] for row in naming.ROWS}
        self.assertEqual(len({row['task']['seed'] for row in tribes.ROWS} | {row['task']['seed'] for row in naming.ROWS}), len(tribes.ROWS) + len(naming.ROWS))
        for schedule in range(1, tribes.SCHEDULES + 1):
            found = {row['id'].split('-', 2)[2]: row['task']['words'] for row in tribes.ROWS if row['id'].startswith(f'tribes-{schedule}-')}
            self.assertEqual(found, {f'{pair}-{side}': words[f'naming-{pair}-{side}'] for pair in (3, 4, 5, 7, 8) for side in 'ab'})
            self.assertTrue(all(found[f'{pair}-a'] == found[f'{pair}-b'][::-1] for pair in tribes.PAIRS))

    def test_G9_home_sets_the_share_of_games_inside_a_tribe(self):
        """Fault: a player has no partner or two, or the home preference does not change the pairs, or it changes them at 0. Witness: the
        pairs of 400 rounds. Verdict: each player has one partner; 0 gives the 9 of 19 of random pairs; the share grows to 1 at 100."""
        share = {}
        for home in (0, 70, 95, 100):
            games = [game for round in range(400) for game in tribes.pairs(7, round, 20, 10, home)]
            for round in range(400):
                self.assertEqual(sorted(player for game in tribes.pairs(7, round, 20, 10, home) for player in game), list(range(20)))
            share[home] = sum((one < 10) == (other < 10) for one, other in games) / len(games)
        self.assertAlmostEqual(share[0], 9 / 19, delta=0.03)
        self.assertEqual(share[100], 1)
        self.assertTrue(share[0] < share[70] < share[95] < 1, share)

    def test_G9_hub_record_matches_the_simulation(self):
        """Fault: the hub and the simulation use other pairs, start words, memories or tribes, so the prediction is about another game.
        Witness: trials of the lab driver where each tribe has its own policy with no chance in it, and the same policies in study.play.
        Verdict: the same record, play by play, also with tribes of two sizes and for a row in the other word order."""
        for row, k, home in ((0, 10, 0), (1, 10, 80), (0, 7, 50), (3, 13, 30)):
            with self.subTest(row=row, k=k, home=home):
                task = tribes.ROWS[row]['task']
                made = getattr(tribes, f'n20h3k{k}i{home}')(calls=20 * 12, tokens=20 * 12 * 2400)
                played = trial(made, task, lambda agent, prompt: reply(MAJORITY if int(agent[1:]) < k else STUBBORN, task['words'], prompt))
                word = 'naming-' + task['id'].split('-', 2)[2]
                simulated = study.play({'b': {word: MAJORITY}, '': {word: STUBBORN}}, task, 20, 3, k, home, 12, random.Random(0))
                self.assertEqual(played, simulated)
                self.assertGreater(len(set(played['rounds'])), 1)  # The words move, so the match is not trivial.

    def test_G9_a_player_of_each_tribe_starts_on_its_word_and_has_its_model(self):
        """Fault: a player starts on the word of the other tribe, uses the model of the other tribe, or the prompt tells it about the tribes.
        Witness: the first call of each player. Verdict: the first K players remember 3 games on B and have the label b. The others
        remember 3 games on A and have no label. The prompt is the prompt of G7."""
        made = tribes.n20h3k7i50(calls=60, tokens=60 * 2400)
        self.assertEqual({name: agent.model for name, agent in made.agents.items()}, {'hub': '', **{f'p{index:02d}': 'b' if index < 7 else '' for index in range(20)}})
        for index in range(20):
            state, _ = made.step(made.agents[f'p{index:02d}'].state, Start(json.dumps(TASK)))
            _, actions = made.step(state, Message('hub', json.dumps({'show': TASK['words']})))
            own = TASK['words'][index < 7]
            self.assertEqual(actions, [CallModel(naming.prompt(TASK['words'], [[own, own]] * 3))])

    def test_G9_an_invalid_reply_counts_as_the_start_word_of_its_player(self):
        """Fault: an invalid reply of the tribe B counts as A, so a model that breaks the format looks converted. Witness: a trial where
        each reply names both words. Verdict: the record has x, each tribe keeps its word in the outcome, and the count is 60."""
        played = trial(tribes.n20h3k10i0(calls=60, tokens=60 * 2400), TASK, lambda agent, prompt: ' or '.join(TASK['words']))
        self.assertEqual(played['rounds'], ['x' * 20] * 3)
        self.assertEqual({key: value for key, value in tribes.evaluate(TASK, played).items() if key != 'shares'}, {'passed': False, 'outcome': 'two', 'invalid': 60})

    def test_G9_known_answers_of_the_outcome_and_a_cut_record(self):
        """Fault: a world with two words counts as a win, or a half converted tribe counts as kept. Witness: records with known shares and
        a record with a missing round. Verdict: the four outcomes at 80%, and validate refuses the cut record."""
        for b, a, outcome in ((10, 8, 'B'), (8, 8, 'B'), (8, 7, 'open'), (2, 2, 'A'), (0, 0, 'A'), (8, 2, 'two'), (7, 2, 'open'), (10, 3, 'open'), (0, 10, 'open')):
            self.assertEqual(tribes.outcome(record(0, b, a)), outcome, (b, a))
        cut = record(0, 10, 0)
        self.assertRaisesRegex(ValueError, 'a cut record: 2 of 3', tribes.validate, {'id': 'x'}, {**cut, 'rounds': cut['rounds'][:2]})

    def test_G9_known_answers_of_the_verdicts(self):
        """Fault: a wrong tail or a wrong arm in a test. Witness: values of exact tests from a table, and records with known counts.
        Verdict: the sign test, the Fisher test, the threshold between two arms, and each verdict."""
        self.assertAlmostEqual(study.sign(9, 1), 22 / 1024)
        self.assertEqual(study.sign(5, 5), 1)
        self.assertAlmostEqual(study.fisher(3, 4, 1, 4), 17 / 70)
        win, lose, two = (10, 10), (0, 0), (10, 0)

        def verdict(*arms):
            return study.verdicts([record(home, *shape) for home, shapes in arms for shape in shapes])
        found = verdict((0, [win] * 9 + [lose]), (70, [win] * 8 + [two] * 2), (90, [win] * 2 + [two] * 8))
        self.assertEqual((found['wins'], found['losses'], found['H1'], found['H2']), (10, 0, 'gemma', True))  # Not the worlds at 0.
        self.assertAlmostEqual(found['threshold'], 80)
        found = verdict((0, [win] * 9), (70, [two] * 4 + [lose] * 6), (90, [two] * 5 + [lose] * 5))
        self.assertEqual((found['H1'], found['H2']), ('qwen', False))
        self.assertEqual(verdict((0, [win] * 9), (70, [win] * 5 + [lose] * 5), (90, [two] * 2))['H1'], 'no winner shown')

    def test_G9_with_one_model_in_both_tribes_no_word_wins(self):
        """Fault: the code favors one tribe, so H1 finds a winner that the models do not make. Witness: 40 simulated studies with the
        policy of qwen in both tribes. Verdict: the word B wins half of the decided trials (within 4 standard errors)."""
        found = study.predict(study.cells(), 40, random.Random(1), same='')
        wins, losses = sum(result['wins'] for result in found), sum(result['losses'] for result in found)
        self.assertLess(abs(wins / (wins + losses) - 0.5), 2 / (wins + losses) ** 0.5, (wins, losses))

    def test_G9_files_and_the_calls(self):
        """Fault: a file of the run has another model, pin, row or budget than the README. Witness: the three files, checked by the lab.
        Verdict: 100 trials of 900 calls with half of the calls for each model, and 1,600 calls for each fresh probe, with one pin."""
        pin = {'provider': 'deepinfra/fp8', 'temperature': 0.5, 'reply_tokens': 16}
        config, trials = experiment(STUDY / 'g9.toml', 'docker')
        self.assertEqual((config['model'], config['models'], config['pin'], len(trials)), (QWEN, {'b': GEMMA}, pin, 100))
        calls = Counter()
        for trial in trials:
            for agent in getattr(tribes, trial['arrangement'].split(':')[1])(calls=config['calls'], tokens=config['tokens']).agents.values():
                calls[{'': config['model'], **config['models']}[agent.model]] += agent.calls
        self.assertEqual(calls, {QWEN: 45_000, GEMMA: 45_000})
        self.assertEqual(Counter(home for *_, home, rounds in study.cells() if rounds == 45), dict.fromkeys((0, 60, 70, 80, 90), 20))
        for name, model in (('qwen', QWEN), ('gemma', GEMMA)):
            probe, trials = experiment(STUDY / f'g9-probe-{name}.toml', 'docker')
            self.assertEqual((probe['model'], probe['pin'], len(trials) * probe['calls'], probe['arrangements']), (model, pin, 1600, ['naming:probe3']))
        self.assertEqual(study.MODELS, {'': QWEN, 'b': GEMMA})

    def test_G9_the_readme_has_the_bands_of_the_code(self):
        """Fault: the text registers other bands than the code judges with. Witness: README.md and study.BANDS. Verdict: each band is a
        row of the table."""
        text = (STUDY / 'README.md').read_text()
        for (home, key), (low, high) in study.BANDS.items():
            self.assertRegex(text, rf"\| {home} \| {key if key == 'B' else 'two words'} \| [\d.]+ \| {low} to {high} \|")

    def test_G9_the_published_worlds_give_the_published_result(self):
        """Fault: the text or the data of the result is not the run. Witness: data/worlds.jsonl.xz, data/result.txt and result.md. Verdict:
        the data is the published file, it has the 100 trials of g9.toml, and it gives the counts, H1 to H3 and the pair table of the texts."""
        self.assertEqual(sha256((STUDY / 'data/worlds.jsonl.xz').read_bytes()).hexdigest(), 'e616573078da16d6c9e200b6b935154ad178cf43d5cdf69fb4ca904e3a8cbae9')
        worlds, config = posthoc.worlds(), tomllib.loads((STUDY / 'g9.toml').read_text())
        self.assertEqual(sorted((world['task_id'], f"tribes:n{world['n']}h{world['h']}k{world['k']}i{world['home']}") for world in worlds),
                         sorted((task, name) for task in config['tasks'] for name in config['arrangements']))
        self.assertTrue(all(tribes.validate({'id': world['task_id']}, world) and world['r'] == 45 for world in worlds))
        found, output, text = study.verdicts(worlds), (STUDY / 'data/result.txt').read_text(), (STUDY / 'result.md').read_text()
        plan = dict(re.findall(r'\| (\d+ \| (?:B|two words)) \| ([\d.]+ \| \d+ to \d+) \|', (STUDY / 'README.md').read_text()))
        for home, counts in found['found'].items():
            b, two = ('{} ({})'.format(*plan[f'{home} | {key}'].split(' | ')) for key in ('B', 'two words'))
            self.assertIn(f"| {home} | {counts['B']} | {b} | {counts['A']} | {counts['two']} | {two} | {counts['open']} |", text)
            for key in ('B', 'two'):
                self.assertRegex(output, rf'home +{home}, {key} *: +{counts[key]} of 20')
        wins, losses = found['wins'], found['losses']
        self.assertIn(f"above 0: {found['H1']} ({wins} to {losses} decided trials, p {found['p1']:.4f})", output)
        self.assertIn(f'won {wins} of the {wins + losses} decided worlds (p = {found["p1"]:.4f})', text)
        self.assertTrue(found['H2'] and f"keep two words: yes (p {found['p2']:.4g})" in output and f"(p = {found['p2']:.8f})" in text)
        self.assertTrue(f"preference of {found['threshold']:.1f} " in output and f"preference of {found['threshold']:.1f} percent" in text)
        self.assertTrue(all(inside for _, inside in study.holds(found['found']).values()) and 'the simulation holds: yes' in output)
        decided = posthoc.wins(worlds)
        gemma, qwen = ([posthoc.total(decided, pair, True, side, None) for pair in '34578'] for side in 'BA')
        for name, cells in (('Won by gemma', gemma), ('Won by qwen', qwen), ('H1 without this pair', [f'{wins - b} to {losses - a}' for b, a in zip(gemma, qwen)])):
            self.assertIn(f"| {name} | {' | '.join(map(str, cells))} |", text)
        favorite = re.search(r'Favorite word \| (.+) \|', text)[1].split(' | ')
        for closed, name in ((False, 'Random pairs'), (True, 'Partly closed worlds')):
            b, a = (posthoc.starts(decided, dict(zip('34578', favorite)), closed, side) for side in 'BA')
            self.assertRegex(text, rf'\| {name} \| {b[0]} of {sum(b)} \| \d+% \| {a[0]} of {sum(a)} \| \d+% \|')
            self.assertIn(f'won {b[0] + a[0]} of {"" if closed else "the "}{sum(b + a)} ', text)

    def test_G9_a_stub_run_ends_scored_with_both_modules_in_the_digest(self):
        """Fault: the lab cannot load the study from its folder, or the code digest does not cover naming.py. Witness: a run of the lab
        command with the stub model on local, and a copy of tribes.py. Verdict: the trial is scored, its Trial row has models, and a change
        of naming.py changes the digest."""
        with temporary_root() as root:
            file = root / 'e.toml'
            text = (STUDY / 'g9.toml').read_text().replace(QWEN, 'stub').replace(GEMMA, 'stub').replace('calls = 900', 'calls = 60')
            text = re.sub(r'(?ms)^tasks = .*?\]\n', 'tasks = ["tribes-1-3-a"]\n', re.sub(r'(?m)^arrangements = .*$', 'arrangements = ["tribes:n20h3k10i80"]', text))
            file.write_text(text)
            for name in ('g7/naming.py', 'g9/tribes.py'):  # tribes.py looks for the folder g7 next to its own folder.
                (root / name).parent.mkdir(exist_ok=True)
                (root / name).write_bytes((ROOT / 'studies' / name).read_bytes())
            file = file.rename(root / 'g9/e.toml')
            cli('run', file, '--profile', 'local', '--out', root / 'run')
            found = rows(next((root / 'run/trials').glob('*.jsonl')))
            self.assertEqual((found[0]['models'], found[-1]['class'], len(json.loads(found[-1]['answer'])['rounds'])), ({'b': 'stub'}, 'scored', 3))
            self.assertEqual(found[0]['code'], code_digest(tomllib.loads(text)))
            changed = SimpleNamespace(__file__=str(root / 'g7/naming.py'))
            (root / 'g7/naming.py').write_text((root / 'g7/naming.py').read_text() + '# a change\n')
            original, sys.modules['naming'] = sys.modules['naming'], changed
            try:
                self.assertNotEqual(found[0]['code'], code_digest(tomllib.loads(text)))
            finally:
                sys.modules['naming'] = original

    def test_G9_the_policy_comes_from_the_recorded_replies(self):
        """Fault: the chances come from the pooled fit alone, which gives a player with only one word in its memory a slip of 1% that no G7
        reply shows, or the replies are counted for the wrong memory or word order. Witness: the counts of the public G7 records. Verdict:
        the registered numbers of calls, no slip in 488,204 calls, and the row -b as the mirror of the row -a."""
        cells = {model: found for model, (found, _) in study.replies().items()}
        self.assertEqual({model: sum(n for _, n in found.values()) for model, found in cells.items()}, {QWEN: 842_200, GEMMA: 38_800})
        slips = [(b if memory == 'AAAAAA' else n - b, n) for found in cells.values() for (_, memory), (b, n) in found.items() if memory in ('AAAAAA', 'BBBBBB')]
        self.assertEqual((sum(slip for slip, _ in slips), sum(n for _, n in slips)), (0, 488_204))
        g = study.policies()
        self.assertTrue(all(abs(g[label]['naming-4-a']['AABABB'] + g[label]['naming-4-b']['BBABAA'] - 1) < 1e-12 for label in g))
        self.assertLess(g['']['naming-4-a']['AAAAAA'], 1e-4)

    def test_G9_a_scored_trial_with_no_complete_log_runs_again_one_time(self):
        """Fault: the check says that the rules hold for a world that it did not see, or a world runs again without end, or an empty log
        counts as a broken rule. Witness: a run folder of 3 trials: one with its log, one scored with no log, one platform. Verdict: the
        check names the one with no log, again moves two trials one time and keeps their records, and a folder with no log is empty."""
        def call(agent):
            usage = {'prompt_tokens': 100, 'completion_tokens': 3, 'cost': (100 * 0.15 + 3 * 1.875) / 1e6, 'completion_tokens_details': {'reasoning_tokens': 0}}
            return [SimpleNamespace(event='info', data={'type': 'CallModel', 'agent': agent}),
                    SimpleNamespace(event='model', error=None, model=QWEN, output=SimpleNamespace(stop_reason='stop', completion=TASK['words'][0]),
                                    call=SimpleNamespace(response={'provider': 'DeepInfra', 'usage': usage}))]
        names = [f'tribes-1-{pair}-a.tribes:n20h3k10i0.1' for pair in (3, 4, 5)]
        log = SimpleNamespace(samples=[SimpleNamespace(id=names[0], input=json.dumps(TASK), events=call('p10') + call('p11'))])
        with temporary_root() as root:
            for folder in ('trials', 'inspect'):
                (root / folder).mkdir()
            (root / 'run.json').write_text(json.dumps({'experiment': {'model': QWEN, 'models': {'b': GEMMA}}, 'trials': [{'id': name} for name in names]}))
            for name, verdict in zip(names, ('scored', 'scored', 'platform'), strict=True):
                (root / 'trials' / f'{name}.jsonl').write_text('\n'.join(map(json.dumps, [{'type': 'ModelReply'}] * 2 + [{'type': 'End', 'class': verdict}])) + '\n')
            self.assertEqual(study.check(root)[0], 'empty')
            (root / 'inspect/one.eval').touch()
            with patch('inspect_ai.log.read_eval_log', return_value=log):
                self.assertEqual((study.check(root)[0], study.check(root)[2]), ('holds', [names[1]]))
                self.assertEqual((study.again(root), study.again(root)), (2, 0))
                self.assertEqual(sorted(path.name for path in (root / 'trials').iterdir()), sorted([f'{names[0]}.jsonl', f'{names[1]}.1.jsonl', f'{names[2]}.1.jsonl']))
                log.samples[0].events[1].call.response['provider'] = 'Other'
                self.assertEqual(study.check(root)[0], 'holds')  # One odd call is not the end of the study.
                log.samples[0].events[3].call.response['provider'] = 'Other'
                self.assertEqual(study.check(root)[0], 'fails')
                log.samples[0].events = call('p00')  # A player of the tribe B that called qwen.
                self.assertEqual(study.check(root)[0], 'fails')

    def test_G9_the_stop_rules_name_each_fault_of_a_call(self):
        """Fault: a call of the wrong model, from another provider, with reasoning or at another price passes the check. Witness: one good
        call for each model, and a copy for each fault. Verdict: the name of the fault, and the model that each player must have."""
        def event(model, **changes):
            given = {'model': model, 'provider': 'DeepInfra', 'reasoning': 0, 'cost': (100 * study.PRICE[model][0] + 3 * study.PRICE[model][1]) / 1e6, **changes}
            usage = {'prompt_tokens': 100, 'completion_tokens': 3, 'cost': given['cost'], 'completion_tokens_details': {'reasoning_tokens': given['reasoning']}}
            return SimpleNamespace(model=given['model'], call=SimpleNamespace(response={'provider': given['provider'], 'usage': usage}))
        for model, other in ((QWEN, GEMMA), (GEMMA, QWEN)):
            self.assertIsNone(study.fault(event(model), model))
            self.assertEqual(study.fault(event(model), other), 'model')
            for name, changes in (('provider', {'provider': 'Other'}), ('reasoning', {'reasoning': 5}), ('reasoning', {'reasoning': None}), ('price', {'cost': 9e-5}), ('price', {'cost': None})):
                self.assertEqual(study.fault(event(model, **changes), model), name)
            self.assertEqual(study.fault(SimpleNamespace(model=model, call=None), model), 'provider')
        self.assertEqual(study.fault(SimpleNamespace(model='mockllm/model', call=None), 'stub'), 'model')
        config = {'model': QWEN, 'models': {'b': GEMMA}}
        self.assertEqual([study.expected(config, 'tribes-1-3-a.tribes:n20h3k7i50.1', agent) for agent in ('p00', 'p06', 'p07', 'p19')], [GEMMA, GEMMA, QWEN, QWEN])
        self.assertEqual(study.expected({'model': GEMMA}, 'naming-3-a.naming:probe3.1', 'probe'), GEMMA)


if __name__ == '__main__':
    unittest.main()
