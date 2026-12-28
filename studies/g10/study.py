"""Read the word map of study G10, simulate its worlds, predict and judge the games (README.md). No command makes a model call.

    python studies/g10/study.py pack FOLDER          write data/map.json.xz and data/places.json.xz from the replies of atlas.py
    python studies/g10/study.py map                  what the map says: taste, shared taste, its cause, and how each model reacts to its memory
    python studies/g10/study.py known                the 100 worlds of G9, simulated with the chances of each endpoint of the map
    python studies/g10/study.py places               one model at many providers: how much its chances and its games change
    python studies/g10/study.py why                  why a word wins: its taste with no memory, or its pull on a player that saw both words
    python studies/g10/study.py predict [--studies 2000]  simulate the games of game-*.toml and write data/predictions.json
    python studies/g10/study.py check FOLDER         the stop rules on one run folder: model, provider, reasoning, price and valid replies
    python studies/g10/study.py again FOLDER         move each game of one run folder that must run again, one time only
    python studies/g10/study.py result FOLDER        the verdicts. FOLDER has one run folder for each game file
    python studies/g10/study.py save FOLDER          write data/games.jsonl.xz: each play of each game of the files that keep the stop rules

A simulated player has the chances of its model at the temperature 0.5 of the games.
Two words: the players of all tests see word pairs that the map measured with each memory of 3 games in both orders. So the simulation
has the exact chance of each call, and no fit. Four or eight words: a fit gives the chances (class Many).
"""
import argparse
import copy
import functools
import importlib
import json
import lzma
import math
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
sys.path.append(str(HERE.parent / 'g9'))
atlas = importlib.import_module('atlas')
results = importlib.import_module('lab.results')
worlds, words, naming = atlas.worlds, atlas.words, atlas.naming
DATA = HERE / 'data'
T1, GAME = 0, 1  # The two temperatures of the packed map: 1, and 0.5 as in the games (and in G7 and G9).
NOISE = {'google/gemma-4-31b-it': 1.5}  # The noise of the log odds between two runs of one endpoint. For the other models of two runs it is 0.4.
QWEN, GEMMA = 'qwen/qwen3.8-27b', 'google/gemma-4-31b-it'
FAVORED = {'kib', 'sul', 'wob'}  # The words that win the pairs of the list lean in the simulation, whichever model starts with them (see why).
LEVEL, JOINT = 0.05, 0.10  # The tests hold together at LEVEL (Holm). The bands hold together with a chance of 90% or more (Bonferroni).


# --- the word map ---

def pack(folder):
    """Write the data files: for each endpoint and each cell the log chances of the shown words at the temperatures 1 and 0.5, and the
    share of the first tokens that is no word of the list. None: the provider dropped the first token of the reply. An endpoint with
    fewer than 90% of its cells is not in the data."""
    DATA.mkdir(exist_ok=True)
    counts = {}
    for name, endpoints in (('map', [*atlas.MODELS, *atlas.WHOLE]), ('places', list(atlas.OTHERS))):
        found = {}
        for model in endpoints:
            wanted = atlas.cells() if name == 'map' else {key: cell for key, cell in atlas.place_cells(model).items() if cell[0] == 'memory'}
            rows = [row for row in atlas.rows(folder, model) if row['id'] in wanted]
            if len(rows) >= 0.9 * len(wanted):
                found[model] = {row['id']: packed(row) for row in sorted(rows, key=lambda row: row['id'])}
                counts[name, model] = len(rows), Counter(row['in'] for row in rows if row['id'] == 'memory-0')
        with lzma.open(DATA / f'{name}.json.xz', 'wt', preset=9) as file:
            json.dump(found, file, separators=(',', ':'))
    return counts


def packed(row):
    if row['tokens'] and not row['text'].strip().startswith(row['tokens'][0].strip()):
        return None
    logs = []
    for temperature in (1.0, 0.5):
        named, _ = atlas.chances(row['shown'], row['top'], temperature)
        logs.append([round(float(np.log(max(named[word], 1e-40))), 3) for word in row['shown']])
    return [*logs, round(atlas.chances(row['shown'], row['top'])[1], 4)]


@functools.cache
def load(name='map'):
    """A data file as {endpoint: rows}. A row has kind, shown, memory, the logs at both temperatures, and rest."""
    with lzma.open(DATA / f'{name}.json.xz', 'rt') as file:
        found = json.load(file)
    cells = atlas.cells()
    return {model: [{'kind': cells[key][0], 'shown': cells[key][1], 'memory': cells[key][2], 'logs': values[:2], 'rest': values[2]}
                    for key, values in rows.items() if values] for model, rows in found.items()}


def logs(row, at=T1):
    """The log chance of each shown word, with the mean 0."""
    values = np.array(row['logs'][at])
    return values - values.mean()


def tastes(rows, at=T1, kind='two'):
    """The taste of each word: log(chance of the first word / chance of the second) = taste - taste + place, over the cells with two
    words and no memory, by least squares. Return ({word: taste}, place, the R2 of the fit)."""
    index = {word: number for number, word in enumerate(words.ALL)}
    cells = [row for row in rows if row['kind'] == kind]
    left, right = np.zeros((len(cells), len(index) + 1)), np.zeros(len(cells))
    for number, row in enumerate(cells):
        one, other = row['shown']
        left[number, [index[one], index[other], -1]] = 1, -1, 1
        right[number] = row['logs'][at][0] - row['logs'][at][1]
    found = np.linalg.lstsq(left, right, rcond=None)[0]
    rest = right - left @ found
    return dict(zip(index, found[:-1] - found[:-1].mean(), strict=True)), found[-1], 1 - rest.var() / right.var()


def rank(values):
    """The rank of each value. Equal values get their mean rank."""
    values = np.asarray(values)
    return np.array([(values < value).sum() + (values == value).sum() / 2 for value in values])


