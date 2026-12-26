"""The comparison of the G7 repeat with the first run (repeat.md), with no model call.

    PYTHONPATH=. python studies/g7/repeat.py FIRST_ANALYSIS FIRST_POPULATION REPEAT_ANALYSIS REPEAT_POPULATION
    PYTHONPATH=. python studies/g7/repeat.py selftest
    PYTHONPATH=. python studies/g7/repeat.py bands [DRAWS]

FIRST_ANALYSIS and REPEAT_ANALYSIS are the outputs of analysis.py with the probe of the first run and each population folder.
It prints the flip counts of each arm in both runs, the agreement of the trial cells, and the criteria R0 to R5 and the verdict of
repeat.md. repeat.md fixes the criteria and the c50 band before the run. Only the verdicts of E, H1 and the falsifiers come from the
text of analysis.py. The counts, the rates and c50 come from the records.
model2.md uses the same command for model 2: REPEAT_ANALYSIS and REPEAT_POPULATION are then the analysis and the population of model 2.
R4 takes the band of the live dose and of the trials for each dose of that population (BAND). `bands` computes BAND again.
"""
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # The lab is at the root of the repository.
import simulate  # noqa: E402
from analysis import number, rates  # noqa: E402
from naming import flipped  # noqa: E402

# R4: the c50 band for each live dose L + 4 and each count of trials for each dose (repeat.md: 5 and 12, model2.md: 5 to 9 and 12, 10
# or 8), from `repeat.py bands` with 100,000 draws and the seed 0, rounded to 2 decimals. And R3.
BAND = {(5, 12): (2.66, 3.91), (5, 10): (2.61, 3.94), (5, 8): (2.51, 3.95), (6, 12): (2.66, 3.91), (6, 10): (2.62, 3.93), (6, 8): (2.51, 3.95),
        (7, 12): (2.34, 3.91), (7, 10): (2.23, 3.93), (7, 8): (2.09, 3.95), (8, 12): (1.60, 3.09), (8, 10): (1.56, 3.14), (8, 8): (1.50, 3.29),
        (9, 12): (1.93, 3.21), (9, 10): (1.88, 3.24), (9, 8): (1.81, 3.33)}
TOP_RATE = 0.75
# model2.md, S1: the list price of the pin in USD for each million prompt and reply tokens. Rule 0 checks the cost of each call of these
# models against it. The priority endpoint of Gemma 4 31B costs 1.5 x the price, and the pin deepinfra/fp8 can match it.
PRICE = {'openrouter/google/gemma-4-31b-it': (0.20, 0.40), 'openrouter/deepseek/deepseek-v4-flash': (0.09, 0.18)}
# The band of R4: the flips of the first run at c = 0, 1 to 5 and 10, 12 trials for each dose.
FLIPS, FIRST_TRIALS = {0: 0, 1: 0, 2: 1, 3: 4, 4: 11, 5: 12, 10: 12}, 12


def facts(text):
    """The verdicts that the criteria need from an output of analysis.py."""
    found = [re.search(pattern, text, re.M) for pattern in (
        r'^E \(primary\): .*: (PASS|FAIL)$', r'^H1 \(secondary\): .* (positive|negative|inconclusive)$',
        r'^falsifier, the live no-feedback trials .*: (yes|no)', r'^falsifier, the arm c = 0 flips .*: (yes|no)')]
    if not all(found):
        raise ValueError('the text is not a complete output of analysis.py')
    e, h1, f3, f4 = (match[1] for match in found)
    return {'E': e == 'PASS', 'H1': h1 == 'positive', 'F3': f3 == 'yes', 'F4': f4 == 'yes'}


