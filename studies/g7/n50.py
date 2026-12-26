"""The analysis of the G7 runs at N = 50 (n50.md), N = 100 (n100.md) and N = 200 (n200.md), with no model call.

    PYTHONPATH=. python studies/g7/n50.py PROBE_RUN POPULATION_RUN ANCHOR_RUN [--n 100|200] [--boots 200] [--sims 200] [--draws 10000]
        [--seed 0] [--leave-out TRIAL ...]
    PYTHONPATH=. python studies/g7/n50.py bands [--n 100|200]

--n gives the size N of the run: 50 (the default, n50.md), 100 (n100.md) or 200 (n200.md). The run at N compares with the run at the
reference size: N = 20 for N = 50, N = 50 for N = 100 and N = 100 for N = 200. The share world of each size comes from N = 20
(SHARE_REF). At N = 100 and N = 200 the upper edge of the share band comes from the reference size.
At N = 200 rule 0 also checks the list price of each call (PRICE).
PROBE_RUN is the probe folder of the main study of 2026-11-28 (g7-probe-main-mid). POPULATION_RUN is the run folder of g7-nN-mid, and
ANCHOR_RUN is the run folder of g7-nN-anchor-mid of the same day.
The analysis refuses a folder that is not complete, a population or an anchor whose file is not the file of this folder, and another
probe (stop rule 7). It prints E, H1, the falsifiers, the flip rates, c50 at N against the reference size and its class, the secondary
contrasts, the anchor, H2, the invalid plays, stop rule 0 and, on the last line, the verdict of n50.md, n100.md or n200.md. p_nf and H2 use the
fit of the study (simulate.policies) on the probe. The predicted c50 also comes from the joint fit of posthoc.py, as a description.
`bands` prints the two c50 bands of N from the flip counts of the reference sizes, and the anchor band (about 1 minute).
"""
import argparse
import math
import random
import sys
import tomllib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # The lab and experiments/ are at the root of the repository.
import posthoc  # noqa: E402
import simulate  # noqa: E402
from analysis import complete, falsifiers, h1, interval, number, probe_records, rates  # noqa: E402
from naming import flipped  # noqa: E402
from repeat import rule0  # noqa: E402

