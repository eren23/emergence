"""Predict, check and judge study G9 (README.md). No command makes a model call.

    python studies/g9/study.py predict [--studies 1000]   the prediction, its bands and the power, from the replies of G7
    python studies/g9/study.py check FOLDER               the stop rules on a run folder: model, provider, reasoning and price of each call
    python studies/g9/study.py again FOLDER               move each trial that must run again, one time only
    python studies/g9/study.py result FOLDER [PROBE ...]  the verdicts of the run, and the drift of the fresh probes

The policy of a model is its chance to pick the word B, for each word pair and each of the 64 memories of 3 games. It comes from the
replies that G7 recorded: each call of its populations on the 5 word pairs (studies/g7/data/records.jsonl.xz) and its two probes
(probes.json: each memory 5 times). A few memories are rare in G7. There the pooled fit of the probe (studies/g7/simulate.py) counts as
PRIOR more replies. One simulated study draws each chance from what the replies leave open (a beta distribution), then plays each trial
of g9.toml one time on its own pairs of players. So the bands have the noise of the policy, of the plays and of the trial count.
"""
import argparse
import functools
import importlib
import json
import lzma
import math
import random
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]  # This folder, and the lab at the root of the repository.
tribes, results = importlib.import_module('tribes'), importlib.import_module('lab.results')
simulate = importlib.import_module('simulate')  # The simulation of G7: tribes puts studies/g7 on the path.
MODELS = {'': 'openrouter/qwen/qwen3.8-27b', 'b': 'openrouter/google/gemma-4-31b-it'}  # The label of an agent and its model.
PRICE = {'openrouter/qwen/qwen3.8-27b': (0.15, 1.875), 'openrouter/google/gemma-4-31b-it': (0.20, 0.40)}  # USD per million prompt and reply tokens.
WORDS = [f'naming-{pair}-{side}' for pair in tribes.PAIRS for side in 'ab']
PRIOR = 5  # The replies that the fit of the probe counts for, as many as the probe has for each memory and word pair.
LEVEL = 0.05
JOINT = 0.10  # The bands of all counts hold together with a chance of 90% or more (Bonferroni).
WHOLE = 18  # The scored trials that each home preference needs, of 20.
# The registered bands of README.md, from predict --studies 2000: for each home preference, the count of worlds where the word B (the word
# of gemma) wins and where two words stay, of 20. And the band of the home preference at which half of the worlds keep two words.
BANDS = {(0, 'B'): (8, 15), (0, 'two'): (0, 0), (60, 'B'): (9, 16), (60, 'two'): (0, 3), (70, 'B'): (7, 15), (70, 'two'): (0, 7),
         (80, 'B'): (3, 11), (80, 'two'): (5, 13), (90, 'B'): (0, 5), (90, 'two'): (13, 19)}
THRESHOLD = (78.2, 83.8)


