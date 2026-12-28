"""Study G9, two tribes: the naming game of study G7 between players of two models that start on different words (README.md).

An experiment file names task_modules = ["tribes", "naming"], in this order, and these arrangements:

    tribes:nNhHkKiI  N players, each with a private memory of its last H games. The first K players are the tribe B: they use the model
                     with the label b (the key models of the experiment file) and start with H successful games on the word B. The other
                     players are the tribe A: they use the model of the experiment and start with H successful games on the word A.
                     I is the home preference in percent: the chance that a player looks for a partner of its own tribe first. At I = 0
                     the pairs are random. At I = 100 a tribe plays with the other tribe only if its number of players is odd.

Each player makes one call in each round, so R = calls // N rounds. No player is committed, and no prompt says that there are tribes.
The prompt, the parse and the players are those of studies/g7/naming.py. An invalid reply is x in the record. Each memory and each
measure count it as the start word of its player.
"""
import functools
import importlib
import json
import random
import re
import sys
from pathlib import Path

from lab.contract import Agent, Arrangement, Limit, Message, Send, Start, Submit

sys.path.append(str(Path(__file__).resolve().parents[1] / 'g7'))  # The folder comes last. The lab then finds the task module naming too.
naming = importlib.import_module('naming')

PAIRS = (3, 4, 5, 7, 8)  # The word pairs that passed the screen of G7 on both models.
SCHEDULES = 12           # The rows of one pair and one side. Each has its own pairs of players and its own shown orders.
WINDOW = 3               # The outcome uses the plays of the last 3 rounds, as the flip rule of G7.


def _rows():
    """Each schedule has 10 rows: the 5 word pairs, each in both orders, so each word is the word of each tribe equally often."""
    rng, rows, words = random.Random(20261226), [], {row['id']: row['task']['words'] for row in naming.ROWS}
    for schedule in range(1, SCHEDULES + 1):
        for pair in PAIRS:
            for side in 'ab':
                task = {'id': f'tribes-{schedule}-{pair}-{side}', 'words': words[f'naming-{pair}-{side}'], 'seed': rng.randrange(2 ** 31)}
                rows.append({'id': task['id'], 'family': 'tribes', 'prompt': json.dumps(task), 'task': task})
    return rows


ROWS = _rows()


@functools.cache
def pairs(seed, round, n, k, home):
    """The pairs of one round. The players come in a random order. Each one without a partner looks in its own tribe with the chance
    home (percent) if a player of its tribe is left, else among all players that are left. The hub and the simulation use it."""
    rng = random.Random(f'{seed}:{round}:home')
    left, found = rng.sample(range(n), n), []
    while left:
        one = left.pop()
        own = [other for other in left if (other < k) == (one < k)]
        other = rng.choice(own if own and 100 * rng.random() < home else left)
        left.remove(other)
        found.append((one, other))
    return tuple(found)


def counted(plays, k):
    """The plays of one round with each invalid play as the start word of its player."""
    return plays[:k].replace('x', 'B') + plays[k:].replace('x', 'A')


def shares(record):
    """The B share of the tribe B and of the tribe A over the last 3 rounds."""
    k, last = record['k'], [counted(plays, record['k']) for plays in record['rounds'][-WINDOW:]]
    return [sum(plays[part].count('B') for plays in last) / sum(len(plays[part]) for plays in last) for part in (slice(k), slice(k, None))]


def outcome(record):
    """B or A: this word has 80% or more of the plays of each tribe. two: each tribe has its own word in 80% or more. Else open."""
    b, a = shares(record)
    return 'B' if min(b, a) >= 0.8 else 'A' if max(b, a) <= 0.2 else 'two' if b >= 0.8 and a <= 0.2 else 'open'


def validate(task, answer):
    """Check the form of the record of this task. Read no private data."""
    if not isinstance(answer, dict) or answer.get('task_id') != task['id'] or set(answer) != {'task_id', 'n', 'h', 'k', 'home', 'r', 'rounds'}:
        raise ValueError('the answer needs the task_id of this task, n, h, k, home, r and rounds')
    n, k, r, rounds = (answer[key] for key in ('n', 'k', 'r', 'rounds'))
    if (type(n) is not int or type(k) is not int or not 0 < k < n or type(r) is not int or r < WINDOW or not isinstance(rounds, list)
            or not all(isinstance(plays, str) and len(plays) == n and re.fullmatch('[ABx]+', plays) for plays in rounds)):
        raise ValueError('the record needs a string of n plays for each round')
    if len(rounds) != r:  # A Limit stopped a player. The trial does not score.
        raise ValueError(f'a cut record: {len(rounds)} of {r} rounds')
    return (1,)