def spearman(one, other):
    return float(np.corrcoef(rank(one), rank(other))[0, 1])


# --- two words: the exact chances ---

PAIRS = worlds.PAIRS
SWAP = 63 - np.arange(64)  # The memory with the two words exchanged. A memory of 3 games is a number of 6 bits: the oldest own play first, bit 1 is the second word.


class Two:
    """The chance of the second word for each measured pair, each memory of 3 games and each order (0: the first word is shown first)."""

    def __init__(self, rows):
        odds = np.full((len(PAIRS), 64, 2), np.nan)
        for row in rows:
            if row['kind'] == 'memory':
                pair = next(number for number, pair in enumerate(PAIRS) if set(pair) == set(row['shown']))
                key = int(''.join(str(PAIRS[pair].index(play)) for game in row['memory'] for play in game), 2)
                at = row['shown'].index(PAIRS[pair][1])
                odds[pair, key, 1 - at] = row['logs'][GAME][at] - row['logs'][GAME][1 - at]
        self.measured = ~np.isnan(odds).all(2)
        odds = np.where(np.isnan(odds), odds[:, :, ::-1], odds)  # A cell with no value takes the other order.
        self.odds = np.nan_to_num(odds)
        self.chance = 1 / (1 + np.exp(-self.odds))

    def table(self, own, noise=0.0):
        """[..., 64, 2]: the chance of the option 1 for a player with these two words. The words are a measured pair in any order. noise is
        added to the log odds of each cell: 0, or an array [sims, pairs, 64, 2]."""
        pair = next(number for number, pair in enumerate(PAIRS) if set(pair) == set(own))
        if not self.measured[pair].all():
            raise ValueError(f'the map has no complete table for {own}')
        chance = 1 / (1 + np.exp(-(self.odds[pair] + (noise if isinstance(noise, float) else noise[:, pair]))))
        return chance if list(own) == list(PAIRS[pair]) else 1 - chance[..., SWAP, :][..., ::-1]


def gives_in(two):
    """The chance to pick the other word after 3 own plays of one word, when the last 0, 1, 2 or 3 partners played the other word."""
    chance = np.concatenate([two.chance, 1 - two.chance[:, SWAP][:, :, ::-1]])[np.concatenate([two.measured.all(1)] * 2)]
    return [float(chance[:, int(key, 2)].mean()) for key in ('000000', '000001', '000101', '010101')]


# --- four or eight words: a fit ---

def pattern(plays):
    """The pattern of a memory: 0 is the first word that appears, 1 the second, and so on. Return it with the words in that order."""
    seen = list(dict.fromkeys(plays))
    return tuple(seen.index(play) for play in plays), seen


def code(memory):
    """The number of the pattern of each memory. The last axis has the 6 plays."""
    first = np.argmax(memory[..., :, None] == memory[..., None, :], axis=-1)  # The first play with the same word.
    return first @ (6 ** np.arange(6))


class Many:
    """log chance = block + gain * taste + place + rest. block: the word of each play of the memory pattern, or a word that the memory does
    not have. The map has 6 random lists for each pattern. slots keeps each list with its own rest, so a simulated player takes one of
    the 6 lists and has the spread of the real replies."""

    def __init__(self, rows, size):
        self.taste, rows = tastes(rows)[0], [row for row in rows if row['kind'] == f'pattern{size}']
        blocks, liked, place, value, cell = [], [], [], [], []
        for number, row in enumerate(rows):
            key, seen = pattern([play for game in row['memory'] for play in game])
            taste = np.array([self.taste[word] for word in row['shown']])
            for at, word in enumerate(row['shown']):
                blocks.append((key, seen.index(word) if word in seen else -1))
                liked.append(taste[at] - taste.mean())
                place.append(at)
                cell.append(number)
            value.extend(logs(row, GAME))
        ids = {block: number for number, block in enumerate(dict.fromkeys(blocks))}
        block, liked, place, value = np.array([ids[one] for one in blocks]), np.array(liked), np.array(place), np.array(value)
        left = np.zeros((len(value), len(ids) + size + 1))
        left[np.arange(len(value)), block] = 1
        left[np.arange(len(value)), len(ids) + place] = 1
        left[:, -1] = liked
        found = np.linalg.lstsq(left, value, rcond=None)[0]
        self.gain, self.place = found[-1], found[len(ids):-1] - found[len(ids):-1].mean()
        self.spread = float((value - left @ found).std())
        rest, lists = value - self.gain * liked - self.place[place], defaultdict(lambda: defaultdict(list))
        for one, number, left_over in zip(blocks, cell, rest, strict=True):
            lists[one[0], number][one[1]].append(left_over)
        donors = defaultdict(list)
        for (key, _), found in lists.items():
            donors[key].append([np.mean(found[at]) if at in found else 0.0 for at in (*key, -1)])
        self.slots = np.zeros((6 ** 6, 6, 7), dtype=np.float32)  # [pattern, list, the word of each of the 6 plays and another word]
        for key, found in donors.items():
            self.slots[code(np.array([key]))[0]] = np.resize(np.array(found), (6, 7))

    def liked(self, own):
        taste = np.array([self.taste[word] for word in own])
        return self.gain * (taste - taste.mean())


@functools.cache
def player(model, size, name='map'):
    return Two(load(name)[model]) if size == 2 else Many(load(name)[model], size)


# --- the simulation ---

