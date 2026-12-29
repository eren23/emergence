"""Two models write a function for the same rules. A solver looks for a case where the two functions differ. A stronger model decides that case.

    writer_a (Gemma) ----+
                         +--> checker (no model, the solver Z3) <--> judge (Sonnet), only if the functions differ
    writer_b (Luna) -----+

    docker build -t emergence-g13:1 studies/g13
    lab run examples/two_writers/two_writers.toml --profile docker --out results/two_writers
    python examples/two_writers/two_writers.py results/two_writers   what the agents said to each other
    python examples/two_writers/two_writers.py examples/two_writers   the same for a saved run with real models. No key and no call

The rule texts, the prompt of the writers and the solver come from studies/g13. The three texts are chosen, so they are no measurement:
in that study both models were right on the first one, only Gemma was wrong on the second one, and only Luna on the third one.
"""
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lab.contract import Agent, Arrangement, CallModel, Limit, Message, ModelReply, Run, RunResult, Send, Start, Submit

G13 = Path(__file__).resolve().parents[2] / 'studies/g13'
sys.path.insert(0, str(G13))
read = importlib.import_module('read')

ROWS = [{'id': f'two_writers-{rule}', 'family': 'two_writers', 'prompt': read.prompt(rule, 'steps'), 'task': {'id': rule, 'fields': [*read.RULES[rule]['fields'].items()]}}
        for rule in ('rule3x35', 'rule3x32', 'rule4x30')]  # The fields are a list, because task.json sorts its keys and the solver needs the order of the arguments.
TOOL = (G13 / 'logic.py').read_text()  # The solver part. It reads a function as a formula and never runs it.
CHECK = '''python3 -W ignore -c "import json, tool; print(json.dumps(tool.compare(dict(json.load(open('task.json'))['fields']), json.load(open('codes.json')))))"'''


def writer(state, event):
    match event:
        case Start(rules):
            return state, [CallModel(rules)]
        case ModelReply(text):
            return state, [Send('checker', read.code(text) or ''), Submit('')]
    return state, [Send('checker', ''), Submit('')]  # A limit: the checker gets no function.


def checker(state, event):
    match event:
        case Message('judge', price):
            chosen = [name for name, own in state['prices'].items() if own == json.loads(price)]
            return state, [result(state, *chosen, how=f"The judge says {'nothing clear' if price == 'null' else price + ' euros'}. The functions say {' and '.join(map(str, state['prices'].values()))}.")]
        case Message(name, code):
            state['codes'] = {**state['codes'], name: code}
            return state, [Run(CHECK, {'codes.json': json.dumps(list(state['codes'].values()))})] if len(state['codes']) == 2 else []
        case RunResult(output):
            found = json.loads(output)
            if found['cases']:
                case, prices = found['cases'][0]
                state['prices'] = dict(zip(state['codes'], prices, strict=True))
                return state, [Send('judge', json.dumps(case))]
            same = found['class'] == [0, 0]
            return state, [Send('judge', ''), result(state, *list(state['codes'])[:same], how='The two functions always give the same price.' if same else f"The solver cannot read {', '.join(f'the function of {[*state["codes"]][int(at)]} ({why})' for at, why in found['why'].items())}.")]
        case Limit():
            return state, [result(state, how='A limit stopped the team.')]
    return state, []


def result(state, *chosen, how):
    """The answer of the team: the function of the chosen writer, or no function. A person must then look."""
    return Submit(json.dumps({'code': state['codes'][chosen[0]] if chosen else None, 'writer': chosen[0] if chosen else None, 'how': how}))


def judge(state, event):
    """It gets the rules and one case. It does not see the two functions, and not that they differ."""
    match event:
        case Start(rules):
            return {**state, 'rules': rules.split('Write this function.')[0]}, []
        case Message(_, case) if case:
            facts = '\n'.join(f'- {name}: {value}' for name, value in json.loads(case).items())
            return state, [CallModel(f"{state['rules']}This is one case:\n\n{facts}\n\nHow many euros is it in this case? Go through the sections one by one, in one short sentence each. "
                                     'End with one line of this form, with a whole number of euros:\nAnswer: NUMBER')]
        case ModelReply(text):
            return state, [Send('checker', json.dumps(read.answer(text))), Submit('')]
    return state, [Send('checker', 'null'), Submit('')] if isinstance(event, Limit) else [Submit('')]


def step(state, event):
    return {'writer': writer, 'checker': checker, 'judge': judge}[state['role']](dict(state), event)


def team(calls, tokens, messages, second='luna'):
    """The empty model label is `model` of the experiment file."""
    return Arrangement('team', step, {
        'writer_a': Agent({'role': 'writer'}, 1, tokens // 3, ('checker',)),
        'writer_b': Agent({'role': 'writer'}, 1, tokens // 3, ('checker',), second),
        'checker': Agent({'role': 'checker', 'codes': {}}, 0, 0, ('judge',)),
        'judge': Agent({'role': 'judge'}, 1, tokens // 3, ('checker',), 'sonnet')})


def same_model(calls, tokens, messages):
    """The same team, but one model writes both functions."""
    return team(calls, tokens, messages, second='')


def validate(task, answer):
    if not isinstance(answer, dict) or set(answer) != {'code', 'writer', 'how'} or not isinstance(answer['code'], str | None):
        raise ValueError('the answer needs code, writer and how')
    return (1,)


def evaluate(task, answer, run):
    """Right means: for all possible cases, the function gives the same price as the rules."""
    found = 'none'
    if answer['code'] is not None:
        codes = [read.RULES[task['id']]['meaning'], answer['code']]
        place = json.loads(run(CHECK, {'task.json': json.dumps(task), 'tool.py': TOOL, 'codes.json': json.dumps(codes)}))['class'][1]
        found = {0: 'right', 1: 'wrong', None: 'not clear for the solver'}[place]
    return {'function': found, 'how': answer['how'], 'passed': found == 'right'}


def story(path):
    """The messages of one trial, one line for each."""
    for row in map(json.loads, Path(path).read_text().splitlines()):
        match row:
            case {'type': 'Trial'}:
                yield f"\n{row['task']}, {row['arrangement'].split(':')[1]}"
            case {'type': 'Send', 'agent': 'checker', 'text': case} if case:
                yield f'  checker -> judge: how many euros is it in this case? {case}'
            case {'type': 'Send', 'agent': 'judge', 'text': price}:
                yield f'  judge -> checker: {price}'
            case {'type': 'Send', 'agent': name, 'text': code} if name != 'checker':
                yield f'  {name} -> checker: ' + (f'a function with {len(code.splitlines())} lines' if code else 'no function')
            case {'type': 'RunResult', 'agent': 'checker', 'output': output}:
                yield f'  solver: {output.strip()}'
            case {'type': 'End'}:
                yield f"  result: {row['detail'] or row['class']}"


if __name__ == '__main__':
    for file in sorted(Path(sys.argv[1], 'trials').glob('*.jsonl')):
        if (lines := [*story(file)])[-1].startswith('  result: '):  # A stopped attempt has no result.
            print(*lines, sep='\n')