def evaluate(task, answer, run=None):
    """A trial passes if the word of the tribe B won."""
    validate(task, answer)
    return {'passed': outcome(answer) == 'B', 'outcome': outcome(answer), 'shares': [round(share, 3) for share in shares(answer)],
            'invalid': ''.join(answer['rounds']).count('x')}


def _hub(state, event):
    match event:
        case Start(text):
            task = json.loads(text)
            state.update(task=task['id'], words=task['words'], seed=task['seed'], history=[], plays={})
            return state, _round(state)
        case Message(sender, text):
            state['plays'] = {**state['plays'], sender: naming.code(text, state['words'])}
            if len(state['plays']) < state['n']:
                return state, []
            state.update(history=state['history'] + [''.join(state['plays'][f'p{index:02d}'] for index in range(state['n']))], plays={})
            return state, _round(state) if len(state['history']) < state['r'] else [Submit(_record(state))]
        case Limit():  # A player stopped, so the hub got no word. The record has the complete rounds, and validate refuses it.
            return state, [Submit(_record(state))]
    return state, []


def _round(state):
    """The message of each player for the next round: the shown order of the words, and the partner word of the last game."""
    words, history, partner = state['words'], state['history'], {}
    if history:
        last = counted(history[-1], state['k'])
        for one, other in pairs(state['seed'], len(history) - 1, state['n'], state['k'], state['home']):
            partner.update({one: words[last[other] == 'B'], other: words[last[one] == 'B']})
    first = naming.schedule(state['seed'], len(history), state['n'])[1]
    return [Send(f'p{index:02d}', json.dumps({'show': words[::-1] if first[index] else words, **({'partner': partner[index]} if history else {})}))
            for index in range(state['n'])]


def _record(state):
    return json.dumps({'task_id': state['task'], **{key: state[key] for key in ('n', 'h', 'k', 'home', 'r')}, 'rounds': state['history']})


def step(state, event):
    """Return new JSON state and actions without changing the input. A player of naming.py starts on the first word of its task, so a
    player of the tribe B gets the words in the other order. The hub gives the shown order of each call."""
    if state['role'] == 'hub':
        return _hub(dict(state), event)
    if isinstance(event, Start) and state['tribe'] == 'B':
        task = json.loads(event.task)
        event = Start(json.dumps({**task, 'words': task['words'][::-1]}))
    return naming.step(state, event)


def population(n, h, k, home, *, calls, tokens, messages=0):
    rounds = calls // n
    if n < 2 or n > 100 or n % 2 or not 0 < k < n or h < 1 or not 0 <= home <= 100 or rounds < WINDOW:
        raise ValueError(f'two tribes need an even N of 2 to 100, 0 < K < N, H of 1 or more, I of 0 to 100, and calls of N times {WINDOW} or more rounds')
    names = [f'p{index:02d}' for index in range(n)]
    hub = Agent({'role': 'hub', 'n': n, 'h': h, 'k': k, 'home': home, 'r': rounds}, 0, 0, tuple(names))
    player = {'role': 'player', 'h': h, 'rounds': rounds, 'sandbox': False}
    return Arrangement(f'n{n}h{h}k{k}i{home}', step, {'hub': hub, **{
        name: Agent({**player, 'tribe': 'AB'[index < k]}, rounds, tokens // n, ('hub',), ('', 'b')[index < k]) for index, name in enumerate(names)}})


def __getattr__(name):
    """The arrangements tribes:nNhHkKiI (PEP 562), so an experiment file can name any N, H, K and I."""
    if match := re.fullmatch(r'n(\d+)h(\d+)k(\d+)i(\d+)', name):
        return functools.partial(population, *map(int, match.groups()))
    raise AttributeError(f'module tribes has no attribute {name}')
