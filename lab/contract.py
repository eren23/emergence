"""The contract of the lab: events, actions, limits, the budget of an agent, and what an arrangement is.

An arrangement gives each agent one pure step function:

    step(state, event) -> (state, actions)

A driver calls it. The state is the only memory of an agent between two steps.
A driver can thus stop after each step and start again in a new process.
A step function can put the key `fault` into its state. The driver writes each new value to the record.
"""
import json
from bisect import bisect
from collections.abc import Callable, MutableMapping
from dataclasses import asdict, dataclass, field
from typing import Literal, NotRequired, TypedDict, get_args

STATE_LIMIT = 32768  # Bytes of one state as JSON. The kernel has the same limit.
EVENT_LIMIT = 8192   # Bytes of one event as JSON. The kernel has the same limit.
RUN_SECONDS = 10     # Time limit of one `Run`. A step on the kernel has 15 seconds.
REPLY_TOKENS = 2048  # The most tokens of one model reply.


# Events: what a driver gives to a step function.

@dataclass(frozen=True)
class Start:
    task: str  # The public task statement.

@dataclass(frozen=True)
class ModelReply:
    text: str

@dataclass(frozen=True)
class RunResult:
    output: str  # The standard output and the error output of the command, in this order.

@dataclass(frozen=True)
class Message:
    sender: str
    text: str

@dataclass(frozen=True)
class Limit:
    kind: str  # "calls", "tokens", "size" or "stalled". The agent gets no more model calls.


# Actions: what a step function asks the driver to do.

@dataclass(frozen=True)
class CallModel:
    prompt: str  # The reply comes as one `ModelReply`.

@dataclass(frozen=True)
class Run:
    """Run a command in the sandbox of the agent. The result comes as one `RunResult`.

    Each `Run` starts in a new working directory that has the task files and `files`.
    Nothing that the command writes stays for the next `Run`.
    """
    command: str
    files: dict[str, str] = field(default_factory=dict)

@dataclass(frozen=True)
class Send:
    receiver: str  # The driver delivers the text only to a declared peer of the sender.
    text: str

@dataclass(frozen=True)
class Submit:
    answer: str  # The answer of the agent. The agent gets no more events.


Event = Start | ModelReply | RunResult | Message | Limit
Action = CallModel | Run | Send | Submit
Step = Callable[[dict, Event], tuple[dict, list[Action]]]


@dataclass(frozen=True)
class Agent:
    state: dict                  # The state of the first step.
    calls: int                   # The most model calls that the driver permits.
    tokens: int                  # The most model tokens that the driver permits.
    peers: tuple[str, ...] = ()  # The agents that can get a `Send` of this agent.
    model: str = ''              # A name of `models` in the experiment file. Empty: `model` of the experiment.


@dataclass(frozen=True)
class Arrangement:
    name: str
    step: Step
    agents: dict[str, Agent]


# The record of an attempt (trials/ID.jsonl): one JSON row for each line. The driver writes them with sorted keys.
TrialClass = Literal['scored', 'format', 'budget', 'platform']  # The class of a trial in its End row.
CLASSES = get_args(TrialClass)


class Planned(TypedDict):  # One trial of the plan of a run (run.json).
    id: str
    task: str
    arrangement: str
    repeat: int


class TrialRow(Planned):  # The first row of each attempt.
    type: Literal['Trial']
    attempt: int
    run_id: str
    profile: str
    time: float
    model: str
    models: NotRequired[dict[str, str]]  # Only if the experiment has models.
    code: str
    limits: dict[str, int]


# The last row of an attempt that ended. The class syntax cannot name the key `class`.
EndRow = TypedDict('EndRow', {'type': Literal['End'], 'class': TrialClass, 'quality': float, 'tokens': int, 'cost': float | None, 'time': float,
                              'answer': str | None, 'agent': str | None, 'selection': dict[str, dict[str, object]], 'detail': str})


class AgentStamp(TypedDict):
    agent: str
    seq: int
    time: float


class StartRow(AgentStamp):
    type: Literal['Start']
    task: str


class ModelReplyRow(AgentStamp):
    type: Literal['ModelReply']
    text: str
    tokens: int
    cost: float | None
    disposition: NotRequired[str]
    error: NotRequired[str]


class RunResultRow(AgentStamp):
    type: Literal['RunResult']
    output: str
    exit: int | None
    timed_out: bool


class MessageRow(AgentStamp):
    type: Literal['Message']
    sender: str
    text: str


class LimitRow(AgentStamp):
    type: Literal['Limit']
    kind: Literal['calls', 'tokens', 'size', 'stalled']
    used: NotRequired[int]
    limit: NotRequired[int]
    needed: NotRequired[int]


