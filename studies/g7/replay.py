"""Study G7-SB (sandbox.md): replay the replies of a population run with each play in the sandbox, and compare the records. No model call.

    .venv/bin/python studies/g7/replay.py run SOURCE FILE --profile NAME --out DIR [--parallel N]
    .venv/bin/python studies/g7/replay.py compare SOURCE DIR

run is `lab run FILE ...` with one change: each model reply is the reply of the same agent in the same trial of SOURCE, in order.
A trial with the arrangement naming:...sb replays the trial of SOURCE with the same task and the arrangement without sb.
compare prints the measures and the verdict of sandbox.md.
"""
import json
import re
import statistics
import sys
import tomllib
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # The lab is at the root of the repository.
from naming import flipped, parse  # noqa: E402


def trials(folder):
    """Each trial of a run folder that ended, with its rows: {(task, arrangement without sb): (trial, rows)}, and (task, arrangement) of
    all trials. The key has no repeat number, so run refuses repeats other than 1."""
    from lab import results
    found = results.load(folder)
    return ({(trial['task'], trial['arrangement'].removesuffix('sb')): (trial, results.rows(Path(folder) / 'trials' / (trial['id'] + '.jsonl')))
             for trial in found if trial['state'] == 'done'}, [(trial['task'], trial['arrangement']) for trial in found])


def run(source, argv):
    from lab import glue
    from lab.__main__ import main
    from lab.local import stub
    config = tomllib.loads(Path(argv[0]).read_text())
    if config['model'] != 'stub' or config['repeats'] != 1:
        raise ValueError(f'{argv[0]}: the replay needs model = "stub" and repeats = 1')
    replies, real = {}, glue.drive
    found, every = trials(source)
    if len(found) != len(every):
        raise ValueError(f'{source}: {len(every) - len(found)} trials did not end, so their replies are not complete')
    for key, (trial, rows) in found.items():
        if trial['class'] != 'scored':
            raise ValueError(f"{source}: the trial {trial['id']} is {trial['class']}, so its replies are not complete")
        for row in rows:
            if row['type'] == 'ModelReply':
                replies.setdefault(key, {}).setdefault(row['agent'], []).append(row['text'])

    async def drive(arrangement, task, model, sandbox, record, *rest):
        queues = {agent: iter(texts) for agent, texts in replies[task.id, 'naming:' + arrangement.name.removesuffix('sb')].items()}
        return await real(arrangement, task, stub(lambda agent, prompt: next(queues[agent])), sandbox, record, *rest)
    glue.drive = drive
    return main(['run', *argv])


def compare(source, folder):
    """Print the trial classes, the plays that the sandbox changed, the records equal to the source, the time of a play and the verdict.
    A play changed if the output of its run is not the word of parse for the reply, or if the run timed out or exited with another code than 0."""
    (first, every), (replayed, keys) = trials(source), trials(folder)
    mine = {(task, arrangement.removesuffix('sb')) for task, arrangement in keys if arrangement.endswith('sb')}
    other = len(mine) < len(keys) or not mine <= set(every)  # Each trial has sb and a trial in the source.
    changed, times, equal, flips, scored, broken, short = [], [], 0, 0, 0, 0, 0
    for key, (trial, rows) in replayed.items():
        words = next((json.loads(row['task'])['words'] for row in rows if row['type'] == 'Start'), None)
        runs, before = {}, len(changed)
        for row in rows:
            if row['type'] == 'Run':
                runs[row['agent']] = row
            elif row['type'] == 'RunResult':
                start = runs.pop(row['agent'])
                times.append(row['time'] - start['time'])
                if row['output'].strip() != parse(start['files']['reply.txt'], words) or row['exit'] != 0 or row['timed_out']:
                    changed.append(f"{trial['id']} {row['agent']} seq {row['seq']}: {row['output'][:60]!r}")
        if trial['class'] == 'scored' and key in first:
            scored += 1
            short += sum(row['type'] == 'Run' for row in rows) != sum(row['type'] == 'ModelReply' for row in rows)
            mine, theirs = json.loads(trial['answer']), json.loads(first[key][0]['answer'])
            equal += mine == theirs
            flips += flipped(mine) != flipped(theirs)
            broken += mine != theirs and len(changed) == before
    classes = Counter(trial['class'] for trial, _ in replayed.values())
    print(f'trials: {len(keys)}, ended: {len(replayed)}, classes: ' + ', '.join(f'{kind} {number}' for kind, number in classes.most_common()))
    print(f'plays in the sandbox: {len(times)}, changed: {len(changed)}', *changed[:20], sep='\n  ')
    print(f'records equal to the source: {equal} of {scored}, flip outcomes changed: {flips}')
    if times:
        print(f'time of a play in the sandbox: median {statistics.median(times):.3f} s, 95th percentile {sorted(times)[int(0.95 * len(times))]:.3f} s')
    lost = len(replayed) - classes['scored']
    stub = sum(trial['class'] != 'scored' and bool(re.search('StopIteration|KeyError', trial['detail'] or '')) for trial, _ in replayed.values())
    causes = [cause for fault, cause in ((other, 'the trials of the folder are not the trials of the source with sb'),
                                         (broken, 'a record differs with no changed play, so the replay did not hold'),
                                         (short, f'{short} scored trials do not have one Run for each ModelReply'),
                                         (stub, f'{stub} trials lost a reply of the replay (StopIteration or KeyError)')) if fault]
    if causes:
        verdict = 'NO VERDICT: ' + '; '.join(causes)
    else:
        verdict = ' and '.join([f'LOST: {lost} trials did not end as scored'] * bool(lost) + [f'CHANGED: {len(changed)} plays'] * bool(changed)) or 'SAME'
    if len(replayed) < len(keys):  # A stop of sandbox.md ended the run. The verdict holds for the trials that ended.
        verdict = f'PARTIAL ({len(replayed)} of {len(keys)} trials ended): ' + verdict
    if len(keys) < len(every):  # The fallback of sandbox.md, or a file with fewer trials than the source.
        verdict = f'SUBSET ({len(keys)} of {len(every)} trials of the source): ' + verdict
    print('verdict: ' + verdict)
    return verdict


if __name__ == '__main__':
    command, source, *rest = sys.argv[1:]
    raise SystemExit(run(source, rest) if command == 'run' else 0 if compare(source, rest[0]) == 'SAME' else 1)
