"""Check the capacity of an experiment before the lab allocates its trials."""
import contextlib
import io
import os
import runpy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from lab import tasks
from lab.__main__ import main
from lab.glue import experiment, read_plan
from lab_plane.quotas import demand, limits
from lab_plane.profile import deployment_entries

STUDY = Path(__file__).resolve().parents[1] / 'studies/g7'
IMAGE = 'runtime.local/lab-step@sha256:' + 'a' * 64
DEFAULTS = dict(RunObjects=1000, TenantObjects=10000, Objects=1000000,
                RunBytes=1 << 26, TenantBytes=1 << 30, Bytes=1 << 40, Pending=64)


class PlanTests(unittest.TestCase):
    def setUp(self):
        stack = self.enterContext(contextlib.ExitStack())
        root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.file, self.plane = root / 'study.toml', root / 'plane.toml'
        stack.enter_context(patch.dict(os.environ, LAB_PLANE=str(self.plane)))
        os.environ.pop('LAB_PLANE_LIMITS', None)
        stack.enter_context(patch.dict(tasks.EXTRA))
        stack.enter_context(patch.object(sys, 'path', [*sys.path, str(STUDY)]))
        self.study()
        self.plane.write_text(f'image = "{IMAGE}"\n')

    def study(self, names=('n20h3c0', 'n20h3c5'), repeats=1, calls=1200):
        arrangements = ['naming:' + name for name in names]
        self.file.write_text(f'name = "plan"\nmodel = "stub"\ntask_modules = ["naming"]\ntasks = ["naming-4-a"]\n'
                             f'arrangements = {arrangements}\nrepeats = {repeats}\ncalls = {calls}\ntokens = 2880000\nmessages = 0\n')

    def policy(self, **changes):
        rows = [f'{key} = {value}' for key, value in {**DEFAULTS, 'RunObjects': 1222, **changes}.items()]
        self.plane.write_text(f'image = "{IMAGE}"\n[artifact_limits]\n' + '\n'.join(rows))

    def test_preflight_reports_both_trials_before_a_binding_exists(self):
        self.plane.unlink()
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error), self.assertRaises(SystemExit) as exc:
            main(['preflight', str(self.file)])
        self.assertEqual(exc.exception.code, 1)
        for value in ('1222', '917', '2139'):
            self.assertIn(value, output.getvalue())
        self.assertIn('RunObjects', error.getvalue())
        self.policy(TenantObjects=2139, Objects=2139)
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(['preflight', str(self.file), '--limits', str(self.plane)]), 0)

    def test_local_keeps_the_original_temperature_in_the_run_record(self):
        with self.file.open('a') as stream:
            stream.write('pin = {provider="test", temperature=1}\n')
        self.assertIs(type(experiment(self.file, 'local')[0]['pin']['temperature']), int)

    def test_default_refusal_precedes_output_and_preserves_local(self):
        out = self.file.parent / 'results'
        with self.assertRaisesRegex(ValueError, 'RunObjects.*1222.*1000'):
            from lab.__main__ import run
            from argparse import Namespace
            run(Namespace(file=self.file, profile='plane', out=out))
        self.assertFalse(out.exists())
        self.assertEqual(len(experiment(self.file, 'local')[1]), 2)

    def test_per_run_and_cumulative_limits(self):
        self.policy(TenantObjects=2139)
        self.assertEqual(len(experiment(self.file, 'plane')[1]), 2)
        self.policy(TenantObjects=2138)
        with self.assertRaisesRegex(ValueError, 'TenantObjects.*2139.*2138'):
            experiment(self.file, 'plane')
        self.study(repeats=2)
        self.policy(TenantObjects=4000)
        with self.assertRaisesRegex(ValueError, 'TenantObjects.*4278'):
            experiment(self.file, 'plane')

    def test_the_hub_sends_at_most_32_messages_in_one_step(self):
        self.policy()
        self.study(['n34h3c0'], calls=102)
        with self.assertRaisesRegex(ValueError, '32'):
            experiment(self.file, 'plane')

    def test_a_trial_of_600_calls_fits_the_kernel_defaults(self):
        self.study(calls=600)
        self.assertEqual(len(experiment(self.file, 'plane')[1]), 2)

    def test_gateway_probe_and_sandbox_costs(self):
        self.study(['probe2', 'n20h3c5sb'])
        config, _, custom = read_plan(self.file, 'plane')
        # A probe uses complete groups of 16 calls. A sandbox play adds one trace.
        self.assertEqual(demand('naming:probe2', config, custom).objects, 1202)
        self.assertEqual(demand('naming:n20h3c5sb', config, custom).objects, 1817)
        config['model'] = 'openrouter/example/model'
        self.assertEqual(demand('naming:n20h3c5sb', config, custom).objects, 917)

    def test_bound_on_bytes(self):
        self.policy(RunBytes=1000)
        with self.assertRaisesRegex(ValueError, 'RunBytes'):
            experiment(self.file, 'plane')

    def test_operator_file_reaches_the_mission(self):
        create = runpy.run_path(str(STUDY.parents[1] / 'measure/plane-spike/input.py'))['plane_input']
        refs = self.file.parent / 'refs'
        refs.write_text(' '.join(IMAGE.replace('lab-step', name) for name in ('control', 'runner', 'lab-step')))
        self.assertNotIn('artifact_limits', create(refs, refs))
        os.environ['LAB_PLANE_LIMITS'] = str(self.plane)
        with self.assertRaisesRegex(ValueError, 'artifact_limits'):
            create(refs, refs)
        self.policy()
        self.assertEqual(create(refs, refs)['artifact_limits'], dict(DEFAULTS, RunObjects=1222))

    def test_limits_are_strict_and_travel_only_with_the_plane(self):
        self.assertEqual(limits({}), DEFAULTS)
        for bad in (None, {}, {'RunObjects': 5}, *({**DEFAULTS, **change} for change in (
                {'RunObjects': True}, {'Pending': 65}, {'Pending': 0}, {'Objects': 1000001}, {'RunObjects': 10001},
                {'Bytes': 1 << 41}, {'TenantBytes': 2}, {'Other': 3}, {'RunBytes': 0}, {'RunObjects': 1.0}))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                limits({'artifact_limits': bad})
        self.policy()
        config = experiment(self.file, 'plane')[0]
        self.assertEqual(deployment_entries(config)['artifact_limits'], dict(DEFAULTS, RunObjects=1222))
        with self.file.open('a') as stream:
            stream.write('artifact_limits = {RunObjects=9000}\n')
        with self.assertRaises(ValueError):
            experiment(self.file, 'plane')