def cells(file=HERE / 'g9.toml'):
    """Each trial of the experiment file as (task, n, h, k, home, rounds)."""
    config, rows = tomllib.loads(Path(file).read_text()), {row['id']: row['task'] for row in tribes.ROWS}
    numbers = [list(map(int, re.findall(r'\d+', name))) for name in config['arrangements']]
    return [(rows[task], n, h, k, home, config['calls'] // n) for task in config['tasks'] for n, h, k, home in numbers]


def g7_records():
    with lzma.open(HERE.parent / 'g7/data/records.jsonl.xz', 'rt') as lines:
        return [json.loads(line) for line in lines]


@functools.cache
def replies():
    """For each model, the replies of G7 as {(word pair, memory): [B, all]}, with the words in the order of the row -a, and the fit of its
    probe. An invalid reply counts as A, as in G7."""
    seeds, swap = {row['id']: row['task']['seed'] for row in tribes.naming.ROWS}, simulate.SWAP
    pairs, probes = [f'naming-{pair}' for pair in tribes.PAIRS], json.loads((HERE / 'probes.json').read_text())
    found = {model: {(pair, memory): [text.count('B'), len(text)] for pair in pairs for memory, text in simulate.table(records, f'{pair}-a').items()}
             for model, records in probes.items()}
    for record in g7_records():
        pair, side = record['task_id'].rsplit('-', 1)
        if pair not in pairs or record['feedback'] == 'yoked':
            continue
        c, n, memory = record['c'], record['n'], ['AAAAAA'] * record['n']  # The memories of naming.py: 3 games, and all start on A.
        for round, plays in enumerate(record['rounds']):
            plays = plays.replace('x', 'A')
            for index in range(c, n):
                key, play = (memory[index], plays[index]) if side == 'a' else (memory[index].translate(swap), plays[index].translate(swap))
                cell = found[record['model']][pair, key]
                cell[0] += play == 'B'
                cell[1] += 1
            for pair_of in tribes.naming.schedule(seeds[record['task_id']], round, n)[0]:
                for me, other in (pair_of, pair_of[::-1]):
                    memory[me] = (memory[me] + plays[me] + (plays[other] if record['feedback'] or other < c else 'A'))[2:]
    return {model: (cells, simulate.fit({pair: simulate.table(records, f'{pair}-a') for pair in sorted({record['task_id'].rsplit('-', 1)[0] for record in records})}))
            for (model, cells), records in zip(found.items(), probes.values(), strict=True)}


def policies(rng=None):
    """The chance of the word B for each tribe, word row and memory. With rng, one draw of what the replies leave open."""
    found = {}
    for label, model in MODELS.items():
        cells, fit = replies()[model]
        g = found[label] = {word: {} for word in WORDS}
        for (pair, memory), (b, n) in cells.items():
            b, n = b + PRIOR * fit[pair][memory], n + PRIOR
            chance = rng.betavariate(b, n - b) if rng else b / n
            g[pair + '-a'][memory], g[pair + '-b'][memory.translate(simulate.SWAP)] = chance, 1 - chance
    return found


def play(g, task, n, h, k, home, rounds, rng):
    """One trial on the pairs of players of the hub. Return its record as the hub makes it."""
    row, memory, history = 'naming-' + task['id'].split('-', 2)[2], ['BB' * h] * k + ['AA' * h] * (n - k), []
    policy = [g['b' if index < k else ''][row] for index in range(n)]
    for round in range(rounds):
        plays = ''.join('B' if rng.random() < policy[index][memory[index]] else 'A' for index in range(n))
        for pair in tribes.pairs(task['seed'], round, n, k, home):
            for me, other in (pair, pair[::-1]):
                memory[me] = (memory[me] + plays[me] + plays[other])[2:]
        history.append(plays)
    return {'task_id': task['id'], 'n': n, 'h': h, 'k': k, 'home': home, 'r': rounds, 'rounds': history}


def count(records):
    """The outcomes of each home preference: {home: Counter}."""
    found = {}
    for record in records:
        found.setdefault(record['home'], Counter())[tribes.outcome(record)] += 1
    return dict(sorted(found.items()))


def sign(wins, losses):
    """The two-sided exact sign test: the chance of a split this uneven or more if each word is equally likely to win."""
    n = wins + losses
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(max(wins, losses), n + 1)) / 2 ** n)


def fisher(high, n_high, low, n_low):
    """The one-sided exact test of Fisher: the chance of high or more of the high + low hits in the first group."""
    hits = high + low
    return sum(math.comb(n_high, i) * math.comb(n_low, hits - i) for i in range(high, min(hits, n_high) + 1)) / math.comb(n_high + n_low, hits)


def threshold(found):
    """The home preference at which half of the worlds keep two words, linear between the arms, or None."""
    share = {home: outcomes['two'] / outcomes.total() for home, outcomes in found.items()}
    return simulate.c50(share) if max(share.values()) >= 0.5 else None