def decide(f):
    """The criteria of repeat.md as (text, held), and the verdict. f has rule0, E, H1, F3, F4, top (the dose of the live arm),
    top_rate (the flip rate with feedback there) and c50 (within 30 rounds)."""
    c50, (low, high), L = f['c50'], BAND[f['top'], f['trials']], f['top'] - 4
    # model2.md, B1 and N1: the flip rate at L is 0.5 or more, so c50 is at or below L. The band cannot class it when L is in the band
    # or above it (L = 3 to 5). Below the band (L = 1 and 2), c50 is under the band, so R4 fails as LOWER with no note.
    below = f['low_rate'] >= 0.5 and L >= low
    # Each text says what must hold, so it reads right after held and after FAILED.
    checks = [('R0 stop rule 0 must hold: each call goes to DeepInfra with 0 reasoning tokens and a reasoning field, and for a '
               'model of PRICE at the list price within 5%', f['rule0']),
              ('R1 E must pass', f['E']),
              ('R2 H1 must be positive', f['H1']),
              (f"R3 c = {f['top']}: the flip rate with feedback must be 0.75 or more (found {f['top_rate']:.2f}), and falsifier 3 must be false",
               f['top_rate'] >= TOP_RATE and not f['F3']),
              (f"R4 c50 within 30 rounds must be in [{low}, {high}] (found {'None' if c50 is None else f'{c50:.2f}'}), and the flip rate "
               f"at L = {L} must be under 0.5 (found {f['low_rate']:.2f})", c50 is not None and low <= c50 <= high and not below),
              ('R5 falsifier 4 must be false: c = 0 must flip in fewer than 2 trials', not f['F4'])]
    failed = [text.split()[0] for text, held in checks if not held]
    if not f['rule0']:
        verdict = 'NO VERDICT: stop rule 0 fails, so the pin did not hold in the repeat'
    elif f['F3']:
        verdict = 'NULL NOT TRUSTED: a live no-feedback trial flipped more often than p_nf permits, so E is not valid in the repeat'
    elif not f['E']:
        verdict = 'DOES NOT REPEAT: E is not positive in the repeat'
    elif not failed:
        verdict = 'REPEATS'
    else:
        verdict = 'PARTLY REPEATS: ' + ', '.join(failed) + ' failed' + (f' (c50 is at or below L = {L}, so the band does not resolve it)' if below else '')
    return checks, verdict


def records(folder):
    from lab import results
    return [json.loads(trial['answer']) for trial in results.load(folder) if trial['answer']]


def rule0(folder, price=None, levels=(1.0,)):
    """Stop rule 0 on each call of a run folder. A missing reasoning field fails (audit 2026-11-30, A6). For a model of PRICE, or with
    a price (yoke.md), each call must also cost its tokens at the list price within 5% (model2.md, S1). levels are the factors of the
    list price that a call can have, each within 5% (yoke.md: 1 and 0.75). A call with no cost or no tokens fails."""
    calls = list(simulate.log_calls(folder))
    providers = sorted({str(call[3]) for call in calls})
    missing = sum(call[4] is None for call in calls)
    held = bool(calls) and providers == ['DeepInfra'] and missing == 0 and all(call[4] == 0 for call in calls)
    text = f'{len(calls)} calls, providers {providers}, reasoning tokens up to {max((c[4] or 0 for c in calls), default=None)}, {missing} calls with no reasoning field'
    price = price or PRICE.get(json.loads((Path(folder) / 'run.json').read_text())['experiment']['model'])
    if price:
        def listed(usage):
            try:
                ratio = usage['cost'] / ((usage['prompt_tokens'] * price[0] + usage['completion_tokens'] * price[1]) / 1e6)
                return any(0.95 * level <= ratio <= 1.05 * level for level in levels)
            except (KeyError, TypeError, ZeroDivisionError):
                return False
        off = sum(not listed(call[5]) for call in calls)
        also = ''.join(f' or {level:g} times it' for level in levels if level != 1)
        held, text = held and off == 0, text + f', {off} calls not at the list price {price[0]:g} and {price[1]:g} USD{also} (5%)'
    return held, text


def counts(recs, feedback):
    found = {}
    for record in recs:
        if record['feedback'] == feedback:
            found.setdefault(record['c'], []).append(flipped(record))
    return {c: (sum(values), len(values)) for c, values in sorted(found.items())}


def main(argv):
    if argv == ['selftest']:
        return selftest()
    if argv[:1] == ['bands']:
        for L in range(1, 6):
            for trials in (12, 10, 8):
                low, high = band(L, trials, int(argv[1]) if len(argv) > 1 else 100_000)
                print(f'live dose {L + 4}, {trials} trials for each dose, grid {grid(L)}: [{low:.2f}, {high:.2f}] ({low:.4f}, {high:.4f})')
        return 0
    if len(argv) != 4:
        print(__doc__)
        return 2
    first_text, first_folder, repeat_text, repeat_folder = argv
    first, again = records(first_folder), records(repeat_folder)
    print(f'first run: {first_folder}. The repeat (the second run, model 2 in model2.md): {repeat_folder}')
    print('flip counts within 30 rounds, first run and repeat (k of n)')
    for label, feedback in (('with feedback', True), ('live no feedback', False)):
        a, b = counts(first, feedback), counts(again, feedback)
        for c in sorted(set(a) | set(b)):
            show = lambda value: f'{value[0]} of {value[1]}' if value else 'none'
            print(f'  c = {c:>2} {label:<16} first {show(a.get(c)):<9} repeat {show(b.get(c))}')
    cell = lambda recs: {(r['task_id'], r['c'], r['feedback']): flipped(r) for r in recs}
    one, two = cell(first), cell(again)
    common = set(one) & set(two)
    print(f'trial cells with the same flip outcome: {sum(one[key] == two[key] for key in common)} of {len(common)}')
    for rounds in (30, 20):
        print(f'c50 within {rounds} rounds: first {number(simulate.c50(rates(first, rounds)))}, repeat {number(simulate.c50(rates(again, rounds)))}')
    held, text = rule0(repeat_folder)
    print(f'stop rule 0 of the repeat: {text}')
    top = next(iter({record['c'] for record in again if not record['feedback']}))
    trials = len(json.loads((Path(repeat_folder) / 'run.json').read_text())['experiment']['tasks'])
    f = {**facts(Path(repeat_text).read_text()), 'rule0': held, 'top': top, 'top_rate': rates(again)[top], 'c50': simulate.c50(rates(again)),
         'trials': trials, 'low_rate': rates(again)[top - 4]}
    first_facts = facts(Path(first_text).read_text())
    print('first run: ' + ', '.join(f'{key} {value}' for key, value in first_facts.items()))
    checks, verdict = decide(f)
    for text, held in checks:
        print(f"{'held  ' if held else 'FAILED'} {text}")
    print('verdict: ' + verdict)
    return 0


