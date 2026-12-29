"""The stored programs of 26 models for the tasks of CodeAssay (MIT license, github.com/Code-Assay/CodeAssay), and what each program does on the same inputs.

    python studies/g14/pool.py CODEASSAY ARCHIVE old|new OUT [visible|hidden|models|both|six|two|grades]    write OUT (a .json.xz file)

`old` are the tasks before number 200, to choose the settings. `new` are the tasks from 200 on, for the result. Only tasks with plain functions count, see plain().
{task: {'inputs': [text], 'marks': {program: [mark]}, 'runs': {model: [[program, passes the visible tests, is right] for each repeat]}}}. Only programs that pass the visible tests have marks.
The inputs come from the visible tests and changed copies of their calls (visible), from the visible tests and the test files that four models wrote for study G12 (models), or from
these files and changed copies (both). `six` and `two` are `models` with fewer files. These four have only the tasks of study G12. `hidden` is `visible` with the hidden tests: a limit, because nobody has them.
`grades` has only the runs, with no inputs and no container, for the tasks that the others leave out (classes, files and so on).
"""
import csv
import importlib
import json
import lzma
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'g12')]
bank, behave, catch = (importlib.import_module(name) for name in ('bank', 'behave', 'catch'))
FILL = 300  # With changed copies, a task has this number of inputs or more.


def plain(path):
    """A task counts if its reference has only functions, with no class (but its own errors) and nothing async, and if its work is its result: no files, no database, no output and no waiting."""
    text, tests = (path / 'src/solution.py').read_text(), (path / 'tests_public/test_solution.py').read_text()
    outside = r'tmp_path|monkeypatch|capsys|caplog|sqlite3|subprocess|threading|socket|time\.sleep|\bopen\('
    return 'async def' not in text and not re.search(r'^\s*class \w+(?!.*(Error|Exception))', text, re.M) and not re.search(outside, text + tests)


def runs(source, tasks):
    """({task: {model: [[program, passes the visible tests, is right]]}}, {program: (folder, task)}). A program is right if it passes the hidden tests and the stronger suite."""
    unsure, found, place = bank.doubtful(source), {task: {} for task in tasks}, {}
    for own in sorted((source / '.agent_runs').glob('r3-*-std-rep*')):
        model = own.name[3:].split('-std-rep')[0].replace('bridge-', '')
        for row in csv.DictReader((own / 'grades.csv').open()):
            if row['task'] in found and row['task'] not in bank.DROP:
                task, sha = row['task'], row['sha256_attempt1']
                public = row['attempt1_public_pass'] == 'True'
                found[task].setdefault(model, []).append([sha, public, public and row['attempt1_hidden_pass'] == 'True' and (task, sha) not in unsure])
                place[sha] = own.name, task
    return found, place


FEW = {'six': ('gemma4-31b', 'deepseek-v4-flash', 'gpt-oss-120b'), 'two': ('gemma4-31b', 'deepseek-v4-flash')}


def written(way):
    """The test files of study G12: {task: [test file]}. six: the first reply of three testers for each style. two: the first reply of two testers for the style "hunt"."""
    files = {}
    with lzma.open(HERE.parent / 'g12/data/replies.jsonl.xz', 'rt') as file:
        for row in map(json.loads, file):
            task, style, reply = row['id'].split('-')
            if way in FEW and (row['tester'] not in FEW[way] or reply != '0' or way == 'two' and style != 'hunt'):
                continue
            files.setdefault(task, []).append(catch.tests(row['text'], row['end'] == 'length'))
    return files


def main():
    source, archive, part, out, way = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]), (*sys.argv[5:], 'visible')[0]
    files, public = {} if way in ('visible', 'hidden') else written(way), 'tests_hidden' if way == 'hidden' else 'tests_public'
    if way == 'grades':
        rest = [path.name for path in sorted((source / 'tasks/python').glob('task*')) if (int(path.name[4:]) >= 200) == (part == 'new') and path.name not in bank.DROP and not plain(path)]
        with lzma.open(out, 'wt', preset=6) as file:
            json.dump({task: {'inputs': [], 'marks': {}, 'runs': own} for task, own in runs(source, rest)[0].items()}, file)
        return print(len(rest), 'tasks')
    tasks = [path.name for path in sorted((source / 'tasks/python').glob('task*')) if (int(path.name[4:]) >= 200) == (part == 'new') and path.name not in bank.DROP and plain(path) and (way in ('visible', 'hidden') or path.name in files)]
    found, place = runs(source, tasks)
    wanted = {task: [sha for sha, _ in Counter(sha for rows in found[task].values() for sha, public, _ in rows if public).most_common()] for task in tasks}
    tasks = [task for task in tasks if wanted[task]]
    texts = bank.programs(archive, {place[sha] for task in tasks for sha in wanted[task]})
    jobs = [{'first': texts[place[wanted[task][0]]], 'tests': [(source / 'tasks/python' / task / public / 'test_solution.py').read_text(), *files.get(task, [])], 'fill': 0 if way in ('models', *FEW) else FILL,
             'programs': [texts[place[sha]] for sha in wanted[task]], 'seed': task} for task in tasks]
    rows = {task: {'inputs': row['inputs'], 'marks': dict(zip(wanted[task], row['marks'], strict=True)), 'runs': found[task]} for task, row in zip(tasks, behave.run(jobs), strict=True)}
    with lzma.open(out, 'wt', preset=6) as file:
        json.dump(rows, file)
    print(f"{len(rows)} tasks, {sum(len(row['marks']) for row in rows.values())} programs, {sum(len(row['inputs']) for row in rows.values()) / len(rows):.0f} inputs for each task, "
          f"{sum(not row['inputs'] for row in rows.values())} tasks with no input, {sum(not marks for row in rows.values() for marks in row['marks'].values())} programs with no marks")


if __name__ == '__main__':
    main()
