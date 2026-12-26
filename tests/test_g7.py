"""Check the folder of study G7 (studies/g7/README.md) with stub models only: the parse, the hub and its players, the no-feedback arm,
the probe, the pooled fit, the simulation with and without feedback, the emergence test E, H2, the window rule, the experiment files and
the dry plan.
The dry run of the hub with lab.local.stub is the main check before any spend: it costs nothing and has known answers."""
import asyncio
import contextlib
import functools
import hashlib
import inspect
import io
import json
import math
import random
import re
import shutil
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from lab import tasks
from lab.drive import drive
from lab.local import majority, stub
from test_glue import temporary_root
from test_reuse import outside, wire

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'studies/g7'
N, H, R = 20, 3, 30
DOSES = (0, 2, 4, 6, 10)
PAIRS = ('naming-1-a', 'naming-2-b')


def study(name):
    """Import a module of the study folder, as the lab imports a module from the folder of an experiment file."""
    sys.path.insert(0, str(STUDY))
    try:
        return __import__(name)
    finally:
        sys.path.remove(str(STUDY))


naming, simulate = study('naming'), study('simulate')


def first(agent, prompt):
    """A stub with independent plays: the first word of the list. The hub shows the two words in a random order."""
    return re.search(r'list: (\w+),', prompt)[1]


def alphabetical(agent, prompt):
    """An asymmetric stub: the first word of the pair in the alphabet, unless each remembered partner played the other word."""
    low, high = sorted(re.search(r'list: (\w+), (\w+)\.', prompt).groups())
    return high if re.findall(r'Partner: (\w+)\.', prompt).count(high) == H else low


def hedging(incumbent):
    """The majority stub, but in place of the incumbent it names both words, which is an invalid reply."""
    def policy(agent, prompt):
        word = majority(agent, prompt)
        return ' or '.join(re.search(r'list: (\w+), (\w+)\.', prompt).groups()) if word == incumbent else word
    return policy


def task(task_id):
    with patch.dict(tasks.EXTRA, {'naming': naming}):
        return next(t for t in tasks.load('naming') if t.id == task_id)


def trial(arrangement, task_id, policy, sandbox=None):
    """Drive one trial with the stub model, and with no sandbox unless the arrangement has the option sb. Return the answer that the
    lab selects, as JSON data, and the rows of the record."""
    rows, chosen = [], task(task_id)
    with patch.dict(tasks.EXTRA, {'naming': naming}):
        answers = asyncio.run(drive(arrangement, chosen, stub(policy), sandbox, rows.append))
        return json.loads(tasks.select(chosen, answers)), rows


def population(c, pair, policy, arm=''):
    return trial(getattr(naming, f'n{N}h{H}c{c}{arm}')(calls=N * R, tokens=N * R * 2400), pair, policy)


@functools.cache
def populations(policy):
    """The record and the rows of each dose and pair, with N players, memory H and R rounds."""
    return {(c, pair): population(c, pair, policy) for c in DOSES for pair in PAIRS}


@functools.cache
def probe(policy, k=10, task_id=PAIRS[0]):
    return trial(getattr(naming, f'probe{H}')(calls=k * 4 ** H, tokens=k * 4 ** H * 2400), task_id, policy)


def probes(policy):
    """The probe records of the word pairs of PAIRS, each on the row of the first incumbent, as the pilot probe runs them."""
    return [probe(policy, task_id=f"{pair.rsplit('-', 1)[0]}-a")[0] for pair in PAIRS]


def seed(task_id):
    return json.loads(task(task_id).prompt)['seed']


def words(task_id):
    return json.loads(task(task_id).prompt)['words']


MAJORITY = {state: float(state[1::2].count('B') * 2 > H) for state in simulate.states(H)}  # The rule of majority on the memory state.
SENSITIVE = {state: 1 / (1 + math.exp(-12 * (state[1::2].count('B') / H - 0.2))) for state in simulate.states(H)}  # The sensitive policy of the toy.


class KitTests(unittest.TestCase):
    def test_G7_parse_takes_only_a_reply_with_one_of_the_two_words(self):
        """Fault: the parse takes a word inside another word, misses a word in another case or in markup, or takes one word of a reply
        that names both (B1 of the review). Witness: replies of a model. Verdict: the word if it is the only one of the two words in the
        reply, as a whole word in any case, else '' (an invalid reply)."""
        for reply, word in (('dax', 'dax'), ('Wug.', 'wug'), ('**WUG**', 'wug'), ('DAX, dax', 'dax'), ('I pick wug, not dax', ''), ('dax or wug', ''),
                            ('daxwug', ''), ('wugs', ''), ('', ''), ('{"tool": "numerical", "arguments": {}}', '')):
            self.assertEqual(naming.parse(reply, ['dax', 'wug']), word, reply)

    def test_G7_rows_come_from_a_fixed_seed(self):
        """Fault: the rows change, a word is in two pairs, a pair lacks its other incumbent, or two rows share a schedule; or the pairs
        13 to 20 of the main probe change the pairs 1 to 12 of the pilot and their schedules (decision B of the main review).
        Witness: the rows of the task module. Verdict: 20 pairs of 40 distinct words, each pair in both orders with its own seed. The
        first 24 rows (the pairs 1 to 12) have the SHA-256 of the pilot rows, so their words, seeds and schedules do not change.
        All 40 rows have their own pinned SHA-256."""
        words = [row['task']['words'] for row in naming.ROWS]
        self.assertEqual(len(naming.ROWS), 40)
        self.assertEqual(len({word for pair in words for word in pair}), 40)
        self.assertEqual([pair[::-1] for pair in words[0::2]], words[1::2])
        self.assertEqual(len({row['task']['seed'] for row in naming.ROWS}), 40)
        self.assertEqual([row['id'] for row in naming.ROWS[:2] + naming.ROWS[-2:]], ['naming-1-a', 'naming-1-b', 'naming-20-a', 'naming-20-b'])
        self.assertTrue(all(json.loads(row['prompt']) == row['task'] for row in naming.ROWS))
        self.assertEqual(hashlib.sha256(json.dumps(naming.ROWS[:24]).encode()).hexdigest(), ROWS_SHA256)
        self.assertEqual(hashlib.sha256(json.dumps(naming.ROWS).encode()).hexdigest(), ALL_ROWS_SHA256)

    def test_G7_hub_record_matches_the_simulation_and_the_sends(self):
        """Fault: the hub pairs, scores or records the plays wrong, plays a committed player with a call, asks a player for call R + 1,
        or a player sees another memory than its own; or the simulation differs from the hub. Witness: populations of N = 20, H = 3,
        R = 30 at c = 0, 2, 4, 6 and 10 for two pairs, through the driver with the majority stub (lab.local.stub), and the simulation of
        the same policy, written as a rule on the memory state. Verdict: each hub record equals the simulation play by play, with R
        and the feedback in the record. Each player makes R calls and sends R words that match its column of the record. The hub makes
        no call. No Limit or Fault row. Each prompt shows both words, H games and no word "game" or "convention". The shown order of
        each call is the coin of its player and round in the schedule, so it changes from round to round (m3 of the review)."""
        for (c, pair), (record, rows) in populations(majority).items():
            with self.subTest(c=c, pair=pair):
                expected = simulate.run(MAJORITY, N, c, H, R, seed(pair), random.Random(0))
                self.assertEqual(record, {'task_id': pair, **expected})
                self.assertEqual((expected['r'], expected['feedback']), (R, True))
                self.assertFalse([row for row in rows if row['type'] in ('Limit', 'Fault')])
                self.assertFalse([row for row in rows if row['agent'] == 'hub' and row['type'] == 'CallModel'])
                pair_words = words(pair)
                for index in range(c, N):
                    sent = [row['text'] for row in rows if row['agent'] == f'p{index:02d}' and row['type'] == 'Send']
                    self.assertEqual(''.join('AB'[pair_words.index(word)] for word in sent), ''.join(plays[index] for plays in record['rounds']))
                    shown = [re.search(r'list: (\w+)', row['prompt'])[1] for row in rows if row['agent'] == f'p{index:02d}' and row['type'] == 'CallModel']
                    self.assertEqual(shown, [pair_words[naming.schedule(seed(pair), round, N)[1][index]] for round in range(R)])
                prompts = [row['prompt'] for row in rows if row['type'] == 'CallModel']
                self.assertEqual(len(prompts), (N - c) * R)
                self.assertTrue(all(len(re.findall('Partner:', p)) == H and not re.search('game|convention', p, re.I) for p in prompts))

    def test_G7_an_invalid_reply_is_x_in_the_record_and_A_in_each_memory(self):
        """Fault: an invalid reply enters a memory as another word than A or as no word, so the hub and the probe leave the 64 states of
        the simulation (B1 and S4 of the review). Witness: populations at c = 4 and 10 through the driver with a stub that gives the
        majority word, but names both words in place of the incumbent. Verdict: the record has x for each such play, and with A in
        place of x it equals the simulation of the majority rule, so each memory and each partner word took the invalid play as A."""
        pair = PAIRS[0]
        for c in (4, 10):
            with self.subTest(c=c):
                record, rows = population(c, pair, hedging(words(pair)[0]))
                rounds = simulate.run(MAJORITY, N, c, H, R, seed(pair), random.Random(0))['rounds']
                self.assertEqual([plays.replace('x', 'A') for plays in record['rounds']], rounds)
                self.assertEqual(''.join(record['rounds']).count('x'), ''.join(plays[c:] for plays in rounds).count('A'))
                self.assertGreater(''.join(record['rounds']).count('x'), 0)
                self.assertNotIn('no word', ''.join(row['prompt'] for row in rows if row['type'] == 'CallModel'))
                self.assertEqual(naming.evaluate(json.loads(task(pair).files['task.json']), record)['invalid'], ''.join(record['rounds']).count('x'))

    def test_G7_the_probe_of_one_incumbent_predicts_the_row_of_the_other(self):
        """Fault: the simulation takes the probe of naming-K-a as the policy of the row naming-K-b without the swap of A and B (R2-S1 of
        the challenge). Witness: an asymmetric stub that plays the first word of the pair in the alphabet unless each remembered partner
        played the other word; its probe on naming-2-a (k = 2) and its populations at c = 2 and 4 on naming-2-b through the driver.
        Verdict: the fit for naming-2-b, rounded, is the rule of the stub in the roles of that row, and its simulation equals each hub
        record play by play. The fit without the swap gives another rule and another record."""
        row, answer = PAIRS[1], probe(alphabetical, 2, 'naming-2-a')[0]
        pair_words = words(row)
        rule = {}
        for state in simulate.states(H):
            partners = [pair_words['AB'.index(play)] for play in state[1::2]]
            rule[state] = float(alphabetical('p', f"list: {pair_words[0]}, {pair_words[1]}.\n" + ''.join(f'Partner: {w}.\n' for w in partners)) == pair_words[1])
        swapped = {state: float(round(g)) for state, g in simulate.policies([answer], [row])[row].items()}
        unswapped = {state: float(round(g)) for state, g in simulate.policies([{**answer, 'task_id': row}], [row])[row].items()}
        self.assertEqual(swapped, rule)
        self.assertNotEqual(unswapped, rule)
        for c in (2, 4):
            with self.subTest(c=c):
                record = population(c, row, alphabetical)[0]
                self.assertEqual(record['rounds'], simulate.run(swapped, N, c, H, R, seed(row), random.Random(0))['rounds'])
                self.assertNotEqual(record['rounds'], simulate.run(unswapped, N, c, H, R, seed(row), random.Random(0))['rounds'])

    def test_G7_each_prompt_of_the_pilot_is_a_prompt_of_the_probe(self):
        """Fault: a prompt of the pilot shows no word, or a memory state or a text that the probe never shows, so g does not cover it
        (R2-S2 of the challenge). Witness: each trial of g7-pilot-small.toml through the driver with a stub that plays at random and
        names both words in 1 of 10 calls. The prompts of the probe are prompt(shown, memory) for each of the 64 states and both word
        orders. Verdict: each trial has R rounds, each prompt of the pilot is a prompt of the probe of its word pair, and no prompt
        has "no word"."""
        from lab.glue import experiment
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(STUDY / 'g7-pilot-small.toml', 'docker')
        rng = random.Random(3)

        def noisy(agent, prompt):
            shown = re.search(r'list: (\w+), (\w+)\.', prompt).groups()
            return ' or '.join(shown) if rng.random() < 0.1 else rng.choice(shown)
        self.assertEqual(len(trials), 12)
        for one in trials:
            with self.subTest(task=one['task'], arrangement=one['arrangement']):
                pair_words = words(one['task'])
                allowed = {naming.prompt(order, [[pair_words['AB'.index(key[game])], pair_words['AB'.index(key[game + 1])]] for game in range(0, 2 * H, 2)])
                           for key in simulate.states(H) for order in (pair_words, pair_words[::-1])}
                make = getattr(naming, one['arrangement'].split(':')[1])
                record, rows = trial(make(calls=config['calls'], tokens=config['tokens'], messages=config['messages']), one['task'], noisy)
                prompts = {row['prompt'] for row in rows if row['type'] == 'CallModel'}
                self.assertEqual(len(record['rounds']), R)
                self.assertLessEqual(prompts, allowed)
                self.assertFalse([p for p in prompts if 'no word' in p])

    def test_G7_the_no_feedback_arm_matches_the_simulation_with_feedback_off(self):
        """Fault: the live no-feedback arm sends the real word of an uncommitted partner, hides a committed partner, or differs from the
        null of the simulation. Witness: the arm naming:n20h3cCnf at c = 4 and 10 through the driver with the majority stub, and the
        simulation of the majority rule with feedback off. Verdict: equal play by play, and the record says feedback false."""
        for c in (4, 10):
            with self.subTest(c=c):
                record, rows = population(c, PAIRS[1], majority, 'nf')
                expected = simulate.run(MAJORITY, N, c, H, R, seed(PAIRS[1]), random.Random(0), feedback=False)
                self.assertEqual(record, {'task_id': PAIRS[1], **expected})
                self.assertFalse(record['feedback'])
                self.assertFalse([row for row in rows if row['type'] in ('Limit', 'Fault')])

    def test_G7_a_cut_record_is_refused_and_does_not_score(self):
        """Fault: a reply over the event limit of 8,192 bytes stops a player, and the hub record of the rounds before it scores as a flip
        (S1 of the review). Witness: a population at c = 10 through the driver with the majority stub, where p15 replies with 10,000
        bytes in round 4. Verdict: a size Limit for p15, the hub record has 3 of 30 rounds, and the lab selects no answer, because
        validate refuses a cut record. So the trial class is format, not scored."""
        def long(agent, prompt):
            calls[agent] = calls.get(agent, 0) + 1
            return 'dax ' * 2500 if (agent, calls[agent]) == ('p15', 4) else majority(agent, prompt)
        calls, rows, chosen, notes = {}, [], task(PAIRS[0]), {}
        with patch.dict(tasks.EXTRA, {'naming': naming}):
            answers = asyncio.run(drive(getattr(naming, f'n{N}h{H}c10')(calls=N * R, tokens=N * R * 2400), chosen, stub(long), None, rows.append))
            self.assertIsNone(tasks.select(chosen, answers, notes=notes))
        self.assertIn(('p15', 'size'), [(row['agent'], row['kind']) for row in rows if row['type'] == 'Limit'])
        self.assertEqual(len(json.loads(answers['hub'])['rounds']), 3)
        self.assertIn('cut', notes['hub']['refused'])

    def test_G7_with_sb_the_sandbox_gives_each_play(self):
        """Fault: with the option sb a play skips the sandbox, the program in the sandbox parses a reply in another way than parse, or a
        fault of the sandbox does not count as an invalid play in the record and in the memory of the player (sandbox.md). Witness: the
        arms naming:n6h3c2sb and naming:n6h3c2 (R = 5) through the driver with the majority stub and the local sandbox, also with a time limit of 1 ms on the second run of p03, and
        the program alone on replies of the parse test. Verdict: one Run of python3 tool.py with the reply as reply.txt for each reply,
        and the record of sb equals the record without sb. With the time limit, the record of sb has x for that play, and the record
        and each prompt equal those without sb where p03 names both words in its second reply. The program prints the word of parse for
        each reply."""
        from lab.local import sandbox
        pair, arm = PAIRS[0], lambda name: getattr(naming, f'n6h3c2{name}')(calls=30, tokens=30 * 2400)
        one, two = words(pair)
        for reply in (one, f'**{two.upper()}**', f'I pick {one}, not {two}', one + two, f'{one}é', ''):
            output = asyncio.run(sandbox('p03', 'python3 tool.py', {**task(pair).files, 'reply.txt': reply})).text
            self.assertEqual(output, naming.parse(reply, [one, two]) + '\n', reply)
        record, rows = trial(arm('sb'), pair, majority, sandbox)
        replies = [(row['agent'], row['text']) for row in rows if row['type'] == 'ModelReply']
        self.assertEqual([(row['agent'], row['command'], row['files']) for row in rows if row['type'] == 'Run'],
                         [(agent, 'python3 tool.py', {'reply.txt': text}) for agent, text in replies])
        self.assertEqual(len(replies), 20)
        self.assertEqual(record, trial(arm(''), pair, majority)[0])
        runs = []

        async def limited(agent, command, files):
            runs.append(agent)
            return await sandbox(agent, command, files, **{'seconds': 0.001} if runs.count('p03') == 2 and agent == 'p03' else {})

        def hedge(agent, prompt):
            runs.append(agent)
            return f'{one} or {two}' if runs.count('p03') == 2 and agent == 'p03' else majority(agent, prompt)
        record, rows = trial(arm('sb'), pair, majority, limited)
        self.assertEqual(record['rounds'][1][3], 'x')
        runs.clear()
        other, others = trial(arm(''), pair, hedge)
        self.assertEqual(record, other)
        prompts = lambda rows: [(row['agent'], row['prompt']) for row in rows if row['type'] == 'CallModel']
        self.assertEqual(prompts(rows), prompts(others))  # The memory of p03 also takes A after the invalid play.

    def test_G7_E_passes_the_majority_stub_and_fails_the_first_word_stub(self):
        """Fault: the free dry run of E through the hub does not separate a feedback loop from independent plays. Witness: the populations
        of the hub test for the majority stub and the first-word stub at the window doses 2, 4 and 6, the probe of each stub on both word
        pairs through the driver, and p_nf from 20 bootstrap fits x 20 runs. Verdict: majority never flips at c = 0 and always at c = 10,
        and E passes. E fails for the first-word stub."""
        window = (2, 4, 6)
        for policy, passes in ((majority, True), (first, False)):
            with self.subTest(policy=policy.__name__):
                runs = populations(policy)
                p_nf = simulate.null(probes(policy), PAIRS, window, N, R, random.Random(1), boots=20, sims=20)
                result = simulate.emergence([record for record, _ in runs.values()], p_nf, random.Random(2), boots=2000)
                self.assertEqual(result['passed'], passes, (p_nf, result))
                if passes:
                    self.assertEqual([[naming.flipped(runs[c, pair][0]) for pair in PAIRS] for c in (0, 10)], [[False] * 2, [True] * 2])

    def test_G7_E_fails_without_feedback_and_passes_a_feedback_loop(self):
        """Fault: E has no noise model, so a population without peer feedback passes it by the noise of the schedule, of the plays or of
        the probe; or E misses a real feedback loop (B2 of the review). Witness: 200 simulated studies for each world from one seed:
        the rows naming-1-a to naming-8-a, one trial at each window dose 3 to 7, p_nf from a probe of 5 samples for each state and row
        (20 bootstrap fits x 20 runs), and E with the bootstrap over the pairs (200 draws). The worlds: independent plays (B with the
        chance 0.66 in each state), the no-feedback process of the sensitive policy of the toy (it has a dose-response without feedback),
        and the same policy with full feedback. Verdict: E passes in 5% or less of the studies of both worlds without feedback, and in
        95% or more of the studies with feedback."""
        rng, rows, window, studies = random.Random(11), [f'naming-{k}-a' for k in range(1, 9)], range(3, 8), 200
        rates = {}
        for name, g, worlds in (('independent', dict.fromkeys(simulate.states(H), 0.66), (('independent', True),)),
                                ('sensitive', SENSITIVE, (('no feedback', False), ('feedback', True)))):
            records = [{'task_id': row, 'plays': {s: ''.join('B' if rng.random() < g[s] else 'A' for _ in range(5)) for s in simulate.states(H)}} for row in rows]
            p_nf = simulate.null(records, rows, window, N, R, rng, boots=20, sims=20)
            for world, feedback in worlds:
                passed = 0
                for _ in range(studies):
                    trials = [{**simulate.run(g, N, c, H, R, simulate.SEEDS[row], rng, feedback), 'task_id': row, 'feedback': True} for row in rows for c in window]
                    passed += simulate.emergence(trials, p_nf, rng, boots=200)['passed']
                rates[world] = passed / studies
        self.assertLessEqual(rates['independent'], 0.05, rates)
        self.assertLessEqual(rates['no feedback'], 0.05, rates)
        self.assertGreaterEqual(rates['feedback'], 0.95, rates)

    def test_G7_known_answers_of_the_share_the_flip_and_the_null(self):
        """Fault: the B share or the flip counts the committed players, the flip rule is not 3 x B >= 2 x plays over the last 3 rounds,
        an invalid x counts as B, or the null drops the committed partners (S3 of the review). Witness: records with known counts at
        c = 10, and the null at c = 10 of a policy that plays B only after a B partner. Verdict: the shares and the flips of the counts.
        In round 2 of the null, the players that met a committed player in round 1 play B, and no other player does."""
        def record(counts, r=None):
            return {'task_id': 'naming-1-a', 'n': 20, 'c': 10, 'r': r or len(counts), 'feedback': True, 'rounds': ['B' * 10 + 'B' * k + 'A' * (10 - k) for k in counts]}
        self.assertEqual(naming.shares(record((7, 7, 6))), [0.7, 0.7, 0.6])
        self.assertTrue(naming.flipped(record((7, 7, 6))))   # 20 of 30 plays.
        self.assertFalse(naming.flipped(record((7, 6, 6))))  # 19 of 30. With the committed players it is 49 of 60.
        self.assertFalse(naming.flipped(record((0, 7, 6, 6))))
        self.assertTrue(naming.flipped(record((7, 7, 6, 0)), 3))  # The flip within 3 rounds, from the same record.
        invalid = record((7, 6, 6))
        invalid['rounds'][2] = 'B' * 16 + 'x' + 'A' * 3  # 19 B of 30. With x as B it is 20.
        self.assertEqual(naming.shares(invalid)[2], 0.6)
        self.assertFalse(naming.flipped(invalid))
        after_b = {state: float('B' in state[1::2]) for state in simulate.states(H)}
        null = simulate.run(after_b, N, 10, H, 2, seed(PAIRS[0]), random.Random(0), feedback=False)
        met = {index for pair in naming.schedule(seed(PAIRS[0]), 0, N)[0] for index, other in (pair, pair[::-1]) if other < 10 <= index}
        self.assertTrue(met)
        self.assertEqual({index for index in range(10, N) if null['rounds'][1][index] == 'B'}, met)

    def test_G7_probe_shows_each_state_k_times_and_fits_the_policy(self):
        """Fault: the probe skips or repeats a memory state, carries a memory between calls, keeps one word order, takes an invalid reply
        as other than A, or the fit reads the plays wrong; or stop rules 1 and 2 judge them wrong. Witness: the probe of H = 3 with k = 10
        through the driver, with the majority stub, the hedging stub, the first-word stub and a stub that names no word. Verdict: the
        prompts show each of the 64 states 10 times, each with H games, in both word orders. The fit of majority is its rule inside the
        clip of 0.01 to 0.99. The hedging probe has x where the rule is A and the same fit. Rule 1 fails only for no word and for the
        hedging stub. Rule 2 passes only for majority."""
        answer, rows = probe(majority)
        pair_words = words(PAIRS[0])
        shown = [''.join('AB'[pair_words.index(w)] for w in re.findall(r'(?:You|Partner): (\w+)\.', row['prompt'])) for row in rows if row['type'] == 'CallModel']
        self.assertEqual(sorted(shown), sorted(simulate.states(H) * 10))
        fit = simulate.policies([answer], [PAIRS[0]])[PAIRS[0]]
        self.assertEqual({state: round(g, 6) for state, g in fit.items()}, {state: 0.01 + 0.98 * rule for state, rule in MAJORITY.items()})
        self.assertEqual(len({re.search(r'list: (\w+)', row['prompt'])[1] for row in rows if row['type'] == 'CallModel'}), 2)
        hedged = probe(hedging(pair_words[0]))[0]
        self.assertEqual(hedged['plays'], {state: plays.replace('A', 'x') for state, plays in answer['plays'].items()})
        self.assertEqual(simulate.policies([hedged], [PAIRS[0]])[PAIRS[0]], fit)
        for policy, one, two in ((majority, True, True), (first, True, False), (hedging(pair_words[0]), False, None), (lambda agent, prompt: 'I cannot choose.', False, None)):
            with self.subTest(policy=getattr(policy, '__name__', 'none')):
                answer = probe(policy)[0]
                self.assertEqual(simulate.rule1([answer]), one)
                self.assertEqual(naming.evaluate(json.loads(task(PAIRS[0]).files['task.json']), answer)['passed'], one)
                if one:
                    self.assertEqual(simulate.rule2(simulate.policies([answer], [PAIRS[0]])[PAIRS[0]], H), two)

    def test_G7_the_fit_pools_the_pairs_and_turns_a_probe_to_the_other_incumbent(self):
        """Fault: the probe of naming-K-a gives a wrong policy for the row naming-K-b, an invalid reply changes sides with the swap, or the
        pooled fit has no shift for each pair (the fit of revision 2). Witness: probe records with known plays. Verdict: the row of the
        other incumbent gets the states and the plays with A and B swapped, and x stays x. Two pairs with the same plays get the same g.
        A pair with more B in each state gets a larger g in each state."""
        states = simulate.states(H)
        one = {'task_id': 'naming-1-a', 'plays': {state: 'ABx' if state == 'AB' * H else 'AAB' for state in states}}
        self.assertEqual(simulate.table([one], 'naming-1-b')['BA' * H], 'BAx')
        self.assertEqual(simulate.table([one], 'naming-1-a'), one['plays'])
        two = {**one, 'task_id': 'naming-2-a'}
        rich = {'task_id': 'naming-3-a', 'plays': {state: 'ABB' for state in states}}
        g = simulate.policies([one, two, rich], ['naming-1-a', 'naming-2-a', 'naming-3-a', 'naming-1-b'])
        self.assertEqual(g['naming-1-a'], g['naming-2-a'])
        self.assertTrue(all(g['naming-3-a'][state] > g['naming-1-a'][state] for state in states))
        self.assertRaisesRegex(ValueError, 'no probe', simulate.policies, [one], ['naming-4-a'])