PROBE_RUN = 'd1c684616bfa40d5a41a4d603562e912'  # The run_id of the main probe of 2026-11-28 (emergence-design/main/probe-main-mid).
H, R = 3, 30
N20 = {0: 0, 1: 0, 2: 2, 3: 8, 4: 22, 5: 23, 10: 24}  # The flips of 24 trials at N = 20: the first run and the repeat (study-report-g7.md).
N50 = {0: 0, 2: 0, 4: 0, 6: 0, 8: 6, 10: 8, 12: 11, 16: 12, 25: 12}  # The flips of 12 trials at N = 50 (2026-11-30, study-report-g7.md).
N100 = {0: 0, 8: 0, 12: 2, 16: 5, 20: 7, 24: 11, 32: 12}  # The flips of 12 trials at N = 100 (2026-12-01, study-report-g7.md).
FIRST = {3: 4, 4: 11}  # The flips of 12 trials at c = 3 and 4 at N = 20 in the first run. The repeat gave the same counts.
C50_20 = simulate.c50({c: k / 24 for c, k in N20.items()})  # 23 / 7 = 3.29
LIMIT = 2  # More trials with no record than this (left out with --leave-out, or of the class format) give no result.
ANCHOR_N50 = {3: (0, 9), 4: (8, 12)}  # The flips of 12 that the anchor at N = 20 can give at c = 3 and 4 (anchor_band(), n50.md, V4).
# The V4 band of N = 200 (n200.md) takes in the recent anchors: c = 4 in 6 to 12. use(n) sets ANCHOR, the band of V4 at N.
ANCHOR = ANCHOR_N50
SCOPE = '(this model, these 6 pairs, H = 3, R = 30)'
# The constants of each size N (use). REF is the reference size, and FLIPS has its flips of TRIALS trials at each dose. SHARE_REF is
# the reference of the share world only: N = 20 for each size, because its 24 trials fix the share best (n100.md, Decision 3). A band
# draws 12 trials at each dose of both sizes: the two runs at N = 20 used the same 12 schedules. GRID has the doses with feedback, and LIVE
# the dose of the live no-feedback arm. SHARE and COUNT are the bands of c50 within 30 rounds at N in agents (band()), rounded outward
# to 4 decimals. At N = 100 and N = 200 SHARE goes from the lower edge of the share band of SHARE_REF to the upper edge of the share band
# of REF (the wider step of REF, n100.md and n200.md, Decision 3). The edges 20.8 and 4 (N = 100) and 19.6 (N = 200) are c50 values of
# the grid, so they are 0.0001 outside (a float c50 of 4 can be 3.9999999999999987). No c50 of 6 to 12 trials for each dose falls between
# an edge of band() and its registered edge, so the rounding changes no class. S2 is the dose of S2, its flips of 12 at REF and the run
# of these flips. PRICE is the list price of the pin for rule 0 (USD for each million prompt and reply tokens), or None for no price check.
SIZES = {50: {'N': 50, 'REF': 20, 'FLIPS': N20, 'TRIALS': 24, 'GRID': (0, 2, 4, 6, 8, 10, 12, 16, 25), 'LIVE': (12,),
              'SHARE_REF': (20, N20, 24), 'SHARE': (6.5476, 9.7143), 'COUNT': (2.5357, 3.6191), 'S2': (4, FIRST[4], 'the first run'),
              'PRICE': None, 'ANCHOR': ANCHOR_N50},
         100: {'N': 100, 'REF': 50, 'FLIPS': N50, 'TRIALS': 12, 'GRID': (0, 8, 12, 16, 20, 24, 32), 'LIVE': (24,),
               'SHARE_REF': (20, N20, 24), 'SHARE': (13.0952, 20.8001), 'COUNT': (3.9999, 10.0477), 'S2': (12, N50[12], 'the run of 2026-11-30'),
               'PRICE': None, 'ANCHOR': ANCHOR_N50},
         200: {'N': 200, 'REF': 100, 'FLIPS': N100, 'TRIALS': 12, 'GRID': (0, 24, 32, 36, 40, 48, 64), 'LIVE': (48,),
               'SHARE_REF': (20, N20, 24), 'SHARE': (26.1904, 46.2858), 'COUNT': (8.6666, 19.6001), 'S2': (24, N100[24], 'the run of 2026-12-01'),
               'PRICE': (0.15, 1.875), 'ANCHOR': {3: (0, 9), 4: (6, 12)}}}
TEXTS = {'ABOVE': 'c50 at N = {N} is above the share band, or no dose reaches 0.5. A fixed share is excluded: at N = {N} a committed '
                  'group needs more than {F} times the count of N = {REF}',
         'SHARE': 'c50 at N = {N} is in the share band. The data fit the same share of N, and a fixed count is excluded: at N = {N} a '
                  'committed group needs about {F} times the count of N = {REF}',
         'COUNT': 'c50 at N = {N} is in the count band. The data fit the same count at N = {REF} and N = {N}, and a fixed share is excluded',
         'BETWEEN': 'c50 at N = {N} is between the two bands. A fixed share and a fixed count are both excluded: at N = {N} a committed '
                    'group needs more agents than at N = {REF}, but less than {F} times as many. The exponent line gives the size',
         'BELOW': 'c50 at N = {N} is under the count band. A fixed count is excluded: at N = {N} fewer committed agents tip the population',
         'DRIFT': 'c = 0 flips in half or more of its trials at N = {N}. The convention drifts, so c50 is not a critical mass'}


def use(n):
    """Set the constants of the run at N = n (SIZES) as module globals, which the functions read."""
    # ponytail: module globals that main() sets one time for each call. Three sizes share one code path. A class for each size if the
    # rules of a size differ.
    size = SIZES[n]
    globals().update(size, FILE=Path(__file__).with_name(f'g7-n{n}-mid.toml'), ANCHOR_FILE=Path(__file__).with_name(f'g7-n{n}-anchor-mid.toml'),
                     E_DOSES=size['GRID'][1:-1],  # E leaves out the anchors c = 0 and the top dose, as the main study left out c = 0 and 10.
                     C50_REF=simulate.c50({c: k / size['TRIALS'] for c, k in size['FLIPS'].items()}),
                     MEANING={kind: text.format(N=n, REF=size['REF'], F=f"{n / size['REF']:g}") for kind, text in TEXTS.items()})


