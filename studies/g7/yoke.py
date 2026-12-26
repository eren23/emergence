"""The yoked arm of G7 (yoke.md), with no model call.

    PYTHONPATH=. python studies/g7/yoke.py YOKE_RUN ANCHOR_RUN [--leave-out TRIAL ...]
    PYTHONPATH=. python studies/g7/yoke.py extract SOURCE_RUN
    PYTHONPATH=. python studies/g7/yoke.py predict PROBE_RUN [--sims 1000] [--boots 200] [--studies 10000] [--seed 0]
    PYTHONPATH=. python studies/g7/yoke.py selftest

The analysis reads the run folders of g7-yoke-mid.toml and g7-yoke-anchor-mid.toml. It refuses a folder that is not complete, a folder
whose file is not the file of this folder, a Trial row with another code digest than DIGEST, and a source file that
naming.SOURCE_SHA256 does not pin. It prints the flips of each arm, Y1, Y2, Y3, the anchor (V4), the descriptions, stop rule 0 with the
two price levels and, on the last line, the verdict of yoke.md. V4 is a description only: it does not change the verdict.
extract writes yoke-source.json from the run folder of the first run (main-mid, 2026-11-28): its records with feedback at DOSES.
predict gives the prediction of yoke.md from the probe of 2026-11-28 with the joint fit of posthoc.py: the chance of a flip of each
yoked trial and of each anchor trial, MISSES, the five fits of posthoc.py and the power of the verdicts (about 5 minutes).
"""
import argparse
import json
import math
import random
import statistics
import sys
import tomllib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # The lab and experiments/ are at the root of the repository.
import naming  # noqa: E402
from analysis import complete  # noqa: E402
from n50 import ANCHOR, LIMIT, lower  # noqa: E402
from naming import flip_round, flipped, schedule  # noqa: E402
from repeat import rule0  # noqa: E402
from simulate import SEEDS  # noqa: E402

SOURCE_RUN = '2e84e68dd8344c5cb75a62a775e68734'  # The run_id of the first run of 2026-11-28 (emergence-design/main/main-mid).
PROBE_RUN = 'd1c684616bfa40d5a41a4d603562e912'  # The run_id of the main probe of 2026-11-28 (emergence-design/main/probe-main-mid).
DOSES, N, H, R = (2, 3, 4, 5), 20, 3, 30
PRICE = (0.15, 1.875)  # yoke.md, rule 0: the list price of qwen3.8-27b on deepinfra/fp8 in USD for each million prompt and reply tokens.
# yoke.md, rule 0: the endpoint page shows the discount 0.25 since 2026-11-28, and no call cost showed it (0 of 250,920 at N = 100).
# So a call passes at the list price or at 0.75 x the list price, each within 5%. The run script refuses another discount before the key.
DISCOUNT = 0.25
LEVELS = (1.0, 1 - DISCOUNT)
DIGEST = '9c821254eb755427'  # yoke.md: the code digest of the Trial rows of both files.
LEVEL = 0.05  # The one-sided level of Y1 and Y3.
# Y2: the most misses at the 28 flipped sources that the prediction permits: the 95th percentile over 200 bootstrap fits of the probe
# (yoke.py predict, seed 0). OTHER: the predicted flips of the yoked arm and of the anchor at the 20 sources that did not flip (a
# description, the mirror of Y3). The anchor value is a number of the model (yoke.md, "The prediction").
MISSES, OTHER = 1, (0.0, 4.357)
LIVE = (0, 12)  # The flips of the live no-feedback arm at c = 5 in the first run (a description).
FILES = {'yoke': Path(__file__).with_name('g7-yoke-mid.toml'), 'anchor': Path(__file__).with_name('g7-yoke-anchor-mid.toml')}
SCOPE = '(this model, these 6 pairs, the sources of 2026-11-28, H = 3, R = 30)'
MEANING = {'EXPOSURE': 'the yoked arm follows its source, and at the 28 cells with a flipped source it has no deficit against the '
                       'closed loop of the same day. At these cells the B words of the source carry the flip with no closed loop, so the '
                       'loop adds no flip beyond the exposure that it made',
           'LOOP': 'the yoked arm does not follow its source, and at the 28 cells with a flipped source it flips less often than the '
                   'closed loop of the same day. The same B words at the same times do not carry the flip without the closed loop',
           'MIXED': 'the yoked arm carries only a part of the flips of its source. The states of the three tests say which part'}