def verdicts(records):
    """H1: in the partly closed worlds (each home preference above 0), one word wins more often than the other (sign test, two-sided).
    H2: two words last more often at the highest home preference than at the lowest one above 0 (Fisher, one-sided)."""
    found = count(records)
    wins, losses = (sum(outcomes[key] for home, outcomes in found.items() if home) for key in 'BA')
    low, high = (found[home] for home in (min(home for home in found if home), max(found)))
    p1, p2 = sign(wins, losses), fisher(high['two'], high.total(), low['two'], low.total())
    return {'found': found, 'wins': wins, 'losses': losses, 'p1': p1, 'H1': 'no winner shown' if p1 > LEVEL else 'gemma' if wins > losses else 'qwen',
            'p2': p2, 'H2': p2 <= LEVEL, 'threshold': threshold(found)}


def band(values, tail):
    """The values at the lower and the upper tail of a list of simulated values."""
    values = sorted(values)
    return values[int(tail * len(values))], values[min(len(values) - 1, int((1 - tail) * len(values)))]


def predict(trials, studies, rng, same=None):
    """The verdicts of simulated studies. same gives both tribes one model: then no word is favored, and H1 must rarely find a winner."""
    found = []
    for _ in range(studies):
        g = policies(rng)
        g = {label: g[same] for label in g} if same is not None else g
        found.append(verdicts([play(g, *trial, rng) for trial in trials]))
    return found


def bands(found):
    """For each home preference and each of the outcomes B and two: the mean count and the band, at one joint level over all of them."""
    keys = [(home, key) for home in found[0]['found'] for key in ('B', 'two')]
    draws = {(home, key): [study['found'][home][key] for study in found] for home, key in keys}
    return {key: (sum(values) / len(values), *band(values, JOINT / len(keys) / 2)) for key, values in draws.items()}


def expected(config, trial, agent):
    """The model of a player: gemma for the first K players of the two tribes, else the model of the file."""
    k = re.fullmatch(r'tribes:n\d+h\d+k(\d+)i\d+', trial.split('.')[1])
    return config['models']['b'] if k and int(agent[1:]) < int(k[1]) else config['model']


def fault(event, model):
    """The first rule of the pin that a model call breaks, or None. The call must have a reasoning field and its list price within 5%."""
    raw = event.call.response if event.call and isinstance(event.call.response, dict) else {}
    usage, price = raw.get('usage') or {}, PRICE.get(model, (0, 0))  # The stub model has no price, so none of its calls keeps rule 0.
    listed = (usage.get('prompt_tokens', 0) * price[0] + usage.get('completion_tokens', 0) * price[1]) / 1e6
    if event.model != model:
        return 'model'
    if raw.get('provider') != 'DeepInfra':
        return 'provider'
    if (usage.get('completion_tokens_details') or {}).get('reasoning_tokens') != 0:
        return 'reasoning'
    return None if listed and 0.95 <= (usage.get('cost') or 0) / listed <= 1.05 else 'price'


def check(folder):
    """The stop rules on the logged model calls of a run folder. Rule 0: each call uses the model of its player, and at most one
    call, or 0.1% of the calls, has another provider, reasoning tokens or another price. Rule 1: 95% or more of the replies are valid. A reply that the
    limit cut is not valid. Return (state, text, unlogged): the state holds, fails, or empty (no call in the log yet). unlogged has the
    scored trials with fewer calls in the log than in the record: a lab that two signals stopped does not write its last log."""
    from inspect_ai.log import read_eval_log
    config, faults, calls, logged, invalid, failed = results.manifest(folder)['experiment'], Counter(), Counter(), {}, 0, 0
    for path in sorted((folder / 'inspect').glob('*.eval')):
        for sample in read_eval_log(str(path), resolve_attachments=False).samples or []:
            words, agent, before = json.loads(sample.input)['words'], None, calls.total()
            for event in sample.events:
                if event.event == 'info' and isinstance(event.data, dict) and event.data.get('type') == 'CallModel':
                    agent = event.data['agent']
                elif event.event == 'model' and event.error:  # No reply came. The trial ends as platform and runs again.
                    failed += 1
                elif event.event == 'model':
                    model = expected(config, str(sample.id), agent)
                    calls[model] += 1
                    faults[fault(event, model)] += 1
                    invalid += event.output.stop_reason == 'max_tokens' or not tribes.naming.parse(event.output.completion, words)
            logged[sample.id] = max(logged.get(sample.id, 0), calls.total() - before)
    del faults[None]
    state = 'empty' if not calls else 'holds' if not faults['model'] and faults.total() <= max(1, calls.total() / 1000) and invalid <= calls.total() / 20 else 'fails'
    unlogged = [trial['id'] for trial, end in results.records(folder) if end and end['class'] == 'scored'
                and logged.get(trial['id'], 0) < sum(row['type'] == 'ModelReply' for row in results.rows(folder / 'trials' / f"{trial['id']}.jsonl"))]
    text = {'empty': 'no call in the log yet', 'holds': 'the stop rules hold', 'fails': 'A STOP RULE FAILS'}[state]
    return state, (f'{text}: calls {dict(calls)}, calls that break rule 0 {dict(+faults) or 0}, replies that are not valid {invalid}, '
                   f'calls with no reply {failed}, scored trials with no complete log {len(unlogged)}'), unlogged


