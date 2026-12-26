"""Check the plane tables pool and hub_pool from the operator file to the registration of each agent."""
import asyncio
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from double import Kernel
from test_integration import STUDY, real_adapter

from lab import tasks
from lab.local import majority
from lab_plane.profile import deployment_entries, pool_entry
from lab_plane.trial import drive, hub_pool

ROOT = STUDY.parents[1]
IMAGE = 'runtime.local/lab-step@sha256:' + 'a' * 64
SMALL = {'cpu_millis': 250, 'start': 'warm', 'pool_size': 1}
PLANE = {'image': IMAGE, 'pool': SMALL, 'hub_pool': {'cpu_millis': 750}}
LIMITS = """[artifact_limits]
RunObjects = 4222
TenantObjects = 10000
Objects = 1000000
RunBytes = 67108864
TenantBytes = 1073741824
Bytes = 1099511627776
Pending = 64
"""


def deployed(plane):
    return deployment_entries({'model': 'stub', 'plane': plane})['pools']


class Entries(unittest.TestCase):
    def test_the_hub_pool_differs_only_in_its_name_and_cpu(self):
        """Fault. The hub could get another image or program. Witness. Compare both pools. Verdict. Only two fields differ."""
        pool, hub = deployed(PLANE)
        self.assertEqual({key: pool[key] for key in SMALL}, SMALL)
        self.assertEqual(hub, {**pool, 'pool_id': 'lab-hub-v1', 'cpu_millis': 750})

    def test_the_tables_are_optional(self):
        """Fault. An old binding could change its pool. Witness. Omit the tables. Verdict. One pool with 1 CPU and no start field."""
        pool, = deployed({'image': IMAGE})
        self.assertEqual((pool['pool_id'], pool['cpu_millis']), ('lab-step-v1', 1000))
        self.assertFalse({'start', 'pool_size'} & pool.keys())

    def test_each_pool_can_have_a_cpu_limit(self):
        """Fault. The hub could lose its limit, or a pool could get a limit that nobody set. Witness. Set the limits. Verdict. Each pool has its own."""
        plane = {**PLANE, 'pool': {**SMALL, 'cpu_limit_millis': 500}}
        for change, want in (({'cpu_millis': 750, 'cpu_limit_millis': 1000}, 1000), ({'cpu_millis': 400}, 500)):
            pool, hub = deployed({**plane, 'hub_pool': change})
            self.assertEqual((pool['cpu_limit_millis'], hub['cpu_limit_millis'], hub['cpu_millis']), (500, want, change['cpu_millis']))
        self.assertFalse([pool for pool in deployed(PLANE) if 'cpu_limit_millis' in pool])

    def test_another_key_is_refused(self):
        """Fault. A table could replace the pinned image, or give the hub a start that the kernel refuses. Witness. Set other keys. Verdict. Refused."""
        for table, keys in (('pool', ('image', 'cpu', 'pool_id')), ('hub_pool', ('image', 'start', 'pool_size'))):
            for key in keys:
                with self.subTest(table=table, key=key), self.assertRaisesRegex(ValueError, 'Use only cpu_millis, cpu_limit_millis'):
                    pool_entry({'plane': {**PLANE, table: {'cpu_millis': 500, key: 1}}})
        for wrong in ({'hub_pool': {}}, {'hub_pool': {'cpu_millis': 750, 'cpu_limit_millis': 0}}, {'pool': {**SMALL, 'cpu_limit_millis': 0}}):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, 'Use only cpu_millis, cpu_limit_millis'):
                pool_entry({'plane': {**PLANE, **wrong}})


class Operator(unittest.TestCase):
    def test_the_operator_file_reaches_the_mission_and_the_binding(self):
        """Fault. The plane and the lab could use different pools. Witness. Write the mission and then the binding. Verdict. Both give the same pools."""
        create = runpy.run_path(str(ROOT / 'measure/plane-spike/input.py'))['plane_input']
        script = re.search(r"<<'PY'\n(.*?)\nPY\n", (ROOT / 'measure/plane-spike/live.sh').read_text(), re.S)[1]
        text = '[pool]\ncpu_millis = 250\nstart = "warm"\npool_size = 1\n[hub_pool]\ncpu_millis = 750\n'
        limited = {**PLANE, 'pool': {**SMALL, 'cpu_limit_millis': 500}, 'hub_pool': {'cpu_millis': 750, 'cpu_limit_millis': 1000}}
        for tables, plane in (('', {'image': IMAGE}), (text, PLANE), (text.replace('250\n', '250\ncpu_limit_millis = 500\n') + 'cpu_limit_millis = 1000\n', limited)):
            with self.subTest(tables=tables), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / 'refs').write_text(' '.join(IMAGE.replace('lab-step', name) for name in ('control', 'runner', 'lab-step')))
                (root / 'operator.toml').write_text(LIMITS + tables)
                with patch.dict(os.environ, LAB_PLANE_LIMITS=str(root / 'operator.toml')):
                    mission = create(root / 'refs', root / 'refs')
                self.assertEqual(mission['pools'], deployed(plane))
                (root / 'mission.json').write_text(json.dumps(mission))
                (root / '.work/plane/operator/api').mkdir(parents=True)
                (root / '.work/plane/operator/api/runtime.json').write_text(json.dumps({
                    'ArtifactLimits': mission['artifact_limits'],
                    'Pools': [{'Pool': {**pool, 'provider_binding': '8' * 64}} for pool in mission['pools']]}))
                written = subprocess.run([sys.executable, '-B', '-', folder], check=True, capture_output=True, text=True, cwd=ROOT,
                                         input=script.replace('/root/results/spike/mission.json', str(root / 'mission.json')),
                                         env={**os.environ, 'PYTHONPATH': str(ROOT)}).stdout
                self.assertEqual(deployed(tomllib.loads(written)), mission['pools'])


class Registration(unittest.TestCase):
    def play(self, *change):
        pool = pool_entry({'model': 'stub', 'plane': PLANE})
        client = Kernel(pool, real_adapter(None))
        pools = [pool] + [{**hub_pool(pool, PLANE['hub_pool']), **row} for row in change]
        config = dict(model='stub', calls=60, tokens=144000, messages=0, plane=PLANE)
        with (tempfile.TemporaryDirectory() as journal, patch.object(sys, 'path', [*sys.path, str(STUDY)]), patch.dict(tasks.EXTRA),
              patch.object(client, 'execution_pools', return_value={'pools': pools})):
            tasks.register('naming')
            task = next(t for t in tasks.load('naming') if t.id == 'naming-4-a')
            answers = asyncio.run(drive('naming:n20h3c5', config, task, majority, lambda row: None, client=client, pool=pool,
                                        gateway=None, journal_dir=journal, run_id='pools', poll_interval=0))
        return answers, {body['agent_id']: body['program']['oci']['pool_id'] for kind, body in client.calls if kind == 'register'}

    def test_only_the_hub_uses_the_hub_pool(self):
        """Fault. A player could take the hub pool. Witness. Run a G7 trial. Verdict. The hub alone has that pool."""
        answers, used = self.play({})
        self.assertTrue(answers['hub'])
        self.assertEqual((used.pop('hub'), set(used.values()), len(used)), ('lab-hub-v1', {'lab-step-v1'}, 15))

    def test_a_plane_with_another_hub_pool_is_refused(self):
        """Fault. The hub could run in the wrong pool. Witness. Omit its pool from the catalog, or change its CPU. Verdict. The trial stops."""
        for change in ((), ({'cpu_millis': 250},)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'execution pool mismatch'):
                self.play(*change)
