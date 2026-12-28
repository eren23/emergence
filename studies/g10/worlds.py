"""Study G10, larger worlds: the naming game of G7 and G9 with any number of groups, words and models (README.md).

An experiment file names task_modules = ["worlds", "naming"] and these arrangements:

    worlds:gGnNwWhHiI   N players in G groups of the same size, each with a private memory of its last H games. The group j uses the model
                        with the label LABELS[j] and starts with H successful games on the option j. The other options have no group.
                        I is the home preference in percent, as in G9: the chance that a player looks in its own group first.
    worlds:gGnNwWhHiIp  The same with private words. Each player has its own word for each option. So no word is common to two players,
                        and a taste for a word cannot help an option.

An option is a number from 0 to W - 1. The hub sees only options. A player shows its own words to its model and gives the hub an option.
Each player makes one call in each round, so R = calls // N rounds. An invalid reply is x in the record, and it counts as the option
that the group of the player started with. No prompt says that there are groups or other models.
"""
import functools
import importlib
import json
import random
import re
import sys
from pathlib import Path

from lab.contract import Agent, Arrangement, CallModel, Limit, Message, ModelReply, Send, Start, Submit

sys.path[len(sys.path):] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / 'g7')]
naming, words = importlib.import_module('naming'), importlib.import_module('words')

LABELS = ('', 'b', 'c', 'd', 'e', 'f', 'g', 'h')  # The label of the model of each group. '' is the model of the experiment file.
WINDOW = 3     # The outcome uses the plays of the last 3 rounds, as in G9.
OWN = 0.8      # A group has a word if one option has this share of its plays, as in G9.
PAIRS = [next(row['task']['words'] for row in naming.ROWS if row['id'] == f'naming-{number}-a') for number in range(1, 13)]  # The word map has each memory of these pairs.
OWN_PAIRS = [PAIRS[number - 1] for number in (3, 4, 5, 7, 8)]  # The pairs of G9. All endpoints of the study were measured on them.
# The rows: {name: (shared word pairs, count)}. The rows of own have no shared words, because each player has private words.
LISTS = {'lean': ([PAIRS[number - 1] for number in (3, 9, 12)], 18),  # In the simulation one word wins, whichever model starts with it: kib, sul and wob.
         'fair': ([PAIRS[number - 1] for number in (1, 4, 5)], 18),   # In the simulation the word of Gemma wins more often, and no word wins with both models.
         'own': ([], 20)}