use(50)


def world(kind, ref=None):
    """The flip rate at each dose of GRID if the critical mass is a share of N (the rate of SHARE_REF at the dose c ref / N) or a
    count (the rate of REF at the dose c). That rate is the Jeffreys rate (k + 0.5) / (trials + 1), linear between the doses of the
    reference and flat above its top dose. ref (size, flips, trials) gives another reference."""
    ref, flips, trials = ref or (SHARE_REF if kind == 'share' else (REF, FLIPS, TRIALS))
    p, doses = {c: (k + 0.5) / (trials + 1) for c, k in flips.items()}, sorted(flips)

    def at(x):
        x = min(x, doses[-1])
        lo, hi = max(c for c in doses if c <= x), min(c for c in doses if c >= x)
        return p[lo] if hi == lo else p[lo] + (p[hi] - p[lo]) * (x - lo) / (hi - lo)
    return {c: at(ref / N * c if kind == 'share' else c) for c in GRID}


def band(kind, draws=1_000_000, seed=0, ref=None):
    """The band of c50 at N in agents for the world share or count, built as the band of R4 of repeat.md. Each draw takes the flips
    of each dose of the reference size of the world from Binomial(12, p) at the Jeffreys rate of its trials, and of each dose at N from
    Binomial(12, p) of the world. Both N = 20 runs used the same 12 schedules and agree in 87 of 96 cells, so they count as 12 trials,
    not 24. The band is the observed value of the reference size plus the 2.5th and 97.5th percentile of the difference of the shares
    c50 / N (share world) or of the counts c50 (count world), in agents at N. A draw with no c50 counts as a difference above the band.
    ref (size, flips, trials) gives another reference."""
    ref, flips, trials = ref or (SHARE_REF if kind == 'share' else (REF, FLIPS, TRIALS))
    rng, scale, diffs = random.Random(seed), N / ref if kind == 'share' else 1, []
    p20, p50 = {c: (k + 0.5) / (trials + 1) for c, k in flips.items()}, world(kind, (ref, flips, trials))

    def draw(p, n):
        return simulate.c50({c: sum(rng.random() < q for _ in range(n)) / n for c, q in p.items()})
    for _ in range(draws):
        a, b = draw(p20, 12), draw(p50, 12)
        diffs.append(math.inf if a is None or b is None else b - a * scale)
    diffs.sort()
    centre = simulate.c50({c: k / trials for c, k in flips.items()}) * scale
    return centre + diffs[int(0.025 * draws)], centre + diffs[int(0.975 * draws) - 1]


def anchor_band(draws=1_000_000, seed=0):
    """The band of V4: the flips of 12 that the anchor at N = 20 can give at c = 3 and 4 if the model and the provider did not move.
    As the band of R4 of repeat.md: each draw takes two counts from Binomial(12, p) at the Jeffreys rate (k + 0.5) / 25 of the 24
    trials. The band is the count of the first run plus the 2.5th and 97.5th percentile of the difference, inside 0 to 12."""
    rng, bands = random.Random(seed), {}
    for c, k in FIRST.items():
        p = (N20[c] + 0.5) / 25
        diffs = sorted(sum(rng.random() < p for _ in range(12)) - sum(rng.random() < p for _ in range(12)) for _ in range(draws))
        bands[c] = (max(0, k + diffs[int(0.025 * draws)]), min(12, k + diffs[int(0.975 * draws) - 1]))
    return bands


def label(c):
    """The class of c50 within 30 rounds at N (None if no dose reaches 0.5): SHARE, COUNT, BETWEEN, ABOVE, BELOW or DRIFT."""
    if c is None or c > SHARE[1]:
        return 'ABOVE'
    if c >= SHARE[0]:
        return 'SHARE'
    if COUNT[0] <= c <= COUNT[1]:
        return 'COUNT'
    if c == 0:
        return 'DRIFT'
    return 'BETWEEN' if c > COUNT[1] else 'BELOW'


