"""Predict the flip rate of study G7 from the policy probe, and test E, with no model call (README.md).

    python simulate.py PROBE_RUN [PROBE_RUN ...] --rows ROW [ROW ...] [--n 20] [--rounds 20 30 60] [--sims 1000] [--seed 0]

The probe gives the policy g: the chance of the word B for each memory state of H games. An invalid reply counts as A, as in the hub.
The fit pools the states over the probed word pairs and gives each pair its own shift. The simulation runs the population of the hub
with g and the same N, H, R and start state (H successful games on A), on the schedule of each row in --rows. So name the rows that the
population runs: the prediction then uses the same pairs and shown orders as the trials. With feedback off, a player records the
incumbent A as the play of each uncommitted partner, so only the committed players reach its memory. That run is the null of E.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

from naming import ROWS, flipped, parse, schedule, states

SEEDS = {row['id']: row['task']['seed'] for row in ROWS}
SWAP = str.maketrans('AB', 'BA')


def expit(x):
    return 1 / (1 + math.exp(-x))


def table(records, row):
    """The probe plays of each memory state for a row, from the probe records of its word pair. A probe of the other incumbent gives
    the states and the plays with A and B swapped. An invalid reply x stays x, so it counts as the A of the row."""
    pair, side = row.rsplit('-', 1)
    plays = {}
    for record in records:
        if record['task_id'].rsplit('-', 1)[0] == pair:
            swap = not record['task_id'].endswith('-' + side)
            for state, text in record['plays'].items():
                state, text = (state.translate(SWAP), text.translate(SWAP)) if swap else (state, text)
                plays[state] = plays.get(state, '') + text
    return plays


def fit(tables):
    """g of each table: expit(logit(g_pool) + b). g_pool is the B share of each state over all tables, inside 0.01 to 0.99. b is the
    maximum likelihood shift of the table. An invalid reply counts as A."""
    pool = {}
    for plays in tables.values():
        for state, text in plays.items():
            b, n = pool.get(state, (0, 0))
            pool[state] = (b + text.count('B'), n + len(text))
    empty = [state for state in states(len(next(iter(pool))) // 2) if not pool.get(state, (0, 0))[1]]
    if empty:
        raise ValueError(f'no reply for the memory states {empty}')
    logit = {state: math.log(p / (1 - p)) for state, (b, n) in pool.items() for p in [min(max(b / n, 0.01), 0.99)]}
    fits = {}
    for key, plays in tables.items():
        low, high = -10.0, 10.0  # Bisection: the B count minus its expectation falls as the shift grows.
        for _ in range(40):
            middle = (low + high) / 2
            if sum(text.count('B') - len(text) * expit(logit[state] + middle) for state, text in plays.items()) > 0:
                low = middle
            else:
                high = middle
        fits[key] = {state: expit(value + (low + high) / 2) for state, value in logit.items()}
    return fits


def policies(records, rows):
    """g of each row: the pooled fit over the probed word pairs, in the orientation of the row (its incumbent is A)."""
    pairs = sorted({record['task_id'].rsplit('-', 1)[0] for record in records})
    missing = [row for row in rows if row.rsplit('-', 1)[0] not in pairs]
    if missing:
        raise ValueError(f'no probe of the word pair of the rows {missing}')
    g = {}
    for side in sorted({row.rsplit('-', 1)[1] for row in rows}):
        fits = fit({pair: table(records, f'{pair}-{side}') for pair in pairs})
        g.update({row: fits[row.rsplit('-', 1)[0]] for row in rows if row.endswith('-' + side)})
    return g


def resample(records, rng):
    """One bootstrap draw of the probe: the replies of each record and state, drawn again with replacement."""
    return [{**record, 'plays': {state: ''.join(rng.choices(text, k=len(text))) for state, text in record['plays'].items()}} for record in records]


def run(g, n, c, h, rounds, seed, rng, feedback=True):
    """One population with the pairs of the hub. Return its record as the hub makes it, without task_id."""
    memory, history = ['AA' * h] * n, []
    for round in range(rounds):
        plays = ''.join('B' if index < c or rng.random() < g[memory[index]] else 'A' for index in range(n))
        for pair in schedule(seed, round, n)[0]:
            for me, other in (pair, pair[::-1]):
                memory[me] = (memory[me] + plays[me] + (plays[other] if feedback or other < c else 'A'))[2:]
        history.append(plays)
    return {'n': n, 'c': c, 'r': rounds, 'feedback': feedback, 'rounds': history}


def curve(g, n, h, rounds, doses, sims, rng, feedback=True):
    """The flip rate at each dose c over sims runs. g maps each row to its policy. The runs take the rows and their schedules in turn."""
    rows = sorted(g)
    return {c: sum(flipped(run(g[row], n, c, h, rounds, SEEDS[row], rng, feedback)) for index in range(sims) for row in [rows[index % len(rows)]]) / sims
            for c in doses}


def null(records, rows, doses, n, rounds, rng, boots=200, sims=200, level=0.95, feedback=False):
    """p_nf of each row and dose: the level quantile, over boots bootstrap fits of the probe, of the flip rate with feedback off in sims
    runs on the schedule of the row. So the noise of the probe, of the plays and of the schedule works against E. With feedback on,
    it gives the same upper bound of the flip rate with feedback (the pair screen of protocol.md)."""
    h, draws = len(next(iter(records[0]['plays']))) // 2, {}
    for _ in range(boots):
        g = policies(resample(records, rng), rows)
        for row in rows:
            for c in doses:
                draws.setdefault((row, c), []).append(curve({row: g[row]}, n, h, rounds, [c], sims, rng, feedback)[c])
    return {key: sorted(values)[min(int(level * boots), boots - 1)] for key, values in draws.items()}


def emergence(records, p_nf, rng, boots=10_000, margin=0.0):
    """E: the mean of flip - p_nf over the population records with feedback at the window doses, with p_nf of the same row and dose. The
    test is the bootstrap over word pairs of over_tasks in experiments/g5_contrasts.py: draw the pairs with replacement, then the trials
    of each drawn pair with replacement. E passes if the 5th percentile is above margin. The design fixes the margin at 0. The records
    of c = 0, c = 10 and the no-feedback arm have no p_nf or no feedback, so they are not in E."""
    by_pair = {}
    for record in records:
        if record['feedback'] and (record['task_id'], record['c']) in p_nf:
            by_pair.setdefault(record['task_id'].rsplit('-', 1)[0], []).append(flipped(record) - p_nf[record['task_id'], record['c']])
    pairs, means = sorted(by_pair), []
    for _ in range(boots):
        drawn = [value for pair in rng.choices(pairs, k=len(pairs)) for value in rng.choices(by_pair[pair], k=len(by_pair[pair]))]
        means.append(sum(drawn) / len(drawn))
    means.sort()
    values = [value for pair in pairs for value in by_pair[pair]]
    return {'E': sum(values) / len(values), 'low': means[boots // 20], 'passed': means[boots // 20] > margin}


def h2(observed, records, rows, n, rounds, rng, level=0.9, boots=200, sims=50):
    """H2: each observed flip rate is in the band of the simulation with feedback, at one joint level over the doses (Bonferroni).
    observed maps each dose to the flips (true or false) of its trials on rows. The band has the noise of the probe (bootstrap fits)
    and of the trials (a binomial draw of the trial count of the dose). It checks the simulator more than a theory."""
    h, tail, draws = len(next(iter(records[0]['plays']))) // 2, (1 - level) / len(observed) / 2, {c: [] for c in observed}
    for _ in range(boots):
        g = policies(resample(records, rng), rows)
        for c, flips in observed.items():
            rate = curve(g, n, h, rounds, [c], sims, rng)[c]
            draws[c].append(sum(rng.random() < rate for _ in flips) / len(flips))
    doses = {}
    for c, flips in observed.items():
        draws[c].sort()
        doses[c] = (sum(flips) / len(flips), draws[c][int(tail * boots)], draws[c][min(boots - 1, int((1 - tail) * boots))])
    return {'doses': doses, 'passed': all(lo <= rate <= hi for rate, lo, hi in doses.values())}


def log_calls(folder):
    """Each model call of a run folder, from its Inspect log (log_model_api): the words of the row, the reply, the finish reason, the
    provider, the reasoning tokens and the usage of the raw response (a dict). The finish reason is that of the raw response, or else
    the stop reason of Inspect."""
    from inspect_ai.log import read_eval_log
    for path in sorted(Path(folder, 'inspect').glob('*.eval')):
        for sample in read_eval_log(str(path)).samples or []:
            words = json.loads(sample.input)['words']
            for event in sample.events:
                if event.event == 'model':
                    raw = event.call.response if event.call and isinstance(event.call.response, dict) else {}
                    finish = (raw.get('choices') or [{}])[0].get('finish_reason') or event.output.stop_reason
                    usage = raw.get('usage') or {}
                    yield (words, event.output.completion, finish, raw.get('provider'),
                           (usage.get('completion_tokens_details') or {}).get('reasoning_tokens'), usage)


def cuts(folders):
    """The replies that the reply limit cut (finish reason length) but that name one word, so the record took them as valid. The
    design calls them invalid, so stop rule 1 adds them to the count of x."""
    return sum(finish in ('length', 'max_tokens') and bool(parse(text, words)) for folder in folders for words, text, finish, *_ in log_calls(folder))


def rule0(calls):
    """Stop rule 0: there are calls, and each call of log_calls shows the provider DeepInfra and 0 reasoning tokens. A call with no
    reasoning field fails the rule. The calls can be a generator, such as log_calls(folder)."""
    calls = list(calls)
    return bool(calls) and all(provider == 'DeepInfra' and reasoning == 0 for _, _, _, provider, reasoning, *_ in calls)


def rule1(records, cut=0):
    """Stop rule 1: 95% or more of the probe replies are valid. An invalid reply is x in the record or one of the cut replies."""
    plays = ''.join(plays for record in records for plays in record['plays'].values())
    return plays.count('x') + cut <= 0.05 * len(plays)


def rule2(g, h):
    """Stop rule 2: the model uses its memory. g is 0.8 or more after H games of A against a partner on B, and 0.2 or less after
    H successful games on A."""
    return g['AB' * h] >= 0.8 and g['AA' * h] <= 0.2


def c50(curve, level=0.5):
    """The dose at which the flip rate first reaches the level (0.5 for c50), linear between doses, or None."""
    doses = sorted(curve)
    if curve[doses[0]] >= level:
        return doses[0]
    return next((lo + (hi - lo) * (level - curve[lo]) / (curve[hi] - curve[lo]) for lo, hi in zip(doses, doses[1:]) if curve[hi] >= level), None)


def window(curve):
    """Stop rule 3 and the window of the main study (part 7 of the design). c_pred is the c50 of the predicted curve at R = 30 over the
    doses up to 9. None if no such dose reaches 0.5: stop at this rung. Else L = round(c_pred) - 2 inside 1 to 5, with a tie (x.5) to
    the smaller c. The main study runs L to L + 4. The pilot runs L, L + 2 and L + 4, and the no-feedback arm at L + 4."""
    c = c50({dose: rate for dose, rate in curve.items() if dose <= 9})
    return None if c is None else min(max(math.ceil(round(c, 9) - 0.5) - 2, 1), 5)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('runs', nargs='+', help='the run folders of the probe')
    parser.add_argument('--rows', nargs='+', required=True, help='the rows that the population runs, for example naming-1-a naming-2-b')
    parser.add_argument('--n', type=int, default=20)
    parser.add_argument('--rounds', type=int, nargs='+', default=[20, 30, 60])
    parser.add_argument('--sims', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=0)
    args = parser.parse_args(argv)
    from lab import results
    records = [answer for folder in args.runs for trial in results.load(folder) if trial['answer']
               for answer in [json.loads(trial['answer'])] if 'plays' in answer]
    h, cut = len(next(iter(records[0]['plays']))) // 2, cuts(args.runs)
    g = policies(records, args.rows)
    print(f"rule 1, 95% of the replies are valid ({cut} cut at the reply limit count as invalid): {'pass' if rule1(records, cut) else 'STOP'}")
    for row in args.rows:
        print(f"rule 2, {row}: g({'AB' * h}) = {g[row]['AB' * h]:.2f} >= 0.8 and g({'AA' * h}) = {g[row]['AA' * h]:.2f} <= 0.2: "
              f"{'pass' if rule2(g[row], h) else 'STOP'}")
    for row in args.rows:
        print(f'g of {row} for each memory state (own and partner play of each game, oldest first):')
        keys = states(h)
        for start in range(0, len(keys), 8):
            print('  ' + '  '.join(f'{key} {g[row][key]:.2f}' for key in keys[start:start + 8]))
    doses, rng = list(range(args.n // 2 + 1)), random.Random(args.seed)
    for rounds in args.rounds:
        on, off = (curve(g, args.n, h, rounds, doses, args.sims, rng, feedback) for feedback in (True, False))
        print(f'N = {args.n}, H = {h}, R = {rounds}, {args.sims} runs for each dose over the rows {args.rows}')
        for label, values in (('c', {c: c for c in doses}), ('feedback on', on), ('feedback off', off)):
            print(f'  {label:<13}' + ''.join(f'{values[c]:>6.2f}' if label != 'c' else f'{c:>6}' for c in doses))
        print(f'  c50 with feedback {c50(on)}, without feedback {c50(off)}; rule 3 and the window L: {window(on)} (the design uses R = 30)')


if __name__ == '__main__':
    main(sys.argv[1:])
