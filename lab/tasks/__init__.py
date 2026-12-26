"""Load the public tasks of the task modules and score submissions with the private data of each module."""
from dataclasses import dataclass
from importlib import import_module
import re

from .common import ScorerFault, decode, digest, encode


@dataclass(frozen=True)
class Task:
    id: str
    family: str
    prompt: str
    files: dict[str, str]


@dataclass(frozen=True)
class Score:
    value: float
    graded: float | None
    detail: str


TASK_LIMIT = 32768  # The bytes of task.json that the selection reads.
EXTRA = {}  # The task modules of the experiment (key task_modules): family name -> module.


def register(name):
    """Import one task module from the path and add its family to the catalog. The family is the module name.
    The module has ROWS, validate(task, answer), evaluate(task, answer, run) and optionally TOOL, the text of its tool.py."""
    if not name.isidentifier():
        raise ValueError(f'task module {name}: the name must be a Python identifier')
    try:
        module = import_module(name)
    except Exception as error:
        raise ValueError(f'task module {name}: {type(error).__name__}: {error}') from None
    rows = getattr(module, 'ROWS', None)
    good = lambda row: (isinstance(row, dict) and row.get('family') == name and isinstance(row.get('prompt'), str) and isinstance(row.get('task'), dict)
                        and isinstance(row.get('id'), str) and re.fullmatch(r'[A-Za-z0-9][\w-]{0,99}', row['id'], re.ASCII))  # The id is part of a file name. A dot would match the records of another trial.
    if (not isinstance(rows, list) or not rows or not all(map(good, rows)) or not isinstance(getattr(module, 'TOOL', ''), str)
            or not all(callable(getattr(module, f, None)) for f in ('validate', 'evaluate'))):
        raise ValueError(f'task module {name} needs ROWS (rows with an id of letters, digits, _ and -, family {name}, prompt and task), validate and evaluate')
    EXTRA.pop(name, None)
    seen = {row['id'] for row in catalog()}
    for row in rows:
        if row['id'] in seen:
            raise ValueError(f"task module {name} repeats the task id {row['id']}")
        if len(encode(row['task'])) > TASK_LIMIT:
            raise ValueError(f"task module {name}: the task of {row['id']} has more than {TASK_LIMIT} bytes as JSON")
        seen.add(row['id'])
    EXTRA[name] = module


def catalog():
    """The rows of the task modules."""
    return [row for module in EXTRA.values() for row in module.ROWS]


def load(family: str | None = None) -> list[Task]:
    """Return the prompt and the public files of each task: task.json, tool.py if the module has TOOL, and the starter files of the task."""
    tasks = []
    for row in catalog():
        kind, task = row['family'], row['task']
        if family is not None and kind != family:
            continue
        tool = {'tool.py': EXTRA[kind].TOOL} if hasattr(EXTRA[kind], 'TOOL') else {}
        tasks.append(Task(row['id'], kind, row['prompt'], {'task.json': encode(task).decode(), **tool, **task.get('starter', {})}))
    return tasks


def select(task: Task, answers: dict[str, str | None], notes=None) -> str | None:
    """Return the best public candidate. Use the smallest text hash to break a tie.
    A dict in `notes` gets the public rank and text hash of each answer, or the reason of its refusal."""
    public = decode(task.files['task.json'], TASK_LIMIT)
    choices, notes = [], {} if notes is None else notes
    for agent, text in answers.items():
        if not text:
            notes[agent] = {'refused': 'no answer'}
            continue
        try:
            rank = EXTRA[task.family].validate(public, decode(text))
            choices.append((tuple(-value for value in rank), digest(text.encode('utf-8')), text))
            notes[agent] = {'rank': list(rank), 'sha256': choices[-1][1]}
        except Exception as error:
            notes[agent] = {'refused': ' '.join(str(error).split())[:300] or type(error).__name__}
    return min(choices, key=lambda choice: choice[:2])[2] if choices else None


def score(task: Task, answer: str, run=None) -> Score:
    """Return binary trial quality and the components of the scorer of the task module. The answer passed its validate.

    The driver starts a fresh isolated sandbox with Python 3 for each run call.
    The callback materializes the supplied files, executes the command, and returns its text output.
    """
    try:
        row = next(row for row in catalog() if row['id'] == task.id and row['family'] == task.family)
        decoded = decode(answer)
        try:
            components = EXTRA[task.family].evaluate(row['task'], decoded, run)
        except ValueError:  # A malformed answer: quality 0.
            raise
        except Exception as error:
            raise ScorerFault(f'task module {task.family}: evaluate raised {type(error).__name__}: {error}') from error
        if type(components.get('passed') if isinstance(components, dict) else None) is not bool:
            raise ScorerFault(f'task module {task.family}: passed must be true or false')
        value = float(components['passed'])
        detail = f'quality={value:g}, graded=None; ' + encode(components).decode()
        return Score(value, None, detail)
    except ScorerFault:
        raise
    except Exception as exc:
        reason = ' '.join(str(exc).split()) or type(exc).__name__
        return Score(0.0, None, 'quality=0, graded=None, components unavailable; format or execution fault: ' + reason)