def extract(folder):
    """Write naming.SOURCE from the first run: its records with feedback at DOSES, in the order of the rows of the file and of c."""
    from lab import results
    run_id = results.manifest(Path(folder)).get('run_id')
    if run_id != SOURCE_RUN:
        raise ValueError(f'{folder} is not the first run of 2026-11-28: its run_id is {run_id}, not {SOURCE_RUN}')
    records, trials, _ = complete(folder, 'g7-main-mid')
    rows = results.manifest(Path(folder))['experiment']['tasks']
    chosen = sorted((r for r in records if r['feedback'] is True and r['c'] in DOSES), key=lambda r: (rows.index(r['task_id']), r['c']))
    if len(chosen) != len(rows) * len(DOSES):
        raise ValueError(f'{folder} has {len(chosen)} records with feedback at c = {DOSES}, not {len(rows) * len(DOSES)}')
    for record in chosen:
        naming.validate({'id': record['task_id']}, record)
    naming.SOURCE.write_text(f'{{"run_id": {json.dumps(run_id)}, "records": [\n' + ',\n'.join(map(json.dumps, chosen)) + '\n]}\n')
    return chosen


def run(g, source, h, rng):
    """One yoked population on the source record, as the hub makes it: each player plays B with the chance g of its memory state, and
    its memory takes its own play and the play of its partner in the same round of the source. An invalid play x counts as A."""
    n, c, seed = source['n'], source['c'], SEEDS[source['task_id']]
    memory, history = ['AA' * h] * n, []
    for round, played in enumerate(source['rounds']):
        plays = ''.join('B' if index < c or rng.random() < g[memory[index]] else 'A' for index in range(n))
        for pair in schedule(seed, round, n)[0]:
            for me, other in (pair, pair[::-1]):
                memory[me] = (memory[me] + plays[me] + 'AB'[played[other] == 'B'])[2:]
        history.append(plays)
    return {'task_id': source['task_id'], 'n': n, 'c': c, 'r': source['r'], 'feedback': 'yoked', 'rounds': history}


def follow(cells):
    """Y1: the one-sided exact p of the yoked flips at the flipped sources, if the yoked flips of each dose fall on its trials at random.
    cells has (c, source flip, yoked flip) for each trial. In each dose the count is hypergeometric, and the p is the tail of the sum."""
    total, observed = {0: 1.0}, 0
    for c in sorted({cell[0] for cell in cells}):
        dose = [cell for cell in cells if cell[0] == c]
        n, m, k = len(dose), sum(s for _, s, _ in dose), sum(y for _, _, y in dose)
        observed += sum(s and y for _, s, y in dose)
        law = {x: math.comb(m, x) * math.comb(n - m, k - x) / math.comb(n, k) for x in range(max(0, k - n + m), min(k, m) + 1)}
        new = {}
        for a, p in total.items():
            for b, q in law.items():
                new[a + b] = new.get(a + b, 0) + p * q
        total = new
    return min(1.0, sum(p for value, p in total.items() if value >= observed))


def below(pairs):
    """Y3: the one-sided exact p (McNemar) that the yoked arm flips less often than the anchor. pairs has (yoked flip, anchor flip) of
    each cell with a flipped source."""
    only, other = sum(a and not y for y, a in pairs), sum(y and not a for y, a in pairs)
    return sum(math.comb(only + other, i) for i in range(only, only + other + 1)) / 2 ** (only + other)


