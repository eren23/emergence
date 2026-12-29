"""Who catches whose bugs: four models write tests for programs that they do not see (README.md).

    python studies/g12/catch.py plan                    the calls and the price. No key and no call
    python studies/g12/catch.py ask FOLDER [--stop USD] [--first N]   the calls, for the first N tasks or all. The same command resumes
    python studies/g12/catch.py check FOLDER            the rules for the replies. No key, no call and no container
    python studies/g12/catch.py grade FOLDER            run each test against the programs, in the container. Writes FOLDER/grades.json
    python studies/g12/catch.py result FOLDER           the tables and the tests of README.md
"""
import argparse
import ast
import functools
import importlib
import json
import lzma
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'g10')]
atlas, bench = importlib.import_module('atlas'), importlib.import_module('bench')

# Each author of the bank and the endpoint of the same model as a tester: the model, the tag, the USD per million prompt and reply tokens, and its reasoning.
TESTERS = {
    'gemma4-31b': ('google/gemma-4-31b-it', 'primeintellect/fp8', 0.080, 0.133, 'none'),
    'gpt-oss-120b': ('openai/gpt-oss-120b', 'deepinfra/bf16', 0.037, 0.170, 'low'),  # It cannot turn its reasoning off. The stored programs used low too.
    'deepseek-v4-flash': ('deepseek/deepseek-v4-flash-0731', 'deepinfra/fp8', 0.060, 0.180, 'none'),
    'qwen36-35b': ('qwen/qwen3.6-35b-a3b', 'parasail/fp8', 0.100, 0.900, 'none'),
}
ENDPOINTS = {f'{model}@{name}': name for name, (model, *_) in TESTERS.items()}  # The names for the files of atlas.py.
STYLES = {
    'hunt': 'Write new pytest tests that find a mistake which these tests miss. Think of the inputs where a programmer gets this task wrong.',
    'audit': 'Go through the text of the task rule by rule. For each rule that the tests above do not check, write one new pytest test at its limit.',
}
SAMPLES, REPLY, MOST = 2, 4096, 8  # The replies for each style, the limit of a reply in tokens with its reasoning, and the tests in one file.
WRONG, RIGHT = 3, 2  # The most programs of one author for one task that the tests run against.


@functools.cache
def bank():
    with lzma.open(HERE / 'data/bank.jsonl.xz', 'rt') as file:
        return {row['task']: row for row in map(json.loads, file)}


def prompt(task, style):
    row = bank()[task]
    return f"""You test a Python program that somebody else wrote. You do not see the program. This is its task:

{row['text']}

These tests already pass:

```python
{row['public'].strip()}
```

{STYLES[style]}

- The file runs alone, without the tests above. So repeat each import and each helper that you need. Import the program from src.solution, like the tests above.
- Use only pytest and the standard library, and plain functions with the name test_...
- Write at most {MOST} test functions. Each one checks one thing that the text of the task demands.
- A wrong test is as bad as a missed mistake. Leave a test out if you are not sure of the right result.
- Reply with one block of Python code and no explanation."""


def cells(first=None):
    """The calls, the same for each tester: {id: (task, style)}, the tasks in a random order."""
    tasks = sorted(bank())
    random.Random('G12').shuffle(tasks)
    return {f'{task}-{style}-{number}': (task, style) for task in tasks[:first] for number in range(SAMPLES) for style in STYLES}


def query(name, text, most=REPLY):
    """The call of one tester with this text."""
    model, tag, _, _, effort = TESTERS[ENDPOINTS[name]]
    return {'model': model, 'messages': [{'role': 'user', 'content': text}], 'max_tokens': most, 'temperature': 0.7,
            'extra_body': {'provider': {'order': [tag], 'allow_fallbacks': False, 'require_parameters': True}, 'service_tier': 'default', 'reasoning': {'effort': effort}}}


def request(name, cell):
    return query(name, prompt(*cell))


def line(key, cell, raw):
    choice, usage = raw['choices'][0], raw['usage']
    return {'id': key, 'text': choice['message'].get('content') or '', 'end': choice.get('finish_reason'), 'provider': raw.get('provider'), 'in': usage['prompt_tokens'],
            'out': usage['completion_tokens'], 'reasoning': (usage.get('completion_tokens_details') or {}).get('reasoning_tokens') or 0, 'cost': usage.get('cost') or 0}


async def stub(name, cell):
    """A tester for the dry run: it copies one half of the hidden tests of the task, and adds one wrong test."""
    tests = bank()[cell[0]]['hidden']
    starts = [found.start() for found in re.finditer(r'^(?:@pytest\S* *.*\n)*(?:async )?def test', tests, re.M)] + [len(tests)]
    kept = [tests[a:b] for a, b in zip(starts, starts[1:], strict=False)][list(ENDPOINTS).index(name) % 2::2]
    text = tests[:starts[0]] + ''.join(kept) + '\n\ndef test_wrong():\n    assert False\n'
    return {'provider': 'stub', 'usage': {'prompt_tokens': 1100, 'completion_tokens': 900, 'cost': 0.0001}, 'choices': [{'message': {'content': f'```python\n{text}```'}, 'finish_reason': 'stop'}]}


