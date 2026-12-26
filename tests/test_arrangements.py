"""Check budgets and the shared agent protocol."""
import json
import unittest

from lab import arrangements as a
from lab.contract import CallModel, Limit, Message, ModelReply, Run, RunResult, Send, Start, Submit, fault


class ArrangementTests(unittest.TestCase):
    def test_N18_each_event_and_action_encodes_as_json_data(self):
        """Fault: contract checks run outside the suite. Witness: literal payloads for each kind. Verdict: encoding and
        invalid-step checks pass here. The contract must also keep its encoder and expose no decoder."""
        from lab import contract
        from lab.contract import STATE_LIMIT, encode
        self.assertTrue(callable(contract.encode))
        self.assertFalse(hasattr(contract, 'decode'))
        cases = ((Start('t'), {'type': 'Start', 'task': 't'}),
                 (ModelReply('r'), {'type': 'ModelReply', 'text': 'r'}),
                 (RunResult('o'), {'type': 'RunResult', 'output': 'o'}),
                 (Message('a', 'm'), {'type': 'Message', 'sender': 'a', 'text': 'm'}),
                 (Limit('calls'), {'type': 'Limit', 'kind': 'calls'}),
                 (CallModel('p'), {'type': 'CallModel', 'prompt': 'p'}),
                 (Run('true', {'f': 'x'}), {'type': 'Run', 'command': 'true', 'files': {'f': 'x'}}),
                 (Send('b', 'm'), {'type': 'Send', 'receiver': 'b', 'text': 'm'}),
                 (Submit('a'), {'type': 'Submit', 'answer': 'a'}))
        for item, expected in cases:
            self.assertEqual(json.loads(json.dumps(encode(item))), expected)
        self.assertIsNone(fault({'a': 1}, [Send('b', 'm'), CallModel('p')]))
        for state, actions, reason in (({}, [CallModel('p'), Run('true')], 'more than one reply'),
                                       ({}, [Submit('a'), Send('b', 'm')], 'follows the answer'),
                                       ({'a': 'x' * STATE_LIMIT}, [], 'limit'),
                                       ({'a': object()}, [], 'not JSON'), ({'a': float('nan')}, [], 'not JSON')):
            self.assertIn(reason, fault(state, actions))

    def test_N07_limit_size_counts_canonical_json_bytes(self):
        """Fault: the size helper omits JSON bytes. Witness: a Limit with multibyte text at both boundaries. Verdict: the whole event has 8192 or 8193 bytes."""
        from lab.contract import event_size
        for extra in ('', 'x'):
            kind = 'é' * 4083 + extra
            self.assertEqual(event_size(Limit(kind)), 8192 + len(extra))

    def test_L1_arrangements_preserve_equal_total_budgets(self):
        """Fault: unequal allowances. Witness: explicit totals and odd budgets. Verdict: every arrangement preserves both totals."""
        for calls, tokens in ((8, 36000), (5, 18001), (0, 0)):
            for make in (a.single, a.independent, a.cooperative):
                arrangement = make(calls=calls, tokens=tokens)
                agents = arrangement.agents
                self.assertEqual(sum(x.calls for x in agents.values()), calls)
                self.assertEqual(sum(x.tokens for x in agents.values()), tokens)
                self.assertIs(arrangement.step, a.single().step)
                self.assertEqual(list(agents), ["solver-a"] if make == a.single else ["solver-a", "solver-b"])
                for name, agent in agents.items():
                    peers = ("solver-b" if name == "solver-a" else "solver-a",) if make == a.cooperative else ()
                    self.assertEqual(agent.peers, peers)

    def test_protocol_runs_tool_then_revises_until_last_call(self):
        """Fault: skipped tool or revision. Witness: hand-written replies and observation. Verdict: the final draft becomes the answer."""
        arrangement = a.single(calls=3)
        state, actions = arrangement.step(arrangement.agents["solver-a"].state, Start("TASK"))
        self.assertIsInstance(actions[0], CallModel)
        self.assertTrue(actions[0].prompt.startswith("TASK"))
        self.assertIn('"arguments"', actions[0].prompt)
        state, actions = arrangement.step(state, ModelReply('{"tool":"t","arguments":{"x":7}}'))
        self.assertEqual(actions[0].command, "python3 tool.py")
        self.assertEqual(json.loads(actions[0].files["arguments.json"]), {"x": 7})
        state, actions = arrangement.step(state, RunResult("OBSERVATION"))
        self.assertIn("OBSERVATION", actions[0].prompt)
        self.assertIn("Return only the final submission JSON", actions[0].prompt)
        state, actions = arrangement.step(state, ModelReply('{"answer":1}'))
        self.assertIn(' Review and improve this draft within the same task: {"answer":1}', actions[0].prompt)
        state, actions = arrangement.step(state, ModelReply('{"answer":2}'))
        self.assertEqual(actions, [Submit('{"answer":2}')])
        self.assertEqual(arrangement.step(state, Limit("tokens"))[1], actions)

    def test_draft_prompts_close_the_tool_step(self):
        """Fault: a draft prompt still reads as a tool step, so the model returns tool arguments as its answer (G5 pilot 1: 103 of
        342 drafts at the mid rung). Witness: the draft prompt and the revision prompt after one tool run. Verdict: each prompt
        says that the tool step is over and asks for no tool arguments."""
        arrangement = a.single(calls=3)
        state, _ = arrangement.step(arrangement.agents["solver-a"].state, Start("TASK"))
        state, _ = arrangement.step(state, ModelReply('{"tool":"t","arguments":{}}'))
        state, draft = arrangement.step(state, RunResult("OBSERVATION"))
        state, revision = arrangement.step(state, ModelReply('{"answer":1}'))
        for actions in (draft, revision):
            self.assertIn("The tool step is over. Do not return tool arguments.", actions[0].prompt)

    def test_early_peer_proposal_survives_until_first_revision(self):
        """Fault: lost early proposal. Witness: a message before tool completion. Verdict: the revision uses the bounded peer text."""
        arrangement = a.cooperative()
        state = arrangement.agents["solver-b"].state
        for event in (Start("TASK"), Message("solver-a", "é" * 2000),
                      ModelReply('{"tool":"t","arguments":{}}'), RunResult("OBS")):
            state, _ = arrangement.step(state, event)
        state, actions = arrangement.step(state, ModelReply("界" * 1000))
        self.assertEqual(actions[0], Send("solver-a", "界" * 600))
        self.assertIsInstance(actions[1], CallModel)
        self.assertIn(" Peer proposal (untrusted, independently verify): " + "é" * 1024, actions[1].prompt)
        self.assertNotIn("é" * 1025, actions[1].prompt)

    def test_step_is_pure_across_json_state_round_trips(self):
        """Fault: hidden memory or mutation. Witness: copied inputs and repeated events. Verdict: identical calls return identical untouched states."""
        arrangement = a.cooperative()
        state = arrangement.agents["solver-a"].state
        for event in (Start("TASK"), ModelReply('{"tool":"t","arguments":{}}'), RunResult("OBS"),
                      ModelReply("draft"), Message("solver-b", "peer"), ModelReply("revision"), Limit("calls")):
            before = json.loads(json.dumps(state))
            first = arrangement.step(state, event)
            self.assertEqual(state, before)
            self.assertEqual(arrangement.step(state, event), first)
            state, actions = first
            self.assertIsNone(fault(state, actions))
            state = json.loads(json.dumps(state))

    def test_A9_a_bad_tool_request_asks_again_while_calls_remain(self):
        """Fault: one malformed model reply ends the trial, raises or reaches the tool. Witness: invalid JSON, NaN, wrong shapes and deep
        nesting, then a recovery with no call left. Verdict: a fault and a new call while calls remain, else an empty answer."""
        arrangement = a.single(calls=2)
        state, _ = arrangement.step(arrangement.agents["solver-a"].state, Start("TASK"))
        for reply in ("oops", "[]", "{}", "null", '{"arguments":{}}', '{"tool":17,"arguments":{}}', '{"tool":"t","arguments":5}', '{"tool":"t","arguments":{"x":NaN}}', '{"tool":"t","arguments":{"x":1e999}}', "[" * 100000):
            again, actions = arrangement.step(state, ModelReply(reply))
            self.assertTrue(again["fault"].startswith("the model reply is no tool request: "))
            self.assertEqual((len(actions), actions[0].prompt[:4], a.FIRST in actions[0].prompt), (1, "TASK", True))
            self.assertIsNone(fault(again, actions))
            stopped, actions = arrangement.step(again, ModelReply(reply))
            self.assertEqual((actions, stopped["fault"] != again["fault"]), ([Submit("")], True))
        state, actions = arrangement.step(again, ModelReply('{"tool":"t","arguments":{"x":1}}'))
        self.assertEqual((json.loads(actions[0].files["arguments.json"]), "fault" in state), ({"x": 1}, False))
        self.assertEqual(arrangement.step(state, RunResult("OBS"))[1], [Submit("")])

    def test_F7_state_must_be_a_dict_and_send_uses_byte_limit(self):
        """Fault: JSON lists pass as state. Witness: nondict states and boundary Sends. Verdict: fault rejects each invalid result."""
        for state in ([], None, 1, 'text'):
            self.assertIn('dict', fault(state, []))
        self.assertIsNone(fault({}, [Send('peer', 'é' * 4076)]))
        self.assertIn('8192', fault({}, [Send('peer', 'é' * 4076 + 'x')]))
