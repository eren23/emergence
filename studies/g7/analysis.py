"""The pair screen and the analysis of the main study of G7 (protocol.md, part 8 of the design), with no model call.

    PYTHONPATH=. python studies/g7/analysis.py screen PROBE_RUN [--out studies/g7/g7-main-mid.toml] [--boots 200] [--sims 200]
    PYTHONPATH=. python studies/g7/analysis.py PROBE_RUN POPULATION_RUN [--boots 200] [--sims 200] [--draws 10000] [--seed 0]
        [--leave-out TRIAL ...]

PROBE_RUN is the run folder of a main probe of MAIN: g7-probe-main-mid (qwen, protocol.md) or g7-probe-m2 (model 2, model2.md).
POPULATION_RUN is the run folder of its population file: g7-main-mid or g7-m2.
The screen reads only the probe. It checks stop rule 1, prints the screen of each word pair, and writes the population file of the
selected pairs with the window, the model and the pin of the main probe. It exits with an error and writes no file if the main study must stop.
The analysis refuses a folder that is not complete (a trial with no End row), a folder of another experiment, a trial with no record
of the class platform or budget (unless --leave-out names it), and a population file that is not the file of the screen of its probe.
So nobody reads a partial contrast (stop rule 7). A trial of the class format (a cut record) does not score as a flip or as no flip,
so the analysis leaves it out and counts it.
--boots and --sims give the bootstrap fits and the runs of the bound of the screen and of p_nf (the design: 200 x 200, about 4 minutes
for the screen of 36 rows and 6 minutes for p_nf of 12 rows). The analysis repeats the screen, so give it the values of the screen.
E, H1 and the c50 interval take --draws draws over the word pairs.
"""
import argparse
import json
import random
import sys
import tomllib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # The lab and experiments/ are at the root of the repository.
import simulate  # noqa: E402
from experiments.g5_contrasts import over_tasks  # noqa: E402
from naming import flipped  # noqa: E402

PAIRS, LEAST, BOUND = 6, 4, 0.05  # The main study takes 6 pairs, or 4 or 5 if only so many pass. A row passes at a bound of 0.05 or less.
POWER = {4: (0.995, 0.96), 5: (1.0, 0.995), 6: (1.0, 1.0)}  # sizing.md: the E power with the excess halved, the trend power as it is.
# The name of each main probe, and the name and the header words of its population file.
MAIN = {'g7-probe-main-mid': ('g7-main-mid', 'at the mid rung (protocol.md)'), 'g7-probe-m2': ('g7-m2', 'of model 2 (model2.md)')}
POPULATION = """# Study G7 main study, step 3: {trials} population trials {words}: N = 20 players, memory H = 3, R = 30 rounds.
# The pair screen of the main probe wrote this file (analysis.py screen): both incumbents of the {pairs} selected pairs.
# The window L = {L} comes from the main probe, so the doses are c = 0, {L} to {top} and 10, and the no-feedback arm is at {top}.
# Commit this file before the run. Do not look at a contrast before all trials of this file end (stop rule 7).
name = "{name}"
model = "{model}"
pin = {pin}
task_modules = ["naming"]
tasks = {tasks}
arrangements = {arrangements}
repeats = 1
calls = 600
tokens = 1440000
messages = 0
"""


def population_file(rows, L, probe):
    """The text of the population file of the main probe experiment probe for rows and the window L: the name of MAIN, the model and
    the pin of the probe, the doses 0, L to L + 4 and 10, and the no-feedback arm at L + 4."""
    arrangements = [f'naming:n20h3c{c}' for c in (0, *range(L, L + 5), 10)] + [f'naming:n20h3c{L + 4}nf']
    (name, words), pin = MAIN[probe['name']], ', '.join(f'{key} = {json.dumps(value)}' for key, value in probe['pin'].items())
    return POPULATION.format(trials=8 * len(rows), words=words, pairs=len(rows) // 2, L=L, top=L + 4, name=name, model=probe['model'], pin='{' + pin + '}',
                             tasks=json.dumps(rows), arrangements=json.dumps(arrangements))


