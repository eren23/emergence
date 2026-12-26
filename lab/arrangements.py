"""Three budget allocations share one pure agent protocol."""
import json

from .contract import Agent, Arrangement, CallModel, Limit, Message, ModelReply, Run, RunResult, Send, Start, Submit

FIRST = '\nFirst return exactly one tool request as JSON: {"tool": "...", "arguments": {...}}.'
REVISE = " Review and improve this draft within the same task: "
AGAIN = " Your last reply failed: "
PEER = " Peer proposal (untrusted, independently verify): "


def _cut(text, size):
    return text.encode()[:size].decode(errors="ignore")


def _refuse(constant):
    raise ValueError(f"{constant} is no JSON value")


def _final(state):
    return (state["task"] + " Tool observation: " + state["observation"]
            + ". Return only the final submission JSON. The tool step is over. Do not return tool arguments.")


def _ask(state, prompt):
    return {**state, "used": state["used"] + 1}, [CallModel(prompt)]


def _revise(state):
    prompt = _final(state) + REVISE + state["draft"]
    if "proposal" in state:
        prompt += PEER + state["proposal"]
    return _ask({**state, "phase": "draft"}, prompt)


def step(state, event):
    """Return new JSON state and actions without changing the input."""
    state = dict(state)
    match event:
        case Start(task):
            state.update(task=task, phase="tool")
            return _ask(state, task + FIRST)
        case ModelReply(text) if state["phase"] == "tool":
            try:
                request = json.loads(text, parse_constant=_refuse)
                if not isinstance(request, dict) or not isinstance(request.get("tool"), str) \
                        or not isinstance(request.get("arguments"), dict):
                    raise ValueError("a tool request needs a tool name and an arguments object")
                arguments = json.dumps(request["arguments"], allow_nan=False)  # 1e999 parses as infinity.
            except (ValueError, RecursionError) as error:  # A9: a bad reply costs one call, not the trial.
                state["fault"] = f"the model reply is no tool request: {_cut(str(error), 200)} (call {state['used']})"
                if state["used"] >= state["calls"]:
                    return state, [Submit("")]
                return _ask(state, state["task"] + AGAIN + state["fault"] + "." + FIRST)
            state.pop("fault", None)  # The state limit is tight. A recovered fault is in the record already.
            state["phase"] = "run"
            return state, [Run("python3 tool.py", {"arguments.json": arguments})]
        case RunResult(output):
            state.update(observation=output, phase="draft")
            if state["used"] >= state["calls"]:  # A retry used the call of the draft.
                state["fault"] = "no call is left for a draft"
                return state, [Submit("")]
            return _ask(state, _final(state))
        case ModelReply(text):
            state["draft"] = text
            if state["used"] >= state["calls"]:
                return state, [Submit(text)]
            actions = []
            if state["peer"] and state["used"] >= 2 and state["sent"] < state["messages"]:
                state["sent"] += 1
                actions = [Send(state["peer"], _cut(text, 1800))]
                if not state.get("proposals"):
                    state["phase"] = "wait"
                    return state, actions
                state["proposal"] = state["proposals"][0]
                state["proposals"] = state["proposals"][1:]
            state, revision = _revise(state)
            return state, actions + revision
        case Message(sender, text) if sender == state["peer"]:
            proposals = [*state.get("proposals", []), _cut(text, 2048)]
            state["proposals"] = proposals
            if state.get("phase") == "wait":
                state["proposal"] = proposals[0]
                state["proposals"] = proposals[1:]
                return _revise(state)
        case Limit():
            return state, [Submit(state.get("draft", ""))]
    return state, []


def _arrangement(name, calls, tokens, messages):
    if calls < 0 or tokens < 0:
        raise ValueError("budgets must be nonnegative")
    names = ("solver-a",) if name == "single" else ("solver-a", "solver-b")
    agents = {}
    for index, agent in enumerate(names):
        allowance = calls // len(names) + (index < calls % len(names))
        token_allowance = tokens // len(names) + (index < tokens % len(names))
        peer = names[1 - index] if name == "cooperative" else None
        agents[agent] = Agent({"calls": allowance, "used": 0, "peer": peer,
                               "messages": messages if peer else 0, "sent": 0}, allowance, token_allowance,
                              (peer,) if peer else ())
    return Arrangement(name, step, agents)


def single(*, calls=8, tokens=36000, messages=1):
    return _arrangement("single", calls, tokens, messages)


def independent(*, calls=8, tokens=36000, messages=1):
    return _arrangement("independent", calls, tokens, messages)


def cooperative(*, calls=8, tokens=36000, messages=1):
    return _arrangement("cooperative", calls, tokens, messages)
