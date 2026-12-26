"""The dry plan of study G7: the model calls of experiment files, and the estimate and the bound of their cost, with no model call.

    python plan.py FILE [FILE ...] [--pilot RUN ...]

The calls of a trial are the call budgets of its agents, as the arrangement of the file makes them. Each agent of the study uses all
its calls, and the hub has none. The prices are the list prices of the pinned provider (the cost basis of the design, 2026-11-27):
- The estimate takes 150 prompt and 5 reply tokens for each call. The bound takes 400 prompt tokens (the prompt guard of 1,000
  bytes, times 1.5) and 16 reply tokens (reply_tokens of the pin).
- Stop rule 5: --pilot gives the run folders of the pilot. If the mean cost of a call of a model there is over 1.5 times the
  estimate, the plan re-prices each call of that model at the measured cost.
- Stop rule 6: the hard stop is 6.0 USD of committed key cost for both rungs together. The plan compares the estimate times 1.5 with it.
"""
import argparse
import json
from pathlib import Path

from lab import results
from lab.glue import arrangement, experiment

PRICES = {'deepinfra/bf16': (0.15, 0.225), 'deepinfra/fp8': (0.15, 1.875)}  # USD per million prompt and reply tokens. bf16 at the priority price.
ESTIMATE, BOUND = (150, 5), (400, 16)  # Prompt and reply tokens of one call.
MARGIN, HARD_STOP = 1.5, 6.0


def measured(runs):
    """For each model in the run folders of a pilot: the USD of the calls with a cost, the count of these calls, and the count of all
    calls (stop rule 5). Each attempt of a trial counts."""
    found = {}
    for folder in runs:
        model = json.loads((Path(folder) / 'run.json').read_text())['experiment']['model']
        calls = results.calls(folder)
        costs = [call['cost'] for call in calls if call['cost'] is not None]
        spend, priced, count = found.get(model, (0, 0, 0))
        found[model] = (spend + sum(costs), priced + len(costs), count + len(calls))
    return found


def plan(files, pilot=None):
    """One row for each file. pilot maps a model to its measured USD of one call."""
    rows = []
    for file in files:
        config, trials = experiment(file, 'docker')
        provider = config.get('pin', {}).get('provider')
        if provider not in PRICES:
            raise ValueError(f'the plan has no price of the provider {provider!r}: pin a provider of the cost basis')
        price = lambda tokens: (tokens[0] * PRICES[provider][0] + tokens[1] * PRICES[provider][1]) / 1e6
        one = (pilot or {}).get(config['model'], 0)
        repriced = one > MARGIN * price(ESTIMATE)
        budget = {key: config[key] for key in ('calls', 'tokens', 'messages')}
        calls = sum(agent.calls for trial in trials for agent in arrangement(trial['arrangement'])(**budget).agents.values())
        rows.append({'file': Path(file).name, 'model': config['model'], 'trials': len(trials), 'calls': calls, 'repriced': repriced,
                     'estimate': calls * (one if repriced else price(ESTIMATE)), 'bound': calls * price(BOUND)})
    return rows


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('files', nargs='+')
    parser.add_argument('--pilot', nargs='+', default=[], help='the run folders of the pilot, for stop rule 5')
    args = parser.parse_args(argv)
    pilot = measured(args.pilot)
    for model, (spend, priced, count) in sorted(pilot.items()):
        print(f'pilot {model}: {count} calls, {priced} with a cost, {spend:.4f} USD' + (f', {spend / priced:.8f} USD for each call' if priced else
              ': NO COST, so stop rule 5 cannot re-price. Read the cost in the OpenRouter activity'))
    spent = sum(spend for spend, _, _ in pilot.values())
    if pilot:
        print(f"spend of the pilot folders: {spent:.4f} USD. Hard stop (rule 6): {HARD_STOP} USD: {'ok' if spent < HARD_STOP else 'STOP'}")
    rows = plan(args.files, {model: spend / priced for model, (spend, priced, _) in pilot.items() if priced})
    total = {'file': 'total', 'model': '', 'repriced': any(row['repriced'] for row in rows),
             **{key: sum(row[key] for row in rows) for key in ('trials', 'calls', 'estimate', 'bound')}}
    print(f"{'file':<22} {'model':<28} {'trials':>6} {'calls':>6} {'estimate USD':>12} {'bound USD':>9}")
    for row in rows + [total]:
        print(f"{row['file']:<22} {row['model']:<28} {row['trials']:>6} {row['calls']:>6} {row['estimate']:>12.4f} {row['bound']:>9.4f}"
              + ('  re-priced from the pilot (stop rule 5)' if row['repriced'] else ''))
    print(f"estimate x {MARGIN} = {MARGIN * total['estimate']:.4f} USD. Hard stop (rule 6): {HARD_STOP} USD for both rungs together: "
          + ('fits' if MARGIN * total['estimate'] <= HARD_STOP else 'DOES NOT FIT'))


if __name__ == '__main__':
    import sys
    main(sys.argv[1:])
