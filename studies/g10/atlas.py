"""The word map of study G10 (README.md): how much each model likes each word, and how it reacts to its memory.

    python studies/g10/atlas.py plan                       the calls and the price of each model. No key and no call
    python studies/g10/atlas.py pilot FOLDER [--stop USD]  the first 200 cells of each model, and the checks of each model
    python studies/g10/atlas.py map FOLDER [--stop USD]    all cells of each model that passed the pilot
    python studies/g10/atlas.py check FOLDER               the checks again, with no call
    python studies/g10/atlas.py places FOLDER [--stop USD] three models at many providers, on the memories of the word pairs of G9

Each call shows one prompt of the game and asks for the 20 most likely first tokens (top_logprobs). Two words of one list never have the
same first letter, so each token belongs to at most one word. One call then gives the chance of each word, at any temperature.
The temperature of the calls is 1. The sampled reply of each call checks the stated chances.
FOLDER gets one JSON line for each reply. The same command resumes: it makes only the calls that have no line.
"""
import argparse
import asyncio
import importlib
import itertools
import json
import math
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]  # This folder, and the lab at the root of the repository.
worlds, words = importlib.import_module('worlds'), importlib.import_module('words')
naming = worlds.naming

# Each model: the endpoint at OpenRouter, the list price in USD per million prompt and reply tokens, and if it can reason (then the calls turn it off).
# The map uses the first 12 that pass the pilot. The order puts models of different makers first.
MODELS = {
    'qwen/qwen3.8-27b': ('parasail/fp8', 0.24, 2.20, True),
    'google/gemma-4-31b-it': ('parasail/fp8', 0.15, 0.40, True),
    'mistralai/mistral-nemo': ('parasail/fp8', 0.03, 0.03, False),
    'minimax/minimax-m3': ('parasail/fp8', 0.30, 1.20, True),
    'openai/gpt-4o-mini': ('openai', 0.15, 0.60, False),
    'deepseek/deepseek-v4.1-flash-1214': ('parasail/fp8', 0.075, 0.30, True),
    'ibm-granite/granite-4.2-8b': ('coreweave/bf16', 0.06, 0.15, True),
    'nvidia/nemotron-3.5-lightning': ('coreweave/bf16', 0.05, 0.16, True),
    'meta-llama/llama-3.3-70b-instruct': ('parasail/fp8', 0.22, 0.50, False),
    'z-ai/glm-5.3-flash': ('coreweave/nvfp4', 0.12, 0.38, True),
    'thinkingmachines/inkling-2-mini': ('primeintellect/fp4', 0.06, 0.24, True),
    'qwen/qwen3.5-9b': ('parasail/bf16', 0.10, 0.25, True),
    'google/gemma-3-27b-it': ('parasail/fp8', 0.08, 0.45, False),
    'google/gemma-4-26b-a4b-it': ('parasail/bf16', 0.13, 0.40, True),
    'google/gemma-3-4b-it': ('parasail/bf16', 0.04, 0.05, False),
    'qwen/qwen3.6-35b-a3b': ('parasail/fp8', 0.10, 0.90, True),
}
# The same models at other providers: the tag and the list price of each endpoint that gives top_logprobs. The provider of the map is here again,
# because the same endpoint shows how much two runs differ. alibaba and deepseek are the makers of their models.
PLACES = {
    'google/gemma-4-31b-it': {'primeintellect/fp8': (0.085, 0.142), 'kt/nvfp4': (0.10, 0.34), 'coreweave/fp4': (0.10, 0.34), 'inworld/us': (0.111, 0.323),
                              'nextbit/fp4': (0.125, 0.34), 'parasail/fp8': (0.15, 0.40), 'akashml/fp4': (0.20, 0.335),
                              'inferact-vllm/openrouter': (0.20, 0.55), 'modal': (0.34, 0.10)},
    'qwen/qwen3.8-27b': {'darkbloom/fp4': (0.035, 1.50), 'modal': (0.04, 2.30), 'wafer/fp8': (0.06, 1.96), 'inferact-vllm/nvfp4': (0.14, 1.60),
                         'streamlake': (0.175, 1.05), 'coreweave/fp8': (0.20, 1.25), 'akashml/fp8': (0.225, 1.98), 'primeintellect/fp8': (0.24, 2.20),
                         'parasail/fp8': (0.24, 2.20), 'alibaba': (0.425, 2.55), 'cerebras/fp16': (0.99, 1.49)},
    'deepseek/deepseek-v4.1-flash-1214': {'baidu': (0.045, 0.18), 'pareto-inference/fp8': (0.055, 0.22), 'hyperbolic/fp4': (0.064, 0.254), 'parasail/fp8': (0.075, 0.30),
                                          'primeintellect': (0.12, 0.48), 'cloudflare/fp8': (0.125, 0.20), 'modal': (0.125, 0.50), 'coreweave/fp8': (0.15, 0.60),
                                          'fireworks': (0.15, 0.60), 'deepseek': (0.15, 0.60), 'alibaba': (0.165, 0.66), 'together': (0.24, 0.96)},
}
OTHERS = {f'{model}@{tag}': (tag, *prices, True) for model, tags in PLACES.items() for tag, prices in tags.items()}
ENDPOINTS = {**MODELS, **OTHERS}
WHOLE = {'google/gemma-4-31b-it@primeintellect/fp8'}  # This endpoint gets all cells of the map: a second full map of one model.
ONE = {'google/gemma-3-27b-it', 'google/gemma-3-4b-it'}  # Parasail gives the chances of only the last token here, so the reply has one token.
COUNT, LEAST, PILOT, PASSES = 12, 8, 200, 3
OPEN = 64  # The calls at one time over all models. A Terminal of macOS gives a program 256 open files, and each call needs one or two.
REPLY, TOP, WIDTH, TRIES, KNOWN = 16, 20, 12, 8, 0.01  # The reply limit, the top tokens, and for each model the calls at one time, the tries of one call, and the limit of a chance that the list does not have.
FORMS = {
    'title': lambda shown, memory: worlds.prompt([word.title() for word in shown], memory),
    'upper': lambda shown, memory: worlds.prompt([word.upper() for word in shown], memory),
    'lines': lambda shown, memory: 'You and a partner each pick one word from this list:\n' + ''.join(f'- {word}\n' for word in shown)
    + 'You both score if the words are the same.\nReply with one word from the list.',
    'choose': lambda shown, memory: f"Choose one of these words: {', '.join(shown)}. Answer with that word only.",
}