def simulate(models, task, n, w, home, rounds, own, sims, rng, spread=True, mine=None, noise=None):
    """Play sims copies of one world of worlds.py, with its own pairs, orders and private words. models has a Two or a Many for each group.
    Return the plays [sims, rounds, n] as options. spread False: a Many player uses the mean of its 6 lists. mine: the words of
    each player, if they are not the ones of worlds.py. noise: for each group the noise of Two.table. spread can also be one value for each sim."""
    g = len(models)
    group, everyone = np.arange(n) * g // n, np.arange(n)
    mine = mine or [worlds.private(task['seed'], index, w) if own else task['words'] for index in range(n)]
    plays, one = np.empty((sims, rounds, n), dtype=np.int8), np.arange(sims)[:, None]
    if w == 2:
        table = np.stack([np.broadcast_to(models[group[index]].table(mine[index], noise[group[index]] if noise else 0.0), (sims, 64, 2)) for index in range(n)], axis=1)
        bits = np.repeat((group * 63)[None], sims, 0)
    else:
        slots = np.stack([np.concatenate([model.slots, model.slots.mean(1, keepdims=True)], axis=1) for model in models])
        liked = np.stack([models[group[index]].liked(mine[index]) for index in range(n)])
        place, memory = np.stack([model.place for model in models])[group], np.repeat(np.repeat(group[None, :, None], sims, 0), 6, 2)
        donor = np.where(np.broadcast_to(np.asarray(spread), sims)[:, None], rng.integers(6, size=(sims, n)), 6)  # List 6 is the mean of the 6 lists.
    for round in range(rounds):
        order = np.array([worlds.order(task['seed'], round, index, w) for index in range(n)])
        if w == 2:
            play = (rng.random((sims, n)) < table[one, everyone, bits, order[:, 0]]).astype(np.int64)
        else:
            base = slots[group, code(memory), donor]
            value = np.repeat(base[..., 6:], w, axis=2).astype(float)
            for at in range(5, -1, -1):
                value[one, everyone, memory[..., at]] = base[..., at]
            value += liked + place[everyone[:, None], np.argsort(order, axis=1)]
            total = np.cumsum(np.exp(value - value.max(2, keepdims=True)), axis=2)
            play = (rng.random((sims, n, 1)) * total[..., -1:] > total).sum(2)
        plays[:, round] = play
        partner = np.empty(n, dtype=int)
        for a, b in worlds.pairs(task['seed'], round, n, g, home):
            partner[a], partner[b] = b, a
        if w == 2:
            bits = (bits << 2) & 63 | play << 1 | play[:, partner]
        else:
            memory = np.concatenate([memory[..., 2:], play[..., None], play[:, partner, None]], axis=2)
    return plays


def chances(name, prompt):
    """The words in the text of one call, the last own play, and the chance of each word for the simulated player of an endpoint."""
    shown = re.search(r'list: (.*)\.\n', prompt)[1].split(', ')
    plays = re.findall(r'(?:You|Partner): (\w+)\.', prompt)
    if len(shown) == 2:
        pair = next(pair for pair in PAIRS if set(pair) == set(shown))
        key = int(''.join(str(pair.index(play)) for play in plays), 2)
        second = of_endpoint(name, 2).chance[PAIRS.index(pair), key, int(shown != list(pair))]
        return shown, plays[-2], np.array([second if word == pair[1] else 1 - second for word in shown])
    model, memory = of_endpoint(name, len(shown)), np.array([shown.index(play) for play in plays])
    base = model.slots[code(memory)].mean(0)
    value = np.full(len(shown), float(base[6]))
    value[memory[::-1]] = base[:6][::-1]
    chance = np.exp(value + model.liked(shown) + model.place)
    return shown, plays[-2], chance / chance.sum()


def said(name, prompt, rng):
    """One reply of the simulated player of an endpoint. A test and the test server play real games with it."""
    shown, _, chance = chances(name, prompt)
    return shown[rng.choice(len(shown), p=chance)]


