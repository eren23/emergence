"""An example task family of another project: count the words of a text.

agents.toml names this module in task_modules, so the lab imports it from the folder of agents.toml.
The family name is the module name. Only the field `task` of a row enters the sandbox, as task.json.
"""
ROWS = [
    {'id': 'my_tasks-1', 'family': 'my_tasks',
     'prompt': 'Count the words of the text in task.json. The tool counts them. Return only the JSON object {"task_id": ID, "words": N}.',
     'task': {'id': 'my_tasks-1', 'text': 'The lab runs each command in a sandbox with no network.'},
     'expected': {'words': 11}},
    {'id': 'my_tasks-2', 'family': 'my_tasks',
     'prompt': 'Count the words of the text in task.json. The tool counts them. Return only the JSON object {"task_id": ID, "words": N}.',
     'task': {'id': 'my_tasks-2', 'text': 'Read the results as JSON lines.'},
     'expected': {'words': 6}},
]

# The text of tool.py. The agent runs `python3 tool.py`, with its arguments in arguments.json, next to task.json.
TOOL = '''import json
task = json.load(open('task.json'))
print(json.dumps({'task_id': task['id'], 'words': len(task['text'].split())}))
'''


def validate(task, answer):
    """Check the public form of an answer. Do not read expected data. Return a rank tuple: the higher rank wins."""
    if not isinstance(answer, dict) or set(answer) != {'task_id', 'words'} or answer['task_id'] != task['id']:
        raise ValueError('the answer needs exactly task_id and words')
    if type(answer['words']) is not int:
        raise ValueError('words must be an integer')
    return (1,)


def evaluate(task, answer, run=None):
    """Score an answer with the hidden data. Return components with a boolean passed.
    run(command, files) runs a command in the sandbox of the trial, after the sweep of the earlier run, and returns its output,
    for example a hidden test. A ValueError marks a malformed answer (quality 0). Another exception is a scorer fault (class platform)."""
    validate(task, answer)
    expected = next(row['expected'] for row in ROWS if row['task']['id'] == task['id'])
    return {'words': answer['words'], 'passed': answer['words'] == expected['words']}