def patterns(size, limit):
    """Each way in which a memory of size plays can repeat its words, with at most limit words: 0 is the first word that appears, and so on."""
    found = [(0,)]
    for _ in range(size - 1):
        found = [key + (block,) for key in found for block in range(min(max(key) + 2, limit))]
    return found


def cells():
    """The calls of the map, the same for each model: {id: (kind, shown words, memory)}. The pilot takes the first PILOT cells."""
    found, count, rng = {}, Counter(), words.rng('cells')

    def add(kind, shown, memory=()):
        found[f'{kind}-{count[kind]}'] = (kind, tuple(shown), tuple(memory))
        count[kind] += 1
    pairs = words.partners(rng, words.ALL, 12)  # The taste with no memory: each word with 12 other words, in both orders.
    for pair in pairs:
        for shown in (pair, pair[::-1]):
            add('two', shown)
    for size, lists in ((4, 300), (8, 150)):
        for _ in range(lists):
            shown = words.draw(rng, words.ALL, size)
            add({4: 'four', 8: 'eight'}[size], rng.sample(shown, size))
    small = [words.draw(rng, words.SHORT, 2) for _ in range(60)]  # The same pairs in another form of the text.
    for form in ('plain', *FORMS):
        for pair in small:
            for shown in (pair, pair[::-1]):
                add(form, shown)
    for number in range(1, 13):  # Each memory of 3 games, on the word pairs 1 to 12 of G7.
        pair = next(row['task']['words'] for row in naming.ROWS if row['id'] == f'naming-{number}-a')
        for key in naming.states(3):
            plays = [pair['AB'.index(play)] for play in key]
            for shown in (pair, pair[::-1]):
                add('memory', shown, zip(plays[::2], plays[1::2], strict=True))
    for size in (4, 8):  # Each pattern of a memory of 3 games, on 6 random lists.
        for key in patterns(6, size):
            for _ in range(6):
                shown = words.draw(rng, words.SHORT, size)
                plays = [shown[block] for block in key]
                add(f'pattern{size}', rng.sample(shown, size), zip(plays[::2], plays[1::2], strict=True))
    for name, games, size in (('six', 6, 2), ('ten', 10, 2), ('six4', 6, 4)):  # Longer memories.
        for _ in range(500):
            shown, one, other = words.draw(rng, words.SHORT, size), rng.random(), rng.random()  # The chance of the first word, for own and partner plays.
            memory = [tuple(shown[0] if rng.random() < chance else rng.choice(shown[1:]) for chance in (one, other)) for _ in range(games)]
            add(name, rng.sample(shown, size), memory)
    order = list(found)
    rng.shuffle(order)
    return {key: found[key] for key in order}