def again(folder):
    """Move the record of each finished trial that did not score or that has no complete log, so that the lab runs it again. A trial runs
    again one time only. Return the count."""
    unlogged, moved = check(folder)[2], 0
    for trial, end in results.records(folder):
        path, mark = folder / 'trials' / f"{trial['id']}.jsonl", folder / 'again' / trial['id']
        if end and (end['class'] != 'scored' or trial['id'] in unlogged) and not mark.exists():
            mark.parent.mkdir(exist_ok=True)
            mark.touch()
            path.rename(path.with_name(f"{trial['id']}.{1 + len(results.archived(folder, trial))}.jsonl"))
            moved += 1
    return moved


def answers(folder, unlogged=()):
    """The record of each scored trial of a run folder, and the names of the other trials. A trial with no complete log does not count."""
    trials = [(trial, trial['class'] == 'scored' and trial['id'] not in unlogged) for trial in results.load(folder)]
    return [json.loads(trial['answer']) for trial, scored in trials if scored], [trial['id'] for trial, scored in trials if not scored]


def holds(found):
    """For each band, the count on a scale of 20 worlds, and if it is inside the band."""
    counts = {(home, key): 20 * found[home][key] / found[home].total() for home, key in BANDS}
    return {key: (counts[key], low <= counts[key] <= high) for key, (low, high) in BANDS.items()}


def drift(old, new):
    """The B share of the probe replies for each count of partner plays B (0 to 3), on the word pairs of both probes."""
    pairs = {record['task_id'] for record in old} & {record['task_id'] for record in new}
    for label, records in (('G7', old), ('now', new)):
        plays = {}
        for record in records:
            for state, text in record['plays'].items() if record['task_id'] in pairs else ():
                plays[state[1::2].count('B')] = plays.get(state[1::2].count('B'), '') + text
        yield f'{label}: ' + ', '.join(f'{seen} B {text.count("B") / len(text):.3f}' for seen, text in sorted(plays.items()))


def show_result(folder, fresh):
    if results.manifest(folder)['experiment'] != tomllib.loads((HERE / 'g9.toml').read_text()):
        raise SystemExit('the folder is not a run of g9.toml')
    state, text, unlogged = check(folder)
    records, lost = answers(folder, unlogged)
    print(text)
    found = count(records)
    print(f'{len(records)} scored trials. Not scored: {lost or 0}')
    if state != 'holds' or len(found) < len(BANDS) // 2 or min(outcomes.total() for outcomes in found.values()) < WHOLE:
        print('NO VERDICT: a stop rule fails, or a home preference has too few scored trials')
        return
    result = verdicts(records)
    for (home, key), (_, inside) in holds(found).items():
        print(f"home {home:>3}, {key:<3}: {found[home][key]:>2} of {found[home].total()}, band {BANDS[home, key][0]} to {BANDS[home, key][1]} of 20"
              + ('' if inside else '  OUTSIDE'))
    print(f"H1, who wins at a home preference above 0: {result['H1']} ({result['wins']} to {result['losses']} decided trials, p {result['p1']:.4f})")
    print(f"H2, closed tribes keep two words: {'yes' if result['H2'] else 'not shown'} (p {result['p2']:.4g})")
    half = result['threshold']
    print(f"half of the worlds keep two words at a home preference of {'none' if half is None else f'{half:.1f}'} (band {THRESHOLD[0]} to {THRESHOLD[1]})")
    print(f"H3, the simulation holds: {'yes' if all(inside for _, inside in holds(found).values()) else 'NO'}")
    old = json.loads((HERE / 'probes.json').read_text())
    for probe in fresh:
        model = results.manifest(probe)['experiment']['model']
        print(f'{model}, the B share of the probe replies by the partner plays B in memory:', *drift(old[model], answers(probe)[0]), sep='\n  ')