def decide(f):
    """The verdict of n50.md, n100.md or n200.md from lost (the trials left out and the trials of the class format), rule0, F3, E, F4, anchor
    (V4) and c50 (within 30 rounds at N, None if no dose reaches 0.5). A gate after rule 0 also names the class of c50, so a failed gate does
    not hide the primary answer."""
    kind, (left, formats) = label(f['c50']), f['lost']
    if left + formats > LIMIT:
        return f'NO RESULT: {left + formats} trials have no record ({left} left out, {formats} of the class format), more than the limit of {LIMIT}'
    if not f['rule0']:
        return 'NO VERDICT: stop rule 0 fails, so the pin did not hold'
    gate = ('NULL NOT TRUSTED: a live no-feedback trial flipped more often than p_nf permits, so E is not valid' if f['F3'] else
            f'NO EMERGENCE: at c = {E_DOSES[0]} to {E_DOSES[-1]} the population does not flip more than the same calls without the peer words'
            if not f['E'] else f'NOT STABLE: c = 0 flips in 2 or more trials at N = {N}, so c50 is not a critical mass' if f['F4'] else
            'ANCHOR OUTSIDE: the anchor at N = 20 of the same day is outside its band, so the model or the provider can differ from 2026-11-28'
            if not f['anchor'] else None)
    return f'{gate}. The class of c50 (a description here): {kind}' if gate else f'{kind}: {MEANING[kind]} {SCOPE}'


def lower(k, n, k20, n20):
    """The one-sided Fisher exact p that the rate k / n is under the rate k20 / n20: P(K <= k) for the hypergeometric of the table."""
    flips, total = k + k20, n + n20
    return sum(math.comb(flips, i) * math.comb(total - flips, n - i) for i in range(k + 1)) / math.comb(total, n)


