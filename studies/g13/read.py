"""Who reads the rules right: models turn the same rule text into a function, Z3 compares the functions, and one case settles a difference (README.md).

    python studies/g13/read.py plan                      the calls and the price. No key and no call
    python studies/g13/read.py choose FOLDER --stop USD  eight models read 36 texts. The rules of README.md pick the four models, the instruction and the texts of the study
    python studies/g13/read.py ask FOLDER --stop USD     the four models read the other texts, and Z3 compares the readings
    python studies/g13/read.py settle FOLDER --stop USD  each model works out the cases where two readings differ
    python studies/g13/read.py result FOLDER             the tables and the tests of README.md. No key and no call

The same command resumes. The limit counts all replies in the folder. Exit codes: 3 the calls ended early, 4 a rule of README.md is broken, 5 the limit is reached.
"""
import argparse
import importlib
import itertools
import json
import random
import re
import statistics
import sys
import textwrap
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'g10'), str(HERE.parent / 'g12')]
atlas, box, catch = (importlib.import_module(name) for name in ('atlas', 'box', 'catch'))

# Eight models of eight makers: the model, the endpoint at OpenRouter, and the USD per million prompt and reply tokens. All of them work with no reasoning.
CANDIDATES = {
    'haiku-5.5': ('anthropic/claude-haiku-5.5', 'anthropic', 0.10, 0.50),
    'gpt-6-luna': ('openai/gpt-6-luna', 'openai', 0.10, 0.50),
    'gemma4-31b': ('google/gemma-4-31b-it', 'primeintellect/fp8', 0.09, 0.15),
    'deepseek-v4.1-flash': ('deepseek/deepseek-v4.1-flash-1214', 'pareto-inference/fp8', 0.055, 0.22),
    'qwen4-35b': ('qwen/qwen4-35b-a3b', 'venice/fp8', 0.02, 0.15),
    'hy4.1-flash': ('tencent/hy4.1-flash', 'tencent/fp8', 0.035, 0.14),
    'nemotron-3.5': ('nvidia/nemotron-3.5-lightning', 'coreweave/bf16', 0.05, 0.16),
    'inkling-2-mini': ('thinkingmachines/inkling-2-mini', 'primeintellect/fp4', 0.06, 0.24),
}
ENDPOINTS = {f'{model}@{name}': name for name, (model, *_) in CANDIDATES.items()}  # The names for the files of atlas.py.
RULES = {row['id']: row for row in map(json.loads, (HERE / 'data/rules.jsonl').read_text().splitlines())}
STYLES = {
    'direct': 'Reply with one block of Python code and no explanation.',
    'steps': 'First go through the sections one by one, in one short sentence each. Then give one block of Python code.',
}
FIRST, TEAM, SAMPLES, REPLY, CASES = 6, 4, 3, 4096, 4  # The texts of each level for `choose`, the models of the study, their readings of a text, the limit of a reply in tokens, and the most cases of a text.
SPANS, AIM, TEXTS = ((1, 2, 3, 4), (2, 3, 4, 5), (3, 4, 5, 6)), 0.60, (25, 40)  # The levels that the study can have, the share of right readings that it looks for, and its fewest and most texts of a level.
SPEND = 0.9  # The share of the limit that the study plans to use. The rest is for longer replies.
CLEAR, CUT, WHOLE = 0.85, 0.05, 0.95  # The rules for a model: the least share of clear readings, the most of cut replies and of replies with reasoning, and the least share of replies that came.
EASY, HARD, TOP = 0.80, 0.25, 0.98  # The limits for the share of right readings: the mean of the four models, and the best one.


def facts(row):
    """What a program knows of a case, as a list for the prompt."""
    for name, about in row['about'].items():
        yield f'- {name}: True if {about[0]}, False if {about[1]}' if isinstance(about, list) else f"- {name}: {about} (a whole number, {row['fields'][name][0]} to {row['fields'][name][1]})"


def prompt(rule, style):
    row = RULES[rule]
    return f"""Here are the rules for the {row['result']}:

{row['text']}

A program knows these facts of a case:

{chr(10).join(facts(row))}

Write this function. It returns the {row['result']} in euros, a whole number, for each possible case:

def decide({', '.join(row['fields'])}):

- Follow the text exactly. Do not add a rule that the text does not have.
- Use only assignments, if / elif / else, return, and / or / not, comparisons, + - * //, min and max. No loop, no import and no second function.
- The only values are whole numbers, True and False. Do not use text or None as a value.
- {STYLES[style]}"""