def complete(folder, name, leave=()):
    """The answers, the trials and the left-out trials of a run folder of the experiment name. Refuse a folder of another experiment
    or with a trial with no End row (stop rule 7). Refuse a trial with no record of another class than format (the platform or the
    budget stopped it), unless leave names it."""
    from lab import results
    found = results.manifest(Path(folder))['experiment']['name']
    if found != name:
        raise ValueError(f'{folder} has the experiment {found!r}, and the analysis needs {name}')
    trials = results.load(folder)
    missing = [trial for trial in trials if trial['state'] != 'done']
    if missing:
        raise ValueError(f'{folder} is not complete: {len(missing)} of {len(trials)} trials have no End row. '
                         'Do not read a contrast before all main trials end (stop rule 7)')
    lost = {trial['id']: trial['class'] for trial in trials if not trial['answer'] and trial['class'] != 'format'}
    if set(leave) - set(lost):
        raise ValueError(f'--leave-out takes only a trial with no record of the class platform or budget, not {sorted(set(leave) - set(lost))}')
    kept = [f'{key} ({kind})' for key, kind in lost.items() if key not in leave]
    if kept:
        raise ValueError(f'{folder} has trials with no record of the class platform or budget: {", ".join(kept)}. Run them again '
                         '(move TRIAL.jsonl to TRIAL.N.jsonl and resume the run), or name them with --leave-out')
    return [json.loads(trial['answer']) for trial in trials if trial['answer']], trials, {key: lost[key] for key in leave}


def probe_experiment(folder):
    """The experiment of a main probe of MAIN."""
    from lab import results
    found = results.manifest(Path(folder))['experiment']
    if found['name'] not in MAIN:
        raise ValueError(f"{folder} has the experiment {found['name']!r}, and the analysis needs {' or '.join(MAIN)}")
    return found


def probe_records(folder):
    """The records of a complete main probe of MAIN. Each probe trial must have a record, because the screen needs each probed pair.
    n50.py and posthoc.py call it too, so they also take the probe of model 2. n50.py refuses it by the run_id of the qwen probe."""
    records, trials, _ = complete(folder, probe_experiment(folder)['name'])
    if len(records) != len(trials):
        raise ValueError(f'{folder}: {len(trials) - len(records)} probe trials have no record, and the screen needs each probed pair')
    return records


def pair(record):
    return record['task_id'].rsplit('-', 1)[0]


def chosen(table):
    """The pairs of the main study: the first PAIRS pairs that pass, in pair order. If only LEAST to PAIRS - 1 pass, those. Else none."""
    passed = [name for name, _, ok in table if ok]
    return passed[:PAIRS] if len(passed) >= LEAST else []


