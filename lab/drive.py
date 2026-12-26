"""Run a deterministic trial and record each event and action."""
import json
import time
import traceback
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from . import contract as c


class Output(NamedTuple):
    """The result of one run in a sandbox: stdout and stderr as text, the exit status, and the time limit flag."""
    text: str
    code: int | None
    timed_out: bool


class PaidError(Exception):
    """A model call failed after the provider counted its use. The driver records the use, then raises the cause."""
    def __init__(self, cause, tokens, cost):
        super().__init__(str(cause))
        self.cause, self.tokens, self.cost = cause, tokens, cost


def jsonl(path: Path) -> Callable[[c.RecordRow], None]:
    """Return a recorder that appends one JSON line per item."""
    def record(item: c.RecordRow) -> None:
        with open(path, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(item, sort_keys=True) + "\n")
    return record


async def drive(arrangement, task, model, sandbox, record, reply_tokens=c.REPLY_TOKENS) -> dict[str, str | None]:
    """Run one trial and return each agent's answer or None. reply_tokens is the reply limit of each call and its reserve."""
    agents = arrangement.agents
    if c.event_size(c.Start(task.prompt)) > c.EVENT_LIMIT:
        raise ValueError(f"task prompt exceeds {c.EVENT_LIMIT} bytes")
    states = {}
    queues: dict[str, deque[tuple[c.Event, bool]]] = {name: deque([(c.Start(task.prompt), False)]) for name in agents}  # (event, already on record)
    answers = dict.fromkeys(agents)
    sequences = dict.fromkeys(agents, 0)
    budgets = {name: {'calls': a.calls, 'tokens': a.tokens, 'used_calls': 0, 'used_tokens': 0} for name, a in agents.items()}
    done, limited, stalled = set(), set(), set()

    def emit(name: str, item: c.Event | c.Action | dict[str, object], **extra: object) -> None:
        sequences[name] += 1
        fields = item if isinstance(item, dict) else c.encode(item)
        record({"agent": name, "seq": sequences[name], "time": time.time(), **fields, **extra})

    def put(name: str, event: c.Event, *, front: bool = False, **extra: object) -> None:
        """Record a decided event at once, so that a later fault cannot lose it, and queue it for the agent."""
        emit(name, event, **extra)
        (queues[name].appendleft if front else queues[name].append)((event, True))

    def fail(name: str, reason: str, **extra: object) -> None:
        emit(name, {"type": "Fault", "reason": reason, **extra})
        done.add(name)

    for name, agent in agents.items():
        reason = c.fault(agent.state, [])
        if reason:
            fail(name, reason)
        else:
            states[name] = json.loads(json.dumps(agent.state))

    # Sequential stepping limits throughput. Run agents with asyncio.gather when wall time matters.
    while len(done) < len(agents):
        progressed = False
        for name in sorted(agents):
            if name in done or not queues[name]:
                continue
            progressed = True
            event, recorded = queues[name].popleft()
            if not recorded:
                emit(name, event)
            if isinstance(event, c.Limit):
                limited.add(name)
            previous_fault = states[name].get("fault")
            try:
                state, actions = arrangement.step(states[name], event)
            except Exception as error:  # An error in one step function must not lose the record of the trial.
                fail(name, f"the step function raised {error!r}", raised=True,
                     traceback=traceback.format_exc().encode()[:2000].decode(errors="ignore"))
                continue
            reason = c.fault(state, actions, sender=name)
            if not reason and state.get("fault") and state["fault"] != previous_fault:
                emit(name, {"type": "Fault", "reason": state["fault"]})  # The cause comes before the actions that follow from it.
            if reason:
                for fields in c.rejected(actions):
                    emit(name, fields)
                fail(name, reason)
                continue
            states[name] = json.loads(json.dumps(state))
            for action in actions:
                refused = isinstance(action, c.Send) and (
                    action.receiver not in agents[name].peers or action.receiver not in agents)
                emit(name, action, **({"refused": True} if refused else {}))
                match action:
                    case c.CallModel(prompt):
                        if name in limited:
                            fail(name, "model call requested after Limit")
                            break
                        if refusal := c.admit(budgets[name], prompt, reply_tokens):
                            put(name, refusal[0], front=True, **refusal[1])  # A Limit row has the numbers that caused it.
                            break
                        try:
                            text, used, cost = await model(name, prompt, max_tokens=reply_tokens)
                        except PaidError as paid:  # The record keeps the use of a failed reply.
                            emit(name, c.ModelReply(""), tokens=paid.tokens, cost=paid.cost, error=str(paid.cause)[:500])
                            raise paid.cause from None
                        text = text.encode(errors="replace").decode()  # A paid reply must reach its row.
                        budgets[name]['used_calls'] += 1
                        over = c.settle(budgets[name], used)
                        size, reply = c.event_size(c.ModelReply(text)), c.bounded(c.ModelReply, text)
                        emit(name, reply, tokens=used, cost=cost)
                        if over:
                            put(name, over[0], front=True, **over[1])
                            break
                        if size > c.EVENT_LIMIT:
                            put(name, c.Limit("size"), used=size, limit=c.EVENT_LIMIT)
                        else:
                            queues[name].append((reply, True))
                    case c.Run(command, files):
                        run = await sandbox(name, command, {**task.files, **files})
                        put(name, c.bounded(c.RunResult, run.text, "\n[output truncated]"), exit=run.code, timed_out=run.timed_out)
                    case c.Send(receiver, text):
                        if receiver in agents[name].peers and receiver in agents:
                            queues[receiver].append((c.Message(name, text), False))
                    case c.Submit(answer):
                        answers[name] = answer
                        done.add(name)
        if not progressed:
            waiting = set(agents) - done - stalled
            if not waiting:
                break
            for name in sorted(waiting):
                stalled.add(name)
                put(name, c.Limit("stalled"))
    return answers