def question(rule, case):
    """One case for a model. It does not see a reading, and not that there is a difference."""
    row = RULES[rule]
    lines = '\n'.join(f'- {about[not case[name]]}' if isinstance(about, list) else f'- {about}: {case[name]}' for name, about in row['about'].items())
    return f"""Here are the rules for the {row['result']}:

{row['text']}

This is one case:

{lines}

What is the {row['result']} in this case? Go through the sections one by one, in one short sentence each. End with one line of this form, with a whole number of euros:
Answer: NUMBER"""


def code(text):
    """The last block of a reply that has the function, because a model can correct a first draft."""
    blocks = [block for block in re.findall(r'```[ \t]*\w*[ \t]*\n(.*?)(?:```|\Z)', text, re.S) if 'def decide(' in block]
    return textwrap.dedent(blocks[-1]) if blocks else atlas.code(text, 'decide')


def answer(text):
    """The number after the last "Answer:" of a reply to `question`, or None. If a sum is there, its result counts."""
    lines = re.findall(r'answer\W*:[\s*]*(.*)', text, re.I) or re.findall(r'answer\b(.*)', text, re.I)
    found = re.search(r'-?\d+', lines[-1].split('=')[-1]) if lines else None
    return int(found[0]) if found else None


def cells(study=None):
    """The readings, the same for each model: {id: (rule, style)}. With the content of chosen.json, the texts of the study. With none, the first texts of each level, in both styles."""
    first, last, levels = (FIRST, FIRST + study['texts'], study['levels']) if study else (0, FIRST, SPANS[0] + SPANS[-1])
    rules = [name for name, row in RULES.items() if first <= int(name[-2:]) < last and row['level'] in levels]
    random.Random('G13').shuffle(rules)
    return {f'{rule}-{one}-{number}': (rule, one) for rule in rules for number in range(SAMPLES if study else 1) for one in ([study['style']] if study else STYLES)}


def compare(folder, names):
    """For each text, the class of each reading, and the cases for `settle`: {rule: {'class': {model: {id: class or None}}, 'why': {id: text}, 'cases': [[case, results]]}}.
    Class 0 has the right meaning, and None is a reading that is not a clear rule. The results are the results of each class."""
    found, result = {}, {}
    for endpoint in names:
        for row in atlas.rows(folder, endpoint):
            found.setdefault(row['id'].split('-')[0], []).append((ENDPOINTS[endpoint], row['id'], code(row['text'])))
    jobs = [{'fields': RULES[rule]['fields'], 'codes': [RULES[rule]['meaning'], *(text for *_, text in own)]} for rule, own in found.items()]
    for (rule, own), row in zip(found.items(), box.run(jobs), strict=True):
        classes = {ENDPOINTS[endpoint]: {} for endpoint in names}
        for (name, reading, _), number in zip(own, row['class'][1:], strict=True):
            classes[name][reading] = number
        result[rule] = {'class': classes, 'why': {' '.join(own[int(at) - 1][:2]): why for at, why in row['why'].items()}, 'cases': chosen(row['class'][1:], row['cases'])}
    (folder / 'classes.json').write_text(json.dumps(result))
    return result


def chosen(classes, cases):
    """Up to CASES cases. Each one is the case that tells the most pairs of readings apart that the cases before it do not tell apart."""
    left = {(a, b) for a, b in itertools.combinations(sorted({one for one in classes if one is not None}), 2)}
    weight, kept = {pair: classes.count(pair[0]) * classes.count(pair[1]) for pair in left}, []
    while left and len(kept) < CASES:
        best = max(cases, key=lambda row: sum(weight[a, b] for a, b in left if row[1][a] != row[1][b]))
        left -= {(a, b) for a, b in left if best[1][a] != best[1][b]}
        kept.append(best)
    return kept


def key(rule, case):
    """The id of a case has the case in it, so an answer can never count for another case."""
    return f'{rule}-case-{zlib.crc32(json.dumps(case).encode()):08x}'


