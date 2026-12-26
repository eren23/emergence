"""Give the results of study G7 again from its records in data/, with no model key and no model call. Python 3.12 is enough.

    python studies/g7/reproduce.py            the checks and the flip table of each run
    python studies/g7/reproduce.py --full     also analysis.py on the main study, compared with data/analysis.txt

1. The SHA-256 of each data file.
2. The main study (main.tar.xz: each prompt and each reply of its probe and its population). The code of the lab plays each trial again
   with the recorded replies. Each prompt and each result must be equal to the recorded one, so the flips follow from the replies.
3. The flip rates and the critical mass c50 of each run (records.jsonl.xz: one result for each trial), against the published c50.
The Inspect logs are not in data/. They hold the provider, the reasoning tokens and the finish reason of each call. So --full does not
compare the two lines that count these calls, and its count of cut replies is always 0.
"""
import argparse
import asyncio
import contextlib
import hashlib
import io
import json
import lzma
import sys
import tarfile
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]  # This folder, and the lab at the root of the repository.
import analysis  # noqa: E402
import naming  # noqa: E402
import simulate  # noqa: E402
from lab import results, tasks  # noqa: E402
from lab.drive import drive  # noqa: E402

DATA = HERE / 'data'
SHA256 = {'analysis.txt': '4d177c7ef3ae6f64a871901c99950f42e81dcc0c8e30a0ab323cc93669f58229',
          'main.tar.xz': 'a741cd97200518e359362fc614020f06403798a6ba5e39ae76bdabfe5589c6bf',
          'records.jsonl.xz': '99b44ff28ad74553c47eac02291ead8438e591c26d3f7424e7d97780fd8b263b'}
PUBLISHED = {'main': 3.29, 'repeat': 3.29, 'n50': 8.00, 'n100': 18.00, 'n200': 36.00, 'model2': 4.20}  # c50 within 30 rounds (study-report-g7.md).


def replay(folder):
    """Play each trial of the run folder again with its recorded replies. Return the results by (task, arrangement) and the count of calls."""
    tasks.EXTRA['naming'] = naming
    settings, rows, found, count = results.manifest(folder)['experiment'], {task.id: task for task in tasks.load('naming')}, {}, 0
    for trial in results.load(folder):
        texts = {}
        for row in results.rows(folder / 'trials' / f"{trial['id']}.jsonl"):
            if row['type'] in ('CallModel', 'ModelReply'):
                texts.setdefault(row['agent'], []).append(row['prompt' if row['type'] == 'CallModel' else 'text'])
        recorded = {agent: iter(list(zip(said[::2], said[1::2], strict=True))) for agent, said in texts.items()}

        async def model(agent, prompt, max_tokens):
            asked, reply = next(recorded[agent], (None, ''))
            if prompt != asked:
                raise ValueError(f"{trial['id']}: the code asks {agent} another prompt than the recorded one")
            return reply, 1, None
        make = getattr(naming, trial['arrangement'].removeprefix('naming:'))
        arrangement, task = make(calls=settings['calls'], tokens=settings['tokens']), rows[trial['task']]
        answer = tasks.select(task, asyncio.run(drive(arrangement, task, model, None, lambda row: None)))
        if json.loads(answer or 'null') != json.loads(trial['answer']) or any(next(left, None) for left in recorded.values()):
            raise ValueError(f"{trial['id']}: the recorded replies do not give the recorded result")
        found[trial['task'], trial['arrangement']], count = json.loads(answer), count + sum(map(len, texts.values())) // 2
    return found, count


def table(runs):
    """Print the flip rates and c50 of each run. Return the runs whose c50 is not the published one."""
    for name, records in runs.items():
        rates, live = analysis.rates(records), [naming.flipped(record) for record in records if not record['feedback']]
        n, mass = records[0]['n'], simulate.c50(rates)
        print(f"{name}: {records[0]['model'].split('/')[-1]}, N = {n}, {len(records)} trials"
              + (f', c50 {analysis.number(mass)} (published {PUBLISHED[name]:.2f}), {(mass or 0) / n:.1%} of N' if name in PUBLISHED else ''))
        print(f"  flip rate {'with recorded partner words (yoked)' if records[0]['feedback'] == 'yoked' else 'with feedback'}: " + ', '.join(f'c {c}: {rate:.2f}' for c, rate in rates.items())
              + (f'. Without feedback: {sum(live)} of {len(live)} trials' if live else ''))
    return [name for name, mass in PUBLISHED.items() if analysis.number(simulate.c50(analysis.rates(runs[name]))) != f'{mass:.2f}']


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--full', action='store_true', help='also run analysis.py on the main study (about 10 minutes)')
    args = parser.parse_args(argv)
    if wrong := [name for name, digest in SHA256.items() if hashlib.sha256((DATA / name).read_bytes()).hexdigest() != digest]:
        raise ValueError(f'the SHA-256 is not the recorded one: {", ".join(wrong)}')
    runs = {}
    for line in lzma.decompress((DATA / 'records.jsonl.xz').read_bytes()).decode().splitlines():
        record = json.loads(line)
        runs.setdefault(record.pop('run'), []).append(record)
    with tempfile.TemporaryDirectory() as root:
        with tarfile.open(DATA / 'main.tar.xz') as archive:
            archive.extractall(root, filter='data')
        probe, population = Path(root, 'probe-main-mid'), Path(root, 'main-mid')
        (_, probed), (played, calls) = replay(probe), replay(population)
        if list(played.values()) != [{key: value for key, value in record.items() if key != 'model'} for record in runs['main']]:
            raise ValueError('main.tar.xz and records.jsonl.xz do not have the same results of the main study')
        print(f'main study: {probed} calls of the probe and {calls} calls of the {len(played)} trials give the recorded prompts and results again\n')
        if wrong := table(runs):
            raise ValueError(f'c50 is not the published one: {", ".join(wrong)}')
        if args.full:
            print('\nanalysis.py runs now, for about 10 minutes', flush=True)
            simulate.log_calls = lambda folder: iter(())  # data/ has no Inspect log, so do not import Inspect.
            with contextlib.redirect_stdout(io.StringIO()) as output:
                analysis.main([str(probe), str(population)])
            new, old = ([line for line in text.splitlines() if ' calls, providers ' not in line]
                        for text in (output.getvalue(), (DATA / 'analysis.txt').read_text()))
            print(*new, sep='\n')
            if new != old:
                raise ValueError(f'{sum(a != b for a, b in zip(new, old)) + abs(len(new) - len(old))} lines differ from data/analysis.txt')
            print(f'\nequal to data/analysis.txt: {len(new)} lines')
    print('\nOK')


if __name__ == '__main__':
    main(sys.argv[1:])