def _rows():
    """The rows of each list. The pairs take turns, and each pair starts each group equally often. Each row has its own seed."""
    rows = []
    for name, (pairs_of, count) in LISTS.items():
        for index in range(count):
            shared = pairs_of[index // 2 % len(pairs_of)][::-1 if index % 2 else 1] if pairs_of else []
            task = {'id': f'worlds-{name}-{index + 1}', 'words': shared, 'seed': words.rng(f'row:{name}:{index}').randrange(2 ** 31)}
            rows.append({'id': task['id'], 'family': 'worlds', 'prompt': json.dumps(task), 'task': task})
    return rows


ROWS = _rows()


def prompt(shown, memory):
    """The text of one call: the text of studies/g7/naming.py, with any number of words in the list."""
    return naming.prompt((', '.join(shown[:-1]), shown[-1]), memory)


@functools.cache
def pairs(seed, round, n, groups, home):
    """The pairs of one round, by the rule of studies/g9/tribes.py for any number of groups."""
    rng, size = random.Random(f'{seed}:{round}:home'), n // groups
    left, found = rng.sample(range(n), n), []
    while left:
        one = left.pop()
        own = [other for other in left if other // size == one // size]
        other = rng.choice(own if own and 100 * rng.random() < home else left)
        left.remove(other)
        found.append((one, other))
    return tuple(found)


def order(seed, round, index, size):
    """The order in which a player sees the options in one round."""
    return random.Random(f'{seed}:{round}:{index}:show').sample(range(size), size)


def private(seed, index, size):
    """The own words of a player, one for each option. With two options they are one of OWN_PAIRS in a random order, so the map has the exact
    chance of each call. Two players can have the same words, but then not more often for the same options than for the other ones."""
    rng = random.Random(f'{seed}:{index}:words')
    return rng.sample(rng.choice(OWN_PAIRS), 2) if size == 2 else words.draw(rng, words.SHORT, size)


def counted(plays, groups):
    """The plays of one round with each invalid play as the start option of its player."""
    size = len(plays) // groups
    return ''.join(str(index // size) if play == 'x' else play for index, play in enumerate(plays))


def favorites(record):
    """For each group, the option with the most plays in the last 3 rounds, and its share."""
    groups, size = record['g'], record['n'] // record['g']
    last, found = [counted(plays, groups) for plays in record['rounds'][-WINDOW:]], []
    for group in range(groups):
        plays = ''.join(plays[group * size:(group + 1) * size] for plays in last)
        top = max(sorted(set(plays)), key=plays.count)
        found.append((int(top), plays.count(top) / len(plays)))
    return found


def outcome(record):
    """The option of each group, for example '0011', with '-' for a group in which no option has 80% or more of the plays."""
    return ''.join(str(option) if share >= OWN else '-' for option, share in favorites(record))


def validate(task, answer):
    """Check the form of the record of this task. Read no private data."""
    keys = {'task_id', 'g', 'n', 'w', 'h', 'home', 'private', 'r', 'rounds'}
    if not isinstance(answer, dict) or answer.get('task_id') != task['id'] or set(answer) != keys:
        raise ValueError('the answer needs the task_id of this task and ' + ', '.join(sorted(keys)))
    g, n, w, r, rounds = (answer[key] for key in ('g', 'n', 'w', 'r', 'rounds'))
    if (not all(type(value) is int for value in (g, n, w, r)) or not 0 < g <= w <= 8 or n % g or r < WINDOW or not isinstance(rounds, list)
            or not all(isinstance(plays, str) and re.fullmatch(f'[0-{w - 1}x]{{{n}}}', plays) for plays in rounds)):
        raise ValueError('the record needs a string of n plays for each round')
    if len(rounds) != r:  # A Limit stopped a player. The trial does not score.
        raise ValueError(f'a cut record: {len(rounds)} of {r} rounds')
    return (1,)


def evaluate(task, answer, run=None):
    """A trial passes if all groups end on one option."""
    validate(task, answer)
    end = outcome(answer)
    return {'passed': len(set(end)) == 1 and end[0] != '-', 'outcome': end, 'invalid': ''.join(answer['rounds']).count('x')}


def _hub(state, event):
    match event:
        case Start(text):
            task = json.loads(text)
            state.update(task=task['id'], seed=task['seed'], history=[], plays={})
            return state, _round(state)
        case Message(sender, text):
            state['plays'] = {**state['plays'], sender: text}
            if len(state['plays']) < state['n']:
                return state, []
            state.update(history=state['history'] + [''.join(state['plays'][f'p{index:02d}'] for index in range(state['n']))], plays={})
            return state, _round(state) if len(state['history']) < state['r'] else [Submit(_record(state))]
        case Limit():  # A player stopped, so the hub got no play. The record has the complete rounds, and validate refuses it.
            return state, [Submit(_record(state))]
    return state, []


def _round(state):
    """The message of each player for the next round: the order of the options, and the option of its partner in the last game."""
    seed, history, partner = state['seed'], state['history'], {}
    if history:
        last = counted(history[-1], state['g'])
        for one, other in pairs(seed, len(history) - 1, state['n'], state['g'], state['home']):
            partner.update({one: int(last[other]), other: int(last[one])})
    return [Send(f'p{index:02d}', json.dumps({'show': order(seed, len(history), index, state['w']), **({'partner': partner[index]} if history else {})}))
            for index in range(state['n'])]


def _record(state):
    return json.dumps({'task_id': state['task'], **{key: state[key] for key in ('g', 'n', 'w', 'h', 'home', 'private', 'r')}, 'rounds': state['history']})


def _player(state, event):
    match event:
        case Start(text):
            task = json.loads(text)
            own = private(task['seed'], state['index'], state['w']) if state['private'] else task['words']
            state.update(words=own, memory=[[state['group']] * 2] * state['h'], last=state['group'], used=0)
        case Message('hub', text):
            message, own = json.loads(text), state['words']
            if 'partner' in message:
                state['memory'] = (state['memory'] + [[state['last'], message['partner']]])[-state['h']:]
            return state, [CallModel(prompt([own[option] for option in message['show']], [[own[mine], own[other]] for mine, other in state['memory']]))]
        case ModelReply(text):
            word = naming.parse(text, state['words'])
            play = state['words'].index(word) if word else None
            state.update(last=state['group'] if play is None else play, used=state['used'] + 1)  # The memory takes an invalid reply as the start option.
            return state, [Send('hub', 'x' if play is None else str(play))] + [Submit('')] * (state['used'] == state['r'])
        case Limit():
            return state, [Submit('')]
    return state, []


def step(state, event):
    """Return new JSON state and actions without changing the input."""
    return (_hub if state['role'] == 'hub' else _player)(dict(state), event)


def population(g, n, w, h, home, own, *, calls, tokens, messages=0):
    rounds = calls // n
    if not 0 < g <= w <= 8 or n % 2 or n % g or not n <= 100 or h < 1 or not 0 <= home <= 100 or rounds < WINDOW:
        raise ValueError(f'a world needs 1 to 8 groups, as many words or more (at most 8), an even N of at most 100 that the groups divide, '
                         f'H of 1 or more, I of 0 to 100, and calls of N times {WINDOW} or more rounds')
    names, common = [f'p{index:02d}' for index in range(n)], {'w': w, 'h': h, 'private': own, 'r': rounds}
    hub = Agent({'role': 'hub', 'g': g, 'n': n, 'home': home, **common}, 0, 0, tuple(names))
    return Arrangement(f'g{g}n{n}w{w}h{h}i{home}' + 'p' * own, step, {'hub': hub, **{
        name: Agent({'role': 'player', 'index': index, 'group': index * g // n, **common}, rounds, tokens // n, ('hub',), LABELS[index * g // n])
        for index, name in enumerate(names)}})


def __getattr__(name):
    """The arrangements worlds:gGnNwWhHiI and worlds:gGnNwWhHiIp (PEP 562)."""
    if match := re.fullmatch(r'g(\d+)n(\d+)w(\d+)h(\d+)i(\d+)(p?)', name):
        return functools.partial(population, *map(int, match.groups()[:5]), bool(match[6]))
    raise AttributeError(f'module worlds has no attribute {name}')