def selftest():
    text = ('E (primary): E = 0.467 over the window [1, 2, 3, 4, 5], 5th percentile 0.350, margin 0: PASS\n'
            'H1 (secondary): T = 1.133, interval=[0.75, 1.54422] positive\n'
            'falsifier, the live no-feedback trials flip more often than p_nf permits (0 of 12 live no-feedback trials flip, '
            'P(K >= 0) = 1.0000 under p_nf, one-sided 5%): no\n'
            'falsifier, the arm c = 0 flips in 2 or more trials (c = 0 flips in 0 of 12 trials): no\n')
    assert facts(text) == {'E': True, 'H1': True, 'F3': False, 'F4': False}
    try:
        facts(text.replace(': PASS', ''))
        raise AssertionError('a cut text passed')
    except ValueError:
        pass
    base = {**facts(text), 'rule0': True, 'top': 5, 'top_rate': 1.0, 'c50': 3.29, 'trials': 12, 'low_rate': 0.0}
    verdict = lambda **change: decide({**base, **change})[1]
    assert verdict() == 'REPEATS'
    assert verdict(c50=3.92).startswith('PARTLY REPEATS: R4') and verdict(c50=None).startswith('PARTLY REPEATS: R4')
    assert verdict(c50=2.66) == verdict(c50=3.91) == 'REPEATS'
    assert verdict(top_rate=0.74).startswith('PARTLY REPEATS: R3') and verdict(top_rate=0.75) == 'REPEATS'
    assert verdict(H1=False) == 'PARTLY REPEATS: R2 failed' and verdict(F4=True) == 'PARTLY REPEATS: R5 failed'
    assert verdict(E=False).startswith('DOES NOT REPEAT') and verdict(E=False, F3=True).startswith('NULL NOT TRUSTED')
    assert verdict(rule0=False, F3=True).startswith('NO VERDICT')
    assert verdict(top=7, low_rate=0.5) == 'PARTLY REPEATS: R4 failed (c50 is at or below L = 3, so the band does not resolve it)'
    assert verdict(low_rate=0.5, c50=1.0) == 'PARTLY REPEATS: R4 failed'
    print('repeat.py selftest: ok')
    return 0


def grid(L):
    """The doses with feedback of the window L."""
    return (0, *range(L, L + 5), 10)


def band(L, trials, draws, seed=0):
    """The band of R4 for the window L and trials for each dose of the second run (repeat.md, model2.md). A draw takes the flips of
    each dose of the first run from Binomial(12, p) at the Jeffreys rate (k + 0.5) / 13. It takes the flips of each dose of grid(L) from
    Binomial(trials, p) of the same curve, linear between the doses of the first run. The band is c50 of the first run plus the 2.5th
    and 97.5th percentile of the difference of the two c50 values. A draw with no c50 counts as a difference above the band."""
    p = {c: (k + 0.5) / (FIRST_TRIALS + 1) for c, k in FLIPS.items()}
    doses = sorted(p)

    def rate(x):
        lo, hi = max(c for c in doses if c <= x), min(c for c in doses if c >= x)
        return p[lo] if lo == hi else p[lo] + (p[hi] - p[lo]) * (x - lo) / (hi - lo)

    def draw(curve, n):
        return simulate.c50({c: sum(rng.random() < q for _ in range(n)) / n for c, q in curve.items()})
    rng, second, diffs = random.Random(seed), {c: rate(c) for c in grid(L)}, []
    for _ in range(draws):
        a, b = draw(p, FIRST_TRIALS), draw(second, trials)
        diffs.append(float('inf') if a is None or b is None else b - a)
    diffs.sort()
    first = simulate.c50({c: k / FIRST_TRIALS for c, k in FLIPS.items()})
    return first + diffs[int(0.025 * draws)], first + diffs[int(0.975 * draws) - 1]


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