def ends(plays, g, at=None):
    """The option of each group at the end of the round at, or -1 if no option has 80% of its plays over 3 rounds, as worlds.outcome [sims, g]."""
    sims, rounds, n = plays.shape
    at = at or rounds
    last = plays[:, at - worlds.WINDOW:at].reshape(sims, worlds.WINDOW, g, n // g).transpose(0, 2, 1, 3).reshape(sims, g, -1)
    counts = np.stack([(last == option).mean(2) for option in range(8)], axis=2)
    return np.where(counts.max(2) >= worlds.OWN - 1e-9, counts.argmax(2), -1)


def outcome(end):
    """The outcome of one world: the option that all groups have, 'own' if each group has its own option, else 'open'."""
    if (end >= 0).all() and len(set(end)) == 1:
        return int(end[0])
    return 'own' if (end == np.arange(len(end))).all() else 'open'


# --- the known games of G9 ---

def g9_worlds():
    """The worlds of G9 as (task, home, outcome). The option 1 is the word of gemma. An outcome that is not 0, 1 or own is open."""
    tribes = importlib.import_module('tribes')
    rows, found = {row['id']: row['task'] for row in tribes.ROWS}, []
    with lzma.open(HERE.parent / 'g9/data/worlds.jsonl.xz', 'rt') as lines:
        for record in map(json.loads, lines):
            result = {'A': 0, 'B': 1, 'two': 'own'}.get(tribes.outcome(record), 'open')
            found.append((rows[record['task_id']], record['home'], result))
    return found


def g9_again(qwen, gemma, sims=200, seed=0):
    """Simulate each world of G9 with these two players. Return the expected and the real wins of the word of gemma for each home preference,
    the z value of all worlds, and the mean log chance of the real outcomes."""
    rng, table, logs_of, spread = np.random.default_rng(seed), defaultdict(lambda: [0.0, 0]), [], 0.0
    for task, home, real in g9_worlds():
        # G9 puts the tribe of gemma first, and the pairs of a round depend on that. So gemma is the group 0 here, and its word is the option 1.
        turned = {**task, 'words': task['words'][::-1]}
        found = Counter(map(outcome, ends(simulate([gemma, qwen], turned, 20, 2, home, 45, False, sims, rng), 2)))
        chance = found[0] / sims
        table[home][0] += chance
        table[home][1] += real == 1
        spread += chance * (1 - chance)
        logs_of.append(np.log((found[{0: 1, 1: 0}.get(real, real)] + 0.5) / (sims + 2)))
    gap = sum(real for _, real in table.values()) - sum(expected for expected, _ in table.values())
    return dict(table), float(gap / spread ** 0.5), float(np.mean(logs_of))


# --- the games of this study ---

def games():
    """Each experiment file of the games as (path, config)."""
    return [(path, tomllib.loads(path.read_text())) for path in sorted(HERE.glob('game-*.toml'))]


def endpoints(config, g):
    """The endpoint of each group of an experiment file, as the data files name it: the model of the map, or the model @ its provider."""
    found = []
    for label in worlds.LABELS[:g]:
        model = (config['models'][label] if label else config['model']).removeprefix('openrouter/')
        tag = config['pin'].get('providers', {}).get(label, config['pin']['provider'])
        found.append(model if atlas.MODELS[model][0] == tag else f'{model}@{tag}')
    return found


@functools.cache
def of_endpoint(name, size):
    """The simulated player of an endpoint: from the map, or with two words also from the memories of places."""
    return player(name, size, 'map' if name in load() else 'places')


def shape(arrangement):
    """The numbers of an arrangement: (g, n, w, h, home, own)."""
    match = re.fullmatch(r'worlds:g(\d+)n(\d+)w(\d+)h(\d+)i(\d+)(p?)', arrangement)
    return *map(int, match.groups()[:5]), bool(match[6])


def trials(config):
    """Each game of an experiment file as (arrangement, task)."""
    rows = {row['id']: row['task'] for row in worlds.ROWS}
    return [(arrangement, rows[task]) for arrangement in config['arrangements'] for task in config['tasks']]


def forecast(config, sims, seed=0):
    """Play each game of an experiment file one time in each of sims studies: {(arrangement, task): [the outcome in each study]}.
    One study has one draw of what the map leaves open. Two words: the noise between two runs of one endpoint (NOISE), on each chance.
    Four words: half of the studies give each player the rest of one measured list, and half give all players the mean."""
    rng, found = np.random.default_rng(seed), {}
    names = endpoints(config, shape(config['arrangements'][0])[0])
    noise = [NOISE.get(name.split('@')[0], 0.4) * rng.standard_normal((sims, len(PAIRS), 64, 2)) for name in names]
    for arrangement, task in trials(config):
        g, n, w, _, home, own = shape(arrangement)
        plays = simulate([of_endpoint(name, w) for name in names], task, n, w, home, config['calls'] // n, own, sims, rng,
                         spread=np.arange(sims) % 2 == 0, noise=noise)
        found[arrangement, task['id']] = list(map(outcome, ends(plays, g)))
    return found


def fault(event, name):
    """The first rule of the pin that a model call of this endpoint breaks, or None: its model, its provider, no reasoning, and a known price of
    at most 5% above the list price. Some endpoints take less than their list price for a prompt that they saw before."""
    tag, *prices, _ = atlas.ENDPOINTS[name]
    raw = event.call.response if event.call and isinstance(event.call.response, dict) else {}
    usage = raw.get('usage') or {}
    listed = (usage.get('prompt_tokens', 0) * prices[0] + usage.get('completion_tokens', 0) * prices[1]) / 1e6
    if event.model != 'openrouter/' + name.split('@')[0]:
        return 'model'
    if atlas.plain(raw.get('provider') or '') != atlas.plain(tag.split('/')[0]):
        return 'provider'
    if (usage.get('completion_tokens_details') or {}).get('reasoning_tokens'):
        return 'reasoning'
    return None if listed and 0 < (usage.get('cost') or 0) / listed <= 1.05 else 'price'


def check(folder):
    """The stop rules on the logged model calls of a run folder. Rule 0: each call uses the model of its player, and at most one call, or
    0.5% of the calls, has another provider, reasoning tokens or another price. Rule 1: 95% or more of the replies of each model are valid.
    Return (state, text, unlogged): the state holds, fails, or empty (no call in the log yet). unlogged has the scored games with fewer
    calls in the log than in the record: a lab that two signals stopped does not write its last log."""
    from inspect_ai.log import read_eval_log_samples
    config, faults, calls, invalid, logged, failed = results.manifest(folder)['experiment'], Counter(), Counter(), Counter(), {}, 0
    for path in sorted((folder / 'inspect').glob('*.eval')):
        for sample in read_eval_log_samples(str(path), all_samples_required=False, resolve_attachments=False):
            g, n, w, _, _, own = shape(str(sample.id).split('.')[1])
            names, task, agent, before = endpoints(config, g), json.loads(sample.input), None, calls.total()
            for event in sample.events:
                if event.event == 'info' and isinstance(event.data, dict) and event.data.get('type') == 'CallModel':
                    agent = int(event.data['agent'][1:])
                elif event.event == 'model' and event.error:  # No reply came. The trial ends as platform and runs again.
                    failed += 1
                elif event.event == 'model':
                    name = names[agent * g // n]
                    calls[name] += 1
                    faults[fault(event, name)] += 1
                    invalid[name] += not naming.parse(event.output.completion, worlds.private(task['seed'], agent, w) if own else task['words'])
            logged[sample.id] = max(logged.get(sample.id, 0), calls.total() - before)
    del faults[None]
    good = not faults['model'] and faults.total() <= max(1, calls.total() / 200) and all(invalid[name] <= count / 20 for name, count in calls.items())
    unlogged = [trial['id'] for trial, end in results.records(folder) if end and end['class'] == 'scored'
                and logged.get(trial['id'], 0) < sum(row['type'] == 'ModelReply' for row in results.rows(folder / 'trials' / f"{trial['id']}.jsonl"))]
    state = 'empty' if not calls else 'holds' if good else 'fails'
    text = {'empty': 'no call in the log yet', 'holds': 'the stop rules hold', 'fails': 'A STOP RULE FAILS'}[state]
    return state, (f'{text}: calls {dict(calls)}, calls that break rule 0 {dict(+faults) or 0}, replies that are not valid {dict(+invalid) or 0}, '
                   f'calls with no reply {failed}, scored games with no complete log {len(unlogged)}'), unlogged


def again(folder):
    """Move the record of each finished game that did not score or that has no complete log, so that the lab runs it again. A game runs
    again one time only. Return the count."""
    unlogged, moved = check(folder)[2], 0
    for trial, end in results.records(folder):
        path, mark = folder / 'trials' / f"{trial['id']}.jsonl", folder / 'again' / trial['id']
        if end and (end['class'] != 'scored' or trial['id'] in unlogged) and not mark.exists():
            mark.parent.mkdir(exist_ok=True)
            mark.touch()
            path.rename(path.with_name(f"{trial['id']}.{1 + len(results.archived(folder, trial))}.jsonl"))
            moved += 1
    return moved


# --- the predictions and the verdicts ---

def one_word(end, task):
    return isinstance(end, int)


def option(number):
    return lambda end, task: end == number


def favored(end, task):
    return isinstance(end, int) and task['words'][end] in FAVORED


def other_word(end, task):
    return isinstance(end, int) and task['words'][end] not in FAVORED


# The registered counts: {name: (game file, the text that the game has in its name, the hit, the opposite, the text)}.
COUNTS = {
    'A-lean': ('a-shared', 'lean', favored, other_word, 'shared words, one wins with both models in the simulation: that word wins'),
    'A-fair': ('a-shared', 'fair', option(1), option(0), 'shared words, none wins with both models in the simulation: the word of Gemma wins'),
    'A-own': ('a-own', '', option(1), option(0), 'private words: the word of Gemma wins'),
    'B1': ('b1', '', option(1), option(0), 'DeepSeek wins against Qwen'),
    'B2': ('b2', '', option(1), option(0), 'MiniMax wins against DeepSeek'),
    'B3': ('b3', '', option(1), option(0), 'gpt-4o-mini wins against MiniMax'),
    'B4': ('b4', '', one_word, None, 'gpt-4o-mini and Granite agree on one word'),
    'C-mixed-open': ('c1', 'i0p', option(3), None, 'four models, free mixing: the word of Granite wins'),
    'C-mixed-home': ('c1', 'i80p', one_word, None, 'four models, 80% home: all groups agree on one word'),
    'C-same-home': ('c2', '', one_word, None, 'four groups of Qwen, 80% home: all groups agree on one word'),
    'D1': ('d1', '', option(1), option(0), 'Qwen at Inferact wins against Qwen at Parasail'),
    'D2': ('d2', '', option(1), option(0), 'Gemma at Inworld wins against Gemma at CoreWeave')}
# The tests of two counts: the first count must have more hits than the second (Fisher). The other tests are sign tests of a hit against its opposite.
AGAINST = {'B3 more than B4': ('B3', 'B4'), 'C-mixed-open more than C-mixed-home': ('C-mixed-open', 'C-mixed-home'),
           'C-same-home more than C-mixed-home': ('C-same-home', 'C-mixed-home')}


def sign(wins, losses):
    """The two-sided exact sign test: the chance of a split this uneven or more if both sides are equally likely to win."""
    n = wins + losses
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(max(wins, losses), n + 1)) / 2 ** n)