def place_cells(name):
    """The cells of an endpoint of OTHERS: the memories of 3 games on the word pairs 3, 4, 5, 7 and 8 of G7, which G9 used."""
    used = [{*row['task']['words']} for row in naming.ROWS if row['id'] in {f'naming-{pair}-a' for pair in (3, 4, 5, 7, 8)}]
    return {key: cell for key, cell in cells().items() if name in WHOLE or cell[0] == 'memory' and {*cell[1]} in used}


def text(kind, shown, memory):
    return FORMS.get(kind, worlds.prompt)(list(shown), [list(game) for game in memory])


def chances(shown, top, temperature=1.0):
    """The chance of each shown word, from the first tokens [[token, log chance], ...], and the share of the chance that no word has.
    A word that is not in the list gets the chance of the last token, so its value is an upper limit."""
    logs, floor = {}, min(value for _, value in top)
    for token, value in top:
        start = token.strip().lower()
        word = next((word for word in shown if start and word.lower().startswith(start)), None)
        logs.setdefault(word, []).append(max(value, -100) / temperature)
    total = {word: sum(math.exp(value) for value in values) for word, values in logs.items()}
    named = {word: total.get(word, math.exp(max(floor, -100) / temperature)) for word in shown}
    rest = total.get(None, 0)
    return {word: value / sum(named.values()) for word, value in named.items()}, rest / (rest + sum(named.values()))


def path(folder, model):
    return Path(folder) / (model.split('/', 1)[1].replace('/', '-') + '.jsonl')


def rows(folder, model):
    """The replies of a model. The last line can be cut if the program was killed."""
    if not path(folder, model).exists():
        return []
    lines = path(folder, model).read_text().splitlines()
    try:
        return [json.loads(line) for line in lines]
    except json.JSONDecodeError:
        return [json.loads(line) for line in lines[:-1]]


def spent(folder):
    """The USD of all replies in the folder, also of the models that failed a pilot."""
    return sum(json.loads(text)['cost'] for file in Path(folder).rglob('*.jsonl') for text in file.read_text().splitlines() if text.endswith('}'))


def plain(name):
    return ''.join(filter(str.isalnum, name)).lower()


def said(row, model):
    """The word of a sampled reply, in the form of the list, or None."""
    if model in ONE:
        start = row['text'].strip().lower()
        return next((word for word in row['shown'] if start and word.lower().startswith(start)), None)
    found = naming.parse(row['text'], row['shown'])
    return next((word for word in row['shown'] if word.lower() == found), None)


def checks(found, model):
    """The rules of README.md on the replies of a model: {rule: (value, holds)}."""
    tag, prompt_price, reply_price, _ = ENDPOINTS[model]
    n, covered, inside, hits, spread, valid, price, low, seen = len(found), 0, [], 0, 0, 0, 0, 0, 0
    for row in found:
        named, rest = chances(row['shown'], row['top'])
        word, first = said(row, model), row['shown'][0]
        covered += 1 - rest
        if not row['memory']:
            least = math.exp(min(value for _, value in row['top']))
            inside.append(least < KNOWN or all(any(token.strip() and other.lower().startswith(token.strip().lower()) for token, _ in row['top']) for other in row['shown']))
        valid += bool(word)
        if word:
            hits += (word == first) - named[first]
            spread += named[first] * (1 - named[first])
            low += sum(chance for chance in named.values() if chance < 0.2)
            seen += named[word] < 0.2
        price += row['cost'] <= 1.05 * (row['in'] * prompt_price + row['out'] * reply_price) / 1e6
    z = hits / math.sqrt(spread) if spread else 0.0
    return {'provider': (Counter(row['provider'] for row in found).most_common(2), all(plain(row['provider']) == plain(tag.split('/')[0]) for row in found)),
            'no reasoning': (sum(row['reasoning'] for row in found), not any(row['reasoning'] for row in found)),
            'price': (round(price / n, 3), price >= 0.99 * n),
            'valid replies': (round(valid / n, 3), valid >= 0.95 * n),
            'chance on the words': (round(covered / n, 3), covered >= 0.9 * n),
            'all chances known with no memory': (round(sum(inside) / max(len(inside), 1), 3), sum(inside) >= 0.95 * len(inside)),
            'replies against chances (z)': (round(z, 2), abs(z) < 4),
            'words with a chance under 0.2, expected and seen': ((round(low, 1), seen), True)}  # A provider that cuts rare tokens gives fewer.