def disputes(folder):
    """The calls of `settle`, the same for each model: {id: (rule, case, results)}."""
    return {key(rule, case[0]): (rule, *case) for rule, row in json.loads((folder / 'main/classes.json').read_text()).items() for case in row['cases']}


def request(endpoint, cell):
    """The call for a reading or a case. It has no temperature, because two of the models do not take one."""
    model, tag, _, _ = CANDIDATES[ENDPOINTS[endpoint]]
    return {'model': model, 'messages': [{'role': 'user', 'content': question(*cell[:2]) if len(cell) == 3 else prompt(*cell)}], 'max_tokens': REPLY,
            'extra_body': {'provider': {'order': [tag], 'allow_fallbacks': False, 'require_parameters': True}, 'service_tier': 'default', 'reasoning': {'effort': 'none'}}}


async def stub(endpoint, cell):
    """A model for the dry run. A later model of the list makes more mistakes: it changes one number of the function, or it adds 1 to the answer of a case."""
    place, rng = list(ENDPOINTS).index(endpoint), random.Random(f'{endpoint}{cell[:2]}{random.random()}')
    wrong = rng.random() < 0.3 + 0.05 * place
    text = f'Section 1 fits. Answer: {cell[2][0] + wrong}' if len(cell) == 3 else '```python\n' + re.sub(
        r'price < (\d+)', lambda found: f'price < {int(found[1]) + 20 + wrong * place}' if wrong else found[0], RULES[cell[0]]['meaning']) + '\n```'
    return {'provider': 'stub', 'usage': {'prompt_tokens': 1000, 'completion_tokens': 600, 'cost': 0.0001}, 'choices': [{'message': {'content': text}, 'finish_reason': 'stop'}]}


def calls(folder, part, names, todo, stop, call):
    """Make the calls of one part, with one limit for all parts. True if no call is missing."""
    own = folder / part
    own.mkdir(parents=True, exist_ok=True)
    return atlas.ask(own, names, todo, stop - atlas.spent(folder) + atlas.spent(own), call or atlas.live(request, 120), catch.line)


def quality(folder, endpoint, found, wanted):
    """The rules for the replies of one model to some cells: (all hold, the share of right readings)."""
    rows, name = [row for row in atlas.rows(folder, endpoint) if row['id'] in wanted], ENDPOINTS[endpoint]
    classes = [number for row in found.values() for reading, number in row['class'][name].items() if reading in wanted]
    if not rows:
        print(f'{name:20} no reply')
        return False, 0.0
    clear, right = sum(number is not None for number in classes) / len(classes), classes.count(0) / len(classes)
    cut, places, usd = statistics.fmean(row['end'] == 'length' for row in rows), {row['provider'] for row in rows}, statistics.fmean(row['cost'] for row in rows)
    _, _, before, after = CANDIDATES[name]
    thinks = statistics.fmean(row['reasoning'] > 0 for row in rows)
    holds = len(rows) >= WHOLE * len(wanted) and clear >= CLEAR and max(cut, thinks) <= CUT and len(places) == 1 and usd <= 1.1 * statistics.fmean(row['in'] * before + row['out'] * after for row in rows) / 1e6
    print(f"{name:20} {len(rows):4} replies, right {right:4.0%}, clear {clear:4.0%}, cut {cut:3.0%}, reasoning {thinks:3.0%}, {statistics.fmean(row['out'] for row in rows):5.0f} tokens, "
          f"{usd * 1000:.3f} USD for 1,000, at {', '.join(map(str, places))}{'' if holds else '   does not fit'}")
    return holds, right