def label(f):
    """EXPOSURE, LOOP or MIXED from Y1, Y2 and Y3 (yoke.md). The anchor (V4) does not count (review 1, N1)."""
    return 'EXPOSURE' if f['Y1'] and f['Y2'] and f['Y3'] else 'LOOP' if not f['Y1'] and not f['Y3'] else 'MIXED'


def decide(f):
    """The verdict of yoke.md from lost (the trials left out and the trials of the class format), rule0, anchor (V4), Y1, Y2 and Y3.
    V4 is a description only (review 1, B1 and N1). With V4 outside and Y2 failed, the line says to check a drift first."""
    kind, (left, formats) = label(f), f['lost']
    if left + formats > LIMIT:
        return f'NO RESULT: {left + formats} trials have no record ({left} left out, {formats} of the class format), more than the limit of {LIMIT}'
    if not f['rule0']:
        return 'NO VERDICT: stop rule 0 fails, so the pin or the price of a call did not hold'
    state = lambda name: 'holds' if f[name] else 'fails'
    v4 = 'inside' if f['anchor'] else 'outside' if f['Y2'] else 'outside: check a drift first'
    return f"{kind}: {MEANING[kind]} (Y1 {state('Y1')}, Y2 {state('Y2')}, Y3 {state('Y3')}, V4 {v4}) {SCOPE}"