def show_known(sims=400, seed=0):
    """The flips of the G7 runs at N = 20 on the word pairs of this study, and the flips that the same chances give."""
    g, rng = policies(), random.Random(seed)
    for label, runs in (('', ('main', 'repeat')), ('b', ('model2',))):
        flips = {}
        for record in g7_records():
            if record['run'] in runs and record['feedback'] is True and record['task_id'] in WORDS:
                flips.setdefault(record['c'], []).append(tribes.naming.flipped(record))
        print(f"G7 {' and '.join(runs)}, flips at each count of committed players:", ', '.join(
            f'{c}: {sum(found)} of {len(found)} (simulated {len(found) * simulate.curve(g[label], 20, 3, 30, [c], sims, rng)[c]:.1f})' for c, found in sorted(flips.items())))


def show_prediction(studies, seed=0):
    trials, rng = cells(), random.Random(seed)
    found = predict(trials, studies, rng)
    trials_of = Counter(trial[4] for trial in trials)
    print(f'{studies} simulated studies of {len(trials)} trials')
    for home in trials_of:
        games = [(one < k) == (other < k) for task, n, _, k, at, rounds in trials if at == home for round in range(rounds) for one, other in tribes.pairs(task['seed'], round, n, k, at)]
        print(f'home {home:>3}: {sum(games) / len(games):.1%} of the games are inside a tribe')
    for (home, key), (mean, low, high) in bands(found).items():
        print(f"home {home:>3}, {key:<3}: {mean:5.1f} of {trials_of[home]}, band {low} to {high}")
    wins, decided = sum(study['wins'] for study in found), sum(study['wins'] + study['losses'] for study in found)
    print(f'the word of gemma wins {wins / decided:.3f} of the decided trials with a home preference above 0')
    print('H1 finds', {key: round(value / studies, 3) for key, value in Counter(study['H1'] for study in found).most_common()})
    print('all bands of README.md hold in', sum(all(inside for _, inside in holds(study['found']).values()) for study in found) / studies)
    print('H2 holds', round(sum(study['H2'] for study in found) / studies, 3))
    halves = [study['threshold'] for study in found if study['threshold'] is not None]
    print(f'threshold: {sum(halves) / len(halves):.1f}, 90% of the studies {band(halves, 0.05)[0]:.1f} to {band(halves, 0.05)[1]:.1f}, none in {studies - len(halves)}')
    for label, name in (('', 'qwen'), ('b', 'gemma')):
        null = predict(trials, studies // 4, rng, same=label)
        print(f'{name} in both tribes: H1 finds a winner in {sum(study["H1"] != "no winner shown" for study in null) / len(null):.3f} of the studies')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('predict').add_argument('--studies', type=int, default=1000)
    commands.add_parser('check').add_argument('folder', type=Path)
    commands.add_parser('again').add_argument('folder', type=Path)
    last = commands.add_parser('result')
    last.add_argument('folder', type=Path)
    last.add_argument('fresh', type=Path, nargs='*')
    args = parser.parse_args()
    if args.command == 'predict':
        show_known()
        show_prediction(args.studies)
    elif args.command == 'check':
        state, line, _ = check(args.folder)
        print(line)
        sys.exit({'holds': 0, 'fails': 3, 'empty': 4}[state])
    elif args.command == 'again':
        print(again(args.folder))
    else:
        show_result(args.folder, args.fresh)