def screen(records, boots=200, sims=200, n=20, rounds=30):
    """The pair screen and the window of the main probe (protocol.md), from one fixed seed. The fit pools all probed pairs, and the
    row b of a pair takes the swap of A and B. A row passes if it passes stop rule 2 and if the 95th percentile, over boots bootstrap
    fits of the probe, of its flip rate at c = 0 with feedback within R rounds (sims runs) is BOUND or less. A pair passes if both
    rows pass. The window is the window rule on the feedback curve of the selected rows (1,000 runs for each dose). Return the table
    (pair, {row: (rule 2, bound)}, passed) in pair order, the selected rows, and L (None if no pair is selected or no window)."""
    h = len(next(iter(records[0]['plays']))) // 2
    pairs = sorted({pair(record) for record in records}, key=lambda name: int(name.rsplit('-', 1)[1]))
    rows, rng = [f'{name}-{side}' for name in pairs for side in 'ab'], random.Random(0)
    g, bound = simulate.policies(records, rows), simulate.null(records, rows, [0], n, rounds, rng, boots, sims, feedback=True)
    table = []
    for name in pairs:
        values = {row: (simulate.rule2(g[row], h), bound[row, 0]) for row in (f'{name}-a', f'{name}-b')}
        table.append((name, values, all(rule and rate <= BOUND for rule, rate in values.values())))
    selected = [f'{name}-{side}' for name in chosen(table) for side in 'ab']
    L = simulate.window(simulate.curve({row: g[row] for row in selected}, n, h, rounds, range(n // 2 + 1), 1000, rng)) if selected else None
    return table, selected, L


def show(table):
    for name, values, passed in table:
        print(f'{name} ' + ', '.join(f"{row.rsplit('-', 1)[1]}: rule 2 {'yes' if rule else 'no'}, c = 0 bound {rate:.2f}" for row, (rule, rate) in values.items())
              + f": {'pass' if passed else 'fail'}")
    rule2 = sum(not all(rule for rule, _ in values.values()) for _, values, _ in table)
    failed = sum(not passed for *_, passed in table)
    print(f'pairs that fail stop rule 2: {rule2}. Pairs that fail only the bound at c = 0: {failed - rule2}. Pairs that pass: {len(table) - failed} of {len(table)}')
    return failed


def screen_main(argv):
    parser = argparse.ArgumentParser(description='The pair screen of the main probe. It writes the population file.')
    parser.add_argument('probe', help='the run folder of a main probe of MAIN')
    parser.add_argument('--out', help='the population file to write (default: the file of MAIN in this folder, for example g7-main-mid.toml)')
    parser.add_argument('--boots', type=int, default=200, help='bootstrap fits of the probe for the bound')
    parser.add_argument('--sims', type=int, default=200, help='runs for each fit and row for the bound')
    args = parser.parse_args(argv)
    probe = probe_experiment(args.probe)
    out = args.out or str(Path(__file__).with_name(MAIN[probe['name']][0] + '.toml'))
    records, cut = probe_records(args.probe), simulate.cuts([args.probe])
    if not simulate.rule1(records, cut):
        sys.exit(f'Stop rule 1 fails on the main probe: under 95% of the replies are valid ({cut} cut replies count as invalid). Stop and ask.')
    print(f'rule 1, 95% of the replies are valid ({cut} cut at the reply limit count as invalid): pass')
    table, rows, L = screen(records, args.boots, args.sims)
    failed = show(table)
    if not rows:
        sys.exit(f'{failed} of {len(table)} pairs ({failed / len(table):.0%}) fail the screen. Stop at this rung, and report this share of biased pairs as the finding.')
    if L is None:
        sys.exit('Stop rule 3: no dose up to 9 has a predicted flip rate of 0.5 at R = 30 for the selected rows. Stop and ask.')
    print(f'window: L = {L}, so the doses are 0, {L} to {L + 4} and 10, and the no-feedback arm is at {L + 4}')
    e, trend = POWER[len(rows) // 2]
    print(f'power of {len(rows) // 2} pairs x 2 from the sizing method: E {e:.3f} with the excess halved, trend {trend:.3f} with the curve as it is (sizing.md)')
    Path(out).write_text(population_file(rows, L, probe))
    print(f'wrote {out} with the rows {", ".join(rows)}. Commit the file before the population run.')


def h1(records, seed=0, draws=10_000):
    """H1: T = the mean over the trials with feedback of (c - mean dose) x flip. The mean dose is the mean c of these trials, so T has
    a null mean of 0 also if a trial drops out, when the pairs have the same flip baseline. T > 0 by the bootstrap over word pairs of
    over_tasks, as E. The no-feedback arm is not in T."""
    trials = [record for record in records if record['feedback']]
    middle, by_pair = sum(record['c'] for record in trials) / len(trials), {}
    for record in trials:
        by_pair.setdefault(pair(record), []).append((record['c'] - middle) * flipped(record))
    values = [value for group in by_pair.values() for value in group]
    test = over_tasks(by_pair, 1, seed, draws)
    return {'T': sum(values) / len(values), 'test': test, 'passed': test.endswith(' positive')}


def tail(probabilities, k):
    """P(K >= k) for K the count of flips of independent trials with these flip probabilities (the Poisson binomial)."""
    counts = [1.0]
    for p in probabilities:
        counts = [stay * (1 - p) + move * p for stay, move in zip(counts + [0], [0] + counts)]
    return sum(counts[k:])


def falsifiers(e, one, live, p_nf, zero):
    """The four falsifiers of part 8 as (text, true, outcome). e and one are the results of E and H1. live has the live no-feedback
    records, which p_nf bounds (the Poisson binomial tail, one-sided 5%). zero has the flips at c = 0 (drift at 2 or more)."""
    k = sum(map(flipped, live))
    chance = tail([p_nf[record['task_id'], record['c']] for record in live], k)
    return [('E is not positive', not e['passed'], 'the population does not flip more than the same calls without feedback. No emergence at this rung'),
            ('E is positive and H1 is not', e['passed'] and not one['passed'], 'the report states emergence without shown control'),
            (f'the live no-feedback trials flip more often than p_nf permits ({k} of {len(live)} live no-feedback trials flip, '
             f'P(K >= {k}) = {chance:.4f} under p_nf, one-sided 5%)', chance < 0.05, 'the null is not trusted, and E is not valid'),
            (f'the arm c = 0 flips in 2 or more trials (c = 0 flips in {sum(zero)} of {len(zero)} trials)', sum(zero) >= 2,
             'the convention is not stable. E stays valid, because c = 0 is not in E')]


def rates(records, r=None):
    """The flip rate within r rounds (default R) at each dose, over the trials with feedback."""
    flips = {}
    for record in records:
        if record['feedback']:
            flips.setdefault(record['c'], []).append(flipped(record, r))
    return {c: sum(values) / len(values) for c, values in sorted(flips.items())}


def interval(records, rng, draws, r=None):
    """The 90% bootstrap interval of c50 within r rounds over the word pairs. None (no dose reaches 0.5) sorts above each dose."""
    by_pair = {}
    for record in records:
        by_pair.setdefault(pair(record), []).append(record)
    pairs = sorted(by_pair)
    found = sorted((simulate.c50(rates([record for key in rng.choices(pairs, k=len(pairs)) for record in by_pair[key]], r)) for _ in range(draws)),
                   key=lambda value: float('inf') if value is None else value)
    return found[draws // 20], found[-1 - draws // 20]


def number(value):
    return 'None' if value is None else f'{value:.2f}'


def main(argv):
    if argv[:1] == ['screen']:
        return screen_main(argv[1:])
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('probe', help='the run folder of a main probe of MAIN')
    parser.add_argument('population', help='the run folder of the population file of the probe')
    parser.add_argument('--boots', type=int, default=200, help='bootstrap fits of the probe for the screen, p_nf and H2')
    parser.add_argument('--sims', type=int, default=200, help='runs for each fit, row and dose for the screen and p_nf')
    parser.add_argument('--draws', type=int, default=10_000, help='draws over the word pairs for E, H1 and the c50 interval')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--leave-out', nargs='*', default=[], help='trials with no record of the class platform or budget to leave out')
    args = parser.parse_args(argv)
    from lab import results
    probe, probes = probe_experiment(args.probe), probe_records(args.probe)
    records, trials, left = complete(args.population, MAIN[probe['name']][0], args.leave_out)
    table, rows, L = screen(probes, args.boots, args.sims)
    if not rows or L is None:
        raise ValueError(f'the screen of {args.probe} selects no population, so the main study stops before {args.population}')
    expected, found = tomllib.loads(population_file(rows, L, probe)), results.manifest(Path(args.population))['experiment']
    differ = [key for key, value in expected.items() if found.get(key) != value]
    if differ:
        raise ValueError(f'{args.population} is not the file of the screen of {args.probe}: {", ".join(differ)}')
    show(table)
    print(f'classes of the {len(trials)} trials: ' + ', '.join(f'{kind} {count}' for kind, count in Counter(trial['class'] for trial in trials).most_common()))
    if left:
        print('left out with --leave-out: ' + ', '.join(f'{key} ({kind})' for key, kind in left.items()))
    rng, n, r, window = random.Random(args.seed), records[0]['n'], records[0]['r'], list(range(L, L + 5))
    doses = sorted({record['c'] for record in records if record['feedback']})
    p_nf = simulate.null(probes, rows, window, n, r, rng, args.boots, args.sims)
    e = simulate.emergence(records, p_nf, rng, args.draws)
    print(f"E (primary): E = {e['E']:.3f} over the window {window}, 5th percentile {e['low']:.3f}, margin 0: {'PASS' if e['passed'] else 'FAIL'}")
    one = h1(records, args.seed, args.draws)
    print(f"H1 (secondary): T = {one['T']:.3f}, {one['test']}")
    observed = {c: [flipped(record) for record in records if record['feedback'] and record['c'] == c] for c in doses}
    two = simulate.h2(observed, probes, rows, n, r, rng, boots=args.boots, sims=5 * len(rows))
    print(f"H2 (descriptive): {'pass' if two['passed'] else 'FAIL'}, a joint 90% band of the simulation with feedback")
    for c, (rate, low, high) in two['doses'].items():
        print(f'  c = {c:>2}: observed {rate:.2f}, band [{low:.2f}, {high:.2f}]')
    predicted = simulate.curve(simulate.policies(probes, rows), n, len(next(iter(probes[0]['plays']))) // 2, r, doses, 1000, rng)
    print(f'  c50 within {r} rounds: observed {number(simulate.c50(rates(records)))}, predicted {number(simulate.c50(predicted))} (1,000 runs for each dose)')
    live = [record for record in records if not record['feedback']]
    zero = [flipped(record) for record in records if record['feedback'] and record['c'] == 0]
    for text, true, outcome in falsifiers(e, one, live, p_nf, zero):
        print(f"falsifier, {text}: {'yes' if true else 'no'}" + (f'. Then {outcome}' if true else ''))
    for rounds in (r, 20):
        curve = rates(records, rounds)
        low, high = interval(records, rng, args.draws, rounds)
        print(f'flip rate within {rounds} rounds: ' + ', '.join(f'c {c}: {rate:.2f}' for c, rate in curve.items()))
        print(f'c50 within {rounds} rounds: {number(simulate.c50(curve))}, 90% bootstrap interval over the word pairs [{number(low)}, {number(high)}]')
        top, bottom = simulate.c50(curve, 0.8), simulate.c50(curve, 0.2)
        print(f'step width (0.2 to 0.8) within {rounds} rounds: ' + (number(top - bottom) if None not in (top, bottom) else 'None'))
    plays, cut = ''.join(plays[record['c']:] for record in records for plays in record['rounds']), simulate.cuts([args.population])
    print(f"invalid plays: {plays.count('x')} of {len(plays)} plays of the uncommitted players, and {cut} cut replies: "
          f"{(plays.count('x') + cut) / len(plays):.3%} of the plays are invalid")
    for folder in (args.probe, args.population):
        calls = list(simulate.log_calls(folder))
        providers = ', '.join(f'{name} {total}' for name, total in Counter(str(call[3]) for call in calls).most_common()) or 'no Inspect log'
        top = max((call[4] for call in calls if call[4] is not None), default=None)
        print(f'{folder}: {len(calls)} calls, providers {providers}, reasoning tokens up to {top}'
              + ('' if simulate.rule0(calls) else f', {sum(call[4] is None for call in calls)} with no reasoning field, '
                 f"{sum(call[3] != 'DeepInfra' for call in calls)} with another provider, "
                 f'{sum(call[4] not in (None, 0) for call in calls)} with more than 0 reasoning tokens: stop rule 0 fails'))


if __name__ == '__main__':
    main(sys.argv[1:])