def analyse(args):
    from lab import results
    sources = {(record['task_id'], record['c']): record for record in naming.sources()}
    anchor_keys = [key for key in args.leave_out if not key.split('.')[1].endswith('y')]
    found = {}
    for name, keys in (('yoke', [key for key in args.leave_out if key not in anchor_keys]), ('anchor', anchor_keys)):
        folder = getattr(args, name)
        found[name] = complete(folder, FILES[name].stem, keys)
        expected, manifest = tomllib.loads(FILES[name].read_text()), results.manifest(Path(folder))['experiment']
        differ = [key for key, value in expected.items() if manifest.get(key) != value]
        if differ:
            raise ValueError(f'{folder} is not the file of yoke.md: {", ".join(differ)}')
        codes = Counter(results.rows(Path(folder) / 'trials' / f"{trial['id']}.jsonl")[0].get('code') for trial in found[name][1])
        if set(codes) != {DIGEST}:
            raise ValueError(f'{folder} has Trial rows with the code digests {dict(codes)}, and yoke.md needs {DIGEST}')
        print(f"classes of the {len(found[name][1])} {'yoked' if name == 'yoke' else name} trials: " + ', '.join(f'{kind} {count}' for kind, count in Counter(trial['class'] for trial in found[name][1]).most_common()))
    left = {**found['yoke'][2], **found['anchor'][2]}
    if left:
        print('left out with --leave-out: ' + ', '.join(f'{key} ({kind})' for key, kind in left.items()))
    lost = (len(left), sum(trial['class'] == 'format' for name in found for trial in found[name][1]))
    flips = {name: {(record['task_id'], record['c']): flipped(record) for record in found[name][0]} for name in found}
    source = {key: flipped(record) for key, record in sources.items()}
    count = lambda values, c: sum(value for key, value in values.items() if key[1] == c)
    print(f"flips of 12 at c = {', '.join(map(str, DOSES[:-1]))} and {DOSES[-1]}: " + '; '.join(
        f"{name} {', '.join(str(count(values, c)) for c in DOSES)}" for name, values in (('source', source), ('yoked', flips['yoke']), ('anchor', flips['anchor']))))
    yoked, anchored = flips['yoke'], flips['anchor']
    cells = [(key[1], source[key], value) for key, value in yoked.items() if key[1] < DOSES[-1]]
    p1 = follow(cells)
    f = {'Y1': p1 <= LEVEL}
    print(f'Y1 (primary, the yoked flip follows its source within each dose): {sum(s and y for _, s, y in cells)} yoked flips at the '
          f'{sum(s for _, s, _ in cells)} flipped sources of c = {DOSES[0]} to {DOSES[-2]}, one-sided exact p = {p1:.6f}: ' + ('holds' if f['Y1'] else 'fails'))
    hit = [key for key in yoked if source[key]]
    misses = sum(not yoked[key] for key in hit)
    f['Y2'] = misses <= MISSES
    print(f"Y2 (primary, the prediction): {misses} misses at the {len(hit)} flipped sources (the prediction permits {MISSES}): " + ('holds' if f['Y2'] else 'fails'))
    pairs = [(yoked[key], anchored[key]) for key in hit if key in anchored]
    p3 = below(pairs)
    f['Y3'] = p3 > LEVEL
    print(f'Y3 (primary, against the closed loop of the same day): at the {len(pairs)} flipped sources, {sum(a and not y for y, a in pairs)} cells '
          f'flip only in the anchor and {sum(y and not a for y, a in pairs)} only in the yoked arm, one-sided exact p = {p3:.6f}: ' + ('holds' if f['Y3'] else 'fails'))
    band = {dose: [value for key, value in anchored.items() if key[1] == dose] for dose in ANCHOR}
    f['anchor'] = all(len(band[dose]) == 12 and lo <= sum(band[dose]) <= hi for dose, (lo, hi) in ANCHOR.items())
    print('the anchor (V4): ' + ', '.join(f'c = {dose} flips in {sum(band[dose])} of {len(band[dose])} (band {lo} to {hi})' for dose, (lo, hi) in ANCHOR.items())
          + (': inside' if f['anchor'] else ': outside'))
    other = [key for key in source if not source[key]]
    arm = lambda values: f'{sum(values[key] for key in other if key in values)} of {sum(key in values for key in other)}'  # A lost trial is not a cell (N2).
    print(f'the flips at the {len(other)} sources that did not flip (description, the mirror of Y3): yoked {arm(yoked)}, anchor {arm(anchored)} '
          f'(the memory model predicts {OTHER[0]:.3f} and {OTHER[1]:.3f})')
    print(f"cells with the outcome of the source (description): yoked {sum(value == source[key] for key, value in yoked.items())} of {len(yoked)}, "
          f"anchor {sum(value == source[key] for key, value in anchored.items())} of {len(anchored)}")
    top = [value for key, value in yoked.items() if key[1] == DOSES[-1]]
    print(f'c = {DOSES[-1]} (description): the yoked arm flips in {sum(top)} of {len(top)}, the live no-feedback arm of the first run in '
          f'{LIVE[0]} of {LIVE[1]}, one-sided Fisher p = {lower(LIVE[0], LIVE[1], sum(top), len(top)):.6f}')
    records = {(record['task_id'], record['c']): record for record in found['yoke'][0]}
    lags = sorted(flip_round(records[key]) - flip_round(sources[key]) for key in hit if yoked[key])
    print('the lag of the yoked flip round after the source flip round (description): '
          + (f'median {statistics.median(lags):g}, from {lags[0]} to {lags[-1]} over {len(lags)} cells' if lags else 'no cell'))
    from simulate import cuts
    for name in found:
        plays = ''.join(plays[record['c']:] for record in found[name][0] for plays in record['rounds'])
        print(f"invalid plays of the {name} (description): {plays.count('x')} of {len(plays)}, and {cuts([getattr(args, name)])} cut replies")
    checks = {name: rule0(getattr(args, name), PRICE, LEVELS) for name in found}  # The same test of each call in both files.
    f['rule0'] = all(held for held, _ in checks.values())
    print('stop rule 0: ' + ', '.join(f'{name} {text}' for name, (_, text) in checks.items()) + (': holds' if f['rule0'] else ': FAILS'))
    f['lost'] = lost
    print('verdict: ' + decide(f))


