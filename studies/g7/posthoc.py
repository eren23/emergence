"""Post-hoc checks of the fit of the G7 simulation on the main probe, with no model call (docs/study-report-g7.md, "Post-hoc notes").

    PYTHONPATH=. python studies/g7/posthoc.py PROBE_RUN [--fits 100] [--sims 100]

PROBE_RUN is the run folder of g7-probe-main-mid. The protocol did not fix these checks. They come from the audit of 2026-11-30, after
the result. The fit, the tests and the analysis of simulate.py and analysis.py stay as they ran, and each published
number stays. The script fits the probe in five ways:
- built: the fit of the study. The pooled B share of each memory state uses all probed pairs, inside 0.01 to 0.99.
- passing pairs: the pool uses only the 8 pairs that passed the published screen.
- joint: the state logits and the pair shifts by joint maximum likelihood, so the level of a biased pair does not go into the states.
- clip 0.001: the pooled share inside 0.001 to 0.999.
- Jeffreys: the pooled share (b + 0.5) / (n + 1), with no clip.
For each fit it prints the predicted flip rate of the population rows at c = 0 to 10 (1,000 runs for each dose, seed 0) within 30
rounds with and without feedback and within 20 rounds, the c50 values, the window L, and the B plays in a run at c = 0. Then it runs
the pair screen of analysis.py for built, clip 0.001 and Jeffreys, with --fits bootstrap fits and --sims runs (the study: 200 x 200).
"""
import argparse
import math
import random
import sys
import tomllib
from pathlib import Path

import analysis
import simulate
from simulate import expit, table

PASSED = ('naming-3', 'naming-4', 'naming-5', 'naming-7', 'naming-8', 'naming-10', 'naming-11', 'naming-20')  # The published screen.
N, H, R = 20, 3, 30


def logit(p):
    return math.log(p / (1 - p))


def clip(low, high):
    return lambda b, n: min(max(b / n, low), high)


def jeffreys(b, n):
    return (b + 0.5) / (n + 1)


def shift(logits, plays):
    """The maximum likelihood shift of one table, by the bisection of simulate.fit."""
    low, high = -10.0, 10.0
    for _ in range(40):
        middle = (low + high) / 2
        if sum(text.count('B') - len(text) * expit(logits[state] + middle) for state, text in plays.items()) > 0:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def pooled(tables, estimate):
    """The logit of the pooled B share of each state over the tables, as simulate.fit makes it, with another estimate of the share."""
    pool = {}
    for plays in tables.values():
        for state, text in plays.items():
            b, n = pool.get(state, (0, 0))
            pool[state] = (b + text.count('B'), n + len(text))
    return {state: logit(estimate(b, n)) for state, (b, n) in pool.items()}


def joint_logits(tables, rounds=15):
    """The state logits by joint maximum likelihood with the shifts of the tables. In each round, each shift is fit to the logits,
    then each logit to the shifts (inside the logits of 0.01 and 0.99). Then the logits move by the mean shift."""
    logits, low_edge, high_edge = pooled(tables, clip(0.01, 0.99)), logit(0.01), logit(0.99)
    for _ in range(rounds):
        shifts, new = {key: shift(logits, plays) for key, plays in tables.items()}, {}
        for state in logits:
            low, high = low_edge, high_edge
            for _ in range(40):
                middle = (low + high) / 2
                if sum(plays[state].count('B') - len(plays[state]) * expit(middle + shifts[key]) for key, plays in tables.items() if state in plays) > 0:
                    low = middle
                else:
                    high = middle
            new[state] = (low + high) / 2
        mean = sum(shift(new, plays) for plays in tables.values()) / len(tables)
        logits = {state: value + mean for state, value in new.items()}
    return logits