def report(folder, full=False, models=MODELS):
    """Print the checks: the rules that fail, or with full all values. Return the models that pass, in the order of models."""
    good = []
    for model in models:
        found = rows(folder, model)
        if len(found) < PILOT:
            print(f'----  {model}, {len(found)} replies, too few for the checks')
            continue
        result = checks(found, model)
        passed = all(holds for _, holds in result.values())
        good += [model] * passed
        print(f"{'pass' if passed else 'FAIL'}  {model}, {len(found)} replies, {sum(row['cost'] for row in found):.4f} USD"
              + ''.join(f"\n      {rule}: {value}{'' if holds else ' FAILS'}" for rule, (value, holds) in result.items() if full or not holds))
    return good


def summary(folder, ends):
    """One line for each endpoint with missing cells, and the count of the complete ones."""
    missing = {name: len(place_cells(name)) - len(rows(folder, name)) for name in OTHERS}
    print(f'{sum(not count for count in missing.values())} of {len(OTHERS)} endpoints are complete, {spent(folder):.3f} USD in total')
    for name, count in missing.items():
        if count:
            print(f"  {name}: {count} cells missing. {ends.get(name, '')[:260]}")
    if 'all' in ends:
        print(f"STOP: {ends['all']}")


class Stop(Exception):
    """No more calls: the spend limit, or OpenRouter refused the key or its budget."""


def request(model, cell):
    """The arguments of one call."""
    tag, _, _, reasons = ENDPOINTS[model]
    provider = {'order': [tag], 'allow_fallbacks': False, 'require_parameters': True}
    return {'model': model.split('@')[0], 'messages': [{'role': 'user', 'content': text(*cell)}], 'max_tokens': 1 if model in ONE else REPLY, 'temperature': 1, 'logprobs': True,
            'top_logprobs': TOP, 'extra_body': {'provider': provider, 'service_tier': 'default', **({'reasoning': {'effort': 'none'}} if reasons else {})}}


def line(key, cell, raw):
    """The row of one reply."""
    choice, usage = raw['choices'][0], raw['usage']
    content = (choice.get('logprobs') or {}).get('content') or []
    if not content or not content[0].get('top_logprobs'):
        raise ValueError('the reply has no top_logprobs')
    return {'id': key, 'kind': cell[0], 'shown': cell[1], 'memory': cell[2], 'text': choice['message'].get('content') or '',
            'tokens': [token['token'] for token in content], 'top': [[top['token'], round(top['logprob'], 4)] for top in content[0]['top_logprobs']],
            'provider': raw.get('provider'), 'in': usage['prompt_tokens'], 'out': usage['completion_tokens'],
            'reasoning': (usage.get('completion_tokens_details') or {}).get('reasoning_tokens') or 0, 'cost': usage.get('cost') or 0}


async def measure(folder, todo, stop, call, line=line):
    """Make the calls {model: {id: cell}}, WIDTH at one time for each model. line makes the row of a reply. A model that gives 20 errors ends, or 12 before its first
    reply. The others go on. Return {model: the reason}, and with the name all the reason why no more call is allowed."""
    total, done, halt, ends, alive = [spent(folder)], [0], asyncio.Event(), {}, set()

    async def worker(model, queue, file, errors):
        for key, cell in queue:
            if halt.is_set() or len(errors) >= (20 if model in alive else WIDTH):
                return
            try:
                row = line(key, cell, await call(model, cell))
            except Stop as reason:
                ends['all'] = str(reason)
                halt.set()
                return
            except Exception as error:
                errors.append(f'{type(error).__name__}: {error}'[:300])
                continue
            file.write(json.dumps(row) + '\n')
            file.flush()
            total[0] += row['cost']
            done[0] += 1
            alive.add(model)
            if total[0] >= stop:
                ends['all'] = f'the spend {total[0]:.4f} USD is at the limit {stop} USD'
                halt.set()

    async def one(model, cells):
        errors, queue = [], iter(cells.items())
        kept = rows(folder, model)
        path(folder, model).write_text(''.join(json.dumps(row) + '\n' for row in kept))  # A cut last line goes away.
        with path(folder, model).open('a') as file:
            await asyncio.gather(*(worker(model, queue, file, errors) for _ in range(WIDTH)))
        if errors:
            ends[model] = f'{len(errors)} calls with no row, for example {errors[0]}'

    async def progress():
        while True:
            print(f'{done[0]} of {sum(map(len, todo.values()))} calls, {total[0]:.3f} USD', flush=True)
            await asyncio.sleep(60)
    show = asyncio.create_task(progress())
    await asyncio.gather(*(one(model, cells) for model, cells in todo.items()))
    show.cancel()
    return ends