def main(argv):
    if argv[:1] == ['bands']:
        sizes = argparse.ArgumentParser(prog='n50.py bands')
        sizes.add_argument('--n', type=int, default=50, choices=sorted(SIZES))
        use(sizes.parse_args(argv[1:]).n)
        other = [('share', f' with N = {REF} as the reference', (REF, FLIPS, TRIALS))] if SHARE_REF[0] != REF else []
        for kind, name, ref in [('share', '', None), *other, ('count', '', None)]:
            lo, hi = band(kind, ref=ref)
            print(f'{kind} band of c50 within 30 rounds at N = {N}{name}: [{lo:.4f}, {hi:.4f}] agents (n50.py keeps it rounded outward). The rates of the world: '
                  + ', '.join(f'c {c}: {rate:.3f}' for c, rate in world(kind, ref).items()))
        print('anchor band of the flips of 12 at N = 20: ' + ', '.join(f'c = {c}: {lo} to {hi} (the first run {FIRST[c]})' for c, (lo, hi) in anchor_band().items()))
        return 0
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('probe', help='the run folder of g7-probe-main-mid (2026-11-28)')
    parser.add_argument('population', help='the run folder of g7-nN-mid')
    parser.add_argument('anchor', help='the run folder of g7-nN-anchor-mid')
    parser.add_argument('--boots', type=int, default=200, help='bootstrap fits of the probe for p_nf and H2')
    parser.add_argument('--sims', type=int, default=200, help='runs for each fit, row and dose for p_nf')
    parser.add_argument('--draws', type=int, default=10_000, help='draws over the word pairs for E, H1 and the c50 interval')
    parser.add_argument('--seed', type=int, default=0)
    parser.add_argument('--leave-out', nargs='*', default=[], help='trials with no record of the class platform or budget to leave out')
    parser.add_argument('--n', type=int, default=50, choices=sorted(SIZES), help='the size of the run: 50 (n50.md), 100 (n100.md) or 200 (n200.md)')
    args = parser.parse_args(argv)
    use(args.n)
    from lab import results
    run_id = results.manifest(Path(args.probe)).get('run_id')
    if run_id != PROBE_RUN:
        raise ValueError(f'{args.probe} is not the probe of 2026-11-28: its run_id is {run_id}, not {PROBE_RUN}')
    probes = probe_records(args.probe)
    anchor_keys = [key for key in args.leave_out if '.naming:n20h' in key]  # With the h: '.naming:n20' is also in '.naming:n200h'.
    records, trials, left = complete(args.population, FILE.stem, [key for key in args.leave_out if key not in anchor_keys])
    anchors, anchor_trials, anchor_left = complete(args.anchor, ANCHOR_FILE.stem, anchor_keys)
    for folder, file in ((args.population, FILE), (args.anchor, ANCHOR_FILE)):
        expected, found = tomllib.loads(file.read_text()), results.manifest(Path(folder))['experiment']
        differ = [key for key, value in expected.items() if found.get(key) != value]
        if differ:
            raise ValueError(f'{folder} is not the file of n{N}.md: {", ".join(differ)}')
    rows, rng = tomllib.loads(FILE.read_text())['tasks'], random.Random(args.seed)
    for name, group in (('trials', trials), ('anchor trials', anchor_trials)):
        print(f'classes of the {len(group)} {name}: ' + ', '.join(f'{kind} {count}' for kind, count in Counter(trial['class'] for trial in group).most_common()))
    if left or anchor_left:
        print('left out with --leave-out: ' + ', '.join(f'{key} ({kind})' for key, kind in {**left, **anchor_left}.items()))
    lost = (len(left) + len(anchor_left), sum(trial['class'] == 'format' for trial in trials + anchor_trials))
    p_nf = simulate.null(probes, rows, list(E_DOSES), N, R, rng, args.boots, args.sims)
    e = simulate.emergence(records, p_nf, rng, args.draws)
    used = sum(record['feedback'] and (record['task_id'], record['c']) in p_nf for record in records)
    print(f"E (validity): E = {e['E']:.3f} over {used} trials at the doses {sorted({c for _, c in p_nf})}, 5th percentile {e['low']:.3f}, "
          f"margin 0: {'PASS' if e['passed'] else 'FAIL'}")
    one = h1(records, args.seed, args.draws)
    print(f"H1 (secondary): T = {one['T']:.3f}, {one['test']}")
    live = [record for record in records if not record['feedback']]
    zero = [flipped(record) for record in records if record['feedback'] and record['c'] == 0]
    checks = falsifiers(e, one, live, p_nf, zero)
    for text, true, outcome in checks:
        print(f"falsifier, {text}: {'yes' if true else 'no'}" + (f'. Then {outcome}' if true else ''))
    c50, bounds = {}, {}
    for rounds in (R, 20):
        curve = rates(records, rounds)
        low, high = interval(records, rng, args.draws, rounds)
        c50[rounds], bounds[rounds] = simulate.c50(curve), (low, high)
        print(f'flip rate within {rounds} rounds: ' + ', '.join(f'c {c}: {rate:.2f}' for c, rate in curve.items()))
        print(f'c50 within {rounds} rounds at N = {N}: {number(c50[rounds])}, 90% bootstrap interval over the word pairs [{number(low)}, {number(high)}]')
        top, bottom = simulate.c50(curve, 0.8), simulate.c50(curve, 0.2)
        print(f'step width (0.2 to 0.8) within {rounds} rounds: ' + (number(top - bottom) if None not in (top, bottom) else 'None'))
    c = c50[R]
    beta = [number(math.log(x / C50_REF) / math.log(N / REF)) if x else 'None' for x in (c, *bounds[R])]
    print(f"the comparison (primary): c50 within 30 rounds {number(c)} at N = {N} (share {number(c and c / N * 100)}%), {C50_REF:.2f} at N = {REF} "
          f'(share {C50_REF / REF * 100:.2f}%), exponent {beta[0]}, [{beta[1]}, {beta[2]}] from the 90% interval of c50 at N = {N} with the '
          f'N = {REF} c50 fixed. Share band [{SHARE[0]}, {SHARE[1]}], count band [{COUNT[0]}, {COUNT[1]}]')
    flips = {c: [flipped(record) for record in records if record['feedback'] and record['c'] == c] for c in GRID}
    dose, reference, run = S2
    k, n = sum(flips[dose]), len(flips[dose])
    p = lower(k, n, reference, 12)
    print(f"S2 (secondary, a fixed count): c = {dose} flips in {k} of {n} trials at N = {N} and in {reference} of 12 at N = {REF} ({run}), "
          f"one-sided Fisher p = {p:.4f}: " + (f'lower at N = {N}' if p < 0.05 else 'not lower'))
    print('the same count (description): ' + ', '.join(f'c = {c} flips in {sum(flips[c])} of {len(flips[c])} at N = {N} and {FLIPS[c]} of {TRIALS} at N = {REF}'
                                                       for c in GRID if c in FLIPS and c <= dose))
    print('the same share (description): ' + ', '.join(f'c = {c} at N = {N} {sum(flips[c])} of {len(flips[c])}, c = {c * REF // N} at N = {REF} '
                                                       f'{FLIPS[c * REF // N]} of {TRIALS}' for c in GRID if c * REF % N == 0 and c * REF // N in FLIPS))
    for dose in LIVE:
        on = {record['task_id']: flipped(record) for record in records if record['feedback'] and record['c'] == dose}
        off = {record['task_id']: flipped(record) for record in records if not record['feedback'] and record['c'] == dose}
        print(f'live arm at c = {dose}: {sum(off.values())} of {len(off)} flip, and {sum(on.values())} of {len(on)} with feedback. '
              f'Rows that flip with feedback and not without: {sum(on[row] and not off[row] for row in on.keys() & off.keys())}')
    anchored = {dose: [flipped(record) for record in anchors if record['c'] == dose] for dose in ANCHOR}
    inside = all(len(anchored[dose]) == 12 and lo <= sum(anchored[dose]) <= hi for dose, (lo, hi) in ANCHOR.items())
    for name, edges in [('(V4)', ANCHOR)] + ([('with the band of n50.md (a description)', ANCHOR_N50)] if ANCHOR != ANCHOR_N50 else []):
        held = all(len(anchored[dose]) == 12 and lo <= sum(anchored[dose]) <= hi for dose, (lo, hi) in edges.items())
        print(f'the anchor at N = 20 {name}: ' + ', '.join(f'c = {dose} flips in {sum(anchored[dose])} of {len(anchored[dose])} (band {lo} to {hi})'
                                                         for dose, (lo, hi) in edges.items()) + (': inside' if held else ': outside'))
    observed = {dose: values for dose, values in flips.items() if values}
    two = simulate.h2(observed, probes, rows, N, R, rng, boots=args.boots, sims=5 * len(rows))
    print(f"H2 (descriptive): {'pass' if two['passed'] else 'FAIL'}, a joint 90% band of the simulation with feedback")
    for dose, (rate, low, high) in two['doses'].items():
        print(f'  c = {dose:>2}: observed {rate:.2f}, band [{low:.2f}, {high:.2f}]')
    predicted = [simulate.c50(simulate.curve(g, N, H, R, list(GRID), 1000, rng)) for g in (simulate.policies(probes, rows), posthoc.policies(probes, rows, joint=True))]
    print(f'  c50 within {R} rounds: observed {number(c)}, predicted {number(predicted[0])} by the fit of the study and {number(predicted[1])} '
          'by the joint fit of posthoc.py (1,000 runs for each dose)')
    plays, cut = ''.join(plays[record['c']:] for record in records for plays in record['rounds']), simulate.cuts([args.population])
    print(f"invalid plays: {plays.count('x')} of {len(plays)} plays of the uncommitted players, and {cut} cut replies: "
          f"{(plays.count('x') + cut) / len(plays):.3%} of the plays are invalid")
    held, text = rule0(args.population, PRICE)
    anchor_held, anchor_text = rule0(args.anchor, PRICE)
    print(f"stop rule 0: population {text}, anchor {anchor_text}: {'holds' if held and anchor_held else 'FAILS'}")
    print(f'the class of c50 (primary only if the verdict line is a class): {label(c)}')
    print('verdict: ' + decide({'lost': lost, 'rule0': held and anchor_held, 'E': e['passed'], 'F3': checks[2][1], 'F4': checks[3][1],
                                'anchor': inside, 'c50': c}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
