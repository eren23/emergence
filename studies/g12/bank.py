"""The programs of study G12: stored programs of eight models for the tasks of CodeAssay (MIT license, github.com/Code-Assay/CodeAssay, commit in SOURCE).

    python studies/g12/bank.py CODEASSAY ARCHIVE OUT    read the repository and its program archive, grade each program again, and write OUT (a .jsonl.xz file)

One row for each task: its text, its visible and hidden tests, its reference program, and the programs that pass the visible tests. A program is wrong if it
fails a hidden test. A program that passes them and fails the stronger suite of CodeAssay is not in the bank. The bank keeps the tasks for which one of the four AUTHORS has a wrong program. No code of a program runs outside the container.
"""
import csv
import importlib
import io
import json
import lzma
import re
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
bench = importlib.import_module('bench')

SOURCE = '9daf254942962995886a4dff1979045b0e070724'
AUTHORS = ['gemma4-31b', 'gpt-oss-120b', 'deepseek-v4-flash', 'qwen36-35b']  # The models that also write tests.
OTHERS = ['llama4-maverick', 'mistral-small-32', 'gpt-oss-20b', 'deepseek-v4-pro']  # More programs for the same tests, with no call.
REPEATS = 5
DROP = {'task070': 'the reference fails a visible test with Python 3.12.13'}


def folder(model, repeat):
    return f'r3-{model}-std-rep{repeat}'


def candidates(source):
    """The first programs that pass the visible tests in the stored grades: {(task, model, sha): the stored result of the hidden tests}, and how often each one came."""
    found, count = {}, {}
    for model in AUTHORS + OTHERS:
        for repeat in range(1, REPEATS + 1):
            for row in csv.DictReader((source / '.agent_runs' / folder(model, repeat) / 'grades.csv').open()):
                key = (row['task'], model, row['sha256_attempt1'])
                if row['attempt1_public_pass'] == 'True' and row['task'] not in DROP:
                    found[key] = row['attempt1_hidden_pass'] == 'True'
                    count.setdefault(key, []).append(repeat)
    return found, count


def doubtful(source):
    """The programs {(task, sha)} that fail the stronger hidden tests of CodeAssay (suites/hplus). A program that passes only the first hidden tests is not right for sure."""
    with (source / 'reports/r3_hplus/container_hplus.csv').open() as file:
        return {(row['task'], row['hash']) for row in csv.DictReader(file) if row['suite'] == 'hplus' and row['passed'] == 'False'}


def programs(archive, wanted):
    """The text of the programs {(folder, task)} from the archive, read with no unpacking."""
    found = {}
    with tarfile.open(archive) as tar:
        for member in tar:
            parts = member.name.split('/')
            if len(parts) == 5 and parts[3] == 'attempt1' and (key := (parts[1], parts[4].split('__')[0])) in wanted:
                found[key] = io.TextIOWrapper(tar.extractfile(member), encoding='utf-8').read()
    return found


def description(text):
    """The title and the text of a task, read like scripts/agents/openrouter_agent.py of CodeAssay does it. So a tester sees the text that the author saw."""
    title, text = re.search(r'title:\s*(.+)', text)[1].strip().strip('"\' '), re.search(r'description:\s*(.+)', text, re.S)[1].strip()
    return f'{title}\n{text}'


def main():
    source, archive, out = map(Path, sys.argv[1:])
    (stored, count), unsure = candidates(source), doubtful(source)
    stored = {key: right for key, right in stored.items() if not (right and (key[0], key[2]) in unsure)}
    keep = {task for (task, model, _), right in stored.items() if model in AUTHORS and not right}
    stored = {key: right for key, right in stored.items() if key[0] in keep}
    texts = programs(archive, {(folder(model, count[task, model, sha][0]), task) for task, model, sha in stored})
    task_file = {(task, kind): (source / 'tasks/python' / task / kind).read_text() for task in keep for kind in
                 ('task.yaml', 'src/solution.py', 'tests_public/test_solution.py', 'tests_hidden/test_solution.py')}
    keys = list(stored)
    jobs = [(texts[folder(model, count[task, model, sha][0]), task], task_file[task, f'tests_{kind}/test_solution.py']) for task, model, sha in keys for kind in ('public', 'hidden')]
    grades = [bool(row) and all(row.values()) for row in bench.run(jobs)]
    rows, changed = {}, []
    for at, key in enumerate(keys):
        task, model, sha = key
        public, hidden = grades[2 * at:2 * at + 2]
        if not public or hidden != stored[key]:
            changed.append((*key, public, hidden, stored[key]))
            continue
        row = rows.setdefault(task, {'task': task, 'text': description(task_file[task, 'task.yaml']), 'public': task_file[task, 'tests_public/test_solution.py'],
                                     'hidden': task_file[task, 'tests_hidden/test_solution.py'], 'reference': task_file[task, 'src/solution.py'], 'programs': []})
        row['programs'].append({'model': model, 'sha': sha, 'right': hidden, 'times': len(count[key]), 'code': jobs[2 * at][0]})
    rows = [row for _, row in sorted(rows.items()) if any(not one['right'] and one['model'] in AUTHORS for one in row['programs'])]
    with lzma.open(out, 'wt', preset=9) as file:
        file.writelines(json.dumps(row) + '\n' for row in rows)
    print(f'{len(rows)} tasks, {sum(len(row["programs"]) for row in rows)} programs, {len(changed)} of {len(keys)} programs left out because the grade changed')
    for change in changed[:12]:
        print('  changed:', *change)
    for model in AUTHORS + OTHERS:
        own = [(row['task'], one['right']) for row in rows for one in row['programs'] if one['model'] == model]
        print(f'  {model:20} wrong {sum(not right for _, right in own):4} in {len({task for task, right in own if not right}):3} tasks, right {sum(right for _, right in own):4}')


if __name__ == '__main__':
    main()