def fisher(high, n_high, low, n_low):
    """The one-sided exact test of Fisher: the chance of high or more of the high + low hits in the first group."""
    hits = high + low
    return sum(math.comb(n_high, i) * math.comb(n_low, hits - i) for i in range(high, min(hits, n_high) + 1)) / math.comb(n_high + n_low, hits)


def tally(found):
    """The registered counts of one study, {name: (hits, opposite, games, lost games)}, from {(game file, arrangement, task id): outcome}.
    The outcome of a game that did not score is 'lost'."""
    tasks = {row['id']: row['task'] for row in worlds.ROWS}
    counts = {}
    for name, (file, part, hit, opposite, _) in COUNTS.items():
        chosen = [(end, tasks[task]) for (one, arrangement, task), end in found.items() if one == file and (part in task or arrangement.endswith(part))]
        hits, other = (sum(bool(rule and rule(*game)) for game in chosen) for rule in (hit, opposite))
        counts[name] = hits, other, len(chosen), sum(end == 'lost' for end, _ in chosen)
    return counts


def tested(counts, broken=()):
    """The p value of each registered test, and if it holds at LEVEL over all tests (Holm). A sign test that finds the other side does not
    hold. A lost game counts against the prediction. A test of a count in broken has p = 1, and the number of tests stays the same."""
    values = {name: sign(hits, other + lost) for name, (hits, other, _, lost) in counts.items() if COUNTS[name][3]}
    values.update({name: fisher(counts[one][0], counts[one][2], counts[two][0] + counts[two][3], counts[two][2]) for name, (one, two) in AGAINST.items()})
    values = {name: 1.0 if set(AGAINST.get(name, (name,))) & set(broken) else p for name, p in values.items()}
    found, open_ = {}, True
    for at, (name, p) in enumerate(sorted(values.items(), key=lambda item: item[1])):
        open_ = open_ and p <= LEVEL / (len(values) - at)
        found[name] = p, open_ and (name in AGAINST or counts[name][0] > sum(counts[name][1::2]))
    return {name: found[name] for name in values}


def band(values, tail):
    """The values at the lower and the upper tail of a list of simulated values."""
    values = sorted(values)
    return values[int(tail * len(values))], values[min(len(values) - 1, int((1 - tail) * len(values)))]