def policies(records, rows, pool=None, estimate=clip(0.01, 0.99), joint=False):
    """g of each row as simulate.policies gives it, with the pool of the pairs in pool (default all probed pairs), another estimate
    of the pooled share, or the joint fit. With the defaults it is the fit of the study."""
    pairs = [name for name in sorted({record['task_id'].rsplit('-', 1)[0] for record in records}) if pool is None or name in pool]
    g = {}
    for side in sorted({row.rsplit('-', 1)[1] for row in rows}):
        tables = {name: table(records, f'{name}-{side}') for name in pairs}
        logits = joint_logits(tables) if joint else pooled(tables, estimate)
        for row in rows:
            if row.endswith('-' + side):
                move = shift(logits, table(records, row))
                g[row] = {state: expit(value + move) for state, value in logits.items()}
    return g


FITS = {'built': {}, 'passing pairs': {'pool': PASSED}, 'joint': {'joint': True}, 'clip 0.001': {'estimate': clip(0.001, 0.999)},
        'Jeffreys': {'estimate': jeffreys}}


def curves(probes, rows, options):
    """The curves of one fit for the rows, in the order of the audit (seed 0): within 30 rounds with and without feedback, within 20
    rounds, then the mean B plays of 600 runs at c = 0 over the rows in turn."""
    g, rng, doses = policies(probes, rows, **options), random.Random(0), range(11)
    on, off, short = (simulate.curve(g, N, H, rounds, doses, 1000, rng, feedback) for rounds, feedback in ((R, True), (R, False), (20, True)))
    runs = [simulate.run(g[rows[index % len(rows)]], N, 0, H, R, simulate.SEEDS[rows[index % len(rows)]], rng) for index in range(600)]
    return on, off, short, sum(''.join(run['rounds']).count('B') for run in runs) / len(runs)


def screen(probes, options, fits, sims):
    """The pairs that pass the screen of analysis.py with this fit: both rows pass stop rule 2, and the 95th percentile of the flip
    rate at c = 0 over fits bootstrap fits (sims runs each, seed 0) is analysis.BOUND or less."""
    pairs = sorted({analysis.pair(record) for record in probes}, key=lambda name: int(name.rsplit('-', 1)[1]))
    rows, rng, draws = [f'{name}-{side}' for name in pairs for side in 'ab'], random.Random(0), {}
    for _ in range(fits):
        g = policies(simulate.resample(probes, rng), rows, **options)
        for row in rows:
            draws.setdefault(row, []).append(simulate.curve({row: g[row]}, N, H, R, [0], sims, rng)[0])
    g = policies(probes, rows, **options)
    return pairs, [name for name in pairs if all(simulate.rule2(g[row], H) and sorted(draws[row])[min(int(0.95 * fits), fits - 1)] <= analysis.BOUND
                                                 for row in (f'{name}-a', f'{name}-b'))]


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('probe', help='the run folder of g7-probe-main-mid')
    parser.add_argument('--fits', type=int, default=100, help='bootstrap fits of the probe for the screen')
    parser.add_argument('--sims', type=int, default=100, help='runs for each fit and row for the screen')
    args = parser.parse_args(argv)
    probes = analysis.probe_records(args.probe)
    rows = tomllib.loads(Path(__file__).with_name('g7-main-mid.toml').read_text())['tasks']
    print(f'Post-hoc fits of the main probe for the {len(rows)} population rows, N = {N}, H = {H}, 1,000 runs for each dose, seed 0')
    for name, options in FITS.items():
        on, off, short, plays = curves(probes, rows, options)
        print(f'{name}: c50 within {R} rounds {simulate.c50(on):.2f}, within 20 rounds {simulate.c50(short):.2f}, L {simulate.window(on)}, '
              f'B plays in a run at c = 0 {plays:.2f}')
        for label, curve in ((f'feedback on, R = {R}', on), (f'feedback off, R = {R}', off), ('feedback on, R = 20', short)):
            print(f'  {label:<20}' + ''.join(f'{curve[c]:>6.2f}' for c in curve))
    print(f'The pair screen, {args.fits} fits x {args.sims} runs for each row (the study: 200 x 200)')
    for name in ('built', 'clip 0.001', 'Jeffreys'):
        pairs, passed = screen(probes, FITS[name], args.fits, args.sims)
        print(f'{name}: {len(passed)} of {len(pairs)} pairs pass ({", ".join(passed)}), {len(pairs) - len(passed)} fail')


if __name__ == '__main__':
    main(sys.argv[1:])
