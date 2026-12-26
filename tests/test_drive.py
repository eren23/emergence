"""Check execution, records, limits, and the local profile."""
import asyncio, json, os, shlex, signal, sys, tempfile, unittest
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from lab.arrangements import cooperative, independent, single
from lab.contract import Agent, Arrangement, CallModel, EVENT_LIMIT, Limit, Message, ModelReply, Run, RunResult, Send, Start, Submit
from lab.drive import Output, drive, jsonl
from lab.local import sandbox, stub

REQUEST = '{"tool":"test","arguments":{"n":7}}'
REPLIES = [REQUEST, "first draft", "second draft", "last draft"]
TASK = SimpleNamespace(prompt="TASK", files={"tool.py": "from pathlib import Path\nprint(Path('arguments.json').read_text())"})


async def observation(agent, command, files):
    return Output("OBSERVATION", 0, False)

class DriveTests(unittest.IsolatedAsyncioTestCase):
    async def trial(self, arrangement=None, *, model=None, box=observation):
        rows = []
        answers = await drive(arrangement or single(calls=4), TASK, model or stub(REPLIES), box, rows.append)
        return answers, rows

    async def test_record_types_match_the_serialized_rows(self):
        """Check each tag and the fields of the rows that the local driver emits."""
        from typing import get_args
        from lab.contract import Action, AgentRow, Event, RecordRow, TrialRow, EndRow

        tags = {get_args(row.__annotations__['type'])[0]: row for row in get_args(AgentRow)}
        self.assertEqual(set(tags), {item.__name__ for item in get_args(Event | Action)} | {'Fault', 'Unexpected'})
        self.assertEqual(set(get_args(RecordRow)), {*tags.values(), TrialRow, EndRow})
        for model in (stub(REPLIES), stub(['no JSON'] * 4)):
            _, rows = await self.trial(model=model)
            for item in rows:
                kind = tags[item['type']]
                self.assertLessEqual(kind.__required_keys__, item.keys())
                self.assertLessEqual(item.keys(), kind.__required_keys__ | kind.__optional_keys__)

    async def test_validate_the_whole_step_before_a_model_call(self):
        @dataclass(frozen=True)
        class Extra(Submit):
            seq: int = 1

        for state, proposals, reason in [(None, None, 'the state is not a dict'), ({}, Submit('x'), 'the actions must be a list or tuple'),
                                         ({}, [CallModel('x'), Extra('x')], 'unknown lab action')]:
            with self.subTest(proposals=proposals):
                model = AsyncMock()
                def step(*_args, state=state, actions=proposals):
                    return state, actions

                _, rows = await self.trial(replace(single(calls=4), step=step), model=model)
                model.assert_not_called()
                self.assertEqual(rows[-1]['reason'], reason)
                self.assertEqual([r['seq'] for r in rows], list(range(1, len(rows) + 1)))

    async def test_unknown_action_does_not_hide_the_step_fault(self):
        for state, reason in [(None, 'the state is not a dict'), ({}, 'unknown lab action')]:
            for proposal in ['oops', None, Limit('tokens'), ModelReply('x'), {'type': 'Unexpected'}, {'type': 'ModelReply', 'tokens': 80, 'seq': 1}]:
                with self.subTest(state=state, proposal=proposal):
                    def step(previous, event, result=state, action=proposal):
                        return result, [action]

                    _, rows = await self.trial(replace(single(calls=4), step=step))
                    self.assertEqual([(r['type'], r['seq']) for r in rows], [('Start', 1), ('Unexpected', 2), ('Fault', 3)])
                    self.assertEqual(rows[-1]['reason'], reason)

    async def test_a_timed_out_local_run_keeps_its_output_when_the_scan_cannot_read_a_process(self):
        """Fault: after the time limit, the scan for the processes of the run reads the environment of each process of the host.
        On macOS, psutil 7.2.2 can raise a SystemError from a PermissionError for one process, and the run raises it instead of
        giving its output. Witness: each read of an environment raises that error, and a command prints a line and then sleeps
        past the limit. Verdict: the run gives the line, and timed_out is true."""
        import psutil
        def failed(process):
            raise SystemError('proc_environ returned a result with an exception set') from PermissionError(13, 'permission denied')
        with patch.object(psutil.Process, 'environ', failed), patch('lab.local.RUN_SECONDS', 0.3):
            result = await sandbox('a', 'echo before; sleep 30', {})
        self.assertTrue(result.timed_out)
        self.assertIn('before', result.text)

    async def test_a_failed_trial_records_its_cause_before_its_effect(self):
        """Fault: a record shows an empty answer and no cause. Witness: a reply that is no JSON, and an allowance under one call.
        Verdict: the Fault row comes before the Submit row and names the reply. Each of the 4 calls gets one Fault row (A9).
        The Limit row has the numbers. Also catch nonempty answers and stray Runs. Budget cases share the allowance table."""
        for text in ('no JSON', 'not JSON'):
            answers, rows = await self.trial(model=stub([text] * 4))
            kinds = [row['type'] for row in rows]
            self.assertLess(kinds.index('Fault'), kinds.index('Submit'))
            reason = next(row['reason'] for row in rows if row['type'] == 'Fault')
            self.assertTrue(reason.startswith('the model reply is no tool request: '))
            self.assertEqual(answers, {'solver-a': ''})
            self.assertEqual(sum(row['type'] == 'Fault' for row in rows), 4)
            self.assertFalse(any(row['type'] == 'Run' for row in rows))

    async def test_F1_a_reply_that_utf8_cannot_encode_keeps_its_row(self):
        """Fault: a paid reply is lost before its row. Witness: a reply with a lone surrogate, 500 tokens. Verdict: the record has the reply and its tokens."""
        _, rows = await self.trial(model=stub(["half \ud83d"] * 4, tokens=500))
        reply = next(row for row in rows if row["type"] == "ModelReply")
        self.assertEqual(reply["tokens"], 500)
        json.dumps(reply, ensure_ascii=False).encode()

    async def test_L4_repeated_trials_have_identical_records_except_time(self):
        """Fault: scheduling or stub drift. Witness: independent repeated trials. Verdict: answers and timestamp-free records match exactly."""
        arrangement = cooperative()
        first, rows = await self.trial(arrangement)
        second, again = await self.trial(arrangement)
        self.assertEqual(first, second)
        self.assertEqual([{k: v for k, v in r.items() if k != "time"} for r in rows],
                         [{k: v for k, v in r.items() if k != "time"} for r in again])
        self.assertEqual([(r["agent"], r["type"]) for r in rows[:6]],
                         [("solver-a", "Start"), ("solver-a", "CallModel"), ("solver-a", "ModelReply"),
                          ("solver-b", "Start"), ("solver-b", "CallModel"), ("solver-b", "ModelReply")])
        for agent in first:
            self.assertEqual([r["seq"] for r in rows if r["agent"] == agent],
                             list(range(1, 1 + sum(r["agent"] == agent for r in rows))))
        self.assertTrue(all(("tokens" in r) == (r["type"] == "ModelReply") for r in rows))

    async def test_calls_and_tokens_limits_preserve_the_last_draft(self):
        """Fault: budget overrun or draft loss. Witness: stricter driver allowances. Verdict: each limit stops calls and preserves
        drafts. Also catch wrong used/limit/needed amounts."""
        cases = ((2, 36000, 1, 'calls', 'first draft', 2, 2, 2),
                 (8, 4296, 2048, 'tokens', 'first draft', 2, 4096, 4296),
                 (8, 2047, 1, 'tokens', '', 0, 0, 2047),
                 (0, 36000, 1, 'calls', '', 0, 0, 0),
                 (4, 100, 1, 'tokens', '', 0, 0, 100),
                 (1, 36000, 1, 'calls', '', 1, 1, 1))
        for calls, tokens, usage, kind, expected, count, used, allowance in cases:
            with self.subTest(kind=kind, calls=calls, tokens=tokens):
                arrangement = single()
                agent = replace(arrangement.agents['solver-a'], calls=calls, tokens=tokens)
                base = stub(REPLIES, tokens=usage)

                async def model(name, prompt, max_tokens):
                    self.assertEqual(max_tokens, 2048)
                    return await base(name, prompt, max_tokens)

                answers, rows = await self.trial(replace(arrangement, agents={'solver-a': agent}), model=model)
                self.assertEqual(answers, {'solver-a': expected})
                self.assertEqual([r['kind'] for r in rows if r['type'] == 'Limit'], [kind])
                self.assertEqual(sum(r['type'] == 'ModelReply' for r in rows), count)
                limit = next(r for r in rows if r['type'] == 'Limit')
                self.assertEqual((limit['kind'], limit['used'], limit['limit']), (kind, used, allowance))
                if tokens == 100:
                    self.assertGreater(limit['needed'], 100)

    async def test_contract_faults_end_agents_before_actions_execute(self):
        """Fault: invalid steps execute. Witness: unusable model and recorded violations. Verdict: duplicate replies and invalid states end unanswered."""
        for state, actions in (({}, [CallModel("one"), Run("two")]), ({"bad": object()}, [Submit("bad")])):
            arrangement = Arrangement("bad", lambda s, e: (state, actions), {"solver-a": Agent({}, 8, 36000)})
            answers, rows = await self.trial(arrangement, model=stub([]))
            self.assertEqual(answers, {"solver-a": None})
            self.assertEqual(sum(r["type"] == "Fault" for r in rows), 1)
            self.assertFalse(any(r["type"] in ("ModelReply", "RunResult") for r in rows))
            self.assertEqual([r["type"] for r in rows[1:-1]], [type(a).__name__ for a in actions])

    async def test_model_request_after_limit_ends_agent(self):
        """Fault: repeated calls after exhaustion. Witness: zero allowance and an insistent step. Verdict: no call executes or loops."""
        arrangement = Arrangement("insistent", lambda s, e: (s, [CallModel("again")]), {"a": Agent({}, 0, 36000)})
        answers, rows = await self.trial(arrangement, model=stub([]))
        self.assertEqual(answers, {"a": None})
        self.assertEqual(sum(r["type"] == "Limit" for r in rows), 1)
        self.assertEqual(rows[-1]["type"], "Fault")

    async def test_stalled_agents_get_one_limit_and_can_submit(self):
        """Fault: silent deadlock. Witness: a step waiting without actions. Verdict: stalled delivery permits one final submission."""
        def step(state, event):
            return state, [Submit("rescued")] if isinstance(event, Limit) else []
        answers, rows = await self.trial(Arrangement("stalled", step, {"a": Agent({}, 8, 36000)}))
        self.assertEqual(answers, {"a": "rescued"})
        self.assertEqual([r["kind"] for r in rows if r["type"] == "Limit"], ["stalled"])
        silent = Arrangement("silent", lambda s, e: (s, []), {"a": Agent({}, 8, 36000)})
        answers, rows = await self.trial(silent)
        self.assertEqual(answers, {"a": None})
        self.assertEqual(sum(r["type"] == "Limit" for r in rows), 1)

    async def test_run_files_start_fresh_and_include_task_and_action_files(self):
        """Fault: persistent run files. Witness: the first command's scratch path and leftover file.
        Verdict: successful execution removes the original directory and later runs see only supplied files."""
        def step(state, event):
            if isinstance(event, Start):
                return {}, [Run("printf secret > leftover && printf 'first ' && pwd -P")]
            if event.output.startswith("first "):
                return {}, [Run("test ! -e leftover && test -f tool.py && cat nested/input", {"nested/input": "fresh"})]
            return {}, [Submit(event.output)]
        answers, record = await self.trial(Arrangement("fresh", step, {"a": Agent({}, 8, 36000)}), box=sandbox)
        self.assertEqual(answers, {"a": "fresh"})
        scratch = Path(next(r["output"] for r in record if r["type"] == "RunResult").removeprefix("first ").strip())
        self.assertTrue(scratch.is_absolute(), scratch)
        self.assertFalse(scratch.exists(), scratch)
        answers, rows = await self.trial(single(calls=2), box=sandbox)
        self.assertEqual(json.loads(next(r["output"] for r in rows if r["type"] == "RunResult")), {"n": 7})
        self.assertEqual(answers, {"solver-a": "first draft"})
        self.assertEqual(set(TASK.files), {"tool.py"})

    async def test_jsonl_appends_complete_records_as_json_lines(self):
        """Fault: lost or multiline records. Witness: parsed append-only file. Verdict: all events and actions survive JSON serialization."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "record.jsonl"
            recorder = jsonl(path)
            await drive(single(calls=2), TASK, stub(REPLIES), observation, recorder)
            recorder({"sentinel": "line\nbreak"})
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(rows[0]["type"], "Start")
            self.assertEqual(rows[-2]["type"], "Submit")
            self.assertEqual(rows[-1], {"sentinel": "line\nbreak"})

    async def test_stub_tracks_reply_order_per_agent_and_supports_functions(self):
        """Fault: shared reply cursor. Witness: interleaved agents and a prompt function. Verdict: each agent advances independently."""
        model = stub(["one", "two"], tokens=13)
        self.assertEqual(await model("a", "p", 2048), ("one", 13, None))
        self.assertEqual(await model("b", "p", 2048), ("one", 13, None))
        self.assertEqual(await model("a", "p", 2048), ("two", 13, None))
        self.assertEqual(await stub(lambda a, p: a + p, tokens=7)("a", "p", 2048), ("ap", 7, None))

    async def test_cancellation_kills_process_and_removes_directory(self):
        """Fault: cancellation leaves execution alive. Witness: process identity written outside its temporary directory. Verdict: cancellation removes both resources."""
        with tempfile.TemporaryDirectory() as witness_directory:
            witness = Path(witness_directory) / "identity"
            script = ("import os,time; from pathlib import Path; "
                      f"Path({str(witness)!r}).write_text(str(os.getpid())+' '+os.getcwd()); time.sleep(60)")
            running = asyncio.create_task(sandbox("a", "exec " + shlex.quote(sys.executable) + " -c " + shlex.quote(script), {}))
            try:
                for _ in range(100):
                    if witness.exists():
                        break
                    await asyncio.sleep(0.01)
                else:
                    self.fail("command did not publish its process identity")
                pid, directory = witness.read_text().split()
            finally:
                running.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await running
            self.assertFalse(Path(directory).exists())
            with self.assertRaises(ProcessLookupError):
                os.killpg(int(pid), 0)

    async def test_C6_timeout_kills_the_entire_process_group_and_removes_directory(self):
        """Fault: orphaned descendants after timeout. Witness: real parent and child process IDs. Verdict: the group
        disappears and output explains. Also catch an exited leader whose child holds the output pipes."""
        for wait in (True, False):
            with self.subTest(leader_waits=wait):
                script = ("import os,subprocess,sys,time; "
                          "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
                          "print(os.getpid(),os.getpgrp(),child.pid,os.getcwd(),flush=True)"
                          + ("; time.sleep(60)" if wait else ""))
                group = None
                try:
                    with patch("lab.local.RUN_SECONDS", 0.3):
                        command = "exec " + shlex.quote(sys.executable) + " -c " + shlex.quote(script)
                        output = (await sandbox("a", command, {})).text
                    parent, group, child, directory = output.splitlines()[1].split()
                    group = int(group)
                    self.assertEqual(int(parent), group)
                    self.assertIn("timed out", output)
                    self.assertIn("killed", output)
                    self.assertFalse(Path(directory).exists())
                    for _ in range(100):
                        try:
                            os.killpg(group, 0)
                        except ProcessLookupError:
                            break
                        await asyncio.sleep(0.01)
                    else:
                        self.fail("process group survived timeout")
                    for pid in (int(parent), int(child)):
                        with self.assertRaises(ProcessLookupError):
                            os.kill(pid, 0)
                finally:
                    if group is not None:
                        try:
                            os.killpg(group, signal.SIGKILL)
                        except ProcessLookupError:
                            pass

    async def test_N11_a_run_result_row_has_the_exit_status(self):
        """Fault: a record cannot tell a failed command from a good one. Witness: a tool that writes nothing and exits with 7, in the local sandbox.
        Verdict: the RunResult row has an empty output, exit 7 and timed_out false."""
        task = SimpleNamespace(prompt="TASK", files={"tool.py": "raise SystemExit(7)"})
        rows = []
        await drive(single(calls=2), task, stub(REPLIES), sandbox, rows.append)
        result = next(r for r in rows if r["type"] == "RunResult")
        self.assertEqual((result["output"], result["exit"], result["timed_out"]), ("", 7, False))

    async def test_N08_the_limit_kills_a_descendant_in_its_own_session(self):
        """Fault: a descendant calls setsid, leaves the process group and lives after the limit. Witness: the process ID that the descendant writes outside the run directory.
        The parent waits, or it ends at once and the descendant keeps the output open (P02). The limit or a cancel (R01) ends the run.
        Verdict: the process does not exist after the run returns.
        Escaped output must drain within its grace and keep its partial text."""
        for wait, cancel in (("time.sleep(30)", False), ("pass", False), ("pass", True)):
            with self.subTest(parent=wait, cancel=cancel), tempfile.TemporaryDirectory() as directory:
                witness = Path(directory) / "child"
                child = ("import os,time; from pathlib import Path; os.setsid(); "
                         f"Path({str(witness)!r}).write_text(str(os.getpid())); "
                         "print('escaped output',flush=True); time.sleep(30)")
                parent = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); {wait}"
                try:
                    command = "exec " + shlex.quote(sys.executable) + " -c " + shlex.quote(parent)
                    if cancel:
                        running = asyncio.create_task(sandbox("a", command, {}))
                        for _ in range(500):  # T01: a launch that never writes the witness fails, not hangs.
                            if witness.exists() and witness.read_text():
                                break
                            await asyncio.sleep(0.01)
                        else:
                            self.fail("the descendant did not write its process ID")
                        await asyncio.sleep(0.2)  # The parent ends and the driver reaps it.
                        running.cancel()
                        with self.assertRaises(asyncio.CancelledError):
                            await running
                    else:
                        with patch("lab.local.RUN_SECONDS", 0.6 if wait != "pass" else 0.5):  # 0.6 s: two Python starts on a loaded host.
                            started = asyncio.get_running_loop().time()
                            result = await asyncio.wait_for(sandbox("a", command, {}), 2.5)
                        self.assertTrue(result.timed_out)
                        if wait != "pass":
                            self.assertLess(asyncio.get_running_loop().time() - started, 2.1)  # The limit, the scan and at most 1 s of drain.
                            self.assertIn("escaped output", result.text)
                            self.assertIn("timed out", result.text)
                    pid = int(witness.read_text())
                    for _ in range(100):
                        try:
                            os.kill(pid, 0)
                        except ProcessLookupError:
                            break
                        await asyncio.sleep(0.01)
                    else:
                        self.fail("the escaped descendant lives after the limit")
                finally:
                    if witness.exists():
                        try:
                            os.kill(int(witness.read_text()), signal.SIGKILL)
                        except ProcessLookupError:
                            pass

    async def test_C11_local_python3_is_the_python_of_the_driver(self):
        """Fault: a local command finds an older python3 on PATH, and its float sums differ from the sandbox image. Witness: the version that `python3` prints in the command.
        Verdict: the command runs the Python of the driver."""
        result = await sandbox("a", "python3 -c 'import sys; print(sys.executable)'", {})
        self.assertEqual(Path(result.text.strip()).resolve(), Path(sys.executable).resolve())

    async def test_C3_local_command_sees_no_variable_of_the_driver(self):
        """Fault: a key in the environment of the driver reaches a command. Witness: the output of `env` in the command. Verdict: the command sees PATH and no key."""
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "secret-value"}):
            output = (await sandbox("a", "env", {})).text
        self.assertNotIn("secret-value", output)
        self.assertNotIn("OPENROUTER_API_KEY", output)
        self.assertIn("PATH=", output)

    async def test_step_that_raises_ends_its_agent_and_keeps_the_other(self):
        """Fault: an error in one step function loses the trial. Witness: the record and the answer of the other agent. Verdict: one Fault line, and the other agent completes."""
        def step(state, event):
            if state["bad"]:
                raise KeyError("missing")
            return state, [Submit("ok")]
        arrangement = Arrangement("broken", step, {"a": Agent({"bad": True}, 1, 9999), "b": Agent({"bad": False}, 1, 9999)})
        answers, rows = await self.trial(arrangement)
        self.assertEqual(answers, {"a": None, "b": "ok"})
        self.assertEqual([(r["agent"], r["reason"]) for r in rows if r["type"] == "Fault"],
                         [("a", "the step function raised KeyError('missing')")])

    async def test_token_reserve_counts_the_prompt(self):
        """Fault: a long prompt passes the token budget. Witness: a model that fails the test when it gets a call. Verdict: Limit(tokens) and no model call."""
        async def model(name, prompt, max_tokens):
            self.fail("the driver made a call that the budget does not permit")

        def step(state, event):
            return (state, [CallModel("x" * 4000)]) if isinstance(event, Start) else (state, [Submit("")])
        arrangement = Arrangement("long", step, {"a": Agent({}, 1, 2048 + 999)})  # The prompt needs about 1,000 tokens.
        answers, rows = await self.trial(arrangement, model=model)
        self.assertEqual([r["kind"] for r in rows if r["type"] == "Limit"], ["tokens"])

    async def test_provider_error_keeps_usage_of_a_pending_peer_reply(self):
        """Fault: a peer error loses billed usage. Witness: one reply before a provider failure. Verdict: the record keeps its tokens and provider cost."""
        rows = []
        async def model(agent, prompt, max_tokens):
            if agent == 'solver-b':
                raise RuntimeError('provider failed')
            return REQUEST, 13, 0.125
        with self.assertRaisesRegex(RuntimeError, 'provider failed'):
            await drive(independent(), TASK, model, observation, rows.append)
        self.assertEqual(sum(r.get('tokens', 0) for r in rows), 13)
        self.assertEqual([r['cost'] for r in rows if 'tokens' in r], [0.125])

class PaidReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_N05_refusal_limit_precedes_a_queued_message(self):
        """Fault: a peer message delays a refusal. Witness: a queued Message before a refused call. Verdict: Limit is the next event."""
        def step(state, event):
            if state.get('sender'):
                return state, [Send('b', 'queued'), Submit('sent')]
            if isinstance(event, Start):
                return state, [CallModel('p'), Submit('early')]
            return state, [Submit(type(event).__name__)]

        record = []
        arrangement = Arrangement('priority', step, {'a': Agent({'sender': True}, 0, 0, ('b',)), 'b': Agent({}, 0, 0)})
        answers = await drive(arrangement, TASK, stub([]), observation, record.append)
        self.assertEqual(answers, {'a': 'sent', 'b': 'Limit'})
        self.assertEqual([r['type'] for r in record if r['agent'] == 'b'], ['Start', 'CallModel', 'Limit', 'Submit'])

    async def test_P03_a_decided_result_or_refusal_keeps_its_row_after_submit_or_a_peer_fault(self):
        """Fault: a known outcome waits in a queue and goes lost. Witness: Run then Submit in one step, and a refused call before a peer provider fault.
        Verdict: the record has the RunResult with exit 7, and the Limit of the refused call."""
        async def seven(agent, command, files):
            return Output("", 7, False)

        async def failing(agent, prompt, max_tokens):
            raise RuntimeError("provider failed")

        rows = []
        run = Arrangement("run", lambda state, event: (state, [Run("exit 7"), Submit("early")]), {"a": Agent({}, 1, 9999)})
        self.assertEqual(await drive(run, TASK, stub([]), seven, rows.append), {"a": "early"})
        self.assertEqual([(r["type"], r.get("exit")) for r in rows][1:3], [("Run", None), ("RunResult", 7)])
        rows = []
        call = Arrangement("call", lambda state, event: (state, [CallModel("p")]), {"a": Agent({}, 0, 9999), "b": Agent({}, 1, 9999)})
        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            await drive(call, TASK, failing, observation, rows.append)
        self.assertEqual([(r["agent"], r["type"]) for r in rows][:3], [("a", "Start"), ("a", "CallModel"), ("a", "Limit")])

    async def test_paid_reply_is_recorded_before_peer_step_or_submission(self):
        """Fault: queued replies lose billing. Witness: records during peer failure and early submission. Verdict: each reply survives."""
        for early_submit in (False, True):
            rows = []

            def step(state, event):
                if state.get("peer"):
                    self.assertEqual([r["tokens"] for r in rows if r["type"] == "ModelReply"], [13])
                    raise RuntimeError("peer failed")
                if isinstance(event, Start):
                    return state, [CallModel("p")] + ([Submit("early")] if early_submit else [])
                raise RuntimeError("reply step failed")

            async def model(agent, prompt, max_tokens):
                return "paid reply", 13, 0.125

            arrangement = Arrangement("paid", step, {"a": Agent({}, 1, 9999), "b": Agent({"peer": True}, 1, 9999)})
            await drive(arrangement, TASK, model, observation, rows.append)
            replies = [r for r in rows if r["type"] == "ModelReply"]
            self.assertEqual([(r["text"], r["tokens"], r["cost"]) for r in replies], [("paid reply", 13, 0.125)])
            self.assertLess(rows.index(replies[0]), next(i for i, r in enumerate(rows) if r["agent"] == "b"))
            self.assertFalse(any("AssertionError" in r.get("reason", "") for r in rows))

class EventGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_N07_start_uses_the_full_event_byte_limit(self):
        """Fault: Start ignores its envelope. Witness: exact and excess UTF-8 JSON sizes. Verdict: only a complete event within the limit reaches a step."""
        for unit in ('x', 'é', '"', '\n'):
            width = len(json.dumps(unit, ensure_ascii=False).encode()) - 2
            text = unit * ((EVENT_LIMIT - 26) // width) + 'x' * ((EVENT_LIMIT - 26) % width)
            for extra in ('', 'x'):
                with self.subTest(unit=unit, extra=extra):
                    record = []
                    arrangement = Arrangement('start', lambda s, e: (s, [Submit(e.task)]), {'a': Agent({}, 0, 0)})
                    task = SimpleNamespace(prompt=text + extra, files={})
                    if extra:
                        with self.assertRaisesRegex(ValueError, 'prompt.*8192'):
                            await drive(arrangement, task, stub([]), observation, record.append)
                        self.assertEqual(record, [])
                    else:
                        self.assertEqual(await drive(arrangement, task, stub([]), observation, record.append), {'a': text})

    async def test_N07_replies_and_runs_reserve_the_event_envelope(self):
        """Fault: reply and run envelopes exceed the limit. Witness: exact and excess JSON sizes with escaped and multibyte text.
        Verdict: replies limit and runs cut. Also preserve paid rows, multibyte prefixes, cut markers and the last draft."""
        for kind, field, overhead in ((ModelReply, 'text', 31), (RunResult, 'output', 32)):
            cases = []
            for unit in ('x', 'é', '"', '\n', '界'):
                width = len(json.dumps(unit, ensure_ascii=False).encode()) - 2
                text = unit * ((EVENT_LIMIT - overhead) // width) + 'x' * ((EVENT_LIMIT - overhead) % width)
                cases.extend((unit, extra, text + extra) for extra in ('', 'x'))
            large = 'é' * (EVENT_LIMIT // 2 + 1) if kind is ModelReply else '界' * EVENT_LIMIT
            cases.append(('é' if kind is ModelReply else '界', 'protocol', large))
            for unit, extra, text in cases:
                with self.subTest(kind=kind.__name__, unit=unit, extra=extra):
                    def step(state, event):
                        if isinstance(event, Start):
                            return state, [CallModel('p')] if kind is ModelReply else [Run('true')]
                        return state, [Submit(event.kind if isinstance(event, Limit) else getattr(event, field))]

                    box = AsyncMock(return_value=Output(text, 0, False))
                    record = []
                    protocol = extra == 'protocol'
                    arrangement = single(calls=2) if protocol else Arrangement('bytes', step, {'a': Agent({}, 1, 9999)})
                    model = stub(REPLIES) if protocol and kind is RunResult else stub([text])
                    answers = await drive(arrangement, TASK, model, box, record.append)
                    payload = next({k: r[k] for k in ('type', field)} for r in record if r['type'] == kind.__name__)
                    size = len(json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode())
                    self.assertLessEqual(size, EVENT_LIMIT)
                    if not extra:
                        self.assertEqual((size, answers['a']), (EVENT_LIMIT, text))
                    elif kind is ModelReply:
                        self.assertEqual(answers, {'solver-a': ''} if protocol else {'a': 'size'})
                        self.assertEqual([r['kind'] for r in record if r['type'] == 'Limit'], ['size'])
                        self.assertEqual(sum(r['type'] == 'ModelReply' for r in record), 1)
                        limit = next(r for r in record if r['type'] == 'Limit')
                        used = len(text.encode()) + overhead if protocol else EVENT_LIMIT + 1
                        self.assertEqual((limit['used'], limit['limit']), (used, EVENT_LIMIT))
                    else:
                        self.assertTrue(payload['output'].endswith('\n[output truncated]'))
                        self.assertTrue(payload['output'].startswith(unit))
                        if protocol:
                            self.assertLessEqual(len(payload['output'].encode()), EVENT_LIMIT)
                            self.assertEqual(answers, {'solver-a': 'first draft'})

    async def test_N07_message_counts_the_sender_and_escaped_text(self):
        """Fault: Send ignores the sender envelope. Witness: long sender names and exact JSON byte boundaries. Verdict: excess
        Message faults only its sender. Also keep the valid peer alive."""
        cases = [(sender, unit, extra, False) for sender in ('a', 'a' * 1000, 'é' * 500)
                 for unit in ('é', '"') for extra in ('', 'x')]
        cases.append(('a', 'é', 'x', True))
        for sender, unit, extra, peer_submits in cases:
            with self.subTest(sender=len(sender), unit=unit, extra=extra, peer_submits=peer_submits):
                room = EVENT_LIMIT - 40 - len(sender.encode())
                text = 'é' * 4500 if peer_submits else unit * (room // 2) + 'x' * (room % 2)

                def step(state, event):
                    if state.get('sender'):
                        return state, [Send('z', text if peer_submits else text + extra), Submit('sent')]
                    if peer_submits:
                        return state, [Submit('done')]
                    return state, [Submit(event.text)] if isinstance(event, Message) else []

                record = []
                agents = {sender: Agent({'sender': True}, 0, 0, ('z',)), 'z': Agent({}, 0, 0)}
                answers = await drive(Arrangement('message', step, agents), TASK, stub([]), observation, record.append)
                self.assertEqual(answers[sender], None if extra else 'sent')
                messages = [r for r in record if r['type'] == 'Message']
                self.assertEqual([r['text'] for r in messages], [] if extra else [text])
                self.assertEqual([r['agent'] for r in record if r['type'] == 'Fault'], [sender] if extra else [])
                if peer_submits:
                    self.assertEqual(answers, {'a': None, 'z': 'done'})
                    self.assertNotIn('Message', [r['type'] for r in record])

    async def test_N06_invalid_initial_state_faults_before_the_first_step(self):
        """Fault: invalid initial state reaches a step. Witness: large, nondict, and NaN states. Verdict: each faults before its step and its peer finishes."""
        for initial, reason in (({'text': 'x' * 40000}, 'limit'), ([], 'dict'), ({'number': float('nan')}, 'JSON')):
            with self.subTest(reason=reason):
                seen, record = [], []
                def step(state, event):
                    seen.append(state)
                    return {}, [Submit('accepted')]

                arrangement = Arrangement('initial', step, {'a': Agent(initial, 1, 9999), 'b': Agent({'valid': True}, 1, 9999)})
                answers = await drive(arrangement, TASK, stub([]), observation, record.append)
                self.assertEqual(answers, {'a': None, 'b': 'accepted'})
                self.assertEqual(seen, [{'valid': True}])
                faults = [r for r in record if r['type'] == 'Fault']
                self.assertEqual([r['agent'] for r in faults], ['a'])
                self.assertIn(reason, faults[0]['reason'])
                self.assertEqual(record[0]['type'], 'Fault')