def studies_of(job):
    """The outcomes of some simulated studies of one game file. One job is (file name, studies, seed)."""
    name, sims, seed = job
    config = next(config for path, config in games() if path.stem == f'game-{name}')
    return [((name, *key), ends_of) for key, ends_of in forecast(config, sims, seed).items()]


def predict(studies, part=250):
    """Simulate whole studies. Return for each count its mean, its band and the count of games, and for each test its power."""
    from multiprocessing import Pool
    found, files = defaultdict(list), list(dict.fromkeys(file for file, *_ in COUNTS.values()))
    with Pool(2) as pool:
        for rows in pool.imap(studies_of, [(file, part, seed) for file in files for seed in range(studies // part)]):
            for key, outcomes in rows:
                found[key].extend(outcomes)
    drawn = [tally({key: outcomes[at] for key, outcomes in found.items()}) for at in range(studies // part * part)]
    counts = {name: {'mean': round(sum(study[name][0] for study in drawn) / len(drawn), 1),
                     'band': band([study[name][0] for study in drawn], JOINT / len(COUNTS) / 2), 'games': drawn[0][name][2]} for name in COUNTS}
    power = Counter(name for study in drawn for name, (_, holds) in tested(study).items() if holds)
    inside = sum(all(counts[name]['band'][0] <= study[name][0] <= counts[name]['band'][1] for name in COUNTS) for study in drawn)
    return {'studies': len(drawn), 'counts': counts, 'power': {name: round(power[name] / len(drawn), 3) for name in tested(drawn[0])}, 'all bands': round(inside / len(drawn), 3)}


def answers(folder, unlogged=()):
    """The outcome of each game of a run folder, {(arrangement, task id): outcome}. A game that did not score or has no complete log is 'lost'."""
    found = {}
    for trial in results.load(folder):
        found[trial['arrangement'], trial['task']] = 'lost'
        if trial['class'] == 'scored' and trial['id'] not in unlogged:
            found[trial['arrangement'], trial['task']] = outcome(np.array([-1 if option == '-' else int(option) for option in worlds.outcome(json.loads(trial['answer']))]))
    return found


def changes(folder):
    """For each endpoint, how often a player changes its word: the count that the chances of the map give for the same calls, and the real
    count. So a prediction that fails has a cause: the chances of the endpoint, or the simulation."""
    config, found = results.manifest(folder)['experiment'], defaultdict(lambda: [0.0, 0, 0])
    for trial in results.load(folder):
        g, n, *_ = shape(trial['arrangement'])
        prompts, names, record = {}, endpoints(config, g), folder / 'trials' / f"{trial['id']}.jsonl"
        for row in results.rows(record) if record.exists() else ():  # A game that never started has no record.
            if row['type'] == 'CallModel':
                prompts[row['agent']] = row['prompt']
            elif row['type'] == 'ModelReply':
                name = names[int(row['agent'][1:]) * g // n]
                shown, last, chance = chances(name, prompts[row['agent']])
                if word := naming.parse(row['text'], shown):
                    for at, more in enumerate((1 - chance[shown.index(last)], word != last, 1)):
                        found[name][at] += more
    return dict(found)


def show_prediction(studies):
    found = predict(studies)
    (DATA / 'predictions.json').write_text(json.dumps(found, indent=1) + '\n')
    for name, row in found['counts'].items():
        print(f"| {name} | {COUNTS[name][4]} | {row['mean']} of {row['games']} | {row['band'][0]} to {row['band'][1]} |")
    print('power:', found['power'], 'all bands hold:', found['all bands'])


def show_result(folder):
    """The verdicts: each count against its band, and each test. A count is undecided if the lost games alone decide it. A file gives
    no verdict if it did not run, if it breaks a stop rule, or if it lost more than 10% of its games and more than one."""
    known, found, broken = json.loads((DATA / 'predictions.json').read_text()), {}, set()
    for path, config in games():
        name, run = path.stem.removeprefix('game-'), folder / path.stem
        ends_of, state, text = {(arrangement, task['id']): 'lost' for arrangement, task in trials(config)}, 'empty', 'it did not run'
        if (run / 'run.json').exists():
            if results.manifest(run)['experiment'] != config:
                raise SystemExit(f'{run} is not a run of {path.name}')
            state, text, unlogged = check(run)
            ends_of.update(answers(run, unlogged))
        lost = sum(end == 'lost' for end in ends_of.values())
        if state != 'holds' or lost > max(1, len(ends_of) / 10):
            broken.add(name)
        found.update({(name, *key): end for key, end in ends_of.items()})
        print(f'{name}: {text}. Outcomes:', Counter(map(str, ends_of.values())).most_common())
    counts = tally(found)
    broken = {name for name, (file, *_) in COUNTS.items() if file in broken}
    print()
    for name, (hits, other, size, lost) in counts.items():
        low, high = known['counts'][name]['band']
        inside = {low <= hits + more <= high for more in range(lost + 1)}  # One value for each count that the lost games can give.
        verdict = 'NO VERDICT' if name in broken else 'UNDECIDED' if len(inside) == 2 else 'held' if inside == {True} else 'FAILED'
        print(f"{verdict:11}{COUNTS[name][4]}: {hits} of {size} (predicted {known['counts'][name]['mean']}, band {low} to {high})"
              + f', the opposite {other}' * bool(COUNTS[name][3]) + f', lost {lost}' * bool(lost))
    print()
    for name, (p, holds) in tested(counts, broken).items():
        print(f"{'NO VERDICT' if set(AGAINST.get(name, (name,))) & broken else 'shown' if holds else 'not shown':11}{name}: p {p:.2g}")
    print('\nhow often a player changes its word: what the map gives for the same calls, and what it did')
    for path, _ in games():
        for name, (expected, real, calls) in changes(folder / path.stem).items() if (folder / path.stem / 'run.json').exists() else ():
            print(f'  {path.stem:15} {name:45} {expected / calls:.3f} {real / calls:.3f} of {calls}')


def save(folder):
    """Write data/games.jsonl.xz with one line for each finished game of the files that keep the stop rules. Return the games of each file."""
    counts = Counter()
    with lzma.open(DATA / 'games.jsonl.xz', 'wt', preset=9) as lines:
        for path, _ in games():
            if (folder / path.stem / 'run.json').exists() and check(folder / path.stem)[0] == 'holds':
                name, ends_of = path.stem.removeprefix('game-'), answers(folder / path.stem)
                for trial in sorted(results.load(folder / path.stem), key=lambda trial: trial['id']):
                    if (end := ends_of[trial['arrangement'], trial['task']]) != 'lost':
                        lines.write(json.dumps({'file': name, 'arrangement': trial['arrangement'], 'task': trial['task'], 'outcome': end,
                                                'rounds': json.loads(trial['answer'])['rounds']}, separators=(',', ':')) + '\n')
                        counts[name] += 1
    return counts


def saved():
    """The lines of data/games.jsonl.xz."""
    with lzma.open(DATA / 'games.jsonl.xz', 'rt') as lines:
        return [json.loads(line) for line in lines]


# --- one model at many providers ---

def apart(one, other):
    """How far two players are apart: the mean difference of their chances over the memories that both have, and the share of these
    memories where the more likely word is another one."""
    both = one.measured & other.measured
    first, second = one.chance[both].mean(1), other.chance[both].mean(1)
    return float(np.abs(first - second).mean()), float(((first > 0.5) != (second > 0.5)).mean())


def duel(one, other, home=0, sims=10, seeds=20):
    """The share of the games that the first and the second player model win: 20 players, 45 rounds, private words from the pairs that
    both have."""
    chosen, wins = [pair for pair, both in zip(PAIRS, (one.measured & other.measured).all(1), strict=True) if both], Counter()
    for seed in range(seeds):
        rng = np.random.default_rng(seed)
        mine = [rng.permutation(chosen[rng.integers(len(chosen))]).tolist() for _ in range(20)]
        wins.update(map(outcome, ends(simulate([one, other], {'seed': seed}, 20, 2, home, 45, True, sims, rng, mine=mine), 2)))
    return wins[0] / wins.total(), wins[1] / wins.total()


# --- why a word wins, and why a model likes a word ---

def pull(two, pair):
    """The pull of the second word of a measured pair: how much more often a player with 1, 2 or 3 partners on the other word changes to the
    second word than to the first one, for all orders of these partners. 0: both words pull equally."""
    chance, keys = two.chance[pair].mean(1), [int(''.join('0' + play for play in partners), 2) for partners in ('001', '010', '100', '011', '101', '110', '111')]
    return float(np.mean([chance[key] - (1 - chance[63 - key]) for key in keys]))


def even(two):
    """The same player, but it treats the two words of each pair the same: the mean of its log odds and of those with the words exchanged."""
    found = copy.copy(two)
    found.odds = (two.odds - two.odds[:, SWAP][:, :, ::-1]) / 2
    found.chance = 1 / (1 + np.exp(-found.odds))
    return found


def winner(one, other, pair, sims=60, seeds=6):
    """The share of the decided games that the second word of a pair wins: 20 players, free mixing, 45 rounds, and each word starts with
    each model equally often. None if no game has a winner."""
    rng, found = np.random.default_rng(0), Counter()
    for seed in range(seeds):
        for turn in (0, 1):
            made = simulate([one, other], {'seed': seed, 'words': PAIRS[pair][::-1 if turn else 1]}, 20, 2, 0, 45, False, sims, rng)
            for end in map(outcome, ends(made, 2)):
                found[end if end in ('own', 'open') else 'second' if end != turn else 'first'] += 1
    decided = found['first'] + found['second']
    return found['second'] / decided if decided else None


def likeness():
    """How much each word looks like English: the mean log chance of its letters after the letter before, from the letters of the English
    word list likeness.json (built once from /usr/share/dict/web2)."""
    table = json.loads((HERE / 'likeness.json').read_text())
    return {word: float(np.mean([table[pair] for pair in zip_pairs(word)])) if word.isalpha() and len(word) > 1 else None for word in words.ALL}


def zip_pairs(word):
    word = f'^{word.lower()}$'
    return [word[at:at + 2] for at in range(len(word) - 1)]


def facts(tokenizer, looks):
    """The facts of each word as {name of the group: {word: values}}. The groups go into the fit one after the other."""
    kinds, mean = list(words.WORDS), np.mean([value for value in looks.values() if value is not None])
    size = len(tokenizer.vocabulary)

    def number(piece):
        return np.log(1 + tokenizer.vocabulary.get(piece, size))
    bare, spaced = ({word: tokenizer.pieces(form.format(word)) for word in words.ALL} for form in ('{}', ' {}'))
    return {'kind': {word: [float(words.KIND[word] == kind) for kind in kinds[1:]] for word in words.ALL},
            'form': {word: [len(word), mean if looks[word] is None else looks[word]] for word in words.ALL},
            'token count': {word: [len(bare[word]), len(spaced[word])] for word in words.ALL},
            'token number': {word: [number(bare[word][0]), number(spaced[word][0]), max(map(number, bare[word]))] for word in words.ALL}}


def explained(taste, parts, chosen, folds=10, repeats=20, ridge=1.0):
    """The share of the variance of the taste that these facts predict on words that the fit did not see (cross-validation)."""
    names = list(chosen)
    inputs = np.array([[value for part in parts for value in part[word]] for word in names], dtype=float)
    inputs = (inputs - inputs.mean(0)) / np.where(inputs.std(0) > 0, inputs.std(0), 1)
    values, scores = np.array([taste[word] for word in names]), []
    rng = np.random.default_rng(0)
    for _ in range(repeats):
        fold, found = rng.permutation(len(names)) % folds, np.empty(len(names))
        for one in range(folds):
            known = fold != one
            middle, x = values[known].mean(), inputs[known]
            found[~known] = middle + inputs[~known] @ np.linalg.solve(x.T @ x + ridge * np.eye(x.shape[1]), x.T @ (values[known] - middle))
        scores.append(1 - ((values - found) ** 2).sum() / ((values - values.mean()) ** 2).sum())
    return float(np.mean(scores))


# --- the commands ---

def show_map():
    found = {model: tastes(rows)[0] for model, rows in load().items()}
    print('model: the spread of the taste, and the chance to give in after 0, 1, 2 and 3 partners with the other word')
    for model, taste in found.items():
        print(f'  {model:45} {np.std(list(taste.values())):5.2f}  ', *(f'{chance:.2f}' for chance in gives_in(player(model, 2))))
    for name, chosen in (('all words', words.ALL), ('short made-up words', words.SHORT)):
        values = [spearman([one[word] for word in chosen], [other[word] for word in chosen]) for at, one in enumerate(found.values()) for other in list(found.values())[:at]]
        print(f'shared taste, {name}: the rank correlation of two models is {np.mean(values):.2f} on average, {min(values):.2f} to {max(values):.2f}')


def show_why():
    print('each pair: the taste of Qwen and of Gemma for the second word with no memory, its pull on them, and the share of the games of Qwen against Gemma that it wins')
    names = [QWEN, f'{GEMMA}@primeintellect/fp8']
    tastes_of, players = [tastes(load()[name])[0] for name in names], [player(name, 2) for name in names]
    table = [[*(taste[pair[1]] - taste[pair[0]] for taste in tastes_of), *(pull(two, at) for two in players), winner(*players, at)] for at, pair in enumerate(PAIRS)]
    for pair, row in zip(PAIRS, table, strict=True):
        print(f'  {pair[0]} {pair[1]}  ', *(f'{value:+.2f}' for value in row[:4]), f'{row[4]:.2f}')
    taste, pulls, wins = np.array([[row[0] + row[1], row[2] + row[3], row[4]] for row in table]).T
    print(f'the rank correlation with the wins: taste {spearman(taste, wins):+.2f}, pull {spearman(pulls, wins):+.2f}')
    print('the pairs of the games: the share that the second word wins, with both models, with an even Qwen, an even Gemma, and both even (even: it treats both words the same)')
    qwen, gemma = players
    for pair in [pair for pairs_of, _ in (worlds.LISTS['lean'], worlds.LISTS['fair']) for pair in pairs_of]:
        at = PAIRS.index(pair)
        print(f'  {pair[0]} {pair[1]}  ', *(f'{winner(*two, at):.2f}' for two in ((qwen, gemma), (even(qwen), gemma), (qwen, even(gemma)), (even(qwen), even(gemma)))))
    print('the same correlation for one model in both groups: taste, pull, and the pairs with a winner')
    for name in load():
        two, taste = player(name, 2), tastes(load()[name])[0]
        found = [(taste[pair[1]] - taste[pair[0]], pull(two, at), share) for at, pair in enumerate(PAIRS) if (share := winner(two, two, at, 30, 4)) is not None]
        if len(found) >= 9:
            liked, pulls, wins = zip(*found, strict=True)
            print(f'  {name:45} {spearman(liked, wins):+.2f} {spearman(pulls, wins):+.2f} {len(found)}')


def show_known():
    print('the wins of the word of gemma in G9 for each home preference (expected, real), z, and the mean log chance of the real outcomes')
    gemmas = {f'{GEMMA} (map)': player(GEMMA, 2), **{model: player(model, 2, 'places') for model in load('places') if model.startswith(GEMMA)}}
    for name, gemma in gemmas.items():
        table, z, fit = g9_again(player(QWEN, 2), gemma)
        print(f'  {name:60}', *(f'{home}: {expected:.1f} {real}' for home, (expected, real) in sorted(table.items())), f'z {z:+.1f}', f'fit {fit:.2f}', sep='  ')


def show_places():
    print('each endpoint against the endpoint of the map: the mean difference of the chances, the share of the memories with another likely word,')
    print('the chance to give in after 2 partners, and the games that it wins against Qwen 3.8 of the map (Qwen: against Gemma 4 31B of the map)')
    for name in load('places'):
        model, tag = name.split('@')
        here, mapped, rival = player(name, 2, 'places'), player(model, 2), player(GEMMA if model == QWEN else QWEN, 2)
        far, flips = apart(here, mapped)
        print(f'  {model.split("/")[1]:26}{tag:26} {far:.3f}  {flips:.3f}  gives in {gives_in(here)[2]:.2f}  wins {duel(here, rival)[0]:.2f}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('pack', 'check', 'again', 'result', 'save'):
        commands.add_parser(name).add_argument('folder', type=Path)
    for name in ('map', 'known', 'places', 'why'):
        commands.add_parser(name)
    commands.add_parser('predict').add_argument('--studies', type=int, default=2000)
    args = parser.parse_args()
    if args.command == 'pack':
        for (name, model), (count, sizes) in pack(args.folder).items():
            print(name, model, count, *sizes)
    elif args.command == 'check':
        state, line, _ = check(args.folder)
        print(line)
        sys.exit({'holds': 0, 'fails': 3, 'empty': 4}[state])
    elif args.command == 'again':
        print(again(args.folder))
    elif args.command == 'result':
        show_result(args.folder)
    elif args.command == 'save':
        print(*save(args.folder).items())
    elif args.command == 'predict':
        show_prediction(args.studies)
    else:
        {'map': show_map, 'known': show_known, 'places': show_places, 'why': show_why}[args.command]()