class CallModelRow(AgentStamp):
    type: Literal['CallModel']
    prompt: str


class RunRow(AgentStamp):
    type: Literal['Run']
    command: str
    files: dict[str, str] | list[str]  # The scorer records only the names.


class SendRow(AgentStamp):
    type: Literal['Send']
    receiver: str
    text: str
    refused: NotRequired[bool]


class SubmitRow(AgentStamp):
    type: Literal['Submit']
    answer: str


class UnexpectedRow(AgentStamp):
    type: Literal['Unexpected']


class FaultRow(AgentStamp):
    type: Literal['Fault']
    reason: str
    platform: NotRequired[bool]
    raised: NotRequired[bool]
    traceback: NotRequired[str]


AgentRow = StartRow | ModelReplyRow | RunResultRow | MessageRow | LimitRow | CallModelRow | RunRow | SendRow | SubmitRow | UnexpectedRow | FaultRow
RecordRow = TrialRow | AgentRow | EndRow


def encode(item: Event | Action) -> dict:
    """One event or action as JSON data, for the record of a trial and for the kernel."""
    return {"type": type(item).__name__, **asdict(item)}


def rejected(actions: object) -> list[dict[str, object]]:
    """Record the declared actions in a refused step. Keep the original fault."""
    if not isinstance(actions, (list, tuple)):
        return []
    return [encode(a) if type(a) in get_args(Action) else {'type': 'Unexpected'} for a in actions]


def event_size(event: Event) -> int:
    """Return the byte count of the complete event as canonical JSON."""
    return len(json.dumps(encode(event), ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode())


def _proposal_fault(actions: object, sender: str) -> str | None:
    if not isinstance(actions, (list, tuple)):
        return "the actions must be a list or tuple"
    if any(type(a) not in get_args(Action) for a in actions):
        return "unknown lab action"
    if any(isinstance(a, Send) and event_size(Message(sender, a.text)) > EVENT_LIMIT for a in actions):
        return f"Send Message exceeds the event limit of {EVENT_LIMIT} bytes"
    return None


def fault(state: dict, actions: list[Action], *, sender: str = "") -> str | None:
    """The reason why a driver must refuse the result of one step, or None.

    A step can ask for at most one reply (`CallModel` or `Run`), so the next event of the agent is known.
    """
    if not isinstance(state, dict):
        return "the state is not a dict"
    if reason := _proposal_fault(actions, sender):
        return reason
    try:
        size = len(json.dumps(state, sort_keys=True, allow_nan=False).encode())
    except (TypeError, ValueError):
        return "the state is not JSON data"
    if size > STATE_LIMIT:
        return f"the state has {size} bytes, and the limit is {STATE_LIMIT}"
    if sum(isinstance(a, (CallModel, Run)) for a in actions) > 1:
        return "one step asked for more than one reply"
    if any(isinstance(a, Submit) for a in actions[:-1]):
        return "an action follows the answer"
    return None


# The budget of an agent: the limits calls and tokens, and the use so far, used_calls and used_tokens. lab.drive and the step pod share it.
Refusal = tuple[Limit, dict[str, int]] | None  # The Limit and the numbers of its row, or None.


def admit(budget: MutableMapping[str, int], prompt: str, reply_tokens: int = REPLY_TOKENS) -> Refusal:
    """Refuse a CallModel when no call is left, or when the tokens left cannot hold a full reply and the prompt (4 bytes a token)."""
    needed = reply_tokens + len(prompt.encode()) // 4
    if budget['used_calls'] >= budget['calls']:
        return Limit('calls'), {'used': budget['used_calls'], 'limit': budget['calls']}
    if budget['tokens'] - budget['used_tokens'] < needed:
        return Limit('tokens'), {'used': budget['used_tokens'], 'limit': budget['tokens'], 'needed': needed}
    return None


def settle(budget: MutableMapping[str, int], tokens: int) -> Refusal:
    """Count the tokens of a reply. Refuse the reply when the use is now above the limit."""
    budget['used_tokens'] += tokens
    return (Limit('tokens'), {'used': budget['used_tokens'], 'limit': budget['tokens']}) if budget['used_tokens'] > budget['tokens'] else None


def bounded[E: (ModelReply, RunResult)](kind: Callable[[str], E], text: str, marker: str = '') -> E:
    """Return the event of the text. A text that does not fit the event limit loses its end, and the marker shows the cut."""
    if event_size(kind(text)) <= EVENT_LIMIT:
        return kind(text)
    # The longest start of the text that fits with the marker, by bisection: the sizes grow with the length.
    cut = bisect(range(1, len(text) + 1), False, key=lambda n: event_size(kind(text[:n] + marker)) > EVENT_LIMIT)
    return kind(text[:cut] + marker)