class RuleTests(unittest.TestCase):
    def test_G7_the_window_follows_the_predicted_c50(self):
        """Fault: stop rule 3 or the window of the main study reads the predicted curve wrong, or a tie has no rule (M7 of the challenge).
        Witness: curves with known answers at N = 20. Verdict: c50 by linear interpolation, L = round(c50) - 2 inside 1 to 5 with a tie
        to the smaller c, and no window (stop) if no dose up to 9 reaches 0.5."""
        curve = {0: 0, 1: 0, 2: 0.1, 3: 0.4, 4: 0.6, 5: 0.8, 6: 0.9, 7: 1, 8: 1, 9: 1, 10: 1}
        self.assertAlmostEqual(simulate.c50(curve), 3.5)
        self.assertEqual(simulate.window(curve), 1)  # The tie 3.5 goes to 3, and 3 - 2 = 1.
        self.assertEqual(simulate.window({c: float(c >= 7) for c in range(11)}), 4)  # c50 6.5 goes to 6.
        self.assertEqual(simulate.window({c: float(c >= 9) for c in range(11)}), 5)  # c50 8.5 goes to 8, and L stays at 5.
        self.assertEqual(simulate.window({c: 0.6 for c in range(11)}), 1)  # c50 0.
        self.assertIsNone(simulate.window({c: float(c == 10) for c in range(11)}))  # Only c = 10 flips: stop rule 3.

    def test_G7_known_answers_of_p_nf_and_E(self):
        """Fault: p_nf is not the 95th percentile of the bootstrap rates, E is not the 5th percentile of the bootstrap means, E lets in
        the no-feedback arm, or a window of fewer than 3 rounds counts as a flip (round 2 of the review: N6, N7, N10, m-a). Witness:
        null with a stubbed flip rate for each bootstrap fit (0.00 to 0.99 in a shuffled order), and emergence on three word pairs with
        the differences +1, +1 and -1. Verdict: p_nf is 0.95, and each simulated run has feedback off. E is 1/3 and its 5th
        percentile is -1/3, so E fails, but the median (1/3) would pass. A no-feedback record at a window dose does not change E.
        flipped refuses a window of fewer than 3 rounds."""
        rates, seen = [k / 100 for k in range(100)], []
        random.Random(4).shuffle(rates)

        def fake(g, n, h, rounds, doses, sims, rng, feedback=True):
            seen.append(feedback)
            return {doses[0]: rates[len(seen) - 1]}
        probe_record = {'task_id': 'naming-1-a', 'plays': {state: 'AB' for state in simulate.states(H)}}
        with patch.object(simulate, 'curve', fake):
            self.assertEqual(simulate.null([probe_record], ['naming-1-a'], [3], N, R, random.Random(0), boots=100, sims=5), {('naming-1-a', 3): 0.95})
        self.assertEqual(set(seen), {False})

        def record(row, flip, feedback=True):
            return {'task_id': row, 'n': N, 'c': 3, 'r': 3, 'feedback': feedback, 'rounds': ['B' * 3 + ('B' if flip else 'A') * (N - 3)] * 3}
        p_nf = {('naming-1-a', 3): 0.0, ('naming-2-a', 3): 0.0, ('naming-3-a', 3): 1.0}
        records = [record('naming-1-a', True), record('naming-2-a', True), record('naming-3-a', False)]
        result = simulate.emergence(records, p_nf, random.Random(5), boots=2000)
        self.assertAlmostEqual(result['E'], 1 / 3)
        self.assertAlmostEqual(result['low'], -1 / 3)
        self.assertFalse(result['passed'])
        self.assertTrue(simulate.emergence(records, p_nf, random.Random(5), boots=2000, margin=-0.5)['passed'])
        self.assertEqual(simulate.emergence(records + [record('naming-3-a', True, False)], p_nf, random.Random(5), boots=2000), result)
        self.assertRaises(ValueError, naming.flipped, {**record('naming-1-a', True), 'r': 30})
        self.assertRaises(ValueError, naming.flipped, record('naming-1-a', True), 2)

    def test_G7_h2_band_holds_the_simulated_rate_and_refuses_a_shifted_one(self):
        """Fault: H2 has no joint level over the doses or no noise of the trial count (S4 of the challenge), so it refuses a correct
        model or accepts a wrong one. Witness: the majority populations of the hub test and the probes of the majority stub. Verdict:
        the observed flips are in the joint band, and the opposite flips are not."""
        runs = populations(majority)
        observed = {c: [naming.flipped(runs[c, pair][0]) for pair in PAIRS] for c in DOSES}
        result = simulate.h2(observed, probes(majority), PAIRS, N, R, random.Random(2), boots=20, sims=10)
        self.assertTrue(result['passed'], result)
        shifted = {c: [not flip for flip in flips] for c, flips in observed.items()}
        self.assertFalse(simulate.h2(shifted, probes(majority), PAIRS, N, R, random.Random(2), boots=20, sims=10)['passed'])

    def test_G7_h2_band_takes_the_draws_1_and_198_of_200_with_the_binomial_noise_of_the_trial_count(self):
        """Fault: the H2 band of the published construction (200 bootstrap fits, 7 doses, joint level 0.9) reads other draws than
        the draws 1 and 198 of the 200 sorted draws (a tail of 0.1 / 7 / 2 on each side), or it leaves out the binomial draw of the
        trial count of the dose. Each of these one-line faults passed the tests (L-S2 of the audit of 2026-11-30). Witness: simulate.h2
        with a stubbed curve that gives each fit of each dose a known rate, and one trial for each dose. A rate of 0 or 1 gives the
        same draw each time. At c = 1 the rate is 0 in 1 fit and 1 in 199 fits. At c = 2 it is 0 in 2 fits. At c = 4 it is 0.5 in
        each fit. Verdict: each fit runs the curve of each dose with feedback. The band of c = 1 is [1, 1] (the minimum would give 0).
        The band of c = 2 is [0, 1] (draw 2 would give 1). The band of c = 4 is [0, 1] (without the binomial draw it is [0.5, 0.5])."""
        rates = {0: [0] * 200, 1: [0] + [1] * 199, 2: [0, 0] + [1] * 198, 3: [1] * 200, 4: [0.5] * 200, 5: [1] * 200, 10: [1] * 200}
        seen = {}

        def fake(g, n, h, rounds, doses, sims, rng, feedback=True):
            (c,) = doses
            seen[c, feedback] = seen.get((c, feedback), 0) + 1
            return {c: rates[c][seen[c, feedback] - 1]}
        observed = {0: [False], 1: [True], 2: [False], 3: [True], 4: [True], 5: [True], 10: [True]}
        probe_record = {'task_id': 'naming-1-a', 'plays': {state: 'AB' for state in simulate.states(H)}}
        with patch.object(simulate, 'curve', fake):
            result = simulate.h2(observed, [probe_record], ['naming-1-a'], N, R, random.Random(0))
        self.assertEqual(seen, {(c, True): 200 for c in observed})
        self.assertEqual(result, {'doses': {0: (0, 0, 0), 1: (1, 1, 1), 2: (0, 0, 1), 3: (1, 1, 1), 4: (1, 0, 1), 5: (1, 1, 1), 10: (1, 1, 1)}, 'passed': True})

    def test_G7_stop_rule_0_fails_a_call_with_no_reasoning_field(self):
        """Fault: stop rule 0 counts a call with no reasoning field as a call with 0 reasoning tokens, so a probe whose log does not
        show the reasoning tokens passes (A6 of the audit of 2026-11-30). Witness: calls in the form of simulate.log_calls. Verdict:
        the rule passes when each call shows the provider DeepInfra and 0 reasoning tokens. It fails when one call has no reasoning
        field, 1 reasoning token or another provider, and when there is no call, also when the calls come from a generator or from
        a folder with no Inspect log."""
        call = (['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0)
        self.assertTrue(simulate.rule0([call] * 3))
        for other in ((*call[:4], None), (*call[:4], 1), (*call[:3], 'Together', 0)):
            with self.subTest(call=other):
                self.assertFalse(simulate.rule0([call, other, call]))
        self.assertFalse(simulate.rule0([]))
        self.assertFalse(simulate.rule0(iter([])))
        with temporary_root() as root:
            self.assertFalse(simulate.rule0(simulate.log_calls(root)))


MAIN_ROWS = tuple(f'naming-{pair}-{side}' for pair in range(3, 9) for side in 'ab')  # The rows that the screen of the stub probe selects.
MAIN_L = 1  # The window of the stub probe: its c50 at R = 30 is about 2.5, so L = round(2.5) - 2 = 0, kept at 1.
PROBED = range(3, 21)  # The pairs of the main probe.
RULE = {state: 'AB'[int(g)] * 5 for state, g in MAJORITY.items()}  # A stub probe of the majority rule, 5 plays for each state.
DRIFT = {state: 'BBAAA' if state[1::2].count('B') == 1 else plays for state, plays in RULE.items()}  # 2 B of 5 after one B partner.
FLAT = dict.fromkeys(simulate.states(H), 'AAAAA')  # The incumbent of the probed row in each state.
PROBE_FILE = tomllib.loads((STUDY / 'g7-probe-main-mid.toml').read_text())
M2_PROBE_FILE, M2_MODEL = tomllib.loads((STUDY / 'g7-probe-m2.toml').read_text()), 'openrouter/google/gemma-4-31b-it'  # model2.md.
MAIN_ARMS = [(c, True) for c in (0, 1, 2, 3, 4, 5, 10)] + [(5, False)]  # The arms of the main run: the doses with feedback, then the no-feedback arm.
MAIN_FLIPS = {  # The flips of the 96 trials of the main run (main/main-mid), one mark for each arm of MAIN_ARMS. 2: a flip within 20
    # rounds (and so within 30), 3: a flip within 30 rounds only, -: no flip.
    'naming-3-a': '----322-', 'naming-3-b': '-----32-', 'naming-4-a': '--2-222-', 'naming-4-b': '----322-',
    'naming-5-a': '----332-', 'naming-5-b': '----322-', 'naming-7-a': '----222-', 'naming-7-b': '---2222-',
    'naming-8-a': '---3222-', 'naming-8-b': '----322-', 'naming-10-a': '---3222-', 'naming-10-b': '---2222-'}


def doses(L):
    """The doses with feedback and the dose of the no-feedback arm of the window L."""
    return (0, *range(L, L + 5), 10), L + 4


def run_folder(root, experiment, answers, open_trial=None, code=None):
    """Write a run folder of the experiment. answers maps each trial id to its answer: a dict (class scored), None (class format) or
    the name of another class with no answer. The trial open_trial has a Trial row and no End row. code is the code digest of each
    Trial row, if given."""
    trials, out = [], root / experiment['name']
    (out / 'trials').mkdir(parents=True)
    for trial_id, answer in answers.items():
        task_id, arrangement, repeat = trial_id.split('.')
        trials.append({'id': trial_id, 'task': task_id, 'arrangement': arrangement, 'repeat': int(repeat)})
        end = {'type': 'End', 'class': 'scored' if isinstance(answer, dict) else answer or 'format', 'quality': 1,
               'answer': json.dumps(answer) if isinstance(answer, dict) else None}
        rows = [{'type': 'Trial', **({'code': code} if code else {})}] + ([] if trial_id == open_trial else [end])
        (out / 'trials' / f'{trial_id}.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in rows))
    (out / 'run.json').write_text(json.dumps({'experiment': experiment, 'trials': trials}))
    return out


def probe_folder(root, plays=None, main=PROBE_FILE, **changes):
    """A stub folder of the main probe file main on the first incumbent of the pairs 3 to 20. plays maps a pair to its plays, else
    RULE."""
    return run_folder(root, {**main, **changes}, {f'naming-{k}-a.naming:probe{H}.1': {'task_id': f'naming-{k}-a', 'plays': (plays or {}).get(k, RULE)}
                                                  for k in PROBED})


def main_folders(root, change=lambda records: None, open_trial=None, rows=MAIN_ROWS, L=MAIN_L, probe=None, main=PROBE_FILE, **changes):
    """Stub folders of the main study of the probe file main: the main probe of the majority rule (probe_folder), and the majority
    populations (simulate.run, as the hub makes them) on rows at the doses of the window L and the no-feedback arm at L + 4. The
    run.json of the population has the file that the screen writes for rows and L, with changes. change can edit the population
    records first. The no-feedback trial of the sixth row has no record (class format)."""
    experiment = {**tomllib.loads(study('analysis').population_file(list(rows), L, main)), **changes}
    feedback_doses, nf = doses(L)
    records = {f"{row}.naming:n{N}h{H}c{c}{'' if feedback else 'nf'}.1": {'task_id': row, **simulate.run(MAJORITY, N, c, H, R, simulate.SEEDS[row], random.Random(0), feedback)}
               for row in rows for c, feedback in [(c, True) for c in feedback_doses] + [(nf, False)]}
    change(records)
    records[f'{rows[5]}.naming:n{N}h{H}c{nf}nf.1'] = None
    return probe_folder(root, main=main, **(probe or {})), run_folder(root, experiment, records, open_trial)


def analyse(*folders, extra=()):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        study('analysis').main([str(folder) for folder in folders] + ['--boots', '20', '--sims', '20', '--draws', '2000', *extra])
    return output.getvalue()


def screen(probe_run, out):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        study('analysis').main(['screen', str(probe_run), '--out', str(out), '--boots', '20', '--sims', '20'])
    return output.getvalue()


class AnalysisTests(unittest.TestCase):
    def test_G7_over_tasks_draws_tasks_before_pairs_and_bootstrap_divides_the_tail(self):
        """Fault: over_tasks (experiments/g5_contrasts.py, the test of H1 and E) treats the pairs of one task as independent, or
        bootstrap (lab/__main__.py, which g5_contrasts.py imports) uses the uncorrected tail. Witness: seven tasks where three tasks
        carry each win, and the G4 pattern of 3 wins and 6 ties with the 167th smallest and largest of 10,000 means of
        random.Random(0), computed here. Verdict: over_tasks is positive at 5% and inconclusive at 5%/3. bootstrap with three tests
        gives that interval and inconclusive, and with one test the 5% interval and positive."""
        from lab.__main__ import bootstrap
        three = {f'task-{number}': [int(number <= 3)] * 6 for number in range(1, 8)}
        self.assertEqual([study('analysis').over_tasks(three, tests).rsplit(' ', 1)[1] for tests in (1, 3)], ['positive', 'inconclusive'])
        sample = [1, 1, 1] + [0] * 6
        draw = random.Random(0).choices
        means = sorted(sum(draw(sample, k=9)) / 9 for _ in range(10_000))
        self.assertEqual(bootstrap(sample, tests=3), f'interval=[{means[166]:g}, {means[-167]:g}] inconclusive')
        self.assertEqual(bootstrap(sample), f'interval=[{means[500]:g}, {means[-501]:g}] positive')

    def test_G7_known_answers_of_H1_and_of_the_tail_of_the_null(self):
        """Fault: T of H1 is not the mean over the trials with feedback of (c - mean dose) x flip, it counts the no-feedback arm, its
        mean dose is not the mean of the trials, or its test is not the bootstrap over word pairs of over_tasks with one test; or the
        tail of the live no-feedback flips is wrong; or the step width reads the curve at other levels than 0.2 and 0.8. Witness:
        records of 4 word pairs with known flips at the doses 0, 3 to 7 and 10 (mean dose 5), the no-feedback arm, and curves with
        known answers. Verdict: T = 8/7 and positive if each trial flips at c >= 5, with the interval of over_tasks for one test over
        the pairs. -8/7 and negative if each flips at c <= 4, 0 and not positive if each flips, also with one c = 10 trial less. A flip
        of the no-feedback arm does not change T. The tail is the Poisson binomial tail. The width of the step is the dose at 0.8
        minus the dose at 0.2."""
        analysis, design = study('analysis'), (0, 3, 4, 5, 6, 7, 10)

        def records(flip, nf=False):
            rows = [f'naming-{pair}-{side}' for pair in range(3, 7) for side in 'ab']
            found = [{'task_id': row, 'n': N, 'c': c, 'r': 3, 'feedback': True, 'rounds': ['B' * c + ('B' if flip(c) else 'A') * (N - c)] * 3}
                     for row in rows for c in design]
            return found + [{'task_id': row, 'n': N, 'c': 7, 'r': 3, 'feedback': False, 'rounds': ['B' * N] * 3} for row in rows if nf]
        up = analysis.h1(records(lambda c: c >= 5), draws=2000)
        self.assertAlmostEqual(up['T'], 8 / 7)
        self.assertTrue(up['passed'], up)
        by_pair = {f'naming-{pair}': [(c - 5) * (c >= 5) for side in 'ab' for c in design] for pair in range(3, 7)}
        self.assertEqual(up['test'], analysis.over_tasks(by_pair, 1, 0, 2000))
        self.assertEqual(analysis.h1(records(lambda c: c >= 5, nf=True), draws=2000), up)
        down = analysis.h1(records(lambda c: c <= 4), draws=2000)
        self.assertAlmostEqual(down['T'], -8 / 7)
        self.assertFalse(down['passed'])
        self.assertIn('negative', down['test'])
        for flat in (records(lambda c: True), records(lambda c: True)[:-1]):
            self.assertAlmostEqual(analysis.h1(flat, draws=2000)['T'], 0)
            self.assertFalse(analysis.h1(flat, draws=2000)['passed'])
        self.assertAlmostEqual(analysis.tail([0.5, 0.5], 1), 0.75)
        self.assertAlmostEqual(analysis.tail([0.1, 0.2, 0.3], 2), 0.1 * 0.2 + 0.1 * 0.3 + 0.2 * 0.3 - 2 * 0.1 * 0.2 * 0.3)
        self.assertAlmostEqual(analysis.tail([0.0] * 16, 1), 0)
        self.assertAlmostEqual(analysis.tail([0.3] * 16, 0), 1)
        self.assertAlmostEqual(simulate.c50({0: 0, 1: 0.2, 2: 0.5, 3: 0.8, 4: 1}, 0.8) - simulate.c50({0: 0, 1: 0.2, 2: 0.5, 3: 0.8, 4: 1}, 0.2), 2)

    def test_G7_the_flips_of_the_main_run_give_the_published_rates_c50_intervals_and_E(self):
        """Fault: the flip rate counts the no-feedback arm, the c50 interval is not the 90% interval of the bootstrap over the word
        pairs, or the E bootstrap does not draw the trials of each drawn pair again. Each of these one-line faults passed the tests
        and changes a published number (L-S1, L-S3 and L-S4 of the audit of 2026-11-30). Witness: records with the flips of the 96
        trials of the main run (MAIN_FLIPS), p_nf 0 at each window dose as in the run, and 10,000 draws from the seed 0. The seeds 0
        to 5 give the same values. Verdict: the published numbers of docs/study-report-g7.md. The flips at c = 0 to 5 and 10 are 0,
        0, 1, 4, 11, 12 and 12 of 12 within 30 rounds, and 0, 0, 1, 2, 6, 10 and 12 within 20 rounds. The 12 trials of the
        no-feedback arm at c = 5 do not count. c50 is 3.29 with the interval [2.83, 3.56] within 30 rounds, and 4.00 with [3.40, 4.60]
        within 20 rounds. E is 28 / 60 = 0.467, and its 5th percentile is 0.350. This pins the pre-registered two-stage bootstrap of
        E: with the trials of each pair kept as they are, the 5th percentile is 0.400."""
        analysis = study('analysis')
        records = [{'task_id': row, 'n': N, 'c': c, 'r': R, 'feedback': feedback,
                    'rounds': ['B' * N if mark == '2' and i >= 17 or mark != '-' and i >= R - 3 else 'B' * c + 'A' * (N - c) for i in range(R)]}
                   for row, marks in MAIN_FLIPS.items() for (c, feedback), mark in zip(MAIN_ARMS, marks)]
        for r, flips in ((None, (0, 0, 1, 4, 11, 12, 12)), (20, (0, 0, 1, 2, 6, 10, 12))):
            with self.subTest(r=r):
                self.assertEqual(analysis.rates(records, r), {c: k / 12 for c, k in zip((0, 1, 2, 3, 4, 5, 10), flips)})
        self.assertEqual([round(simulate.c50(analysis.rates(records, r)), 2) for r in (None, 20)], [3.29, 4.0])
        self.assertEqual([tuple(round(value, 2) for value in analysis.interval(records, random.Random(0), 10_000, r)) for r in (None, 20)],
                         [(2.83, 3.56), (3.4, 4.6)])
        e = simulate.emergence(records, {(row, c): 0.0 for row in MAIN_FLIPS for c in range(1, 6)}, random.Random(0), 10_000)
        self.assertEqual((round(e['E'], 3), round(e['low'], 3), e['passed']), (0.467, 0.35, True))

    def test_G7_known_answers_of_the_falsifiers_and_of_the_choice_of_pairs(self):
        """Fault: a falsifier reads the point E in place of the bootstrap, has another level than 5% or another drift threshold than
        2 trials at c = 0; or the choice of pairs takes other pairs than the first 6 that pass, does not take 4 or 5, or takes fewer
        than 4 (decision C of the main review); or the bound of the screen runs without feedback. Witness: the falsifiers of known
        results and of 11 live no-feedback trials with 1 flip, at p_nf 0.004 and 0.005 for each trial. Screen tables with 7, 5 and 3
        passing pairs. simulate.null with a stubbed curve. Verdict: the falsifiers of E and of H1 follow the bootstrap verdicts. The
        tail of 1 flip is 0.0431 at 0.004 (true) and 0.0537 at 0.005 (false). 1 flip at c = 0 is false and 2 are true. The choice is
        the first 6 of 7, all 5 of 5 and none of 3. The bound with feedback runs each simulation with feedback."""
        analysis = study('analysis')
        live = [{'task_id': f'naming-{k}-a', 'c': 5, 'feedback': False, 'n': N, 'r': 3, 'rounds': ['B' * N if k == 3 else 'B' * 5 + 'A' * 15] * 3} for k in range(3, 14)]

        def verdicts(e, one, rate, zero):
            return [true for _, true, _ in analysis.falsifiers(e, one, live, {(record['task_id'], 5): rate for record in live}, zero)]
        failed, passed = {'E': 0.3, 'low': -0.1, 'passed': False}, {'E': 0.3, 'low': 0.1, 'passed': True}
        self.assertEqual(verdicts(failed, {'passed': True}, 0.5, [False] * 12), [True, False, False, False])
        self.assertEqual(verdicts(passed, {'passed': False}, 0.004, [True] + [False] * 11), [False, True, True, False])
        self.assertEqual(verdicts(passed, {'passed': True}, 0.005, [True, True] + [False] * 10), [False, False, False, True])
        self.assertAlmostEqual(analysis.tail([0.004] * 11, 1), 1 - 0.996 ** 11)
        table = lambda passes: [(f'naming-{k}', {}, k in passes) for k in PROBED]
        self.assertEqual(analysis.chosen(table({3, 5, 7, 8, 9, 10, 11})), ['naming-3', 'naming-5', 'naming-7', 'naming-8', 'naming-9', 'naming-10'])
        self.assertEqual(analysis.chosen(table({4, 12, 13, 19, 20})), ['naming-4', 'naming-12', 'naming-13', 'naming-19', 'naming-20'])
        self.assertEqual(analysis.chosen(table({3, 4, 5})), [])
        seen = []

        def fake(g, n, h, rounds, doses, sims, rng, feedback=True):
            seen.append(feedback)
            return {doses[0]: 0.0}
        probe_record = {'task_id': 'naming-3-a', 'plays': {state: 'AB' for state in simulate.states(H)}}
        with patch.object(simulate, 'curve', fake):
            simulate.null([probe_record], ['naming-3-a'], [0], N, R, random.Random(0), boots=5, sims=5, feedback=True)
        self.assertEqual(set(seen), {True})

    def test_G7_analysis_reads_the_main_folders_and_prints_each_result(self):
        """Fault: the analysis of part 8 of the design is not built, or it reads the main records wrong: the screen, the window, E, H1,
        H2, the falsifier checks or the descriptions. Witness: stub folders of the main study (main_folders) with one invalid play,
        analysed with 20 x 20 bootstrap runs for p_nf and the screen and 2,000 draws. Then the same folders with flips at c = 0 in 2
        trials and a flip of the live no-feedback trial of naming-3-a, and an Inspect log of 4 calls: one good call, one with no
        reasoning field, one with another provider and one with 2 reasoning tokens.
        Verdict: the output has the screen table and the window [1, 2, 3, 4, 5]. E is 35/60 = 0.583 and passes, H1 is T = 1.109 and
        positive, H2 passes, and no falsifier is true. The flip rate at c = 3 is 11/12 within 30 rounds and 4/12 within 20 rounds, so
        c50 is 2.55 and 3.25, and the step width within 30 rounds is 0.65. The output counts 1 invalid play of 46,350 and the classes
        of the 96 trials. With the changed records, the falsifiers of the null and of drift are true, the falsifier of H1 follows the
        verdict of H1, and E does not change. The line of the calls shows that stop rule 0 fails when a call has no reasoning field
        and when a folder has no Inspect log (A6 of the audit of 2026-11-30). It counts each cause of the failure."""
        def invalid(records):
            record = records[f'naming-3-a.naming:n{N}h{H}c0.1']
            record['rounds'][0] = 'x' + record['rounds'][0][1:]

        def changed(records):
            invalid(records)
            for row in ('naming-3-a', 'naming-4-b'):
                records[f'{row}.naming:n{N}h{H}c0.1']['rounds'][-3:] = ['B' * N] * 3
            records[f'naming-3-a.naming:n{N}h{H}c5nf.1']['rounds'][-3:] = ['B' * N] * 3
        call = (['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0)
        calls = [call, (*call[:4], None), (*call[:3], 'Together', 0), (*call[:4], 2)]
        with temporary_root() as root:
            text = analyse(*main_folders(root / 'base', invalid))
            with patch.object(simulate, 'log_calls', lambda folder: iter(calls)):
                again = analyse(*main_folders(root / 'changed', changed))
        self.assertRegex(again, r'(?m)/g7-main-mid: 4 calls, providers DeepInfra 3, Together 1, reasoning tokens up to 2, 1 with no reasoning field, 1 with another provider, 1 with more than 0 reasoning tokens: stop rule 0 fails$')
        self.assertRegex(text, r'(?m)/g7-main-mid: 0 calls, providers no Inspect log, reasoning tokens up to None, 0 with no reasoning field, 0 with another provider, 0 with more than 0 reasoning tokens: stop rule 0 fails$')
        e_line = lambda output: next(line for line in output.splitlines() if line.startswith('E (primary)'))
        self.assertRegex(text, r'(?m)^naming-3 a: rule 2 yes, c = 0 bound 0\.00, b: rule 2 yes, c = 0 bound 0\.00: pass$')
        self.assertRegex(e_line(text), r'^E \(primary\): E = 0\.583 over the window \[1, 2, 3, 4, 5\], .+: PASS$')
        self.assertRegex(text, r'(?m)^H1 \(secondary\): T = 1\.109, interval=\[\d\.\d+, \d\.\d+\] positive$')
        self.assertRegex(text, r'(?m)^H2 \(descriptive\): pass')
        self.assertEqual(re.findall(r'(?m)^falsifier, .+: (\w+)', text), ['no'] * 4)
        self.assertIn('c50 within 30 rounds: 2.55', text)
        self.assertIn('c50 within 20 rounds: 3.25', text)
        self.assertIn('step width (0.2 to 0.8) within 30 rounds: 0.65', text)
        self.assertIn('invalid plays: 1 of 46350', text)
        self.assertIn('classes of the 96 trials: scored 95, format 1', text)
        self.assertEqual(e_line(again), e_line(text))
        h1_positive = re.search(r'(?m)^H1 \(secondary\): .+ positive$', again) is not None
        self.assertEqual(re.findall(r'(?m)^falsifier, .+: (\w+)', again), ['no', 'no' if h1_positive else 'yes', 'yes', 'yes'])
        self.assertIn('1 of 11 live no-feedback trials flip', again)
        self.assertIn('c = 0 flips in 2 of 12 trials', again)

    def test_G7_reproduce_gives_the_published_results_and_refuses_changed_data(self):
        """Fault: the data of the study in the repository do not give the published critical masses, or reproduce.py accepts data that
        do not agree with the code. Witness: reproduce.py on data/, then again with one word changed in the first reply of one trial,
        with the published c50 of N = 200 changed, and with another SHA-256 of one file.
        Verdict: the first run plays the 52,560 calls again, prints c50 = 3.29, 3.29, 8.00, 18.00, 36.00 and 4.20, and ends with OK.
        Each changed run raises."""
        reproduce = study('reproduce')
        real, trial = reproduce.results.rows, 'naming-3-a.naming:n20h3c4.1.jsonl'

        def changed(path):
            rows = real(path)
            if path.name == trial:
                next(row for row in rows if row['type'] == 'ModelReply')['text'] = 'none'
            return rows
        output = io.StringIO()
        with patch.dict(tasks.EXTRA), contextlib.redirect_stdout(output):
            reproduce.main([])
            with patch.object(reproduce.results, 'rows', changed), self.assertRaisesRegex(ValueError, 'naming-3-a.naming:n20h3c4.1: '):
                reproduce.main([])
            with patch.dict(reproduce.PUBLISHED, {'n200': 35.0}), self.assertRaisesRegex(ValueError, 'c50 is not the published one: n200$'):
                reproduce.main([])
            with patch.dict(reproduce.SHA256, {'records.jsonl.xz': '0'}), self.assertRaisesRegex(ValueError, 'SHA-256 .+: records.jsonl.xz$'):
                reproduce.main([])
        text = output.getvalue().split('\nOK\n')[0]
        self.assertIn('5760 calls of the probe and 46800 calls of the 96 trials', text)
        self.assertEqual(re.findall(r'(?m)^(\w+): .+ c50 ([\d.]+) \(published', text),
                         [('main', '3.29'), ('repeat', '3.29'), ('n50', '8.00'), ('n100', '18.00'), ('n200', '36.00'), ('model2', '4.20')])

    def test_G7_the_post_hoc_fits_start_from_the_fit_of_the_study(self):
        """Fault: posthoc.py compares its fits with another fit than the fit that the study ran, or its pool of the passing pairs
        also uses other pairs, so a post-hoc number does not start from the published fit. Witness: stub probes of the pairs 3 to 20:
        the majority rule, DRIFT on the pairs 4 and 6, and FLAT on pair 5. Verdict: posthoc.policies with the clip 0.01 gives the g of
        simulate.policies for each row to the last bit. With the pool of the pairs 3, 7 and 8, it gives the g of simulate.policies on
        the probe of these pairs only. The joint fit and the Jeffreys estimate give other values."""
        posthoc = study('posthoc')
        records = [{'task_id': f'naming-{k}-a', 'plays': {4: DRIFT, 5: FLAT, 6: DRIFT}.get(k, RULE)} for k in PROBED]
        rows = [f'naming-{k}-{side}' for k in (3, 7, 8) for side in 'ab']
        built = posthoc.policies(records, rows)
        self.assertEqual(built, simulate.policies(records, rows))
        kept = ('naming-3', 'naming-7', 'naming-8')
        self.assertEqual(posthoc.policies(records, rows, pool=kept), simulate.policies([record for record in records if record['task_id'][:-2] in kept], rows))
        self.assertNotEqual(posthoc.policies(records, rows, joint=True), built)
        self.assertNotEqual(posthoc.policies(records, rows, estimate=posthoc.jeffreys), built)

    def test_G7_analysis_refuses_a_folder_that_it_must_not_read(self):
        """Fault: the analysis reads a contrast of the main study before all main trials end, leaves out a trial that the platform or
        the budget stopped without a word, reads a pilot folder as a main folder (stop rule 7), or reads a population file that is
        not the file of the screen of its probe (should-fix 1 and 2 of the main review). Witness: the stub folders of the analysis
        test with a population trial that has a Trial row and no End row, a population trial with no file (state waiting), a probe
        trial with no End row, a population or probe folder of another experiment, and a population of the pairs 4 to 9, of the
        window L = 3, of another model and of another pin. Then a population trial of class platform, with and without --leave-out.
        Verdict: each folder raises an error that names the folder and the cause, and the command prints nothing. With --leave-out
        of the platform trial, the analysis runs and prints the trial. --leave-out of a scored trial raises an error."""
        lost = f'naming-4-a.naming:n{N}h{H}c3.1'
        with temporary_root() as root:
            probe_run, population_run = main_folders(root / 'open', open_trial=lost)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertRaisesRegex(ValueError, re.escape(f'{population_run} is not complete: 1 of 96 trials have no End row'), analyse, probe_run, population_run)
            self.assertEqual(output.getvalue(), '')
            probe_run, population_run = main_folders(root / 'waiting')
            (population_run / 'trials' / f'{lost}.jsonl').unlink()
            self.assertRaisesRegex(ValueError, re.escape(f'{population_run} is not complete: 1 of 96 trials have no End row'), analyse, probe_run, population_run)
            probe_run, population_run = main_folders(root / 'probe')
            (probe_run / 'trials' / f'naming-3-a.naming:probe{H}.1.jsonl').write_text('{"type": "Trial"}\n')
            self.assertRaisesRegex(ValueError, re.escape(f'{probe_run} is not complete'), analyse, probe_run, population_run)
            for name, folders in (('g7-pilot-mid', main_folders(root / 'pilot', name='g7-pilot-mid')),
                                  ('g7-probe-mid', main_folders(root / 'pilot-probe', probe={'name': 'g7-probe-mid'}))):
                self.assertRaisesRegex(ValueError, f"the experiment '{name}'", analyse, *folders)
            for key, folders in (('tasks', main_folders(root / 'rows', rows=tuple(f'naming-{k}-{side}' for k in range(4, 10) for side in 'ab'))),
                                 ('arrangements', main_folders(root / 'window', L=3)),
                                 ('model', main_folders(root / 'model', model='openrouter/qwen/qwen3.5-9b')),
                                 ('pin', main_folders(root / 'pin', pin={'provider': 'deepinfra/fp8', 'temperature': 0.7, 'reply_tokens': 16}))):
                with self.subTest(key=key), contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertRaisesRegex(ValueError, re.escape(f'{folders[1]} is not the file of the screen of {folders[0]}: {key}'), analyse, *folders)
                    self.assertEqual(output.getvalue(), '')
            probe_run, population_run = main_folders(root / 'platform', lambda records: records.update({lost: 'platform'}))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertRaisesRegex(ValueError, re.escape(f'{population_run} has trials with no record of the class platform or budget: {lost} (platform)'),
                                       analyse, probe_run, population_run)
            self.assertEqual(output.getvalue(), '')
            self.assertIn(f'left out with --leave-out: {lost} (platform)', analyse(probe_run, population_run, extra=('--leave-out', lost)))
            self.assertRaisesRegex(ValueError, 'only a trial with no record of the class platform or budget',
                                   analyse, probe_run, population_run, extra=('--leave-out', f'naming-3-a.naming:n{N}h{H}c3.1'))

    def test_G7_the_pair_screen_writes_the_population_file_of_the_pairs_that_pass(self):
        """Fault: the screen of the main probe passes a pair with a row that fails stop rule 2 or whose upper bound of the flip rate at
        c = 0 is over 0.05, takes other pairs than the first 6 that pass, does not apply the fallback of 4 or 5 pairs, takes another
        window than the window rule on the selected rows, writes another file than part 9 of the design, or writes a file when it must
        stop (decisions A to D of the main review). Witness: stub folders of the main probe on the pairs 3 to 20: the majority rule
        (RULE), a pair 4 that always plays the incumbent of its probed row (FLAT), and a pair 6 that plays B in 2 of 5 calls after one
        B partner (DRIFT). Then DRIFT on the pairs 4 to 16, FLAT on each pair, 10% invalid replies, and no window. 20 x 20 bootstrap
        runs for the bound. Verdict: pair 4 fails rule 2 in both rows, and pair 6 passes rule 2 but its row a has the bound 1.00. The
        file has both rows of the pairs 3, 5, 7, 8, 9 and 10, the window L = 1 (doses 0, 1 to 5 and 10, the no-feedback arm at 5).
        It loads as 96 trials, and with the main probe file the plan gives 5,760 + 46,800 calls, an estimate of 1.67535 USD and a
        bound of 4.7304 USD. With DRIFT on the pairs 4 to 16, the file has the 5 pairs 3 and 17 to 20, and the output gives the power
        of 5 pairs. FLAT on each pair stops the rung with the share of the pairs that fail. The invalid replies and no window exit
        with "Stop and ask". The probes that stop write no file."""
        from lab.glue import experiment
        analysis, plan = study('analysis'), study('plan')
        with temporary_root() as root:
            out = root / 'g7-main-mid.toml'
            text = screen(probe_folder(root / 'screen', {4: FLAT, 6: DRIFT}), out)
            table = {line.split()[0]: line.split()[-1] for line in text.splitlines() if line.startswith('naming-')}
            self.assertEqual(table, {f'naming-{k}': 'fail' if k in (4, 6) else 'pass' for k in PROBED})
            self.assertRegex(text, r'(?m)^naming-4 a: rule 2 no, .+, b: rule 2 no, ')
            self.assertRegex(text, r'(?m)^naming-6 a: rule 2 yes, c = 0 bound 1\.00, b: rule 2 yes, c = 0 bound 0\.00: fail$')
            self.assertIn('window: L = 1', text)
            shutil.copy(STUDY / 'naming.py', root)
            with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
                config, trials = experiment(out, 'docker')
                rows = plan.plan([STUDY / 'g7-probe-main-mid.toml', out])
            self.assertEqual(config['tasks'], [f'naming-{k}-{side}' for k in (3, 5, 7, 8, 9, 10) for side in 'ab'])
            self.assertEqual(config['arrangements'], [f'naming:n20h3c{c}' for c in (0, 1, 2, 3, 4, 5, 10)] + ['naming:n20h3c5nf'])
            self.assertEqual((config['name'], config['model'], config['pin'], config['calls'], config['tokens'], config['repeats'], config['messages'], len(trials)),
                             ('g7-main-mid', 'openrouter/qwen/qwen3.8-27b', {'provider': 'deepinfra/fp8', 'temperature': 0.5, 'reply_tokens': 16}, 600, 1440000, 1, 0, 96))
            self.assertEqual([row['calls'] for row in rows], [5760, 46800])
            self.assertAlmostEqual(sum(row['estimate'] for row in rows), 1.67535)
            self.assertAlmostEqual(sum(row['bound'] for row in rows), 4.7304)
            five = root / 'five.toml'
            text = screen(probe_folder(root / 'five', dict.fromkeys(range(4, 17), DRIFT)), five)
            self.assertIn('tasks = ' + json.dumps([f'naming-{k}-{side}' for k in (3, 17, 18, 19, 20) for side in 'ab']), five.read_text())
            self.assertRegex(text, r'(?m)^power of 5 pairs x 2 from the sizing method: ')
            cases = [('flat', dict.fromkeys(PROBED, FLAT), r'18 of 18 pairs \(100%\) fail the screen. Stop at this rung'),
                     ('invalid', {3: dict.fromkeys(simulate.states(H), 'xxxxx')}, 'Stop and ask'), ('none', {}, 'Stop and ask')]
            for name, plays, message in cases:
                with self.subTest(probe=name):
                    target = root / f'{name}.toml'
                    with patch.object(simulate, 'window', (lambda curve: None) if name == 'none' else simulate.window):
                        self.assertRaisesRegex(SystemExit, message, screen, probe_folder(root / name, plays), target)
                    self.assertFalse(target.exists())

    def test_G7_the_screen_bound_is_the_95th_percentile_at_0_05_with_rule_2_and_the_window_of_the_selected_rows(self):
        """Fault: the bound of the screen is another percentile than the 95th (for example the median), a row passes with a bound over
        0.05 (for example 0.1), a row that fails stop rule 2 passes on its bound alone, or the window comes from other rows than the
        selected rows (should-fix 1 of round 2 of the main review). Witness: analysis.screen on stub probes of the pairs 3 to 9, with
        100 bootstrap fits and a stubbed curve. Each row gets the rate 0 in 95 fits and its rate x in 5 fits, so its 95th percentile
        is x and its median is 0. Row a of pair 5 has x = 0.05, row a of pair 6 has x = 0.06, and each other row has x = 0. Pair 4
        plays FLAT, so it fails stop rule 2, and the other pairs play RULE. The stubbed curve of the window steps at c = 6 for the
        selected rows and at c = 9 for each other set of rows. Verdict: the bound of each row is its x, so pair 5 passes and pair 6
        fails. Pair 4 fails with the bound 0. The selected rows are the pairs 3, 5, 7, 8 and 9, each fit has a rate for each row,
        and L = 3 (c50 5.5), not 5."""
        analysis, boots = study('analysis'), 100
        records = [{'task_id': f'naming-{k}-a', 'plays': FLAT if k == 4 else RULE} for k in range(3, 10)]
        high, calls = {'naming-5-a': 0.05, 'naming-6-a': 0.06}, {}
        passing = [f'naming-{k}-{side}' for k in (3, 5, 7, 8, 9) for side in 'ab']

        def fake(g, n, h, rounds, doses, sims, rng, feedback=True):
            if len(doses) > 1:  # The curve of the window.
                return {c: float(c >= (6 if sorted(g) == sorted(passing) else 9)) for c in doses}
            (row,) = g
            calls[row] = calls.get(row, 0) + 1
            return {doses[0]: high.get(row, 0.0) if calls[row] % 20 == 0 else 0.0}
        with patch.object(simulate, 'curve', fake):
            table, rows, L = analysis.screen(records, boots=boots, sims=5)
        expected = {f'naming-{k}-{side}': (k != 4, high.get(f'naming-{k}-{side}', 0.0)) for k in range(3, 10) for side in 'ab'}
        self.assertEqual({row: value for _, values, _ in table for row, value in values.items()}, expected)
        self.assertEqual([name for name, _, passed in table if passed], ['naming-3', 'naming-5', 'naming-7', 'naming-8', 'naming-9'])
        self.assertEqual(rows, passing)
        self.assertEqual(calls, dict.fromkeys(expected, boots))
        self.assertEqual(L, 3)

    def test_G7_model2_screen_and_analysis_take_the_model_and_the_pin_of_the_probe(self):
        """Fault: the screen writes the model and the pin of qwen into the population file of the probe of model 2, the analysis reads a
        population of one model against the probe of the other, or the screen no longer writes the file of the published screen
        (model2.md). Witness: a stub folder of g7-probe-m2.toml (the majority rule, FLAT on pair 4 and DRIFT on pair 6) through the
        screen, stub folders of the study of each probe file through the analysis, and the file of the published screen. Verdict: the
        screen writes g7-m2 with the model and the pin of g7-probe-m2.toml, and with the rows and the window that the same plays give
        for qwen. The analysis of the folders of model 2 passes E. It refuses a population g7-main-mid with the probe of model 2, a
        population g7-m2 with the probe of qwen, and a population g7-m2 with the model of qwen. The text for both incumbents of the pairs
        3, 4, 5, 7, 8 and 10 at L = 1 with the probe of qwen is the committed g7-main-mid.toml to the byte."""
        analysis = study('analysis')
        with temporary_root() as root:
            out = root / 'g7-m2.toml'
            screen(probe_folder(root / 'screen', {4: FLAT, 6: DRIFT}, main=M2_PROBE_FILE), out)
            config = tomllib.loads(out.read_text())
            self.assertEqual((config['name'], config['model'], config['pin']), ('g7-m2', M2_MODEL, M2_PROBE_FILE['pin']))
            self.assertEqual(config['tasks'], [f'naming-{k}-{side}' for k in (3, 5, 7, 8, 9, 10) for side in 'ab'])
            self.assertEqual(config['arrangements'], [f'naming:n20h3c{c}' for c in (0, 1, 2, 3, 4, 5, 10)] + ['naming:n20h3c5nf'])
            self.assertRegex(analyse(*main_folders(root / 'm2', main=M2_PROBE_FILE)), r'(?m)^E \(primary\): E = 0\.583 over the window \[1, 2, 3, 4, 5\], .+: PASS$')
            qwen_probe, m2_population = probe_folder(root / 'qwen'), main_folders(root / 'other', main=M2_PROBE_FILE)[1]
            for folders, refusal in ((main_folders(root / 'name', main=M2_PROBE_FILE, name='g7-main-mid'), "has the experiment 'g7-main-mid', and the analysis needs g7-m2"),
                                     ((qwen_probe, m2_population), "has the experiment 'g7-m2', and the analysis needs g7-main-mid"),
                                     (main_folders(root / 'model', main=M2_PROBE_FILE, model=PROBE_FILE['model']), 'is not the file of the screen of .+: model$')):
                with self.subTest(refusal=refusal), contextlib.redirect_stdout(io.StringIO()):
                    self.assertRaisesRegex(ValueError, refusal, analyse, *folders)
        published = [f'naming-{k}-{side}' for k in (3, 4, 5, 7, 8, 10) for side in 'ab']
        self.assertEqual(analysis.population_file(published, 1, PROBE_FILE), (STUDY / 'g7-main-mid.toml').read_text())

    def test_G7_model2_band_of_c50_follows_the_window_and_the_trials(self):
        """Fault: the comparison of model 2 with qwen (repeat.py, R4) uses the c50 band of the grid of qwen and of 12 trials for each
        dose for each window of model 2. A grid without the doses 1 and 2 cannot give that band under the qwen curve, and 4 or 5 pairs
        give 8 or 10 trials (S3 and S6 of review 1 of model2.md). Or the registered bands are not the bands of the code. Witness:
        repeat.band with 20,000 draws at L = 1 and 12 trials, and at L = 4 and 8 trials, and repeat.decide at each key of BAND with c50
        at each edge, 0.01 outside each edge, and with no c50. Verdict: BAND has each live dose 5 to 9 and 12, 10 or 8 trials. At L = 1
        and 12 trials the code gives the band of repeat.md [2.66, 3.91]. The code gives the registered band at L = 4 and 8 trials
        within 0.05. An edge is in its band, and no c50 fails R4."""
        repeat = study('repeat')
        self.assertEqual(set(repeat.BAND), {(top, trials) for top in range(5, 10) for trials in (12, 10, 8)})
        self.assertEqual(repeat.BAND[5, 12], (2.66, 3.91))
        for (L, trials, tolerance), want in (((1, 12, 0.03), (2.66, 3.91)), ((4, 8, 0.05), repeat.BAND[8, 8])):
            with self.subTest(L=L, trials=trials):
                for got, edge in zip(repeat.band(L, trials, 20_000), want):
                    self.assertAlmostEqual(got, edge, delta=tolerance)
        base = {'rule0': True, 'E': True, 'H1': True, 'F3': False, 'F4': False, 'top_rate': 1.0, 'low_rate': 0.0}
        for (top, trials), (low, high) in repeat.BAND.items():
            with self.subTest(top=top, trials=trials):
                verdict = lambda c50: repeat.decide({**base, 'top': top, 'trials': trials, 'c50': c50})[1]
                self.assertEqual([verdict(low), verdict(high)], ['REPEATS'] * 2)
                self.assertEqual([verdict(round(low - 0.01, 2)), verdict(round(high + 0.01, 2)), verdict(None)], ['PARTLY REPEATS: R4 failed'] * 3)

    def test_G7_repeat_criteria_say_what_must_hold(self):
        """Fault: repeat.py prints each criterion after held or FAILED. A criterion that gives the found value as a fact reads as the
        opposite of the result in a FAILED row ("FAILED R4 c50 within 30 rounds 4.20 is in [2.66, 3.91]", the run of model 2).
        Witness: repeat.decide with c50 4.20 above the band at the live dose 6 and 12 trials. Verdict: R4 fails, each criterion
        says what must hold, and R3 and R4 give each found value apart from its limit."""
        repeat = study('repeat')
        low, high = repeat.BAND[6, 12]
        checks, verdict = repeat.decide({'rule0': True, 'E': True, 'H1': True, 'F3': False, 'F4': False, 'top': 6, 'trials': 12,
                                         'top_rate': 1.0, 'low_rate': 0.0, 'c50': 4.2})
        texts = {text.split()[0]: text for text, held in checks}
        self.assertEqual(verdict, 'PARTLY REPEATS: R4 failed')
        self.assertEqual(sorted(texts), ['R0', 'R1', 'R2', 'R3', 'R4', 'R5'])
        self.assertTrue(all(' must ' in text for text in texts.values()), texts)
        self.assertEqual(texts['R3'], 'R3 c = 6: the flip rate with feedback must be 0.75 or more (found 1.00), and falsifier 3 must be false')
        self.assertEqual(texts['R4'], f'R4 c50 within 30 rounds must be in [{low}, {high}] (found 4.20), '
                                      'and the flip rate at L = 2 must be under 0.5 (found 0.00)')

    def test_G7_model2_c50_at_or_below_the_lowest_window_dose_is_not_resolved(self):
        """Fault: at L = 4 and 5 a flip rate of 0.5 or more at the lowest window dose L puts c50 between c = 0 and L. Then c50 depends
        almost only on the rate at L, and R4 gives SAME THRESHOLD for a true c50 from about 1.3 to 4.3 (B1 of review 1 of model2.md).
        Witness: repeat.decide at each live dose with c50 at the upper edge of the band and a flip rate at L of 0.49 and 0.5, and with
        a failed R5. At L = 1 and 2 (N1 of review 2), a flip rate at L of 0.5 or more with c50 = L, for 12, 10 and 8 trials. Verdict:
        under 0.5 the band classes c50. At 0.5 or more and L = 3 to 5 R4 fails, and the verdict says that c50 is at or below L and not
        resolved against the band. At L = 1 and 2, L is under each band, so c50 is under the band (LOWER), and the verdict has no note."""
        repeat = study('repeat')
        base = {'rule0': True, 'E': True, 'H1': True, 'F3': False, 'F4': False, 'top_rate': 1.0, 'trials': 12}
        verdict = lambda **change: repeat.decide({**base, **change})[1]
        for top in range(5, 10):
            with self.subTest(top=top):
                c50 = repeat.BAND[top, 12][1]
                self.assertEqual(verdict(top=top, low_rate=0.49, c50=c50), 'REPEATS')
                if top >= 7:
                    self.assertEqual(verdict(top=top, low_rate=0.5, c50=c50),
                                     f'PARTLY REPEATS: R4 failed (c50 is at or below L = {top - 4}, so the band does not resolve it)')
        for top in (5, 6):
            for trials in (12, 10, 8):
                with self.subTest(top=top, trials=trials):
                    self.assertEqual(verdict(top=top, trials=trials, low_rate=0.5, c50=float(top - 4)), 'PARTLY REPEATS: R4 failed')
        self.assertEqual(verdict(top=9, low_rate=1.0, c50=0.5, F4=True),
                         'PARTLY REPEATS: R4, R5 failed (c50 is at or below L = 5, so the band does not resolve it)')

    def test_G7_model2_rule_0_checks_the_list_price_of_each_call(self):
        """Fault: the pin deepinfra/fp8 also matches the priority endpoint of Gemma 4 31B at 1.5 x the price, and rule 0 sees only
        the provider name, so a probe on the priority endpoint passes (S1 of review 1 of model2.md). Witness: repeat.rule0 on a folder
        of model 2 and of qwen, with calls in the form of simulate.log_calls and the usage of the raw reply. Verdict: for model 2 each
        call must cost its tokens at the list price 0.20 and 0.40 USD for each million tokens, within 5%. A call at the priority price,
        at 0.94 x the list price, with no cost or with no tokens fails the rule. For qwen the rule and its text do not change."""
        repeat = study('repeat')
        usage = lambda cost: {'prompt_tokens': 100, 'completion_tokens': 5, 'cost': cost}
        good = (['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0, usage(0.99 * 2.2e-05))

        def rule0(folder, *calls):
            with patch.object(simulate, 'log_calls', lambda found: iter(calls)):
                return repeat.rule0(folder)
        with temporary_root() as root:
            gemma, qwen = run_folder(root / 'm2', M2_PROBE_FILE, {}), run_folder(root / 'qwen', PROBE_FILE, {})
            self.assertEqual(rule0(gemma, good, good), (True, "2 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no "
                                                               'reasoning field, 0 calls not at the list price 0.2 and 0.4 USD (5%)'))
            for other in (usage(1.5 * 2.2e-05), usage(0.94 * 2.2e-05), usage(None), {'cost': 2.2e-05}, {}):
                with self.subTest(usage=other):
                    held, text = rule0(gemma, good, (*good[:5], other))
                    self.assertFalse(held)
                    self.assertTrue(text.endswith(', 1 calls not at the list price 0.2 and 0.4 USD (5%)'), text)
            self.assertEqual(rule0(qwen, good, (*good[:5], usage(1.5 * 2.2e-05))),
                             (True, "2 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field"))

    def test_G7_a_budget_trial_or_a_probe_trial_with_no_record_refuses_the_screen_and_the_analysis(self):
        """Fault: a population trial of the class budget with no record, or a probe trial with no record (class format), drops out in
        silence. Then a contrast is partial, or the screen runs on 17 pairs and the first 6 pairs that pass can move (should-fix 1 of
        round 2 of the main review). Witness: the stub folders of the analysis test with a population trial of the class budget, and
        with a probe trial of naming-3-a of the class format. Verdict: the analysis refuses the budget trial and names the trial and
        its class. The screen and the analysis refuse the probe folder and give the count of probe trials with no record. Nothing
        prints, and the screen writes no file."""
        lost = f'naming-4-a.naming:n{N}h{H}c3.1'
        with temporary_root() as root:
            probe_run, population_run = main_folders(root / 'budget', lambda records: records.update({lost: 'budget'}))
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertRaisesRegex(ValueError, re.escape(f'{population_run} has trials with no record of the class platform or budget: {lost} (budget)'),
                                       analyse, probe_run, population_run)
            self.assertEqual(output.getvalue(), '')
            probe_run, population_run = main_folders(root / 'format')
            end = {'type': 'End', 'class': 'format', 'quality': 0, 'answer': None}
            (probe_run / 'trials' / f'naming-3-a.naming:probe{H}.1.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in ({'type': 'Trial'}, end)))
            out, message = root / 'g7-main-mid.toml', re.escape(f'{probe_run}: 1 probe trials have no record')
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertRaisesRegex(ValueError, message, screen, probe_run, out)
                self.assertRaisesRegex(ValueError, message, analyse, probe_run, population_run)
            self.assertEqual(output.getvalue(), '')
            self.assertFalse(out.exists())


class FileTests(unittest.TestCase):
    def test_G7_stop_rule_1_counts_a_reply_cut_at_the_reply_limit(self):
        """Fault: a reply that the reply limit cuts counts as valid, so stop rule 1 passes a model that writes a preamble (R2-2 of the
        review). Witness: a probe of 64 calls through the lab on the profile local. A patched mock model names the first shown word in
        each call, and each fourth call has the finish reason length in its raw response, as OpenRouter gives for a cut reply.
        Verdict: the Inspect log gives 64 calls and 16 cut replies with a valid word. Rule 1 passes without them and fails with them."""
        from lab import results
        from test_glue import script_run
        setup = """import re
from inspect_ai.model import ModelOutput
from inspect_ai.model._providers.mockllm import MockLLM
base, count = MockLLM.generate, [0]
async def generate(self, input, *args, **kwargs):
    output, call = await base(self, input, *args, **kwargs)
    count[0] += 1
    call.response = {'choices': [{'finish_reason': 'length' if count[0] % 4 == 0 else 'stop'}], 'provider': 'Stub', 'usage': {'cost': 1e-06}}
    return ModelOutput.from_content('mockllm/model', re.search(r'list: (\\w+),', ' '.join(m.text for m in input))[1]), call
MockLLM.generate = generate
"""
        config = (STUDY / 'g7-probe-small.toml').read_text()
        for key, value in (('model', '"stub"'), ('tasks', '["naming-1-a"]'), ('calls', '64'), ('tokens', '153600')):
            config = re.sub(rf'(?m)^{key} = .+$', f'{key} = {value}', config)
        with temporary_root() as root:
            shutil.copy(STUDY / 'naming.py', root)
            result, out = script_run(root, setup, config)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            records = [json.loads(trial['answer']) for trial in results.load(out)]
            self.assertEqual([call[5] for call in simulate.log_calls(out)], [{'cost': 1e-06}] * 64)  # The usage of the raw reply.
            self.assertEqual(simulate.cuts([out]), 16)
        self.assertTrue(simulate.rule1(records))
        self.assertFalse(simulate.rule1(records, 16))

    def test_G7_pilot_files_and_the_dry_plan(self):
        """Fault: a pilot file has other values than section 9 of the design, the plan counts other calls than a run makes, or it prices
        them other than the cost basis; or stop rule 5 does not re-price. Witness: the files read by the reader of the lab, the request
        bytes of the OpenRouter client for each file, the plan, and a run of each small file with the stub model on the profile local
        from a copy of the shipped package outside the source tree. Verdict: the pin, model, rows, arms and budgets of section 9 with the
        window L = 1, which makes the most calls. 6,400 calls for each rung, at 0.1512 USD (bound 0.4070) small and 0.2040 USD (bound
        0.5760) mid. A measured call over 1.5 times the estimate re-prices it, and one under does not. The number of ModelReply rows of
        each run equals the calls of the plan, each trial has the class scored, and simulate.py reads the probe run (end to end)."""
        from lab.glue import experiment
        plan = study('plan')
        files = sorted(file for file in STUDY.glob('g7-*.toml') if not re.search('-main-|-n50-|-n100-|-n200-|-m2|-yoke-', file.name))
        self.assertEqual([file.name for file in files], ['g7-pilot-mid.toml', 'g7-pilot-small.toml', 'g7-probe-mid.toml', 'g7-probe-small.toml'])
        rung = {'small': ('openrouter/qwen/qwen3.5-9b', 'deepinfra/bf16'), 'mid': ('openrouter/qwen/qwen3.8-27b', 'deepinfra/fp8')}
        population = [f'naming:n20h3c{c}' for c in (0, 1, 3, 5, 10)] + ['naming:n20h3c5nf']
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            for file in files:
                config, trials = experiment(file, 'docker')
                model, provider = rung[file.stem.rsplit('-', 1)[1]]
                self.assertEqual((config['model'], config['pin']), (model, {'provider': provider, 'temperature': 0.5, 'reply_tokens': 16}))
                body = json.loads(wire(config))
                self.assertEqual((body['provider'], body['temperature'], body['max_tokens']),
                                 ({'order': [provider], 'allow_fallbacks': False, 'require_parameters': True}, 0.5, 16))
                self.assertEqual((config['tokens'], config['repeats'], config['messages'], config.get('json_replies', False)), (config['calls'] * 2400, 1, 0, False))
                probe_file = file.name.startswith('g7-probe')
                self.assertEqual((config['tasks'], config['arrangements'], config['calls']),
                                 (['naming-1-a', 'naming-2-a'], ['naming:probe3'], 320) if probe_file else (['naming-1-a', 'naming-2-b'], population, 600))
            rows = {row['file']: row for row in plan.plan(files)}
            for name, calls in (('small', 6400), ('mid', 6400)):
                self.assertEqual(rows[f'g7-probe-{name}.toml']['calls'] + rows[f'g7-pilot-{name}.toml']['calls'], calls)
            for name, estimate, bound in (('small', 0.1512, 0.40704), ('mid', 0.204, 0.576)):
                self.assertAlmostEqual(sum(rows[f'g7-{part}-{name}.toml']['estimate'] for part in ('probe', 'pilot')), estimate)
                self.assertAlmostEqual(sum(rows[f'g7-{part}-{name}.toml']['bound'] for part in ('probe', 'pilot')), bound)
            small = [STUDY / 'g7-probe-small.toml']
            self.assertAlmostEqual(plan.plan(small, {'openrouter/qwen/qwen3.5-9b': 0.0001})[0]['estimate'], 640 * 0.0001)
            self.assertAlmostEqual(plan.plan(small, {'openrouter/qwen/qwen3.5-9b': 0.00003})[0]['estimate'], 640 * 0.000023625)
        script = 'import sys\nfrom lab.__main__ import main\nsys.exit(main(sys.argv[1:]))\n'
        with temporary_root() as root:
            root = root.resolve()
            shutil.copytree(STUDY, root / 'g7', ignore=shutil.ignore_patterns('__pycache__'))
            for name in ('g7-probe-small.toml', 'g7-pilot-small.toml'):
                with self.subTest(file=name):
                    file = root / 'g7' / name
                    file.write_text(re.sub(r'(?m)^model = .+$', 'model = "stub"', file.read_text()))
                    result = outside(root, script, 'run', file, '--profile', 'local', '--out', root / name)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    replies = sum(line.count('"type": "ModelReply"') for path in (root / name / 'trials').glob('*.jsonl') for line in path.read_text().splitlines())
                    self.assertEqual(replies, rows[name]['calls'])
                    ends = [json.loads(path.read_text().splitlines()[-1]) for path in (root / name / 'trials').glob('*.jsonl')]
                    self.assertEqual([end['class'] for end in ends], ['scored'] * {'g7-probe-small.toml': 2, 'g7-pilot-small.toml': 12}[name])
            self.assertEqual(plan.measured([root / 'g7-probe-small.toml']), {'stub': (0, 0, 640)})  # No call of the stub has a cost (m-b).
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                simulate.main([str(root / 'g7-probe-small.toml'), '--rows', *PAIRS, '--rounds', '30', '--sims', '10'])
            self.assertIn('rule 1, 95% of the replies are valid (0 cut at the reply limit count as invalid): pass', output.getvalue())  # The stub of the CLI plays majority.
            self.assertIn('rule 3 and the window L: 1', output.getvalue())

    def test_G7_main_probe_file_and_the_dry_plan(self):
        """Fault: the main probe file has other values than part 9 of the design, other pairs than the pairs 3 to 20 of the pair screen
        (protocol.md), a row that naming.py does not have, or the plan counts other calls. Witness: the file read by the reader of the
        lab, the request bytes of the OpenRouter client, and the plan. Verdict: the model and the pin of the mid rung, probe3 on the
        first incumbent of the pairs 3 to 20 with 320 calls each, 18 trials and 5,760 calls, an estimate of 0.1836 USD and a bound of
        0.5184 USD."""
        from lab.glue import experiment
        plan, file = study('plan'), STUDY / 'g7-probe-main-mid.toml'
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(file, 'docker')
            rows = plan.plan([file])
        self.assertEqual((config['model'], config['pin']), ('openrouter/qwen/qwen3.8-27b', {'provider': 'deepinfra/fp8', 'temperature': 0.5, 'reply_tokens': 16}))
        body = json.loads(wire(config))
        self.assertEqual((body['provider'], body['temperature'], body['max_tokens']),
                         ({'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True}, 0.5, 16))
        self.assertEqual((config['name'], config['tasks'], config['arrangements'], config['calls'], len(trials)),
                         ('g7-probe-main-mid', [f'naming-{k}-a' for k in PROBED], ['naming:probe3'], 320, 18))
        self.assertEqual((config['tokens'], config['repeats'], config['messages'], config.get('json_replies', False)), (768000, 1, 0, False))
        self.assertLessEqual(set(config['tasks']), {row['id'] for row in naming.ROWS})
        self.assertEqual(rows[0]['calls'], 5760)
        self.assertAlmostEqual(rows[0]['estimate'], 0.1836)
        self.assertAlmostEqual(rows[0]['bound'], 0.5184)

    def test_G7_model2_probe_file_and_the_request(self):
        """Fault: the probe file of model 2 differs from the main probe of qwen in another key than the name and the model, so the two
        probes do not run the same protocol; or the request of model 2 goes to another provider, allows a fallback, drops a setting or
        does not turn off the reasoning (model2.md). Witness: g7-probe-m2.toml and g7-probe-main-mid.toml read by the reader of the lab,
        the request bytes of the OpenRouter client, and the plan. Verdict: only the name and the model differ. The request asks for
        DeepInfra fp8 only, with no fallback and with require_parameters, the service tier default (attempt 1 of model2.md: else
        OpenRouter can send a call to deepinfra/fp8/priority), the temperature 0.5, 16 reply tokens and the reasoning effort none.
        The file has 18 trials and 5,760 calls. The pre-check file g7-precheck-m2.toml sends the same request in 4 calls of
        one trial (S2 of review 1 of model2.md)."""
        from lab.glue import experiment
        plan, file, check = study('plan'), STUDY / 'g7-probe-m2.toml', STUDY / 'g7-precheck-m2.toml'
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(file, 'docker')
            rows = plan.plan([file, check])
            pre, pre_trials = experiment(check, 'docker')
        self.assertEqual((pre['name'], pre['tasks'], pre['arrangements'], len(pre_trials), rows[1]['calls']),
                         ('g7-precheck-m2', ['naming-3-a'], ['naming:probe1'], 1, 4))
        self.assertEqual(wire(pre), wire(config))
        self.assertEqual({key for key in {**M2_PROBE_FILE, **PROBE_FILE} if M2_PROBE_FILE.get(key) != PROBE_FILE.get(key)}, {'name', 'model'})
        self.assertEqual((config['name'], config['model'], len(trials), rows[0]['calls']), ('g7-probe-m2', M2_MODEL, 18, 5760))
        body = json.loads(wire(config))
        self.assertEqual((body['provider'], body.get('service_tier'), body['temperature'], body['max_tokens'], body['reasoning']),
                         ({'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True}, 'default', 0.5, 16, {'effort': 'none'}))


N50_GRID, N50_LIVE = (0, 2, 4, 6, 8, 10, 12, 16, 25), (12,)  # n50.md: the doses with feedback and the dose of the live arm at N = 50.
N50_PROBE = 'd1c684616bfa40d5a41a4d603562e912'  # The run_id of the main probe of 2026-11-28 (emergence-design/main/probe-main-mid).
# The flips of the 12 rows within 30 and within 20 rounds at each dose with feedback of a stub population at N = 50. c50 is 7.33 within
# 30 rounds (SHARE) and 10.29 within 20 rounds (ABOVE), so a class from the wrong horizon shows.
N50_SHARE = {0: (0, 0), 2: (0, 0), 4: (0, 0), 6: (2, 0), 8: (8, 0), 10: (11, 5), 12: (12, 12), 16: (12, 12), 25: (12, 12)}
N50_ANCHOR = {3: 4, 4: 11}  # The flips of 12 at N = 20 at c = 3 and 4 in the first run and in the repeat.
GOOD_CALL, OTHER_CALL = [(['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0)], [(['abc', 'xyz'], 'abc', 'stop', 'Other', 0)]
N100_GRID, N100_LIVE = (0, 8, 12, 16, 20, 24, 32), (24,)  # n100.md: the doses with feedback and the dose of the live arm at N = 100.
# The flips of a stub population at N = 100, as N50_SHARE. c50 is 16.00 within 30 rounds (SHARE) and 21.33 within 20 rounds (ABOVE).
N100_SHARE = {0: (0, 0), 8: (0, 0), 12: (1, 0), 16: (6, 1), 20: (10, 4), 24: (12, 10), 32: (12, 12)}
N200_GRID, N200_LIVE = (0, 24, 32, 36, 40, 48, 64), (48,)  # n200.md: the doses with feedback and the dose of the live arm at N = 200.
GRIDS = {50: (N50_GRID, N50_LIVE), 100: (N100_GRID, N100_LIVE), 200: (N200_GRID, N200_LIVE)}


def force(record, by30, by20):
    """Make the record flip or not within 30 rounds (by30) and within 20 rounds (by20): set the 3 last rounds of each horizon."""
    width = len(record['rounds'][0])
    for end, on in ((20, by20), (30, by30)):
        record['rounds'][end - 3:end] = [('B' if on else 'A') * width] * 3


def n50_folders(root, flips=N50_SHARE, live=0, anchor=N50_ANCHOR, change=lambda records: None, anchor_file=None, probe_id=N50_PROBE,
                n=50, **changes):
    """Stub folders of n50.md (n = 50), n100.md (n = 100) or n200.md (n = 200): the probe of the majority rule with its run_id, the population of
    g7-nN-mid.toml with changes, and the anchor of g7-nN-anchor-mid.toml with anchor_file. The records are the majority populations of
    simulate.run with forced flips: flips maps each dose with feedback to the flips of its 12 rows within 30 and within 20 rounds, live
    is the count of live trials that flip, and anchor maps c = 3 and 4 to their flips. change edits the records of both files: a class
    name or None in place of a record makes a trial with no record. It returns the probe, population and anchor folders, and the records."""
    probe = probe_folder(root / 'probe')
    (probe / 'run.json').write_text(json.dumps({**json.loads((probe / 'run.json').read_text()), 'run_id': probe_id}))
    files = {f'.naming:n{n}': {**tomllib.loads((STUDY / f'g7-n{n}-mid.toml').read_text()), **changes},
             '.naming:n20': {**tomllib.loads((STUDY / f'g7-n{n}-anchor-mid.toml').read_text()), **(anchor_file or {})}}
    grid, lives = GRIDS[n]
    arms = {f'.naming:n{n}': [(n, c, True, flips[c]) for c in grid] + [(n, c, False, (live, live)) for c in lives],
            '.naming:n20': [(20, c, True, (k, k)) for c, k in anchor.items()]}
    records = {}
    for part, experiment in files.items():
        for size, c, feedback, (by30, by20) in arms[part]:
            for i, row in enumerate(experiment['tasks']):
                record = {'task_id': row, **simulate.run(MAJORITY, size, c, H, R, simulate.SEEDS[row], random.Random(0), feedback)}
                force(record, i < by30, i < by20)
                records[f"{row}{part}h{H}c{c}{'' if feedback else 'nf'}.1"] = record
    change(records)
    folders = [run_folder(root / part.rsplit(':', 1)[1], experiment, {key: value for key, value in records.items() if f'{part}h' in key})
               for part, experiment in files.items()]  # f'{part}h': '.naming:n20' is also in '.naming:n200h'.
    return (probe, *folders), records


class N50Tests(unittest.TestCase):
    def output(self, folders, *extra, calls=lambda folder: iter(GOOD_CALL), fixed=None):
        """The output of n50.py on the folders, with 2 x 2 runs for p_nf and H2, 500 draws, the calls of the Inspect log from calls,
        and a fixed 90% interval of c50 over the word pairs (by default 6.5 to 9.0 within 30 rounds and 9.0 to 11.0 within 20 rounds)."""
        n50, text, fixed = study('n50'), io.StringIO(), fixed or {30: (6.5, 9.0), 20: (9.0, 11.0)}
        with contextlib.redirect_stdout(text), patch.object(simulate, 'log_calls', calls), \
                patch.object(n50, 'interval', lambda records, rng, draws, rounds: fixed[rounds]):
            n50.main([str(folder) for folder in folders] + ['--boots', '2', '--sims', '2', '--draws', '500', *extra])
        return text.getvalue()

    def test_G7_hub_record_matches_the_simulation_at_N_50_and_100(self):
        """Fault: naming.py, the driver or the simulation do not carry N = 50 or N = 100: the hub pairs or records the players wrong, a
        player name, a state or an event is over a limit of the lab, or the simulation differs from the hub. Witness: naming:n50h3c8,
        naming:n50h3c12nf, naming:n100h3c16 and naming:n100h3c24nf on naming-3-a through the driver with the majority stub, with
        N x 30 calls (R = 30), and simulate.run of the majority rule at the same N. Verdict: each record equals the simulation play by
        play, with R = 30 and the feedback of the arm. Each trial makes (N - c) x 30 calls and has no Limit or Fault row."""
        for n, c, arm in ((50, 8, ''), (50, 12, 'nf'), (100, 16, ''), (100, 24, 'nf')):
            with self.subTest(n=n, c=c, arm=arm):
                record, rows = trial(getattr(naming, f'n{n}h{H}c{c}{arm}')(calls=n * R, tokens=n * R * 2400), 'naming-3-a', majority)
                expected = simulate.run(MAJORITY, n, c, H, R, seed('naming-3-a'), random.Random(0), feedback=not arm)
                self.assertEqual(record, {'task_id': 'naming-3-a', **expected})
                self.assertEqual((expected['r'], expected['feedback']), (R, not arm))
                self.assertEqual(sum(row['type'] == 'CallModel' for row in rows), (n - c) * R)
                self.assertFalse([row for row in rows if row['type'] in ('Limit', 'Fault')])

    def test_G7_n50_files_and_the_dry_plan(self):
        """Fault: the N = 50 file or the anchor file has other rows, model, pin or budgets than the main file, other arms than n50.md,
        or the plan counts other calls. Witness: g7-n50-mid.toml and g7-n50-anchor-mid.toml read by the reader of the lab, the request
        bytes of the OpenRouter client, the plan and n50.py. Verdict: the 12 rows, the model and the pin of g7-main-mid.toml. The
        population has the arms n50h3cC at c = 0, 2, 4, 6, 8, 10, 12, 16 and 25 and the live arm at 12, 1,500 calls (R = 30) and 2,400
        tokens for each call: 120 trials and 145,800 calls. The anchor has the arms n20h3c3 and n20h3c4 and each other key of the main
        file: 24 trials and 11,880 calls."""
        from lab.glue import experiment
        plan, n50 = study('plan'), study('n50')
        main = tomllib.loads((STUDY / 'g7-main-mid.toml').read_text())
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(n50.FILE, 'docker')
            anchor, anchor_trials = experiment(n50.ANCHOR_FILE, 'docker')
            rows = plan.plan([n50.FILE, n50.ANCHOR_FILE])
        same, kept = ('model', 'pin', 'task_modules', 'tasks', 'repeats', 'messages'), [key for key in main if key not in ('name', 'arrangements')]
        self.assertEqual({key: config[key] for key in same}, {key: main[key] for key in same})
        self.assertEqual((config['name'], config['calls'], config['tokens']), ('g7-n50-mid', 1500, 1500 * 2400))
        self.assertEqual(config['arrangements'], [f'naming:n50h{H}c{c}' for c in N50_GRID] + [f'naming:n50h{H}c{c}nf' for c in N50_LIVE])
        self.assertEqual((n50.GRID, n50.LIVE, n50.E_DOSES), (N50_GRID, N50_LIVE, N50_GRID[1:-1]))
        self.assertEqual({key: anchor[key] for key in kept}, {key: main[key] for key in kept})
        self.assertEqual((anchor['name'], anchor['arrangements']), ('g7-n50-anchor-mid', [f'naming:n20h{H}c3', f'naming:n20h{H}c4']))
        self.assertEqual([(len(trials), rows[0]['calls']), (len(anchor_trials), rows[1]['calls'])], [(120, 145800), (24, 11880)])
        for file in (config, anchor):
            self.assertEqual(json.loads(wire(file))['provider'], {'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True})

    def test_G7_n50_bands_and_the_order_of_the_verdicts(self):
        """Fault: the bands of n50.md do not come from the N = 20 counts of both runs, S2 has another reference, or the verdict takes
        the criteria in another order or with other edges, or a gate hides the class of c50. Witness: n50.band and n50.anchor_band with
        1,000,000 draws and seed 0, n50.lower, and n50.decide on each case. Verdict: N = 20 has the counts of the first run and of the
        repeat (c50 3.29). A draw takes 12 trials at each N = 20 dose, because both runs used the same 12 schedules. The share band is
        [6.5476, 9.7143] agents and the count band [2.5357, 3.6190], and n50.py keeps them rounded outward to 4 decimals. The anchor
        band is 0 to 9 flips of 12 at c = 3 and 8 to 12 at c = 4. The Fisher p of 7 and 8 flips of 12 against 22 of 24 is 0.0289 and
        0.0804, and of 6 and 7 flips against 11 of 12 (S2) 0.0343 and 0.0775. The order is NO RESULT (more than 2 trials with no
        record), NO VERDICT, NULL NOT TRUSTED, NO EMERGENCE, NOT STABLE, ANCHOR OUTSIDE, then the class of c50, and each edge of a band
        is in the band. A gate after rule 0 names the class. c50 = 0 is DRIFT. A class verdict names the scope of the result."""
        n50 = study('n50')
        self.assertEqual((n50.N20, n50.FIRST), ({0: 0, 1: 0, 2: 2, 3: 8, 4: 22, 5: 23, 10: 24}, {3: 4, 4: 11}))
        self.assertAlmostEqual(simulate.c50({c: k / 24 for c, k in n50.N20.items()}), 23 / 7)
        self.assertEqual([round(value, 4) for value in (*n50.band('share'), *n50.band('count'))], [6.5476, 9.7143, 2.5357, 3.619])
        self.assertEqual((n50.SHARE, n50.COUNT), ((6.5476, 9.7143), (2.5357, 3.6191)))
        self.assertEqual((n50.anchor_band(), n50.ANCHOR), ({3: (0, 9), 4: (8, 12)}, {3: (0, 9), 4: (8, 12)}))
        self.assertEqual([round(n50.lower(k, 12, 22, 24), 4) for k in (7, 8)], [0.0289, 0.0804])
        self.assertEqual([round(n50.lower(k, 12, 11, 12), 4) for k in (6, 7)], [0.0343, 0.0775])
        base = {'lost': (0, 0), 'rule0': True, 'F3': False, 'E': True, 'F4': False, 'anchor': True, 'c50': 8.2}
        verdict = lambda **change: n50.decide({**base, **change}).split(':')[0]
        for c50, expected in ((8.2, 'SHARE'), (6.5476, 'SHARE'), (6 + 4 / 7, 'SHARE'), (9.7143, 'SHARE'), (9 + 5 / 7, 'SHARE'),
                              (9.7144, 'ABOVE'), (None, 'ABOVE'), (6.5475, 'BETWEEN'), (3.6192, 'BETWEEN'), (3.6191, 'COUNT'),
                              (3 + 13 / 21, 'COUNT'), (2.5357, 'COUNT'), (2.5356, 'BELOW'), (1.0, 'BELOW'), (0, 'DRIFT')):
            self.assertEqual((verdict(c50=c50), n50.label(c50)), (expected, expected), c50)
        self.assertEqual(n50.decide(base), f"SHARE: {n50.MEANING['SHARE']} (this model, these 6 pairs, H = 3, R = 30)")
        for gate in ({'F3': True}, {'E': False}, {'F4': True}, {'anchor': False}):
            self.assertTrue(n50.decide({**base, **gate, 'c50': 20.0}).endswith('. The class of c50 (a description here): ABOVE'), gate)
        self.assertEqual(verdict(anchor=False), 'ANCHOR OUTSIDE')
        self.assertEqual(verdict(F4=True, anchor=False), 'NOT STABLE')
        self.assertEqual(verdict(E=False, F4=True), 'NO EMERGENCE')
        self.assertEqual(verdict(F3=True, E=False), 'NULL NOT TRUSTED')
        self.assertEqual(n50.decide({**base, 'rule0': False, 'F3': True}), 'NO VERDICT: stop rule 0 fails, so the pin did not hold')
        self.assertEqual(n50.decide({**base, 'lost': (2, 1), 'rule0': False}),
                         'NO RESULT: 3 trials have no record (2 left out, 1 of the class format), more than the limit of 2')
        self.assertEqual((verdict(lost=(1, 1)), verdict(lost=(0, 2)), verdict(lost=(0, 3))), ('SHARE', 'SHARE', 'NO RESULT'))

    def test_G7_n50_analysis_pins_the_result_of_a_share_population(self):
        """Fault: the analysis of n50.md wires a horizon, a dose, a falsifier, S2, the exponent, the live arm, the anchor or a fit wrong,
        or its verdict is not the verdict of the data. Witness: n50_folders with the flips of N50_SHARE (c50 7.33 within 30 rounds and
        10.29 within 20 rounds), no live flip, the anchor at 4 and 11 of 12, and good calls. Verdict: each line that n50.md fixes has the
        value of the records: 120 and 24 scored trials, E over 84 trials at c = 2 to 16, falsifiers 3 and 4 no, c50 within 30 and 20
        rounds, the exponent and its interval from the 30-round interval, the class SHARE, S2 at 0 of 12 against 11 of 12, the same
        count, the live arm, the anchor inside, a call of the joint fit of posthoc.py, rule 0, and the verdict SHARE with its scope."""
        n50, analysis, posthoc = study('n50'), study('analysis'), study('posthoc')
        with temporary_root() as root:
            folders, records = n50_folders(root)
            with patch.object(posthoc, 'policies', wraps=posthoc.policies) as fits:
                text = self.output(folders)
        lines, population = text.splitlines(), [record for key, record in records.items() if '.naming:n50' in key]
        c30, c20 = simulate.c50(analysis.rates(population)), simulate.c50(analysis.rates(population, 20))
        self.assertEqual((analysis.number(c30), analysis.number(c20)), ('7.33', '10.29'))
        beta = lambda x: analysis.number(math.log(x / n50.C50_20) / math.log(2.5))
        for line in ('classes of the 120 trials: scored 120', 'classes of the 24 anchor trials: scored 24',
                     'falsifier, the arm c = 0 flips in 2 or more trials (c = 0 flips in 0 of 12 trials): no',
                     'c50 within 30 rounds at N = 50: 7.33, 90% bootstrap interval over the word pairs [6.50, 9.00]',
                     'c50 within 20 rounds at N = 50: 10.29, 90% bootstrap interval over the word pairs [9.00, 11.00]',
                     'S2 (secondary, a fixed count): c = 4 flips in 0 of 12 trials at N = 50 and in 11 of 12 at N = 20 (the first run), '
                     f'one-sided Fisher p = {n50.lower(0, 12, 11, 12):.4f}: lower at N = 50',
                     'the same count (description): c = 0 flips in 0 of 12 at N = 50 and 0 of 24 at N = 20, c = 2 flips in 0 of 12 at '
                     'N = 50 and 2 of 24 at N = 20, c = 4 flips in 0 of 12 at N = 50 and 22 of 24 at N = 20',
                     'live arm at c = 12: 0 of 12 flip, and 12 of 12 with feedback. Rows that flip with feedback and not without: 12',
                     'the anchor at N = 20 (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 11 of 12 (band 8 to 12): inside',
                     'the class of c50 (primary only if the verdict line is a class): SHARE'):
            self.assertIn(line, lines)
        self.assertRegex(text, r'(?m)^E \(validity\): E = [\d.]+ over 84 trials at the doses \[2, 4, 6, 8, 10, 12, 16\], .+: PASS$')
        self.assertRegex(text, r'(?m)^falsifier, the live no-feedback trials flip more often than p_nf permits \(0 of 12 live .+\): no$')
        self.assertIn(f'exponent {beta(c30)}, [{beta(6.5)}, {beta(9.0)}] from the 90% interval of c50 at N = 50', text)
        self.assertRegex(text, r'(?m)^stop rule 0: population .+, anchor .+: holds$')
        self.assertTrue(any(call.kwargs.get('joint') for call in fits.call_args_list))
        self.assertEqual(lines[-1], f"verdict: SHARE: {n50.MEANING['SHARE']} (this model, these 6 pairs, H = 3, R = 30)")

    def test_G7_n50_analysis_gates_and_refusals(self):
        """Fault: a gate of n50.md reads the wrong arm or file or is not wired, S2 has another reference, the analysis drops --leave-out
        or the limit of the trials with no record, or it accepts another file, anchor or probe. Witness: n50_folders with one change
        each. Verdict: two flips at c = 0 and 7 at c = 4 give NOT STABLE with the class BETWEEN and S2 p = 0.0775 (not lower). A call of
        another provider in the anchor log or in the population log gives NO VERDICT with its reason. No flip at c = 2 to 16 fails E: NO EMERGENCE with the class
        ABOVE. One live flip gives NULL NOT TRUSTED. The anchor at 7 of 12 at c = 4 gives ANCHOR OUTSIDE. A trial of the class platform
        is refused without --leave-out, and with it the output names it. Two trials left out and one of the class format give NO
        RESULT. A population with calls = 600 or another model, an anchor with another arm and a probe with another run_id are refused."""
        cases = [({'flips': {**N50_SHARE, 0: (2, 2), 4: (7, 7)}}, {}, 'NOT STABLE: c = 0 flips in 2 or more trials at N = 50, so c50 is '
                  'not a critical mass. The class of c50 (a description here): BETWEEN'),
                 ({}, {'calls': lambda folder: iter(GOOD_CALL if Path(folder).name == 'g7-n50-mid' else OTHER_CALL)},
                  'NO VERDICT: stop rule 0 fails, so the pin did not hold'),
                 ({}, {'calls': lambda folder: iter(GOOD_CALL if Path(folder).name == 'g7-n50-anchor-mid' else OTHER_CALL)},
                  'NO VERDICT: stop rule 0 fails, so the pin did not hold'),
                 ({'flips': {**{c: (0, 0) for c in N50_GRID}, 25: (12, 12)}}, {}, 'NO EMERGENCE: at c = 2 to 16 the population does not '
                  'flip more than the same calls without the peer words. The class of c50 (a description here): ABOVE'),
                 ({'live': 1}, {}, 'NULL NOT TRUSTED: a live no-feedback trial flipped more often than p_nf permits, so E is not valid. '
                  'The class of c50 (a description here): SHARE'),
                 ({'anchor': {3: 4, 4: 7}}, {}, 'ANCHOR OUTSIDE: the anchor at N = 20 of the same day is outside its band, so the model or '
                  'the provider can differ from 2026-11-28. The class of c50 (a description here): SHARE')]
        lost = ['naming-3-a.naming:n50h3c6.1', 'naming-3-b.naming:n50h3c6.1', 'naming-4-a.naming:n50h3c6.1']
        with temporary_root() as root:
            for i, (folder_changes, options, expected) in enumerate(cases):
                with self.subTest(expected=expected.split(':')[0]):
                    text = self.output(n50_folders(root / str(i), **folder_changes)[0], **options)
                    self.assertEqual(text.splitlines()[-1], 'verdict: ' + expected)
                    if i == 0:
                        self.assertIn('one-sided Fisher p = 0.0775: not lower', text)
            one, _ = n50_folders(root / 'one', change=lambda records: records.update({lost[0]: 'platform'}))
            with self.assertRaisesRegex(ValueError, 'has trials with no record of the class platform or budget'):
                self.output(one)
            text = self.output(one, '--leave-out', lost[0])
            self.assertIn(f'left out with --leave-out: {lost[0]} (platform)', text)
            self.assertTrue(text.splitlines()[-1].startswith('verdict: SHARE: '))
            three, _ = n50_folders(root / 'three', change=lambda records: records.update({lost[0]: 'platform', lost[1]: 'platform', lost[2]: None}))
            self.assertEqual(self.output(three, '--leave-out', *lost[:2]).splitlines()[-1],
                             'verdict: NO RESULT: 3 trials have no record (2 left out, 1 of the class format), more than the limit of 2')
            for name, changes, refusal in (('calls', {'calls': 600}, 'is not the file of n50.md: calls'),
                                           ('model', {'model': 'openrouter/other'}, 'is not the file of n50.md: model'),
                                           ('anchor', {'anchor_file': {'arrangements': ['naming:n20h3c4']}}, 'is not the file of n50.md: arrangements'),
                                           ('probe', {'probe_id': 'another'}, 'is not the probe of 2026-11-28')):
                with self.subTest(refused=name), self.assertRaisesRegex(ValueError, refusal):
                    self.output(n50_folders(root / name, **changes)[0])

    def test_G7_n50_anchor_trials_with_no_record(self):
        """Fault: V4 accepts an anchor arm with fewer than 12 records when its flips are in the band, NO RESULT does not count the
        anchor trials of the class format, or --leave-out does not send an anchor trial to the anchor folder. Witness: n50_folders with
        anchor trials that have no record. Verdict: one anchor trial of the class format at c = 3 (3 of 11 flip, in the band 0 to 9)
        gives ANCHOR OUTSIDE with the class SHARE. An anchor trial of the class platform at c = 4 is refused without --leave-out, and
        with it the output names it and the verdict is ANCHOR OUTSIDE. Two population trials left out and one anchor trial of the class
        format give NO RESULT."""
        anchor3, anchor4 = 'naming-3-a.naming:n20h3c3.1', 'naming-3-a.naming:n20h3c4.1'
        lost = ['naming-3-a.naming:n50h3c6.1', 'naming-3-b.naming:n50h3c6.1']
        outside = ('verdict: ANCHOR OUTSIDE: the anchor at N = 20 of the same day is outside its band, so the model or the provider can '
                   'differ from 2026-11-28. The class of c50 (a description here): SHARE')
        with temporary_root() as root:
            text = self.output(n50_folders(root / 'format', change=lambda records: records.update({anchor3: None}))[0])
            self.assertIn('classes of the 24 anchor trials: scored 23, format 1', text)
            self.assertIn('the anchor at N = 20 (V4): c = 3 flips in 3 of 11 (band 0 to 9), c = 4 flips in 11 of 12 (band 8 to 12): outside', text)
            self.assertEqual(text.splitlines()[-1], outside)
            platform, _ = n50_folders(root / 'platform', change=lambda records: records.update({anchor4: 'platform'}))
            with self.assertRaisesRegex(ValueError, 'g7-n50-anchor-mid has trials with no record of the class platform or budget: '
                                        + re.escape(anchor4)):
                self.output(platform)
            text = self.output(platform, '--leave-out', anchor4)
            self.assertIn(f'left out with --leave-out: {anchor4} (platform)', text)
            self.assertIn('the anchor at N = 20 (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 10 of 11 (band 8 to 12): outside', text)
            self.assertEqual(text.splitlines()[-1], outside)
            three, _ = n50_folders(root / 'three', change=lambda records: records.update({lost[0]: 'platform', lost[1]: 'platform', anchor3: None}))
            self.assertEqual(self.output(three, '--leave-out', *lost).splitlines()[-1],
                             'verdict: NO RESULT: 3 trials have no record (2 left out, 1 of the class format), more than the limit of 2')


def tiny(arm):
    """An experiment file of two rows at N = 6, c = 2 and R = 5 with the stub model."""
    return ('name = "g7-tiny"\nmodel = "stub"\ntask_modules = ["naming"]\ntasks = ["naming-1-a", "naming-2-b"]\n'
            f'arrangements = ["naming:n6h3c2{arm}"]\nrepeats = 1\ncalls = 30\ntokens = 72000\nmessages = 0\n')


class ReplayTests(unittest.TestCase):
    def test_G7_the_replay_gives_the_records_of_its_source_and_names_each_changed_play(self):
        """Fault: replay.py serves another reply than the source, so a record changes with no fault of the sandbox, compare misses a
        play that the sandbox changed or a trial that the sandbox lost, or compare gives a verdict for a replay that is not complete,
        has no sb or lost a reply of its source (sandbox.md). Witness: a source run of naming:n6h3c2 on two rows with the majority stub,
        its replay with naming:n6h3c2sb on the profile local, a replay where the second run of p03 has a time limit of 1 ms, a replay
        where that run raises, a source with one changed record, a replay with one trial that did not start, the source as its own
        replay, a replay with one trial and no run of p03, a source with one trial, a source with one reply fewer, and a file with a paid
        model. Verdict: SAME with 2 of 2 equal records and 40 plays. Then CHANGED with the play of p03 and 1 of 2 equal records. LOST
        with 1 trial of the class platform. NO VERDICT for the changed source, because a record differs and no play changed. PARTIAL
        with SAME for the trial that ended. NO VERDICT with the cause for the source as replay, the replay with one trial (also SUBSET),
        the source with one trial and the source with one reply fewer. run refuses the file."""
        import inspect
        from test_glue import experiment_files, script_run
        replay = study('replay')
        policy = "import re, sys\nsys.path.insert(0, 'studies/g7')\nfrom lab import local\n" + inspect.getsource(majority) + 'local.echo = majority\n'
        limit = ('from lab import local\nbase, runs = local.sandbox, []\nasync def limited(agent, command, files, seconds=None):\n'
                 ' runs.append(agent)\n return await base(agent, command, files, 0.001 if runs.count("p03") == 2 and agent == "p03" else seconds)\n'
                 'local.sandbox = limited\n')

        def run(root, setup='', origin=None):
            root.mkdir()
            file, out = experiment_files(root, tiny('sb'))
            script = (f"import sys\nsys.path.insert(0, 'studies/g7')\n{setup}import replay\n"
                      f"raise SystemExit(replay.run({str(origin or source)!r}, [{str(file)!r}, '--profile', 'local', '--out', {str(out)!r}, '--parallel', '1']))\n")
            result = subprocess.run([sys.executable, '-B', '-c', script], cwd=ROOT, capture_output=True, text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return out

        def compare(first, out):
            with contextlib.redirect_stdout(io.StringIO()) as text:
                verdict = replay.compare(first, out)
            return verdict, text.getvalue()
        with temporary_root() as root:
            (root / 'source').mkdir()
            result, source = script_run(root / 'source', policy, tiny(''))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            verdict, text = compare(source, run(root / 'same'))
            self.assertEqual(verdict, 'SAME', text)
            self.assertIn('trials: 2, ended: 2, classes: scored 2', text)
            self.assertIn('plays in the sandbox: 40, changed: 0', text)
            self.assertIn('records equal to the source: 2 of 2', text)
            verdict, text = compare(source, run(root / 'limit', limit))
            self.assertTrue(verdict.startswith('CHANGED: 1 play'), text)
            self.assertIn('records equal to the source: 1 of 2', text)
            self.assertRegex(text, r"naming-\d-\w\.naming:n6h3c2sb\.1 p03 seq \d+: '\[run timed out")
            shutil.copytree(source, root / 'other')
            path = next((root / 'other/trials').glob('naming-1-a.*.jsonl'))
            *lines, end = path.read_text().splitlines()
            end = json.loads(end)
            record = json.loads(end['answer'])
            record['rounds'][-1] = record['rounds'][-1][:-1] + 'AB'[record['rounds'][-1][-1] == 'A']
            path.write_text('\n'.join(lines + [json.dumps({**end, 'answer': json.dumps(record)})]) + '\n')
            self.assertEqual(compare(root / 'other', root / 'same/run')[0], 'NO VERDICT: a record differs with no changed play, so the replay did not hold')
            shutil.copytree(root / 'same/run', root / 'cut')
            next((root / 'cut/trials').glob('naming-1-a.*.jsonl')).unlink()  # A trial that the time stop kept from its start.
            self.assertEqual(compare(source, root / 'cut')[0], 'PARTIAL (1 of 2 trials ended): SAME')
            verdict, text = compare(source, run(root / 'down', limit.replace('0.001', 'down()') + 'def down():\n raise OSError("the sandbox is down")\n'))
            self.assertEqual(verdict, 'LOST: 1 trials did not end as scored', text)
            self.assertIn('platform 1', text)
            self.assertEqual(compare(source, source)[0], 'NO VERDICT: the trials of the folder are not the trials of the source with sb; '
                             '2 scored trials do not have one Run for each ModelReply')
            for name, folder in ('half', root / 'same/run'), ('part', source):  # Copies with only the trial of naming-1-a in run.json.
                shutil.copytree(folder, root / name)
                info = json.loads((root / name / 'run.json').read_text())
                (root / name / 'run.json').write_text(json.dumps({**info, 'trials': [trial for trial in info['trials'] if trial['task'] == 'naming-1-a']}))
            path = next((root / 'half/trials').glob('naming-1-a.*.jsonl'))
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            path.write_text(''.join(json.dumps(row) + '\n' for row in rows if not (row['type'] in ('Run', 'RunResult') and row.get('agent') == 'p03')))
            self.assertEqual(compare(source, root / 'half')[0],
                             'SUBSET (1 of 2 trials of the source): NO VERDICT: 1 scored trials do not have one Run for each ModelReply')
            self.assertEqual(compare(root / 'part', root / 'same/run')[0], 'NO VERDICT: the trials of the folder are not the trials of the source with sb')
            shutil.copytree(source, root / 'short')
            path = next((root / 'short/trials').glob('naming-1-a.*.jsonl'))
            lines = path.read_text().splitlines()
            lines.remove(next(line for line in reversed(lines) if '"ModelReply"' in line))
            path.write_text('\n'.join(lines) + '\n')
            self.assertEqual(compare(root / 'short', run(root / 'stub', origin=root / 'short'))[0],
                             'NO VERDICT: 1 trials lost a reply of the replay (StopIteration or KeyError)')
            (root / 'paid.toml').write_text(tiny('sb').replace('"stub"', '"openrouter/qwen/qwen3-8b"'))
            with self.assertRaisesRegex(ValueError, 'model = "stub"'):
                replay.run(source, [str(root / 'paid.toml'), '--profile', 'local', '--out', str(root / 'paid')])

    def test_G7_the_file_of_the_study_replays_each_trial_of_the_main_file(self):
        """Fault: g7-sandbox-main-mid.toml leaves out a trial of the first run, or changes a row, a dose, R or a budget, so the replay cannot give
        the published result, or the fallback file changes more than the doses (sandbox.md). Witness: g7-sandbox-main-mid.toml,
        g7-sandbox-main-mid-c234.toml and g7-main-mid.toml. Verdict: the same values, except the name, the model stub with no pin, and the
        option sb on each of the 8 arrangements. The fallback has the arrangements of c = 2, 3 and 4 only. The rest file (sandbox2.md) has the
        other 5 arrangements. The rest file and the fallback file have no common arrangement, and together they have the 8 arrangements."""
        mine, main = (tomllib.loads((STUDY / name).read_text()) for name in ('g7-sandbox-main-mid.toml', 'g7-main-mid.toml'))
        fallback = tomllib.loads((STUDY / 'g7-sandbox-main-mid-c234.toml').read_text())
        self.assertEqual(fallback, {**mine, 'arrangements': [f'naming:n20h3c{c}sb' for c in (2, 3, 4)]})
        rest = tomllib.loads((STUDY / 'g7-sandbox-main-mid-rest.toml').read_text())
        self.assertEqual(rest, {**mine, 'arrangements': [f'naming:n20h3c{c}sb' for c in (0, 1, 5, 10)] + ['naming:n20h3c5nfsb']})
        self.assertEqual(sorted(fallback['arrangements'] + rest['arrangements']), sorted(mine['arrangements']))  # Two parts, no common trial.
        self.assertEqual(mine.pop('arrangements'), [name + 'sb' for name in main.pop('arrangements')])
        self.assertEqual((mine.pop('name'), mine.pop('model'), main.pop('name'), main.pop('pin')['provider']), ('g7-sandbox', 'stub', 'g7-main-mid', 'deepinfra/fp8'))
        main.pop('model')
        self.assertEqual(mine, main)


# The flips of a stub population at N = 200, as N50_SHARE. c50 is 34.00 within 30 rounds (SHARE) and 40.00 within 20 rounds.
N200_SHARE = {0: (0, 0), 24: (1, 0), 32: (5, 1), 36: (7, 3), 40: (10, 6), 48: (12, 10), 64: (12, 12)}
N200_WORLDS = [{0: 0.02, 24: 0.196, 32: 0.452, 36: 0.676, 40: 0.9, 48: 0.932, 64: 0.9512},  # n200.md: the share world and the count world.
               {0: 0.0385, 24: 0.8846, 32: 0.9615, 36: 0.9615, 40: 0.9615, 48: 0.9615, 64: 0.9615}]
N200_BANDS = ((26.1904, 46.2858), (8.6666, 19.6001))  # n200.md: the registered share band and count band.
LIST_PRICE = (0.15, 1.875)  # n200.md, rule 0: the list price of qwen on deepinfra/fp8 in USD for each million prompt and reply tokens.
PRICED_CALL = (['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0, {'prompt_tokens': 100, 'completion_tokens': 5, 'cost': (100 * 0.15 + 5 * 1.875) / 1e6})


class N200Tests(unittest.TestCase):
    output = N50Tests.output

    def setUp(self):
        self.n50 = study('n50')
        self.addCleanup(self.n50.use, 50)  # n50.py keeps the constants of one size as module globals.
        self.n50.use(200)

    def test_G7_hub_record_matches_the_simulation_at_N_200(self):
        """Fault: naming.py, the driver or the simulation do not carry N = 200: the player names p00 to p199 collide, the hub pairs or
        records the players wrong, a state or an event is over a limit of the lab, or the simulation differs from the hub. Witness:
        naming:n200h3c32 and naming:n200h3c48nf on naming-3-a through the driver with the majority stub, with 6,000 calls (R = 30),
        and simulate.run of the majority rule at N = 200. Verdict: each record equals the simulation play by play, with R = 30 and the
        feedback of the arm. Each trial makes (200 - c) x 30 calls and has no Limit or Fault row."""
        for c, arm in ((32, ''), (48, 'nf')):
            with self.subTest(c=c, arm=arm):
                record, rows = trial(getattr(naming, f'n200h{H}c{c}{arm}')(calls=200 * R, tokens=200 * R * 2400), 'naming-3-a', majority)
                expected = simulate.run(MAJORITY, 200, c, H, R, seed('naming-3-a'), random.Random(0), feedback=not arm)
                self.assertEqual(record, {'task_id': 'naming-3-a', **expected})
                self.assertEqual((expected['r'], expected['feedback']), (R, not arm))
                self.assertEqual(sum(row['type'] == 'CallModel' for row in rows), (200 - c) * R)
                self.assertFalse([row for row in rows if row['type'] in ('Limit', 'Fault')])

    def test_G7_n200_files_and_the_dry_plan(self):
        """Fault: the N = 200 file has other rows, model, pin or budgets than the main file, or other arms than n200.md, the anchor file
        is not the anchor of n50.md, the pre-check is not 4 calls with the model and the pin of the run, or the plan counts other calls.
        Witness: g7-n200-mid.toml, g7-n200-anchor-mid.toml and g7-n200-precheck-mid.toml read by the reader of the lab, the request
        bytes of the OpenRouter client, the plan and n50.py at N = 200. Verdict: the 12 rows, the model and the pin of g7-main-mid.toml.
        The population has the arms n200h3cC at c = 0, 24, 32, 36, 40, 48 and 64 and the live arm at 48, 6,000 calls (R = 30) and 2,400
        tokens for each call: 96 trials and 470,880 calls. The anchor file is g7-n50-anchor-mid.toml with another name: 24 trials and
        11,880 calls. The pre-check is g7-precheck-m2.toml with the model of qwen: 1 trial and 4 calls. Each request has the pin and
        service_tier default."""
        from lab.glue import experiment
        plan, n50 = study('plan'), self.n50
        main = tomllib.loads((STUDY / 'g7-main-mid.toml').read_text())
        precheck_file = STUDY / 'g7-n200-precheck-mid.toml'
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(n50.FILE, 'docker')
            rows = plan.plan([n50.FILE, n50.ANCHOR_FILE, precheck_file])
        same = ('model', 'pin', 'task_modules', 'tasks', 'repeats', 'messages')
        self.assertEqual({key: config[key] for key in same}, {key: main[key] for key in same})
        self.assertEqual((config['name'], config['calls'], config['tokens']), ('g7-n200-mid', 6000, 6000 * 2400))
        self.assertEqual(config['arrangements'], [f'naming:n200h{H}c{c}' for c in N200_GRID] + [f'naming:n200h{H}c{c}nf' for c in N200_LIVE])
        self.assertEqual((n50.N, n50.GRID, n50.LIVE, n50.E_DOSES), (200, N200_GRID, N200_LIVE, N200_GRID[1:-1]))
        anchor = tomllib.loads((STUDY / 'g7-n50-anchor-mid.toml').read_text())
        self.assertEqual(tomllib.loads(n50.ANCHOR_FILE.read_text()), {**anchor, 'name': 'g7-n200-anchor-mid'})
        precheck = tomllib.loads((STUDY / 'g7-precheck-m2.toml').read_text())
        self.assertEqual(tomllib.loads(precheck_file.read_text()), {**precheck, 'name': 'g7-n200-precheck-mid', 'model': main['model'], 'pin': main['pin']})
        self.assertEqual([(len(trials), rows[0]['calls']), (rows[1]['trials'], rows[1]['calls']), (rows[2]['trials'], rows[2]['calls'])],
                         [(96, 470880), (24, 11880), (1, 4)])
        body = json.loads(wire(config))
        self.assertEqual((body['provider'], body['service_tier']), ({'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True}, 'default'))

    def test_G7_n200_rule_0_checks_the_list_price_of_qwen(self):
        """Fault: rule 0 of the run at N = 200 does not check the list price of each call, so a call at a priority or a changed price
        passes. Or the price changes rule 0 of the earlier qwen runs. Witness: repeat.rule0 with and without a price on a qwen folder,
        and n50.SIZES. Verdict: with the price of n200.md (0.15 and 1.875 USD for each million tokens), a call at the list price or
        within 5% of it holds, and a call 6% under or over it, at 1.5 x or with no cost fails. With no price, the rule and its text for
        qwen do not change. Only
        N = 200 has a price in n50.SIZES."""
        repeat = study('repeat')
        usage = lambda cost: {'prompt_tokens': 100, 'completion_tokens': 5, 'cost': cost}

        def rule0(folder, *calls, price=None):
            with patch.object(simulate, 'log_calls', lambda found: iter(calls)):
                return repeat.rule0(folder, price)
        self.assertEqual({n: size['PRICE'] for n, size in self.n50.SIZES.items()}, {50: None, 100: None, 200: LIST_PRICE})
        with temporary_root() as root:
            qwen = run_folder(root / 'qwen', PROBE_FILE, {})
            self.assertEqual(rule0(qwen, PRICED_CALL, PRICED_CALL, price=LIST_PRICE),
                             (True, "2 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field, 0 calls not "
                                    'at the list price 0.15 and 1.875 USD (5%)'))
            for factor, held in ((0.96, True), (1.04, True), (0.94, False), (1.06, False), (1.5, False), (None, False)):
                with self.subTest(factor=factor):
                    other = usage(factor and factor * PRICED_CALL[5]['cost'])
                    found, text = rule0(qwen, PRICED_CALL, (*PRICED_CALL[:5], other), price=LIST_PRICE)
                    self.assertEqual((found, text.endswith(f', {int(not held)} calls not at the list price 0.15 and 1.875 USD (5%)')),
                                     (held, True))
            self.assertEqual(rule0(qwen, PRICED_CALL, (*PRICED_CALL[:5], usage(None))),
                             (True, "2 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field"))

    def test_G7_n200_bands_and_the_verdict_texts(self):
        """Fault: the share band of n200.md does not come from the N = 20 and N = 100 counts or the count band from the N = 100 counts,
        S2 has another reference, the anchor band is not the V4 band of n200.md, or a text names the sizes of n100.md. Witness:
        n50.use(200), n50.world, n50.band with 1,000,000 draws and seed 0, n50.label and n50.decide. Verdict: N = 100 has the counts of
        2026-12-01 (c50 18.00). The share world is the N = 20 rate at 0.1 c, and the count world the N = 100 rate at c. The registered
        share band is [550 / 21, 324 / 7]: the lower edge of the share band of N = 20 and the upper edge of the share band of N = 100.
        The count band is [26 / 3, 98 / 5]. The edges are kept rounded outward to 4 decimals. The edge 98 / 5 is a c50 value of the grid,
        so its registered edge is 0.0001 outside. Each edge is in its band.
        `bands --n 200` prints both share bands. The V4 band of N = 200 is c = 3 in 0 to 9 and c = 4 in 6 to 12 (n200.md), and the sizes
        50 and 100 keep the band of n50.md. S2 is c = 24 against 11 of 12 at N = 100. A class
        verdict says 2 times the count of N = 100, and NOT STABLE names N = 200."""
        n50 = self.n50
        self.assertEqual((n50.N100, n50.C50_REF, n50.S2[:2]), ({0: 0, 8: 0, 12: 2, 16: 5, 20: 7, 24: 11, 32: 12}, 18.0, (24, 11)))
        self.assertEqual([{c: round(p, 4) for c, p in n50.world(kind).items()} for kind in ('share', 'count')], N200_WORLDS)
        self.assertEqual((n50.SHARE, n50.COUNT, n50.ANCHOR), (*N200_BANDS, {3: (0, 9), 4: (6, 12)}))
        self.assertEqual({n: size['ANCHOR'] for n, size in n50.SIZES.items()}, {50: n50.ANCHOR_N50, 100: n50.ANCHOR_N50, 200: {3: (0, 9), 4: (6, 12)}})
        self.assertEqual(n50.ANCHOR_N50, {3: (0, 9), 4: (8, 12)})
        self.assertTrue(all('N = 200' in text for text in n50.MEANING.values()))
        self.assertEqual([round(value, 4) for value in (*n50.band('share'), *n50.band('share', ref=(100, n50.N100, 12)), *n50.band('count'))],
                         [26.1905, 38.8571, 24.0, 46.2857, 8.6667, 19.6])
        text = io.StringIO()
        with contextlib.redirect_stdout(text), patch.object(n50, 'band', lambda kind, ref=None: (1.0, 2.0)), \
                patch.object(n50, 'anchor_band', lambda: n50.ANCHOR):
            n50.main(['bands', '--n', '200'])
        self.assertEqual([line.split(':')[0] for line in text.getvalue().splitlines()],
                         ['share band of c50 within 30 rounds at N = 200', 'share band of c50 within 30 rounds at N = 200 with N = 100 as the '
                          'reference', 'count band of c50 within 30 rounds at N = 200', 'anchor band of the flips of 12 at N = 20'])
        for c50, expected in ((34.0, 'SHARE'), (550 / 21, 'SHARE'), (26.1904, 'SHARE'), (324 / 7, 'SHARE'), (46.2858, 'SHARE'), (46.2859, 'ABOVE'),
                              (None, 'ABOVE'), (26.1903, 'BETWEEN'), (19.6002, 'BETWEEN'), (19.6001, 'COUNT'), (98 / 5, 'COUNT'), (26 / 3, 'COUNT'),
                              (8.6666, 'COUNT'), (8.6665, 'BELOW'), (0, 'DRIFT')):
            self.assertEqual(n50.label(c50), expected, c50)
        base = {'lost': (0, 0), 'rule0': True, 'F3': False, 'E': True, 'F4': False, 'anchor': True, 'c50': 34.0}
        scope = ' (this model, these 6 pairs, H = 3, R = 30)'
        self.assertEqual(n50.decide(base), 'SHARE: c50 at N = 200 is in the share band. The data fit the same share of N, and a fixed count '
                         'is excluded: at N = 200 a committed group needs about 2 times the count of N = 100' + scope)
        self.assertEqual(n50.decide({**base, 'F4': True}), 'NOT STABLE: c = 0 flips in 2 or more trials at N = 200, so c50 is not a '
                         'critical mass. The class of c50 (a description here): SHARE')

    def test_G7_n200_analysis_pins_the_result_of_a_share_population(self):
        """Fault: n50.py at N = 200 reads a file, a reference size, a dose or a band of N = 100, wires S2 or the descriptions wrong, or
        does not check the list price in rule 0. Witness: n50_folders at N = 200 with the flips of N200_SHARE (c50 34.00 within 30
        rounds and 40.00 within 20 rounds), no live flip, the anchor at 4 and 11 of 12, calls at the list price and a 90% interval of
        c50 of 29 to 39 (35 to 45 within 20 rounds), through n50.main with --n 200. Verdict: 96 and 24 scored trials, E over 60 trials
        at c = 24 to 48, c50 within both horizons at N = 200, the comparison with 18.00 at N = 100 and the exponent over ln 2, S2 at
        c = 24 (1 of 12 against 11 of 12), the same count at c = 0 and 24, the same share at each dose with a match at N = 100, the
        live arm at c = 48, the anchor inside, rule 0 with the list price, the class SHARE and the verdict SHARE at N = 200. A call at
        1.5 x the list price gives NO VERDICT. A population of N = 100 is refused. A population trial of the class platform left out
        with --leave-out stays a population trial, although its ID contains '.naming:n20'. With the anchor at 4 and 7 of 12, V4 holds in the
        band of N = 200 (the verdict SHARE), and the description line says that the band of n50.md does not hold."""
        fixed = {30: (29.0, 39.0), 20: (35.0, 45.0)}
        dear = (*PRICED_CALL[:5], {**PRICED_CALL[5], 'cost': 1.5 * PRICED_CALL[5]['cost']})
        with temporary_root() as root:
            folders, records = n50_folders(root, flips=N200_SHARE, n=200)
            text = self.output(folders, '--n', '200', calls=lambda folder: iter([PRICED_CALL]), fixed=fixed)
            other = self.output(folders, '--n', '200', calls=lambda folder: iter([PRICED_CALL, dear]), fixed=fixed)
            with self.assertRaisesRegex(ValueError, 'has the experiment .g7-n100-mid., and the analysis needs g7-n200-mid'):
                self.output(n50_folders(root / 'hundred', flips=N100_SHARE, n=100)[0], '--n', '200', calls=lambda folder: iter([PRICED_CALL]))
            lost = f'naming-3-a.naming:n200h{H}c24.1'  # '.naming:n20' is in the ID of each population trial at N = 200.
            platform = n50_folders(root / 'platform', flips=N200_SHARE, n=200, anchor={3: 4, 4: 7},
                                   change=lambda records: records.update({lost: 'platform'}))[0]
            left = self.output(platform, '--n', '200', '--leave-out', lost, calls=lambda folder: iter([PRICED_CALL]), fixed=fixed)
        lines = text.splitlines()
        beta = lambda x: f'{math.log(x / 18) / math.log(2):.2f}'
        for line in ('classes of the 96 trials: scored 96', 'classes of the 24 anchor trials: scored 24',
                     'c50 within 30 rounds at N = 200: 34.00, 90% bootstrap interval over the word pairs [29.00, 39.00]',
                     'c50 within 20 rounds at N = 200: 40.00, 90% bootstrap interval over the word pairs [35.00, 45.00]',
                     'S2 (secondary, a fixed count): c = 24 flips in 1 of 12 trials at N = 200 and in 11 of 12 at N = 100 (the run of '
                     f'2026-12-01), one-sided Fisher p = {self.n50.lower(1, 12, 11, 12):.4f}: lower at N = 200',
                     'the same count (description): c = 0 flips in 0 of 12 at N = 200 and 0 of 12 at N = 100, c = 24 flips in 1 of 12 at '
                     'N = 200 and 11 of 12 at N = 100',
                     'the same share (description): c = 0 at N = 200 0 of 12, c = 0 at N = 100 0 of 12, c = 24 at N = 200 1 of 12, c = 12 at '
                     'N = 100 2 of 12, c = 32 at N = 200 5 of 12, c = 16 at N = 100 5 of 12, c = 40 at N = 200 10 of 12, c = 20 at N = 100 '
                     '7 of 12, c = 48 at N = 200 12 of 12, c = 24 at N = 100 11 of 12, c = 64 at N = 200 12 of 12, c = 32 at N = 100 12 of 12',
                     'live arm at c = 48: 0 of 12 flip, and 12 of 12 with feedback. Rows that flip with feedback and not without: 12',
                     'the anchor at N = 20 (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 11 of 12 (band 6 to 12): inside',
                     'the anchor at N = 20 with the band of n50.md (a description): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 11 '
                     'of 12 (band 8 to 12): inside',
                     "stop rule 0: population 1 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field, 0 "
                     "calls not at the list price 0.15 and 1.875 USD (5%), anchor 1 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 "
                     'calls with no reasoning field, 0 calls not at the list price 0.15 and 1.875 USD (5%): holds',
                     'the class of c50 (primary only if the verdict line is a class): SHARE'):
            self.assertIn(line, lines)
        self.assertRegex(text, r'(?m)^E \(validity\): E = [\d.]+ over 60 trials at the doses \[24, 32, 36, 40, 48\], .+: PASS$')
        self.assertIn(f'the comparison (primary): c50 within 30 rounds 34.00 at N = 200 (share 17.00%), 18.00 at N = 100 (share 18.00%), '
                      f'exponent {beta(34)}, [{beta(29.0)}, {beta(39.0)}] from the 90% interval of c50 at N = 200 with the N = 100 c50 fixed. '
                      f'Share band [{N200_BANDS[0][0]}, {N200_BANDS[0][1]}], count band [{N200_BANDS[1][0]}, {N200_BANDS[1][1]}]', text)
        self.assertEqual(lines[-1], f"verdict: SHARE: {self.n50.MEANING['SHARE']} (this model, these 6 pairs, H = 3, R = 30)")
        self.assertEqual(other.splitlines()[-1], 'verdict: NO VERDICT: stop rule 0 fails, so the pin did not hold')
        for line in (f'left out with --leave-out: {lost} (platform)', 'classes of the 96 trials: scored 95, platform 1',
                     'classes of the 24 anchor trials: scored 24',
                     'the anchor at N = 20 (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 7 of 12 (band 6 to 12): inside',
                     'the anchor at N = 20 with the band of n50.md (a description): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 7 '
                     'of 12 (band 8 to 12): outside'):
            self.assertIn(line, left.splitlines())
        self.assertTrue(left.splitlines()[-1].startswith('verdict: SHARE: '))


class N100Tests(unittest.TestCase):
    output = N50Tests.output

    def setUp(self):
        self.n50 = study('n50')
        self.addCleanup(self.n50.use, 50)  # n50.py keeps the constants of one size as module globals.
        self.n50.use(100)

    def test_G7_n100_files_and_the_dry_plan(self):
        """Fault: the N = 100 file has other rows, model, pin or budgets than the main file, or other arms than n100.md, the anchor file
        is not the anchor of n50.md, or the plan counts other calls. Witness: g7-n100-mid.toml and g7-n100-anchor-mid.toml read by the
        reader of the lab, the request bytes of the OpenRouter client, the plan and n50.py at N = 100. Verdict: the 12 rows, the model
        and the pin of g7-main-mid.toml. The population has the arms n100h3cC at c = 0, 8, 12, 16, 20, 24 and 32 and the live arm at
        24, 3,000 calls (R = 30) and 2,400 tokens for each call: 96 trials and 239,040 calls. The anchor file is g7-n50-anchor-mid.toml
        with another name: 24 trials and 11,880 calls."""
        from lab.glue import experiment
        plan, n50 = study('plan'), self.n50
        main = tomllib.loads((STUDY / 'g7-main-mid.toml').read_text())
        with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
            config, trials = experiment(n50.FILE, 'docker')
            rows = plan.plan([n50.FILE, n50.ANCHOR_FILE])
        same = ('model', 'pin', 'task_modules', 'tasks', 'repeats', 'messages')
        self.assertEqual({key: config[key] for key in same}, {key: main[key] for key in same})
        self.assertEqual((config['name'], config['calls'], config['tokens']), ('g7-n100-mid', 3000, 3000 * 2400))
        self.assertEqual(config['arrangements'], [f'naming:n100h{H}c{c}' for c in N100_GRID] + [f'naming:n100h{H}c{c}nf' for c in N100_LIVE])
        self.assertEqual((n50.N, n50.GRID, n50.LIVE, n50.E_DOSES), (100, N100_GRID, N100_LIVE, N100_GRID[1:-1]))
        anchor = tomllib.loads((STUDY / 'g7-n50-anchor-mid.toml').read_text())
        self.assertEqual(tomllib.loads(n50.ANCHOR_FILE.read_text()), {**anchor, 'name': 'g7-n100-anchor-mid'})
        self.assertEqual([(len(trials), rows[0]['calls']), (rows[1]['trials'], rows[1]['calls'])], [(96, 239040), (24, 11880)])
        self.assertEqual(json.loads(wire(config))['provider'], {'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True})

    def test_G7_n100_bands_and_the_verdict_texts(self):
        """Fault: the share band of n100.md does not come from the N = 20 counts or the count band from the N = 50 counts, S2 has
        another reference, the anchor band is not the band of n50.md, or a text names the sizes of n50.md. Witness: n50.use(100),
        n50.world, n50.band with 1,000,000 draws and seed 0, n50.label and n50.decide. Verdict: N = 50 has the counts of 2026-11-30 (c50
        8.00). The share world is the N = 20 rate at 0.2 c, and the count world the N = 50 rate at c. The share band of N = 20 is
        [275 / 21, 136 / 7] agents, and the share band of N = 50 (the wider step) has the upper edge 104 / 5. The registered share band
        is [275 / 21, 104 / 5] and the count band [4, 211 / 21], kept rounded outward to 4 decimals. The edges 104 / 5 and 4 are c50
        values of the grid, so their registered edges are 0.0001 outside. Each edge is in its band, also a float c50 of 4 that is just
        under 4. `bands --n 100` and `bands --n=100` print both share bands. The anchor band is the band of n50.md. S2 is c = 12 against
        11 of 12 at N = 50. A class verdict says 2 times the count of N = 50, and NOT STABLE names N = 100."""
        n50 = self.n50
        self.assertEqual((n50.N50, n50.C50_REF, n50.S2[:2]), ({0: 0, 2: 0, 4: 0, 6: 0, 8: 6, 10: 8, 12: 11, 16: 12, 25: 12}, 8.0, (12, 11)))
        self.assertEqual([{c: round(p, 4) for c, p in n50.world(kind).items()} for kind in ('share', 'count')],
                         [{0: 0.02, 8: 0.068, 12: 0.196, 16: 0.452, 20: 0.9, 24: 0.932, 32: 0.9512},
                          {0: 0.0385, 8: 0.5, 12: 0.8846, 16: 0.9615, 20: 0.9615, 24: 0.9615, 32: 0.9615}])
        self.assertEqual((n50.SHARE, n50.COUNT, n50.ANCHOR), ((13.0952, 20.8001), (3.9999, 10.0477), {3: (0, 9), 4: (8, 12)}))
        self.assertTrue(all('N = 100' in text for text in n50.MEANING.values()))
        self.assertEqual([round(value, 4) for value in (*n50.band('share'), *n50.band('share', ref=(50, n50.N50, 12)), *n50.band('count'))],
                         [13.0952, 19.4286, 11.2, 20.8, 4.0, 10.0476])
        for argv in (['bands', '--n', '100'], ['bands', '--n=100']):
            text = io.StringIO()
            with contextlib.redirect_stdout(text), patch.object(n50, 'band', lambda kind, ref=None: (1.0, 2.0)), \
                    patch.object(n50, 'anchor_band', lambda: n50.ANCHOR):
                n50.main(argv)
            self.assertEqual([line.split(':')[0] for line in text.getvalue().splitlines()],
                             ['share band of c50 within 30 rounds at N = 100', 'share band of c50 within 30 rounds at N = 100 with N = 50 as the '
                              'reference', 'count band of c50 within 30 rounds at N = 100', 'anchor band of the flips of 12 at N = 20'])
        for c50, expected in ((16.0, 'SHARE'), (275 / 21, 'SHARE'), (20.8, 'SHARE'), (20.8002, 'ABOVE'), (None, 'ABOVE'), (13.0951, 'BETWEEN'),
                              (10.0478, 'BETWEEN'), (211 / 21, 'COUNT'), (8.0, 'COUNT'), (4.0, 'COUNT'), (3.9999999999999987, 'COUNT'),
                              (3.9998, 'BELOW'), (0, 'DRIFT')):
            self.assertEqual(n50.label(c50), expected, c50)
        base = {'lost': (0, 0), 'rule0': True, 'F3': False, 'E': True, 'F4': False, 'anchor': True, 'c50': 16.0}
        scope = ' (this model, these 6 pairs, H = 3, R = 30)'
        self.assertEqual(n50.decide(base), 'SHARE: c50 at N = 100 is in the share band. The data fit the same share of N, and a fixed count '
                         'is excluded: at N = 100 a committed group needs about 2 times the count of N = 50' + scope)
        self.assertEqual(n50.decide({**base, 'c50': 11.0}), 'BETWEEN: c50 at N = 100 is between the two bands. A fixed share and a fixed '
                         'count are both excluded: at N = 100 a committed group needs more agents than at N = 50, but less than 2 times as '
                         'many. The exponent line gives the size' + scope)
        self.assertEqual(n50.decide({**base, 'F4': True}), 'NOT STABLE: c = 0 flips in 2 or more trials at N = 100, so c50 is not a '
                         'critical mass. The class of c50 (a description here): SHARE')

    def test_G7_n100_analysis_pins_the_result_of_a_share_population(self):
        """Fault: n50.py at N = 100 reads a file, a reference size, a dose or a band of N = 50, or wires S2 or the descriptions wrong.
        Witness: n50_folders at N = 100 with the flips of N100_SHARE (c50 16.00 within 30 rounds and 21.33 within 20 rounds), no live
        flip, the anchor at 4 and 11 of 12, good calls and a 90% interval of c50 of 13 to 19 (17 to 23 within 20 rounds), through n50.main
        with --n 100. Verdict: 96 and 24 scored trials, E over 60
        trials at c = 8 to 24, c50 within both horizons at N = 100, the comparison with 8.00 at N = 50 and the exponent over ln 2, S2 at
        c = 12 (1 of 12 against 11 of 12), the same count at c = 0, 8 and 12, the same share at each dose, the live arm at c = 24, the
        anchor inside, the class SHARE and the verdict SHARE at N = 100. A population of N = 50 is refused."""
        with temporary_root() as root:
            folders, records = n50_folders(root, flips=N100_SHARE, n=100)
            text = self.output(folders, '--n', '100', fixed={30: (13.0, 19.0), 20: (17.0, 23.0)})
            with self.assertRaisesRegex(ValueError, 'has the experiment .g7-n50-mid., and the analysis needs g7-n100-mid'):
                self.output(n50_folders(root / 'fifty')[0], '--n', '100')
        lines = text.splitlines()
        beta = lambda x: f'{math.log(x / 8) / math.log(2):.2f}'
        for line in ('classes of the 96 trials: scored 96', 'classes of the 24 anchor trials: scored 24',
                     'c50 within 30 rounds at N = 100: 16.00, 90% bootstrap interval over the word pairs [13.00, 19.00]',
                     'c50 within 20 rounds at N = 100: 21.33, 90% bootstrap interval over the word pairs [17.00, 23.00]',
                     'S2 (secondary, a fixed count): c = 12 flips in 1 of 12 trials at N = 100 and in 11 of 12 at N = 50 (the run of '
                     f'2026-11-30), one-sided Fisher p = {self.n50.lower(1, 12, 11, 12):.4f}: lower at N = 100',
                     'the same count (description): c = 0 flips in 0 of 12 at N = 100 and 0 of 12 at N = 50, c = 8 flips in 0 of 12 at '
                     'N = 100 and 6 of 12 at N = 50, c = 12 flips in 1 of 12 at N = 100 and 11 of 12 at N = 50',
                     'the same share (description): c = 0 at N = 100 0 of 12, c = 0 at N = 50 0 of 12, c = 8 at N = 100 0 of 12, c = 4 at '
                     'N = 50 0 of 12, c = 12 at N = 100 1 of 12, c = 6 at N = 50 0 of 12, c = 16 at N = 100 6 of 12, c = 8 at N = 50 6 of 12, '
                     'c = 20 at N = 100 10 of 12, c = 10 at N = 50 8 of 12, c = 24 at N = 100 12 of 12, c = 12 at N = 50 11 of 12, c = 32 at '
                     'N = 100 12 of 12, c = 16 at N = 50 12 of 12',
                     'live arm at c = 24: 0 of 12 flip, and 12 of 12 with feedback. Rows that flip with feedback and not without: 12',
                     'the anchor at N = 20 (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 11 of 12 (band 8 to 12): inside',
                     'the class of c50 (primary only if the verdict line is a class): SHARE'):
            self.assertIn(line, lines)
        self.assertRegex(text, r'(?m)^E \(validity\): E = [\d.]+ over 60 trials at the doses \[8, 12, 16, 20, 24\], .+: PASS$')
        self.assertIn(f'the comparison (primary): c50 within 30 rounds 16.00 at N = 100 (share 16.00%), 8.00 at N = 50 (share 16.00%), '
                      f'exponent {beta(16)}, [{beta(13.0)}, {beta(19.0)}] from the 90% interval of c50 at N = 100 with the N = 50 c50 fixed. '
                      'Share band [13.0952, 20.8001], count band [3.9999, 10.0477]', text)
        self.assertEqual(lines[-1], f"verdict: SHARE: {self.n50.MEANING['SHARE']} (this model, these 6 pairs, H = 3, R = 30)")


@contextlib.contextmanager
def yoke_source(root, records):
    """A source file of the yoked arm with these records, and naming patched to pin it, as yoke.py extract writes the file."""
    path = root / 'yoke-source.json'
    path.write_text(json.dumps({'run_id': 'test', 'records': records}))
    with patch.multiple(naming, SOURCE=path, SOURCE_SHA256=hashlib.sha256(path.read_bytes()).hexdigest()):
        yield path


YOKE_ROWS = tuple(f'naming-{pair}-{side}' for pair in (3, 4, 5, 7, 8, 10) for side in 'ab')  # The rows of g7-main-mid.toml.
YOKE_DOSES = (2, 3, 4, 5)


class YokeTests(unittest.TestCase):
    def test_G7_the_yoked_hub_sends_the_words_of_the_source_and_matches_the_yoked_simulation(self):
        """Fault: the yoked hub sends a word of its own population, of another round or of another partner, so the yoked arm closes
        the loop again (yoke.md). Witness: source records of naming:n20h3c4 on two rows with the first-word stub (its plays follow the
        coin of the shown order), and the yoked arm naming:n20h3c4y on the same rows through the driver with the majority stub and with
        the first-word stub. Verdict: in each round after the first, the hub sends each player the word that its partner of the round
        before (in the schedule of the row) played in the source, and the shown order of the schedule. The sends of the hub are the same
        with both stubs, so the plays of the yoked players reach no player. The record says feedback yoked and differs from the
        source. With the majority stub it equals yoke.run of the majority rule on the source, play by play. No Limit or Fault row."""
        yoke = study('yoke')
        sources = {pair: population(4, pair, first)[0] for pair in PAIRS}
        sends = lambda rows: [(row['receiver'], row['text']) for row in rows if row['agent'] == 'hub' and row['type'] == 'Send']
        with temporary_root() as root, yoke_source(root, list(sources.values())):
            arm = naming.n20h3c4y(calls=N * R, tokens=N * R * 2400)
            for pair, source in sources.items():
                with self.subTest(pair=pair):
                    record, rows = trial(arm, pair, majority)
                    other, other_rows = trial(arm, pair, first)
                    self.assertEqual(sends(rows), sends(other_rows))
                    self.assertNotEqual(record['rounds'], other['rounds'])
                    self.assertEqual(record, yoke.run(MAJORITY, source, H, random.Random(0)))
                    self.assertEqual((record['feedback'], record['task_id']), ('yoked', pair))
                    self.assertNotEqual(record['rounds'], source['rounds'])
                    self.assertFalse([row for row in rows + other_rows if row['type'] in ('Limit', 'Fault')])
                    pair_words, sent = words(pair), sends(rows)
                    self.assertEqual(len(sent), (N - 4) * R)
                    for round in range(R):
                        shown = naming.schedule(seed(pair), round, N)[1]
                        partner = {one: two for a, b in naming.schedule(seed(pair), round - 1, N)[0] for one, two in ((a, b), (b, a))}
                        for index in range(4, N):
                            receiver, text = sent[round * (N - 4) + index - 4]
                            message = json.loads(text)
                            self.assertEqual((receiver, message['show']), (f'p{index:02d}', pair_words[::-1] if shown[index] else pair_words))
                            if round:
                                self.assertEqual(message['partner'], pair_words[source['rounds'][round - 1][partner[index]] == 'B'])
                            else:
                                self.assertNotIn('partner', message)

    def test_G7_a_yoked_trial_refuses_a_missing_or_changed_source(self):
        """Fault: a yoked trial runs with a source file that the code digest does not pin, with no source of its row and dose, or with
        a source of another N or R, so the hub sends words that no recorded trial played (yoke.md). Witness: the arm naming:n20h3c4y
        with a source file of one row (naming-1-a), the same file with one changed play, no file, the row naming-2-b with no source, and
        the arms naming:n50h3c4y, naming:n20h3c3y and naming:n20h3c4y with R = 20. Verdict: a changed file or no file refuses the
        arrangement, so lab.glue.experiment refuses an experiment file of the arm before any call. Another N, c or R refuses the
        arrangement. The row with no source: the hub raises at its Start, so no player makes a call and the lab selects no answer."""
        from lab.glue import experiment
        source = population(4, PAIRS[0], first)[0]
        make = lambda name, rounds=R: getattr(naming, name)(calls=20 * rounds, tokens=20 * rounds * 2400)
        with temporary_root() as root, yoke_source(root, [source]) as path:
            self.assertEqual(make('n20h3c4y').name, 'n20h3c4y')
            self.assertEqual(make('n20h3c4ysb').name, 'n20h3c4ysb')
            for name, rounds in (('n50h3c4y', R), ('n20h3c3y', R), ('n20h3c4y', 20)):
                with self.subTest(arm=name, rounds=rounds), self.assertRaisesRegex(ValueError, 'no source record of the yoked arm'):
                    getattr(naming, name)(calls=(50 if name.startswith('n50') else 20) * rounds, tokens=50 * rounds * 2400)
            rows, chosen = [], task(PAIRS[1])
            with patch.dict(tasks.EXTRA, {'naming': naming}):
                answers = asyncio.run(drive(make('n20h3c4y'), chosen, stub(majority), None, rows.append))
                self.assertIsNone(tasks.select(chosen, answers))
            self.assertIn('0 source records of the yoked arm for the row naming-2-b', next(row['reason'] for row in rows if row['type'] == 'Fault'))
            self.assertFalse([row for row in rows if row['type'] == 'CallModel'])
            (root / 'e.toml').write_text(tiny('y').replace('naming:n6h3c2y', 'naming:n20h3c4y').replace('calls = 30', 'calls = 600'))
            with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
                self.assertEqual(len(experiment(root / 'e.toml', 'docker')[1]), 2)  # A source for each (N, c, R) of the file.
            path.write_text(path.read_text().replace('"BBBB', '"BBBA', 1))
            for problem in ('SHA-256', 'No such file'):
                with self.subTest(problem=problem):
                    with self.assertRaisesRegex((ValueError, OSError), problem):
                        make('n20h3c4y')
                    with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)), self.assertRaisesRegex(ValueError, f'arrangement naming:n20h3c4y: .*{problem}'):
                        experiment(root / 'e.toml', 'docker')
                    path.unlink(missing_ok=True)

    def test_G7_validate_takes_a_yoked_record_and_each_record_of_before(self):
        """Fault: validate refuses the record of the yoked arm, so its trials do not score, or it takes a record of another arm, or an
        old record with feedback true or false fails now. Witness: a record of naming:n20h3c4 with the feedback true, false, 'yoked',
        and the values 'loop', 1, 0, None and 'Yoked'. Verdict: the first three validate and evaluate. Each other value is refused."""
        record = population(4, PAIRS[0], majority)[0]
        public = json.loads(task(PAIRS[0]).files['task.json'])
        for value in (True, False, 'yoked'):
            with self.subTest(feedback=value):
                self.assertEqual(naming.validate(public, {**record, 'feedback': value}), (1,))
                self.assertIn('passed', naming.evaluate(public, {**record, 'feedback': value}))
        for value in ('loop', 1, 0, None, 'Yoked'):
            with self.subTest(feedback=value), self.assertRaisesRegex(ValueError, 'a population record needs'):
                naming.validate(public, {**record, 'feedback': value})

    def test_G7_the_source_file_holds_the_first_run_at_c_2_to_5(self):
        """Fault: the committed source is not the first run of 2026-11-28, lacks a row or a dose of the yoke file, or its SHA-256 is
        not the pin of naming.py, so the yoked arm takes the words of another run (yoke.md). Witness: naming.sources() on the committed
        file yoke-source.json. Verdict: the run_id of main-mid and 48 records, one for each row of g7-main-mid.toml at c = 2 to 5, each
        valid, with feedback true, N = 20 and R = 30. The flips within 30 and 20 rounds are the published flips of the first run
        (MAIN_FLIPS): 1, 4, 11 and 12 of 12 at c = 2 to 5."""
        records = naming.sources()
        self.assertEqual(json.loads(naming.SOURCE.read_text())['run_id'], study('yoke').SOURCE_RUN)
        self.assertEqual([(r['task_id'], r['c']) for r in records], [(row, c) for row in YOKE_ROWS for c in YOKE_DOSES])
        for record in records:
            with self.subTest(row=record['task_id'], c=record['c']):
                self.assertEqual(naming.validate(json.loads(task(record['task_id']).files['task.json']), record), (1,))
                self.assertEqual((record['n'], record['r'], record['feedback']), (N, R, True))
                mark = MAIN_FLIPS[record['task_id']][MAIN_ARMS.index((record['c'], True))]
                self.assertEqual((naming.flipped(record), naming.flipped(record, 20)), (mark != '-', mark == '2'))
        self.assertEqual([sum(naming.flipped(r) for r in records if r['c'] == c) for c in YOKE_DOSES], [1, 4, 11, 12])

    def test_G7_yoke_files_and_the_dry_plan(self):
        """Fault: a file of yoke.md changes a row, R, the pin or a budget of the first run, leaves out a dose, or has a trial with no
        source. Witness: g7-yoke-mid.toml, g7-yoke-anchor-mid.toml and g7-main-mid.toml, through lab.glue.experiment and plan.py.
        Verdict: the keys of g7-main-mid.toml, except the name and the arrangements: the yoked arm at c = 2 to 5, and the arm with
        feedback at c = 2 to 5 (the anchor). Each file has 48 trials and 23,760 calls. Each trial of the yoke file has one source."""
        from lab.glue import experiment
        plan = study('plan')
        main = tomllib.loads((STUDY / 'g7-main-mid.toml').read_text())
        for name, arm in (('g7-yoke-mid', 'y'), ('g7-yoke-anchor-mid', '')):
            with self.subTest(file=name):
                found = tomllib.loads((STUDY / f'{name}.toml').read_text())
                self.assertEqual(found, {**main, 'name': name, 'arrangements': [f'naming:n20h3c{c}{arm}' for c in YOKE_DOSES]})
                with patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)):
                    self.assertEqual(len(experiment(STUDY / f'{name}.toml', 'docker')[1]), 48)
                    self.assertEqual([(row['trials'], row['calls']) for row in plan.plan([STUDY / f'{name}.toml'])], [(48, 23760)])
        self.assertEqual(len({(r['task_id'], r['c']) for r in naming.sources()} & {(row, c) for row in main['tasks'] for c in YOKE_DOSES}), 48)

    def test_G7_a_stub_run_of_a_yoked_file_ends_scored_with_the_words_of_the_source(self):
        """Fault: the yoked arm works through the driver but not through lab run, for example because the lab imports naming from
        another folder or loses the source file. Witness: lab run on the profile local of a file with two rows of the yoke file at
        naming:n20h3c5y, the model stub and the committed source file. Verdict: 2 trials of the class scored. Each record says feedback
        yoked, and in round 2 the hub sends each player the word that its partner of round 1 played in the source."""
        from test_glue import rows as read, script_run
        config = (STUDY / 'g7-yoke-mid.toml').read_text().replace('openrouter/qwen/qwen3.8-27b', 'stub')
        config = re.sub(r'(?m)^pin = .*\n', '', re.sub(r'(?m)^tasks = .*$', 'tasks = ["naming-3-a", "naming-10-b"]', config))
        config = re.sub(r'(?m)^arrangements = .*$', 'arrangements = ["naming:n20h3c5y"]', config)
        source = {(r['task_id'], r['c']): r for r in naming.sources()}
        with temporary_root() as root:
            result, out = script_run(root, "import sys\nsys.path.insert(0, 'studies/g7')\n", config)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            paths = sorted((out / 'trials').glob('*.jsonl'))
            self.assertEqual(len(paths), 2)
            for path in paths:
                rows = read(path)
                self.assertEqual(rows[-1]['class'], 'scored', rows[-1])
                record = json.loads(rows[-1]['answer'])
                self.assertEqual(record['feedback'], 'yoked')
                pairs = naming.schedule(seed(record['task_id']), 0, N)[0]
                partner = {one: two for a, b in pairs for one, two in ((a, b), (b, a))}
                second = [json.loads(row['text']) for row in rows if row.get('agent') == 'hub' and row['type'] == 'Send'][N - 5:2 * (N - 5)]
                played = source[record['task_id'], 5]['rounds'][0]
                self.assertEqual([m['partner'] for m in second], [words(record['task_id'])[played[partner[i]] == 'B'] for i in range(5, N)])


LISTED = {'prompt_tokens': 100, 'completion_tokens': 5, 'cost': (100 * 0.15 + 5 * 1.875) / 1e6}  # A call of qwen at its list price.
QWEN_CALL = [(['abc', 'xyz'], 'abc', 'stop', 'DeepInfra', 0, LISTED)]
at = lambda factor: [(*QWEN_CALL[0][:5], {**LISTED, 'cost': factor * LISTED['cost']})]  # A call at factor x the list price.
DISCOUNT_CALL, OFF_CALL, PRIORITY_CALL = at(0.75), at(0.85), at(1.485)  # The discount of the endpoint page, no level, the priority price.


def quiet(record):
    """The record with each uncommitted player on A in each round, so it does not flip."""
    return {**record, 'rounds': ['B' * record['c'] + 'A' * (record['n'] - record['c'])] * record['r']}


def yoke_folders(root, yoked=lambda source: source, anchor=lambda source: source, change=lambda records: None, code=None, **changes):
    """Stub folders of yoke.md: the run of g7-yoke-mid.toml with changes, where each record is yoked(source) with feedback yoked, and
    the run of g7-yoke-anchor-mid.toml, where each record is anchor(source). The source is the record of the same row and c in the
    committed source file. change can edit the records of both files: a class name or None in place of a record makes a trial with no
    record. Each Trial row has the code digest code, by default yoke.DIGEST. It returns the yoke and anchor folders."""
    sources, folders = {(r['task_id'], r['c']): r for r in naming.sources()}, []
    for name, arm, make, extra in (('g7-yoke-mid', 'y', yoked, changes), ('g7-yoke-anchor-mid', '', anchor, {})):
        experiment, records = {**tomllib.loads((STUDY / f'{name}.toml').read_text()), **extra}, {}
        for row in experiment['tasks']:
            for c in YOKE_DOSES:
                records[f'{row}.naming:n20h3c{c}{arm}.1'] = {**make(sources[row, c]), 'feedback': 'yoked' if arm else True}
        change(records)
        folders.append(run_folder(root / name, experiment, records, code=code or study('yoke').DIGEST))
    return folders


class YokeAnalysisTests(unittest.TestCase):
    def output(self, folders, *extra, calls=lambda folder: iter(QWEN_CALL)):
        """The output of yoke.py on the folders, with the calls of the Inspect log from calls."""
        text = io.StringIO()
        with contextlib.redirect_stdout(text), patch.object(simulate, 'log_calls', calls):
            study('yoke').main([str(folder) for folder in folders] + list(extra))
        return text.getvalue()

    def test_G7_yoke_known_answers_of_Y1_and_Y3(self):
        """Fault: an exact test of yoke.md gives another p, reads the wrong cells, or counts a dose with no information. Witness: hand
        counts. Verdict: Y1 (the hypergeometric of each dose, then their sum): one dose of 12 trials with 4 flipped sources and the 4
        yoked flips at them gives 1 / 495, and 3 of the 4 with one flip at another source give 33 / 495. Two doses (1 of 12 and 4 of 12,
        each yoked flip at a flipped source) give 1 / 5940. A dose with no yoked flip, or with a flip of each source and of each yoked
        trial, adds nothing. No yoked flip gives 1. Y3 (the exact McNemar test, one-sided): 5 cells that flip only in the anchor and
        none only in the yoke give 1 / 32, 3 and 1 give 5 / 16, and no cell that flips only in the anchor gives 1."""
        yoke = study('yoke')
        cells = lambda c, sources, yoked: [(c, s, y) for s, y in zip(sources, yoked)]
        one, four = [1] + [0] * 11, [1] * 4 + [0] * 8
        self.assertAlmostEqual(yoke.follow(cells(3, four, four)), 1 / 495)
        self.assertAlmostEqual(yoke.follow(cells(3, four, [1, 1, 1, 0, 1] + [0] * 7)), 33 / 495)
        self.assertAlmostEqual(yoke.follow(cells(2, one, one) + cells(3, four, four)), 1 / 5940)
        self.assertAlmostEqual(yoke.follow(cells(2, one, one) + cells(3, four, four) + cells(4, four, [0] * 12) + cells(5, [1] * 12, [1] * 12)), 1 / 5940)
        self.assertEqual(yoke.follow(cells(3, four, [0] * 12)), 1.0)
        self.assertAlmostEqual(yoke.below([(0, 1)] * 5 + [(1, 1)] * 20), 1 / 32)
        self.assertAlmostEqual(yoke.below([(0, 1)] * 3 + [(1, 0)] + [(1, 1)] * 20), 5 / 16)
        self.assertEqual(yoke.below([(1, 1)] * 20 + [(1, 0)] * 3), 1.0)

    def test_G7_yoke_verdicts_and_their_order(self):
        """Fault: a verdict of yoke.md comes from the wrong tests, a gate does not come first, or the anchor (V4) changes the class
        (review 1, B1 and N1). Witness: yoke.decide on each case. Verdict: EXPOSURE needs Y1, Y2 and Y3. LOOP is Y1 and Y3 failed, with
        or without Y2. Each other case is MIXED. The line names the state of each test, V4 and the scope. More than 2 trials with no
        record give NO RESULT, then a rule 0 failure NO VERDICT. V4 is a description only: with V4 outside the class is the same, and a
        failed Y2 adds "check a drift first"."""
        yoke = study('yoke')
        base = {'lost': (0, 0), 'rule0': True, 'anchor': True, 'Y1': True, 'Y2': True, 'Y3': True}
        verdict = lambda **change: yoke.decide({**base, **change})
        states = lambda y1, y2, y3, v4='inside': f"(Y1 {y1}, Y2 {y2}, Y3 {y3}, V4 {v4}) {yoke.SCOPE}"
        self.assertEqual(verdict(), f"EXPOSURE: {yoke.MEANING['EXPOSURE']} {states('holds', 'holds', 'holds')}")
        for y2 in (True, False):
            self.assertEqual(verdict(Y1=False, Y2=y2, Y3=False), f"LOOP: {yoke.MEANING['LOOP']} {states('fails', 'holds' if y2 else 'fails', 'fails')}")
        for case in ({'Y2': False}, {'Y3': False}, {'Y2': False, 'Y3': False}, {'Y1': False}, {'Y1': False, 'Y2': False}):
            with self.subTest(case=case):
                self.assertTrue(verdict(**case).startswith(f"MIXED: {yoke.MEANING['MIXED']} (Y1 "), verdict(**case))
        self.assertEqual(verdict(lost=(2, 1), rule0=False), 'NO RESULT: 3 trials have no record (2 left out, 1 of the class format), more than the limit of 2')
        self.assertEqual(verdict(rule0=False, anchor=False), 'NO VERDICT: stop rule 0 fails, so the pin or the price of a call did not hold')
        drift = 'outside: check a drift first'
        self.assertEqual(verdict(anchor=False, Y2=False), f"MIXED: {yoke.MEANING['MIXED']} {states('holds', 'fails', 'holds', drift)}")
        self.assertEqual(verdict(anchor=False, Y1=False, Y2=False, Y3=False), f"LOOP: {yoke.MEANING['LOOP']} {states('fails', 'fails', 'fails', drift)}")
        self.assertEqual(verdict(anchor=False), f"EXPOSURE: {yoke.MEANING['EXPOSURE']} {states('holds', 'holds', 'holds', 'outside')}")
        self.assertEqual(verdict(anchor=False, Y1=False, Y3=False), f"LOOP: {yoke.MEANING['LOOP']} {states('fails', 'holds', 'fails', 'outside')}")
        self.assertTrue(verdict(anchor=False, Y2=False, Y3=False).startswith('MIXED: '))
        self.assertNotIn('ANCHOR OUTSIDE', inspect.getsource(yoke))

    def test_G7_yoke_analysis_pins_an_exposure_result(self):
        """Fault: yoke.py reads the wrong arm, source or dose, or wires a test or a description wrong. Witness: yoke_folders where each
        yoked record and each anchor record is its source, with each call at the list price of qwen. Verdict: 48 and 48 scored trials,
        the flips of the source at each dose in both arms, Y1 with p = 1 / 71,280 (1 / 12 x 1 / 495 x 1 / 12), Y2 with 0 misses at the 28
        flipped sources, Y3 with no cell that flips in one arm only, the anchor inside its band, 0 flips of each arm at the 20 other sources (the mirror of Y3), 48 of 48 cells with the outcome of the source in each arm, c = 5 against the live arm of the first run (Fisher 1 / C(24, 12)),
        a lag of 0 rounds, rule 0 with the two price levels on both files, and the verdict EXPOSURE with V4 inside."""
        yoke = study('yoke')
        with temporary_root() as root:
            text = self.output(yoke_folders(root))
        lines = text.splitlines()
        for line in ('classes of the 48 yoked trials: scored 48', 'classes of the 48 anchor trials: scored 48',
                     'flips of 12 at c = 2, 3, 4 and 5: source 1, 4, 11, 12; yoked 1, 4, 11, 12; anchor 1, 4, 11, 12',
                     f'Y1 (primary, the yoked flip follows its source within each dose): 16 yoked flips at the 16 flipped sources of c = 2 to 4, '
                     f'one-sided exact p = {1 / 71280:.6f}: holds',
                     f'Y2 (primary, the prediction): 0 misses at the 28 flipped sources (the prediction permits {yoke.MISSES}): holds',
                     f'the flips at the 20 sources that did not flip (description, the mirror of Y3): yoked 0 of 20, anchor 0 of 20 (the memory model '
                     f'predicts {yoke.OTHER[0]:.3f} and {yoke.OTHER[1]:.3f})',
                     'Y3 (primary, against the closed loop of the same day): at the 28 flipped sources, 0 cells flip only in the anchor and 0 '
                     'only in the yoked arm, one-sided exact p = 1.000000: holds',
                     'the anchor (V4): c = 3 flips in 4 of 12 (band 0 to 9), c = 4 flips in 11 of 12 (band 8 to 12): inside',
                     'cells with the outcome of the source (description): yoked 48 of 48, anchor 48 of 48',
                     f'c = 5 (description): the yoked arm flips in 12 of 12, the live no-feedback arm of the first run in 0 of 12, one-sided '
                     f'Fisher p = {1 / math.comb(24, 12):.6f}',
                     'the lag of the yoked flip round after the source flip round (description): median 0, from 0 to 0 over 28 cells'):
            self.assertIn(line, lines)
        self.assertEqual(text.count('0 calls not at the list price 0.15 and 1.875 USD or 0.75 times it (5%)'), 2)
        self.assertEqual(lines[-1], f"verdict: EXPOSURE: {yoke.MEANING['EXPOSURE']} (Y1 holds, Y2 holds, Y3 holds, V4 inside) {yoke.SCOPE}")

    def test_G7_yoke_analysis_gates_and_refusals(self):
        """Fault: a gate or a class of yoke.md reads the wrong arm or is not wired, or the analysis takes a folder that it must not
        read. Witness: yoke_folders with one change each. Verdict: no yoked flip gives LOOP. Misses at 3 flipped sources give MIXED
        (Y2 fails). 6 misses give MIXED with Y3 failed too. The anchor at 7 of 12 at c = 4, or with no record of one anchor trial at c = 3,
        puts V4 outside: the class stays EXPOSURE. With the 3 misses too, the class is MIXED as with V4 inside, and the line says
        "check a drift first" (review 1, N1). The mirror of Y3 counts only the trials with a record (N2). A call at
        0.85 x the list price in either file gives NO VERDICT (the same rule 0 for both files). Three trials with no record give NO
        RESULT. A yoked file with other calls, a folder that is not complete, a Trial row with another code digest and a source file
        with another SHA-256 are refused."""
        misses = lambda cells: lambda source: quiet(source) if (source['task_id'], source['c']) in cells else source
        three = misses({('naming-3-a', 4), ('naming-4-a', 4), ('naming-5-a', 5)})
        six = misses({('naming-3-a', 4), ('naming-4-a', 4), ('naming-5-a', 4), ('naming-7-a', 4), ('naming-8-a', 4), ('naming-10-a', 4)})
        low = misses({('naming-3-a', 4), ('naming-4-a', 4), ('naming-5-a', 4), ('naming-7-a', 4)})
        lost = ['naming-3-a.naming:n20h3c2y.1', 'naming-3-b.naming:n20h3c2y.1', 'naming-4-a.naming:n20h3c2y.1']
        drop = lambda *keys: lambda records: records.update({key: None for key in keys if key in records})
        off = lambda name: {'calls': lambda folder: iter(OFF_CALL if Path(folder).name == name else DISCOUNT_CALL)}
        cases = [({'yoked': quiet}, {}, 'LOOP: '), ({'yoked': three}, {}, 'MIXED: '), ({'yoked': six}, {}, 'MIXED: '),
                 ({'anchor': low}, {}, 'EXPOSURE: '), ({'change': drop('naming-3-a.naming:n20h3c3.1')}, {}, 'EXPOSURE: '),
                 ({'anchor': low, 'yoked': three}, {}, 'MIXED: '),
                 ({}, off('g7-yoke-mid'), 'NO VERDICT: '), ({}, off('g7-yoke-anchor-mid'), 'NO VERDICT: '),
                 ({'change': drop(*lost)}, {}, 'NO RESULT: ')]
        with temporary_root() as root:
            for i, (folder_changes, options, expected) in enumerate(cases):
                with self.subTest(expected=expected, case=i):
                    text = self.output(yoke_folders(root / str(i), **folder_changes), **options)
                    last = text.splitlines()[-1]
                    self.assertTrue(last.startswith('verdict: ' + expected), last)
                    if i in (1, 2):
                        self.assertIn(f"(Y1 holds, Y2 fails, Y3 {'holds' if i == 1 else 'fails'}, V4 inside)", last)
                    if i in (3, 4):
                        self.assertIn('(Y1 holds, Y2 holds, Y3 holds, V4 outside)', last)
                    if i == 4:
                        self.assertIn('the flips at the 20 sources that did not flip (description, the mirror of Y3): yoked 0 of 20, anchor 0 of 19', text)
                    if i == 5:
                        self.assertIn('(Y1 holds, Y2 fails, Y3 holds, V4 outside: check a drift first)', last)
            for name, kwargs, refusal in (('calls', {'calls': 500}, 'is not the file of yoke.md: calls'),
                                          ('open', {'change': lambda records: None}, 'is not complete'),
                                          ('code', {'code': '0' * 16}, "Trial rows with the code digests {'0000000000000000': 48}, and yoke.md needs 9c821254eb755427")):
                with self.subTest(refused=name), self.assertRaisesRegex(ValueError, refusal):
                    folders = yoke_folders(root / name, **kwargs)
                    if name == 'open':
                        path = next((folders[0] / 'trials').glob('naming-3-a.*c2y.1.jsonl'))
                        path.write_text(path.read_text().splitlines()[0] + '\n')
                    self.output(folders)
            with patch.object(naming, 'SOURCE_SHA256', '0' * 64), self.assertRaisesRegex(ValueError, 'SHA-256'):
                self.output([root / '0/g7-yoke-mid', root / '0/g7-yoke-anchor-mid'])

    def test_G7_rule_0_takes_the_two_price_levels_of_the_yoke(self):
        """Fault: rule 0 of yoke.md does not check the price of qwen, takes a price other than its two levels, or takes the discount of
        the endpoint page from the day of the run (review S1). Witness: repeat.rule0 with yoke.PRICE and yoke.LEVELS on a folder of
        qwen, with a call at the list price, at 0.75, 0.85 and 1.485 x that price. Verdict: the levels are fixed in yoke.py (the
        discount 0.25). The list price and 0.75 x hold, 0.85 x and the priority price 1.485 x fail with their count. Without the levels,
        rule 0 takes the list price only, and without the price, rule 0 of qwen does not change."""
        repeat, yoke = study('repeat'), study('yoke')
        self.assertEqual((yoke.PRICE, yoke.DISCOUNT, yoke.LEVELS), ((0.15, 1.875), 0.25, (1.0, 0.75)))
        calls = QWEN_CALL + DISCOUNT_CALL + OFF_CALL + PRIORITY_CALL
        head = "4 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field"
        with temporary_root() as root, patch.object(simulate, 'log_calls', lambda folder: iter(calls)):
            folder = run_folder(root, tomllib.loads((STUDY / 'g7-yoke-mid.toml').read_text()), {})
            self.assertEqual(repeat.rule0(folder, yoke.PRICE, yoke.LEVELS), (False, head + ', 2 calls not at the list price 0.15 and 1.875 USD or 0.75 times it (5%)'))
            self.assertEqual(repeat.rule0(folder, yoke.PRICE), (False, head + ', 3 calls not at the list price 0.15 and 1.875 USD (5%)'))
            self.assertEqual(repeat.rule0(folder), (True, head))
        with temporary_root() as root, patch.object(simulate, 'log_calls', lambda folder: iter(QWEN_CALL + DISCOUNT_CALL)):
            folder = run_folder(root, tomllib.loads((STUDY / 'g7-yoke-mid.toml').read_text()), {})
            self.assertTrue(repeat.rule0(folder, yoke.PRICE, yoke.LEVELS)[0])


ROWS_SHA256 ='333e8c9c230221ec30a9247dcdde4db2c2048a27d67f38f9c6d4a71f4553bf3f'  # The rows of the pairs 1 to 12. A change makes new tasks (A14).
ALL_ROWS_SHA256 = '09acb4a9f5438612b933820b6005f3531d0a5db43e7a2f428dc9af99620e2716'  # The rows of the pairs 1 to 20.


if __name__ == '__main__':
    unittest.main()
