"""Fault, Witness, and Verdict for the plane profile of the lab commands."""
import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from double import Kernel
from test_host import POOL

from lab.glue import experiment
from runtime_orchestrator import APIError, Client as Base

from lab_plane.controller import Controller
from lab_plane.journal import Journal, create_run
from lab_plane.profile import cancel_runs

LIMITS = {'version': 1, 'max_agents': 1}

class PlaneProfile(unittest.TestCase):
    def test_the_plane_binding_comes_from_LAB_PLANE_not_from_the_experiment(self):
        """Fault. One experiment file cannot run on each profile, or a plane run has no pinned binding. Witness. experiment() with and
        without LAB_PLANE. Verdict. The same file reads on plane and local. A missing or tag binding and a plane table in the file are refused."""
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ):
            path, binding = Path(directory) / 'e.toml', Path(directory) / 'plane.toml'
            base = ('name = "m2"\nmodel = "stub"\ntask_modules = ["my_tasks"]\ntasks = ["my_tasks-1"]\narrangements = ["independent"]\n'
                    'repeats = 1\ncalls = 8\ntokens = 36000\nmessages = 1\n')
            path.write_text(base)
            (path.parent / 'my_tasks.py').write_text((Path(__file__).resolve().parents[1] / 'examples/external/my_tasks.py').read_text())
            os.environ.pop('LAB_PLANE', None)
            self.assertRaisesRegex(ValueError, 'LAB_PLANE', experiment, path, 'plane')
            os.environ['LAB_PLANE'] = str(binding)
            binding.write_text('image = "lab:latest"\n')
            self.assertRaisesRegex(ValueError, 'pinned by digest', experiment, path, 'plane')
            binding.write_text(f'image = "{POOL["image"]}"\n')
            config, trials = experiment(path, 'plane')
            self.assertEqual((config['plane']['image'], trials), (POOL['image'], experiment(path, 'local')[1]))
            path.write_text(base + f'[plane]\nimage = "{POOL["image"]}"\n')
            self.assertRaisesRegex(ValueError, 'unknown key: plane', experiment, path, 'plane')
            path.write_text(base)
            for value in ('0', '86401', '"600"', 'true', '600.0'):
                binding.write_text(f'image = "{POOL["image"]}"\ntrial_seconds = {value}\n')
                self.assertRaisesRegex(ValueError, 'trial_seconds must be an integer from 1 to 86400', experiment, path, 'plane')
            binding.write_text(f'image = "{POOL["image"]}"\ntrial_seconds = 9000\n')
            self.assertEqual(experiment(path, 'plane')[0]['plane']['trial_seconds'], 9000)
            for value in ('"yes"', '1', '""'):
                binding.write_text(f'image = "{POOL["image"]}"\nmessage_sender = {value}\n')
                self.assertRaisesRegex(ValueError, 'message_sender must be true or false', experiment, path, 'plane')
            binding.write_text(f'image = "{POOL["image"]}"\nmessage_sender = false\n')
            self.assertIs(experiment(path, 'plane')[0]['plane']['message_sender'], False)

    def test_a_task_module_and_its_arrangement_read_on_plane(self):
        """Fault. Validation refuses task_modules or a MODULE:FUNCTION arrangement on plane, so G7 cannot run on the kernel. Witness.
        experiment() of a G7 file with the stub model on plane. Verdict. It gives the trial of naming:n4h3c0, as on local."""
        import sys
        from lab import tasks
        g7 = ('name = "g7-plane"\nmodel = "stub"\ntask_modules = ["naming"]\ntasks = ["naming-4-a"]\narrangements = ["naming:n4h3c0"]\n'
              'repeats = 1\ncalls = 12\ntokens = 28800\nmessages = 0\n')
        study = str(Path(__file__).resolve().parents[1] / 'studies/g7')
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ), patch.dict(tasks.EXTRA), \
                patch.object(sys, 'path', [*sys.path, study]):
            path, binding = Path(directory) / 'e.toml', Path(directory) / 'plane.toml'
            path.write_text(g7)
            binding.write_text(f'image = "{POOL["image"]}"\n')
            os.environ['LAB_PLANE'] = str(binding)
            trials = experiment(path, 'plane')[1]
            self.assertEqual((trials, experiment(path, 'local')[1]), ([{'id': 'naming-4-a.naming:n4h3c0.1', 'task': 'naming-4-a',
                                                                         'arrangement': 'naming:n4h3c0', 'repeat': 1}],) * 2)

    def test_a_refusal_of_the_admission_gate_is_sent_again(self):
        """Fault. Nine trials in parallel pass the cap of requests in flight, and the plane answers 429 before it handles a request.
        Witness. A request that gets 429 two times, then a reply. Verdict. The client sends it again and returns the reply. Other errors stay,
        also the 429 of a quota (code exhausted), which does not clear. The SDK gives the gate refusal the code http_error."""
        from lab_plane.profile import Client
        answers = [APIError(429, 'http_error'), APIError(429, 'http_error'), {'ok': 1}, APIError(404, 'not_found'), APIError(429, 'exhausted')]
        def request(self, method, path, body=None):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        with patch.object(Base, '_request', request), patch('lab_plane.profile.time.sleep') as sleep:
            client = Client('https://plane.test', token='t', timeout=5)
            self.assertEqual((client._request('POST', '/v1/experiments', b'{}'), sleep.call_count), ({'ok': 1}, 2))
            self.assertRaisesRegex(APIError, '404', client._request, 'GET', '/v1/me')
            self.assertRaisesRegex(APIError, 'exhausted', client._request, 'POST', '/v1/runs', b'{}')
            self.assertEqual(sleep.call_count, 2)

    def test_cancel_fences_and_closes_each_open_kernel_run(self):
        """Fault. lab cancel leaves a kernel run open. Witness. The double's run phase. Verdict. Open runs close, closed runs get no command."""
        client = Kernel(POOL, None)
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for run in ('open', 'done'):
                journal = Journal(folder / 'plane' / (run + '.json'), run)
                create_run(client, journal, {'tokens': 0, 'micros': 10}, LIMITS)
            done = Controller(client, Journal(folder / 'plane' / 'done.json', 'done'), 0)
            done.cancel()
            asyncio.run(done.close())
            before = len(client.calls)
            cancel_runs({}, folder, client=client, poll_interval=0)
            self.assertEqual(client.runs['open']['phase'], 'closed')
            self.assertTrue(client.runs['open']['run']['fenced'])
            self.assertEqual({body.get('kind') for _, body in client.calls[before:]}, {'cancel', 'close_for_retention'})
            self.assertTrue(all(body.get('operation_id', '').startswith(('cancel', 'close')) for _, body in client.calls[before:]))
            after = len(client.calls)
            cancel_runs({}, folder, client=client, poll_interval=0)  # A second cancel finds no open run.
            self.assertEqual(len(client.calls), after)

    def test_a_close_timeout_leaves_no_other_run_and_no_scorer_namespace_open(self):
        """Fault. One slow close in the final sweep stops the close of the other runs or the delete of the scorer namespace. Witness. Two
        open runs whose first close times out, and the kubectl calls of the sweep. Verdict. The second run closes, the namespace delete
        runs, and the sweep still raises the timeout."""
        from lab.__main__ import sweep
        client, close = Kernel(POOL, None), Controller.close
        async def slow(self):
            if self.journal.run == 'a':
                raise TimeoutError('close')
            await close(self)
        with tempfile.TemporaryDirectory() as directory, patch.object(Controller, 'close', slow):
            folder = Path(directory)
            for run in ('a', 'b'):
                create_run(client, Journal(folder / 'plane' / (run + '.json'), run), {'tokens': 0, 'micros': 10}, LIMITS)
            self.assertRaises(TimeoutError, cancel_runs, {}, folder, client=client, poll_interval=0)
            self.assertEqual(client.runs['b']['phase'], 'closed')
            (folder / 'kube-context.json').write_text('{}'); (folder / 'kube-target.json').write_text('{"cluster": "u"}')
            with patch('lab_plane.profile.cancel_runs', side_effect=TimeoutError('close')), patch('lab.glue.cluster', return_value='u'), \
                    patch('lab.__main__.subprocess.run', return_value=SimpleNamespace(stdout='')) as kubectl:
                self.assertRaises(TimeoutError, sweep, {'profile': 'plane', 'run_id': 'r', 'experiment': {}}, folder)
            self.assertIn('namespace', kubectl.call_args.args[0])

if __name__ == '__main__':
    unittest.main()