def tests(reply, cut=False):
    """The test file of a reply. A reply that was cut loses its last function, because a cut can change a number. '' if no test is left."""
    code = atlas.code(reply, r'test_\w+')
    code = code[:max(code.rfind('\ndef '), 0)] if cut else code
    while code:
        try:
            ast.parse(code)
            return code if re.search(r'^def test_', code, re.M) else ''
        except SyntaxError:
            code = code[:max(code.rfind('\ndef '), code.rfind('\n@'), 0)]
    return ''


def check(folder):
    """The rules for the replies of each tester. True if all hold."""
    fine = True
    for name, short in ENDPOINTS.items():
        rows = atlas.rows(folder, name)
        if not rows:
            print(f'{short:20} no reply')
            fine = False
            continue
        used, cut = sum(bool(tests(row['text'], row['end'] == 'length')) for row in rows) / len(rows), sum(row['end'] == 'length' for row in rows) / len(rows)
        places, usd = {row['provider'] for row in rows}, sum(row['cost'] for row in rows) / len(rows)
        _, tag, before, after, _ = TESTERS[short]
        most = sum(row['in'] * before + row['out'] * after for row in rows) / len(rows) / 1e6
        holds = used >= 0.9 and cut <= 0.15 and len(places) == 1 and usd <= 1.1 * most
        fine &= holds
        print(f"{short:20} {len(rows):4} replies, with tests {used:.0%}, cut {cut:.0%}, {sum(row['out'] for row in rows) / len(rows):.0f} tokens, {usd * 1000:.3f} USD for 1,000, "
              f"at {', '.join(map(str, places))}{'' if holds else '   RULE BROKEN'}")
    return fine


def chosen(task):
    """The programs of a task for the tests: for each author up to WRONG wrong ones and RIGHT right ones, the most frequent first."""
    found = []
    for name in TESTERS:
        for right, most in ((False, WRONG), (True, RIGHT)):
            own = [one for one in bank()[task]['programs'] if one['model'] == name and one['right'] is right]
            found += sorted(own, key=lambda one: (-one['times'], one['sha']))[:most]
    return found


def grade(folder):
    """The result of each test file on the reference and on the chosen programs: {tester: {id: {'reference': {test: passed}, sha: {test: passed}}}}."""
    jobs, places = [], []
    for name, short in ENDPOINTS.items():
        for row in atlas.rows(folder, name):
            text, task = tests(row['text'], row['end'] == 'length'), row['id'].split('-')[0]
            if text:
                for sha, code in [('reference', bank()[task]['reference']), *((one['sha'], one['code']) for one in chosen(task))]:
                    jobs.append((code, text))
                    places.append((short, row['id'], sha))
    print(f'{len(jobs)} pairs of a program and a test file', flush=True)
    found = {}
    for (short, key, sha), result in zip(places, bench.run(jobs), strict=True):
        found.setdefault(short, {}).setdefault(key, {})[sha] = result
    (Path(folder) / 'grades.json').write_text(json.dumps(found))


def plan():
    found, total = cells(), 0
    size = sum(len(prompt(*cell)) for cell in found.values()) / 3.6
    for short, (_, tag, before, after, _) in TESTERS.items():
        usd = (size * before + 1100 * len(found) * after) / 1e6
        total += usd
        print(f'  {short} at {tag}: {len(found)} calls, about {usd:.2f} USD')
    print(f'{len(found) * len(TESTERS)} calls, about {total:.2f} USD')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['plan', 'ask', 'check', 'grade', 'result'])
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('--stop', type=float, default=1.5, help='the spend in USD, over all replies in the folder, that ends the calls')
    parser.add_argument('--first', type=int, help='only the first N tasks')
    parser.add_argument('--stub', action='store_true', help='no key and no call: a function gives the replies')
    args = parser.parse_args()
    if args.command == 'plan':
        return plan()
    args.folder.mkdir(parents=True, exist_ok=True)
    if args.command == 'ask':
        call = stub if args.stub else atlas.live(request, 120)
        sys.exit(0 if atlas.ask(args.folder, ENDPOINTS, cells(args.first), args.stop, call, line) else 3)
    if args.command == 'check':
        sys.exit(0 if check(args.folder) else 4)
    if args.command == 'grade':
        return grade(args.folder)
    return importlib.import_module('catch_result').result(args.folder)


if __name__ == '__main__':
    main()
