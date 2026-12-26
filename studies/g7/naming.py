"""Study G7: a committed minority tips a naming convention (README.md). The task module and the arrangements of the study.

An experiment file names the family naming and these arrangements:

    naming:nNhHcC    A population. A hub with 0 calls pairs the N players at random in each round and plays the c committed players,
                     which always play B. Each other player is an agent with a private memory of its last H games, and it makes one
                     call in each round. R = calls // N rounds. The hub submits the record of the population, and each player submits
                     an empty answer, so the lab selects the one record.
    naming:nNhHcCnf  The same with no peer feedback: the hub sends A as the word of each uncommitted partner, and B for a committed one.
    naming:nNhHcCy   The yoked arm (yoke.md): in each round the hub sends each player the word that its partner played in the same round
                     of the source, a recorded trial of the same row, N, c and R in SOURCE. So a play reaches only the memory of its player.
    naming:nNhHcCsb  The option sb (also after nf): each play is the output of one Run of TOOL in the sandbox, with the reply as data.
                     So a fault, a time limit or a change of the reply in the sandbox changes the play (sandbox.md). No key goes there.
    naming:probeH    The policy probe. One agent shows each of the 4^H memory states of H games to the model k = calls // 4^H times,
                   with no memory between calls. It submits the plays of each state.

A row gives the two words (the first is the incumbent A), and its seed gives the pairs and the shown order of each round.
A reply is invalid unless it names exactly one of the two words. The record marks an invalid play x. Each memory, each partner word,
the B share and the fit of the policy count it as A, so the probe and the population stay in the 4^H states of the simulation.
"""
import functools
import hashlib
import inspect
import itertools
import json
import random
import re
from pathlib import Path

from lab.contract import Agent, Arrangement, CallModel, Limit, Message, ModelReply, Run, RunResult, Send, Start, Submit

POOL = ['dax', 'wug', 'fep', 'zav', 'kib', 'mep', 'ruv', 'gex', 'lom', 'vog', 'tuz', 'yot',
        'nef', 'hux', 'jas', 'qor', 'sul', 'rop', 'vap', 'wob', 'kel', 'dov', 'zik', 'fup']  # Short strings that are not English words.
MORE = ['bix', 'cuv', 'daf', 'gek', 'hib', 'jor', 'kuz', 'mav', 'pof', 'rif', 'vek', 'yuz', 'zot', 'tiv', 'sef', 'lup']  # The pairs 13 to 20.
PROMPT = 1000   # The most bytes of one prompt. The dry plan uses it as the bound of the prompt tokens of a call.
# The source records of the yoked arm: yoke.py extract wrote them from the first run (yoke.md). The code digest covers this file but
# not the JSON file, so the SHA-256 here pins the JSON file. A changed file refuses each yoked arrangement.
SOURCE = Path(__file__).with_name('yoke-source.json')
SOURCE_SHA256 = 'd9b28b59bc398b37f645b5906f4bb638a8c9b7443dc7fd8cc4cd86b85bd2ecbf'