def choose(folder, stop):
    """The rules of README.md for the models, the instruction and the texts of the study. Writes FOLDER/chosen.json. True if the study can go on."""
    own, options = folder / 'choose', []
    found, spent = compare(own, list(ENDPOINTS)), atlas.spent(folder)
    for style in STYLES:
        print(f'instruction "{style}":')
        checked = {endpoint: quality(own, endpoint, found, {key for key, cell in cells().items() if cell[1] == style}) for endpoint in ENDPOINTS}
        good = {endpoint: right for endpoint, (holds, right) in checked.items() if holds}
        names = sorted(good, key=good.get, reverse=True)[:TEAM]
        options += [(statistics.fmean(map(good.get, names)), style, names)] if len(names) == TEAM else []
    if not options:
        print(f'STOP: fewer than {TEAM} models fit')
        return False
    _, style, names = max(options)

    def right(some, levels):
        return statistics.fmean(row['class'][ENDPOINTS[name]].get(f'{rule}-{style}-0') == 0 for rule, row in found.items() if RULES[rule]['level'] in levels for name in some)

    def fine(levels):
        return right(names, levels) <= EASY and max(right([name], levels) for name in names) <= TOP
    levels = min(filter(fine, SPANS) if any(map(fine, SPANS)) else SPANS, key=lambda some: abs(right(names, some) - AIM))
    cost = {one: sum(statistics.fmean(row['cost'] for row in atlas.rows(own, name) if f'-{one}-' in row['id'] and int(row['id'][4]) in levels) for name in names) for one in STYLES}
    cases = statistics.fmean(len(row['cases']) for rule, row in found.items() if RULES[rule]['level'] in levels)
    usd = len(levels) * (SAMPLES * cost[style] + cases * cost['direct'])  # For one text of each level. A case has a shorter reply than a function.
    texts = min(TEXTS[1], int((SPEND * stop - spent) / usd))
    share, best = right(names, levels), max(right([name], levels) for name in names)
    print(f"The study: {', '.join(ENDPOINTS[name] for name in names)}, instruction \"{style}\", levels {levels[0]} to {levels[-1]} with {texts} texts each, "
          f"{share:.0%} right, the best model {best:.0%}, about {spent + texts * usd:.2f} USD in total")
    (folder / 'chosen.json').write_text(json.dumps({'models': names, 'style': style, 'levels': levels, 'texts': texts}))
    for broken, words in ((not fine(levels), 'the texts are too easy'), (share < HARD, 'the texts are too hard'), (texts < TEXTS[0], 'the limit is too low for enough texts')):
        if broken:
            print(f'STOP: {words}')
            return False
    return True


def plan():
    """The price for the four cheapest and the four most expensive models."""
    def usd(found, name):
        _, _, before, after = CANDIDATES[name]
        return sum(len(prompt(*cell)) / 4 * before + 900 * after for cell in found.values()) / 1e6
    first, study = cells(), cells({'style': 'steps', 'levels': SPANS[-1], 'texts': TEXTS[1]})
    prices = sorted(usd(study, name) for name in CANDIDATES)
    print(f'{len(first) * len(CANDIDATES)} calls to choose the models, about {sum(usd(first, name) for name in CANDIDATES):.2f} USD')
    print(f'up to {len(study) * TEAM} readings, {sum(prices[:TEAM]):.2f} to {sum(prices[-TEAM:]):.2f} USD, and about as many cases for the same price or less')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['plan', 'choose', 'ask', 'settle', 'result'])
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('--stop', type=float, default=1.0, help='the spend in USD, over all replies in the folder, that ends the calls')
    parser.add_argument('--stub', action='store_true', help='no key and no call: a function gives the replies')
    args = parser.parse_args()
    if args.command == 'plan':
        return plan()
    if args.command == 'result':
        return importlib.import_module('read_result').result(args.folder)
    folder, call = args.folder, stub if args.stub else None
    if args.command == 'choose':
        calls(folder, 'choose', list(ENDPOINTS), cells(), args.stop, call)
        whole = sum(len(atlas.rows(folder / 'choose', endpoint)) >= WHOLE * len(cells()) for endpoint in ENDPOINTS)
        if atlas.spent(folder) >= args.stop or whole < 6:  # One or two models with missing replies do not fit. With more of them, the cause is the network.
            sys.exit(5 if atlas.spent(folder) >= args.stop else 3)
        sys.exit(0 if choose(folder, args.stop) else 4)
    study = json.loads((folder / 'chosen.json').read_text())
    part, todo = ('main', cells(study)) if args.command == 'ask' else ('cases', disputes(folder))
    if not calls(folder, part, study['models'], todo, args.stop, call):
        sys.exit(5 if atlas.spent(folder) >= args.stop else 3)
    if args.command == 'ask':
        found = compare(folder / 'main', study['models'])
        for endpoint in study['models']:
            quality(folder / 'main', endpoint, found, todo)


if __name__ == '__main__':
    main()