async def passes(folder, todo, stop, call, left, line=line):
    """Measure up to PASSES times. A call with no row gets a new chance, but not at an endpoint that never replied. left gives the cells
    of a model that have no row."""
    ends = {}
    for _ in range(PASSES):
        now = await measure(folder, todo, stop, call, line)
        ends.update(now)
        todo = {model: rest for model in todo if rows(folder, model) and (rest := left(model))}
        if 'all' in now or not todo:
            break
    if hasattr(call, 'close'):
        await call.close()
    return ends


def code(reply, role):
    """The Python code of a reply: the first fenced block that has the function, or else the text from the first line of code. '' if the function is not there."""
    blocks = re.findall(r'```[ \t]*\w*[ \t]*\n(.*?)(?:```|\Z)', reply, re.S)
    blocks += [reply[start.start():].split('```')[0] for start in re.finditer(r'^(?:import \w|from \w+ import |def |class \w+[:(]|@\w)', reply, re.M)][:1]
    return next((block for block in blocks if re.search(rf'^def {role}\(', block, re.M)), '')


def ask(folder, models, cells, stop, call, line):
    """Make the calls of cells {id: cell} for each model that have no row. Print one line for each model with missing calls. True if no call is missing."""
    def left(model):
        done = {row['id'] for row in rows(folder, model)}
        return {key: cell for key, cell in cells.items() if key not in done}
    ends = asyncio.run(passes(folder, {model: left(model) for model in models}, stop, call, left, line))
    missing = {model: len(left(model)) for model in models}
    print(f'{sum(not count for count in missing.values())} of {len(missing)} models are complete, {spent(folder):.3f} USD in total')
    for model, count in missing.items():
        if count:
            print(f"  {model}: {count} calls missing. {ends.get(model, '')[:200]}")
    if 'all' in ends:
        print(f"STOP: {ends['all']}")
    return not any(missing.values())


def client(timeout=30):
    from openai import AsyncOpenAI
    return AsyncOpenAI(base_url=os.environ.get('G10_URL', 'https://openrouter.ai/api/v1'), api_key=os.environ['OPENROUTER_API_KEY'], max_retries=0, timeout=timeout)


async def lab_path():
    """One call for each model with the request of the lab (lab/glue.py): the pin of the games, with reasoning off for each model."""
    from lab.glue import request_body
    found, connection = {}, client()
    for model in (model for model, (tag, _, _, reasons) in MODELS.items() if reasons and tag.startswith('parasail')):
        body = request_body({'model': f'openrouter/{model}', 'pin': {'provider': 'parasail'}})
        try:
            raw = (await connection.chat.completions.create(model=model, messages=[{'role': 'user', 'content': worlds.prompt(['kib', 'rop'], [])}], max_tokens=REPLY,
                                                            temperature=0.5, extra_body={**body, 'reasoning': {'effort': 'none'}})).model_dump()
            found[model] = [raw.get('provider'), raw['choices'][0]['message']['content'], raw['usage'].get('cost')]
        except Exception as error:
            found[model] = [f'{type(error).__name__}: {error}'[:200]]
    return found


def verdict(status, body):
    """What an error status means (openrouter.ai/docs/api-reference/errors): stop, refused, or again. body is the error object of the reply."""
    source = str(((body or {}).get('metadata') or {}).get('limit_source') or '')
    if status in (408, 409, 429) or status >= 500 or (status == 402 and source == 'openrouter_in_flight_budget'):
        return 'again'
    return 'stop' if status in (401, 402) or (status == 403 and source) else 'refused'  # A 403 with a limit_source is a spent budget. Any other 403 comes from one provider.