def predict(args):
    """The prediction of yoke.md: the joint fit of posthoc.py on the probe of 2026-11-28."""
    import posthoc
    import simulate
    from analysis import probe_records
    from lab import results
    run_id = results.manifest(Path(args.probe)).get('run_id')
    if run_id != PROBE_RUN:
        raise ValueError(f'{args.probe} is not the probe of 2026-11-28: its run_id is {run_id}, not {PROBE_RUN}')
    probes, sources, rng = probe_records(args.probe), naming.sources(), random.Random(args.seed)
    rows = list(dict.fromkeys(record['task_id'] for record in sources))
    chance = lambda g, sims: [sum(flipped(run(g[s['task_id']], s, H, rng)) for _ in range(sims)) / sims for s in sources]
    loop = lambda g, sims: [simulate.curve({s['task_id']: g[s['task_id']]}, N, H, R, [s['c']], sims, rng)[s['c']] for s in sources]
    hit = [flipped(s) for s in sources]
    g = posthoc.policies(probes, rows, joint=True)
    yoked, anchor = chance(g, args.sims), loop(g, args.sims)
    print(f'the prediction of each trial, the joint fit of posthoc.py, {args.sims} runs each (seed {args.seed}):')
    print('  row          c  source  round  yoked chance  anchor chance')
    for s, y, a in zip(sources, yoked, anchor):
        print(f"  {s['task_id']:<12} {s['c']}  {'flip' if flipped(s) else '-':<6}  {str(flip_round(s) or '-'):>5}  {y:>12.3f}  {a:>13.3f}")
    print(f'expected yoked flips: {sum(y for y, h in zip(yoked, hit) if h):.3f} at the {sum(hit)} flipped sources, '
          f'{sum(y for y, h in zip(yoked, hit) if not h):.3f} at the {len(hit) - sum(hit)} other sources. Expected anchor flips at the '
          f'flipped sources {sum(a for a, h in zip(anchor, hit) if h):.3f}, at all sources {sum(anchor):.3f}')
    for name, options in posthoc.FITS.items():
        values = chance(posthoc.policies(probes, rows, **options), args.sims // 5)
        print(f'the fit {name} ({args.sims // 5} runs each): {sum(v for v, h in zip(values, hit) if h):.3f} at the flipped sources, '
              f'{sum(v for v, h in zip(values, hit) if not h):.3f} at the other sources')
    misses = []
    for _ in range(args.boots):
        fit = posthoc.policies(simulate.resample(probes, rng), rows, joint=True)
        misses.append(sum(not flipped(run(fit[s['task_id']], s, H, rng)) for s, h in zip(sources, hit) if h))
    print(f'misses at the flipped sources over {args.boots} bootstrap fits (one run each): {dict(sorted(Counter(misses).items()))}, '
          f'95th percentile {sorted(misses)[int(0.95 * args.boots)]} (MISSES = {MISSES})')
    shift = lambda d: {row: {state: simulate.expit(math.log(p / (1 - p)) + d) for state, p in policy.items()} for row, policy in g.items()}
    first = {2: 1, 3: 4, 4: 11, 5: 12}  # The flips of 12 of the source at each dose.
    dose = [first[s['c']] / 12 for s in sources]
    worlds = {'EXPOSURE: the memory model (the joint fit)': (yoked, anchor), 'LOOP: no yoked flip, as the live arm': ([0.0] * len(sources), anchor),
              'HALF: each yoked chance at half': ([y / 2 for y in yoked], anchor), 'DOSE: the flip rate of the dose in the first run': (dose, anchor)}
    for d in (-0.12, -0.5, 0.5):  # -0.12: about the drift of the anchors of 2026-11-30 and 2026-12-01 (review B1).
        moved = shift(d)
        worlds[f'DRIFT: each logit of g {d:+g} in both arms'] = (chance(moved, args.sims // 5), loop(moved, args.sims // 5))
    ys, an = worlds['DRIFT: each logit of g -0.12 in both arms']  # Review 1, N1: a half loop effect with the drift of the latest anchors.
    worlds['HALF at the drift -0.12 in both arms'] = ([y / 2 for y in ys], an)
    print(f'the power: {args.studies} studies for each world (seed {args.seed + 1}). The anchor arm draws its flips from its chance in the '
          'world. The verdict columns count each study (rule 0 holds, and no trial is lost). The last column counts the studies with the '
          'anchor outside V4 (a description)')
    print(f"  {'world':<48} {'EXPOSURE':>8} {'MIXED':>6} {'LOOP':>6} {'V4 outside':>10}")
    study = random.Random(args.seed + 1)
    for name, (ys, an) in worlds.items():
        verdicts = Counter()
        for _ in range(args.studies):
            y = [study.random() < p for p in ys]
            a = [study.random() < p for p in an]
            f = {'Y1': follow([(s['c'], h, v) for s, h, v in zip(sources, hit, y) if s['c'] < DOSES[-1]]) <= LEVEL,
                 'Y2': sum(not v for v, h in zip(y, hit) if h) <= MISSES, 'Y3': below([(v, w) for v, w, h in zip(y, a, hit) if h]) > LEVEL}
            f['anchor'] = all(lo <= sum(w for w, s in zip(a, sources) if s['c'] == c) <= hi for c, (lo, hi) in ANCHOR.items())
            verdicts.update([label(f)] + ['V4 outside'] * (not f['anchor']))
        print(f'  {name:<48} ' + ' '.join(f'{verdicts[kind] / args.studies:>{width}.3f}' for kind, width in (('EXPOSURE', 8), ('MIXED', 6), ('LOOP', 6), ('V4 outside', 10))))


def selftest():
    one, four = [1] + [0] * 11, [1] * 4 + [0] * 8
    assert abs(follow([(3, s, y) for s, y in zip(four, four)]) - 1 / 495) < 1e-12
    assert abs(follow([(2, s, y) for s, y in zip(one, one)] + [(3, s, y) for s, y in zip(four, four)]) - 1 / 5940) < 1e-12
    assert follow([(3, s, 0) for s in four]) == 1.0
    assert below([(0, 1)] * 5) == 1 / 32 and below([(1, 1)] * 3) == 1.0
    base = {'lost': (0, 0), 'rule0': True, 'anchor': True, 'Y1': True, 'Y2': True, 'Y3': True}
    assert decide(base).startswith('EXPOSURE: ') and decide({**base, 'Y1': False, 'Y3': False}).startswith('LOOP: ')
    assert decide({**base, 'Y2': False}).startswith('MIXED: ') and decide({**base, 'anchor': False, 'Y2': False}).startswith('MIXED: ')
    assert decide({**base, 'lost': (3, 0), 'rule0': False}).startswith('NO RESULT') and decide({**base, 'rule0': False}).startswith('NO VERDICT')
    print('yoke.py selftest: ok')
    return 0


def main(argv):
    if argv == ['selftest']:
        return selftest()
    if argv[:1] == ['extract'] and len(argv) == 2:
        print(f'{naming.SOURCE}: {len(extract(argv[1]))} records')
        return 0
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    if argv[:1] == ['predict']:
        parser.add_argument('probe', help='the run folder of g7-probe-main-mid (2026-11-28)')
        for name, value in (('--sims', 1000), ('--boots', 200), ('--studies', 10_000), ('--seed', 0)):
            parser.add_argument(name, type=int, default=value)
        return predict(parser.parse_args(argv[1:]))
    parser.add_argument('yoke', help='the run folder of g7-yoke-mid')
    parser.add_argument('anchor', help='the run folder of g7-yoke-anchor-mid')
    parser.add_argument('--leave-out', nargs='*', default=[], help='trials with no record of the class platform or budget to leave out')
    return analyse(parser.parse_args(argv))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