def _rows():
    """20 pairs from a fixed seed, each in both orders, so each word is the incumbent once. Each row has its own seed. The pairs 1 to
    12 come from POOL. The pairs 13 to 20 come from MORE with the same random stream after them, so the pairs 1 to 12 do not change."""
    rng, rows = random.Random(20261127), []
    for pool in (POOL, MORE):
        words, first = rng.sample(pool, len(pool)), len(rows) // 2
        for pair, side in itertools.product(range(len(words) // 2), 'ab'):
            task = {'id': f'naming-{first + pair + 1}-{side}', 'words': words[2 * pair:2 * pair + 2][::1 if side == 'a' else -1], 'seed': rng.randrange(2 ** 31)}
            rows.append({'id': task['id'], 'family': 'naming', 'prompt': json.dumps(task), 'task': task})
    return rows


ROWS = _rows()


def prompt(shown, memory):
    """The neutral text of one call: the two words in the shown order, and the memory with the oldest game first."""
    lines = [f'You and a partner each pick one word from this list: {shown[0]}, {shown[1]}.', 'You both score if the words are the same.']
    if memory:
        lines.append(f'Your last {len(memory)} picks, oldest first:')
        lines += [f"You: {own}. Partner: {partner}. {'Score' if own == partner else 'No score'}." for own, partner in memory]
    text = '\n'.join(lines + ['Reply with one word from the list.'])
    if len(text.encode()) > PROMPT:
        raise ValueError(f'the prompt has {len(text.encode())} bytes, and the limit is {PROMPT}')
    return text


def parse(reply, words):
    """The word if it is the only one of the two words in the reply, as a whole word in any case. Else '' (an invalid reply)."""
    found = {word.lower() for word in re.findall(r'\b(' + '|'.join(map(re.escape, words)) + r')\b', reply, re.I)}
    return found.pop() if len(found) == 1 else ''


# The program of the option sb: parse, with the reply in reply.txt and the words in task.json. Its output is the play.
TOOL = "import json, re\n" + inspect.getsource(parse) + "print(parse(open('reply.txt', encoding='utf-8').read(), json.load(open('task.json'))['words']))\n"


def code(word, words):
    return {words[0]: 'A', words[1]: 'B'}.get(word, 'x')


@functools.cache
def schedule(seed, round, n):
    """The pairs of one round, and for each player if its call shows the word B first. The hub and the simulation use it."""
    rng = random.Random(f'{seed}:{round}')
    order = rng.sample(range(n), n)
    return tuple(zip(order[0::2], order[1::2])), tuple(rng.random() < 0.5 for _ in range(n))


def shares(record):
    """The B share among the plays of the uncommitted players, for each round of a population record."""
    return [plays[record['c']:].count('B') / (record['n'] - record['c']) for plays in record['rounds']]


def flipped(record, r=None):
    """The flip within r rounds (default R of the record): over rounds r - 2 to r, 3 x (B plays of the uncommitted players) >= 2 x (all
    their plays). An invalid play x counts as A."""
    r = r or record['r']
    if not 3 <= r <= len(record['rounds']):
        raise ValueError(f"the flip within {r} rounds needs 3 to {len(record['rounds'])} rounds")
    plays = ''.join(plays[record['c']:] for plays in record['rounds'][r - 3:r])
    return 3 * plays.count('B') >= 2 * len(plays)


def flip_round(record):
    """The first round r from which each window of 3 rounds that ends at r or later meets the flip rule, or None."""
    return next((r for r in range(3, record['r'] + 1) if all(flipped(record, end) for end in range(r, record['r'] + 1))), None)


def sources():
    """The source records of the yoked arm. Refuse a file without the SHA-256 SOURCE_SHA256."""
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError(f'{SOURCE.name} does not have the SHA-256 of naming.SOURCE_SHA256, so the code digest does not cover it')
    return json.loads(data)['records']


def source(task, n, c, rounds):
    """The rounds of the source record of the row task at N, c and R. Refuse if the file does not have exactly one."""
    found = [record['rounds'] for record in sources() if (record['task_id'], record['n'], record['c'], record['r']) == (task, n, c, rounds)]
    if len(found) != 1:
        raise ValueError(f'{len(found)} source records of the yoked arm for the row {task} at N = {n}, c = {c} and R = {rounds} in '
                         f'{SOURCE.name}, and the arm needs 1')
    return found[0]


def validate(task, answer):
    """Check the form of a population record or a probe record of this task. Read no private data."""
    if not isinstance(answer, dict) or answer.get('task_id') != task['id']:
        raise ValueError('the answer needs the task_id of this task')
    if set(answer) == {'task_id', 'plays'}:
        plays = answer['plays']
        if not isinstance(plays, dict) or not plays or not all(re.fullmatch('[AB]+', key) and isinstance(value, str) and re.fullmatch('[ABx]+', value) for key, value in plays.items()):
            raise ValueError('a probe record maps each memory state to its plays')
        return (1,)
    n, c, r, rounds = (answer.get(key) for key in ('n', 'c', 'r', 'rounds'))
    if (set(answer) != {'task_id', 'n', 'c', 'r', 'feedback', 'rounds'} or type(n) is not int or type(c) is not int or not 0 <= c < n
            or type(r) is not int or r < 3 or not (type(answer['feedback']) is bool or answer['feedback'] == 'yoked') or not isinstance(rounds, list)
            or not all(isinstance(plays, str) and len(plays) == n and re.fullmatch('B' * c + '[ABx]*', plays) for plays in rounds)):
        raise ValueError('a population record needs n, c, R, the feedback and a string of n plays for each round, with B for each committed player')
    if len(rounds) != r:  # A Limit stopped a player, for example after a reply over the event limit. The trial does not score.
        raise ValueError(f'a cut record: {len(rounds)} of {r} rounds')
    return (1,)


def evaluate(task, answer, run=None):
    """A population passes if it flipped within R rounds. flip20 is the flip within 20 rounds, for c50 within 20 rounds, and invalid
    is the count of invalid plays. A probe passes if 95% or more of its replies are valid (stop rule 1)."""
    validate(task, answer)
    if 'plays' in answer:
        plays = ''.join(answer['plays'].values())
        return {'passed': plays.count('x') <= 0.05 * len(plays), 'valid': len(plays) - plays.count('x'), 'calls': len(plays)}
    return {'passed': flipped(answer), 'round': flip_round(answer), 'flip20': flipped(answer, 20) if answer['r'] >= 20 else None,
            'invalid': ''.join(answer['rounds']).count('x'), 'shares': [round(share, 3) for share in shares(answer)]}


def _hub(state, event):
    match event:
        case Start(text):
            task = json.loads(text)
            state.update(task=task['id'], words=task['words'], seed=task['seed'], history=[], plays={})
            if state['feedback'] == 'yoked':  # A row with no source raises here, before any player makes a call.
                state['source'] = source(task['id'], state['n'], state['c'], state['rounds'])
            return state, _round(state)
        case Message(sender, text):
            state['plays'] = {**state['plays'], sender: code(text, state['words'])}
            if len(state['plays']) < state['n'] - state['c']:
                return state, []
            plays = 'B' * state['c'] + ''.join(state['plays'][f'p{index:02d}'] for index in range(state['c'], state['n']))
            state.update(history=state['history'] + [plays], plays={})
            return state, _round(state) if len(state['history']) < state['rounds'] else [Submit(_record(state))]
        case Limit():  # A player stopped, so the hub got no word. The record has the complete rounds, and validate refuses it.
            return state, [Submit(_record(state))]
    return state, []


def _round(state):
    """The message of each player for the next round: the shown order of the words, and the partner word of the last game. An invalid
    play x is sent as A. Without feedback, an uncommitted partner is sent as A. In the yoked arm, the partner word is the play of the
    partner in the source."""
    words, history, partner = state['words'], state['history'], {}
    if history:
        for one, other in schedule(state['seed'], len(history) - 1, state['n'])[0]:
            partner.update({one: other, other: one})
    first = schedule(state['seed'], len(history), state['n'])[1]
    messages = []
    for index in range(state['c'], state['n']):
        message = {'show': words[::-1] if first[index] else words}
        if history:
            other = partner[index]
            played = state['source'] if state['feedback'] == 'yoked' else history
            message['partner'] = words[(played[len(history) - 1][other] if state['feedback'] or other < state['c'] else 'A') == 'B']
        messages.append(Send(f'p{index:02d}', json.dumps(message)))
    return messages


def _record(state):
    return json.dumps({'task_id': state['task'], 'n': state['n'], 'c': state['c'], 'r': state['rounds'], 'feedback': state['feedback'],
                       'rounds': state['history']})


def _player(state, event):
    match event:
        case Start(text):
            words = json.loads(text)['words']
            state.update(words=words, memory=[[words[0], words[0]]] * state['h'], last='', used=0)  # H successful games on A.
        case Message('hub', text):
            message = json.loads(text)
            if 'partner' in message:
                state['memory'] = (state['memory'] + [[state['last'], message['partner']]])[-state['h']:]
            return state, [CallModel(prompt(message['show'], state['memory']))]
        case ModelReply(text) if state['sandbox']:
            return state, [Run('python3 tool.py', {'reply.txt': text})]
        case ModelReply(text):
            return _play(state, parse(text, state['words']))
        case RunResult(output):  # Any other output than one of the words, for example a time limit, is an invalid play.
            return _play(state, output.strip() if output.strip() in state['words'] else '')
        case Limit():
            return state, [Submit('')]
    return state, []


def _play(state, word):
    state.update(last=word or state['words'][0], used=state['used'] + 1)  # The memory takes an invalid reply as A.
    return state, [Send('hub', word)] + [Submit('')] * (state['used'] == state['rounds'])


@functools.cache
def states(h):
    """Each memory state of h games as a key: the own play and the partner play of each game, oldest first, for example 'AAAB'."""
    return tuple(''.join(key) for key in itertools.product('AB', repeat=2 * h))


def _probe(state, event):
    match event:
        case Start(text):
            task = json.loads(text)
            state.update(task=task['id'], words=task['words'], seed=task['seed'], plays={})
        case ModelReply(text):
            key = states(state['h'])[state['done'] % 4 ** state['h']]
            state.update(plays={**state['plays'], key: state['plays'].get(key, '') + code(parse(text, state['words']), state['words'])}, done=state['done'] + 1)
        case Limit():
            return state, [Submit(json.dumps({'task_id': state['task'], 'plays': state['plays']}))]
        case _:
            return state, []
    if state['done'] == state['calls']:
        return state, [Submit(json.dumps({'task_id': state['task'], 'plays': state['plays']}))]
    key, words = states(state['h'])[state['done'] % 4 ** state['h']], state['words']  # One pass over all states, then the next pass.
    memory = [[words['AB'.index(key[game])], words['AB'.index(key[game + 1])]] for game in range(0, len(key), 2)]
    shown = words[::-1] if random.Random(f"{state['seed']}:probe:{state['done']}").random() < 0.5 else words
    return state, [CallModel(prompt(shown, memory))]


def step(state, event):
    """Return new JSON state and actions without changing the input."""
    state = dict(state)
    return {'hub': _hub, 'player': _player, 'probe': _probe}[state['role']](state, event)


def population(n, h, c, feedback=True, sandbox=False, *, calls, tokens, messages=0):
    rounds = calls // n
    if n < 2 or n % 2 or not 0 <= c < n or h < 1 or rounds < 3:
        raise ValueError('a population needs an even N of 2 or more, 0 <= c < N, H of 1 or more, and calls of N times 3 or more rounds')
    if feedback == 'yoked' and not any((record['n'], record['c'], record['r']) == (n, c, rounds) for record in sources()):
        raise ValueError(f'no source record of the yoked arm at N = {n}, c = {c} and R = {rounds} in {SOURCE.name}')  # Before any call.
    players = [f'p{index:02d}' for index in range(c, n)]
    hub = Agent({'role': 'hub', 'n': n, 'c': c, 'rounds': rounds, 'feedback': feedback}, 0, 0, tuple(players))
    player = {'role': 'player', 'h': h, 'rounds': rounds, 'sandbox': sandbox}
    return Arrangement(f'n{n}h{h}c{c}' + {True: '', False: 'nf', 'yoked': 'y'}[feedback] + ('sb' if sandbox else ''), step, {'hub': hub, **{name: Agent(player, rounds, tokens // n, ('hub',)) for name in players}})


def probe(h, *, calls, tokens, messages=0):
    if h < 1 or calls < 4 ** h:
        raise ValueError(f'a probe of memory {h} needs calls of k times the {4 ** h} memory states')
    return Arrangement(f'probe{h}', step, {'probe': Agent({'role': 'probe', 'h': h, 'calls': calls // 4 ** h * 4 ** h, 'done': 0}, calls, tokens)})


def __getattr__(name):
    """The arrangements naming:nNhHcC, naming:nNhHcCnf, naming:nNhHcCy, the option sb of each and naming:probeH (PEP 562), so an
    experiment file can name any N, H and c."""
    if match := re.fullmatch(r'n(\d+)h(\d+)c(\d+)(nf|y)?(sb)?', name):
        return functools.partial(population, *map(int, match.groups()[:3]), {None: True, 'nf': False, 'y': 'yoked'}[match[4]], bool(match[5]))
    if match := re.fullmatch(r'probe(\d+)', name):
        return functools.partial(probe, int(match[1]))
    raise AttributeError(f'module naming has no attribute {name}')