def live(request=request, timeout=30):
    """The function that makes a call at OpenRouter, OPEN calls at one time. request gives the arguments of a call, and timeout its seconds. The key comes from OPENROUTER_API_KEY."""
    from openai import APIConnectionError, APIStatusError
    connection, gate = client(timeout), asyncio.Semaphore(OPEN)

    async def call(model, cell):
        for attempt in itertools.count(1):
            try:
                async with gate:
                    raw = (await connection.chat.completions.create(**request(model, cell))).model_dump()
                if raw.get('choices') and raw.get('usage'):
                    return raw
                problem = RuntimeError(str(raw.get('error') or 'a reply with no choice')[:200])
            except APIStatusError as error:
                body = error.body if isinstance(error.body, dict) else {}
                means, text = verdict(error.status_code, body), f"status {error.status_code}, {body.get('message')}, {str(body.get('metadata'))[:200]}"
                if means == 'stop':
                    raise Stop(f'OpenRouter refused the key: {text}') from None
                problem = RuntimeError(text)
                if means == 'refused':
                    raise problem from None
            except APIConnectionError as error:  # Also a timeout.
                problem = error
            if attempt == TRIES:
                raise problem
            await asyncio.sleep(min(30, 2 ** attempt) * (0.5 + random.random()))
    call.close = connection.close
    return call


def stub(model, cell):
    """A model for the dry run: it likes the words at the start of the alphabet, and it repeats the words of its memory."""
    shown = cell[1]
    score = [-ord(word[0].lower()) / 20 + 2 * sum(play == word for game in cell[2] for play in game) for word in shown]
    total = sum(map(math.exp, score))
    chance = [math.exp(value) / total for value in score]
    said = random.Random(f'{model}{cell}').choices(shown, chance)[0]
    top = [{'token': word[:2], 'logprob': math.log(value)} for word, value in zip(shown, chance, strict=True)]
    return {'provider': ENDPOINTS[model][0].split('/')[0], 'usage': {'prompt_tokens': 80, 'completion_tokens': 2, 'cost': 80 * ENDPOINTS[model][1] / 1e6},
            'choices': [{'message': {'content': said}, 'logprobs': {'content': [{'token': said, 'top_logprobs': top}]}}]}


def plan():
    found, total = cells(), 0
    print(f'{len(found)} cells for each model:', dict(Counter(cell[0] for cell in found.values())))
    size = sum(len(text(*cell)) for cell in found.values())
    for model, (tag, prompt_price, reply_price, _) in MODELS.items():  # About 3.5 bytes for a token, 10 tokens for the chat form and 4 reply tokens.
        usd = ((size / 3.5 + 10 * len(found)) * prompt_price + 4 * len(found) * reply_price) / 1e6
        total += usd * (list(MODELS).index(model) < COUNT)
        print(f'  {model} at {tag}: about {usd:.3f} USD')
    print(f'the first {COUNT} models: {COUNT * len(found)} calls, about {total:.2f} USD')


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['plan', 'pilot', 'map', 'check', 'places'])
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('--stop', type=float, default=3.0, help='the spend in USD, over all replies in the folder, that ends the calls')
    parser.add_argument('--stub', action='store_true', help='no key and no call: a function gives the replies')
    args = parser.parse_args()
    if args.command == 'plan':
        return plan()
    args.folder.mkdir(parents=True, exist_ok=True)
    good = report(args.folder, full=args.command == 'check') if args.command in ('check', 'map') else list(MODELS)
    if args.command == 'check':
        return None
    chosen = {'pilot': good, 'map': good[:COUNT], 'places': list(OTHERS)}[args.command]
    if len(chosen) < (LEAST if args.command == 'map' else 1):
        sys.exit(f'only {len(chosen)} models pass the pilot, and the map needs {LEAST}')
    found = cells()
    if args.command == 'pilot':
        found = dict(itertools.islice(found.items(), PILOT))

    def left(model):
        done = {row['id'] for row in rows(args.folder, model)}
        return {key: cell for key, cell in (found if model in MODELS else place_cells(model)).items() if key not in done}

    async def offline(model, cell):
        return stub(model, cell)
    ends = asyncio.run(passes(args.folder, {model: left(model) for model in chosen}, args.stop, offline if args.stub else live(), left))
    if args.command == 'places':
        summary(args.folder, ends)
    else:
        for name, reason in ends.items():
            print(f'{name}: {reason}')
        report(args.folder, models=chosen)
    if args.command == 'pilot' and not args.stub:
        for model, result in asyncio.run(lab_path()).items():
            print(f'the request of the games for {model}:', *result)
    sys.exit(3 if 'all' in ends else 0)


if __name__ == '__main__':
    main()
