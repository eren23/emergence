"""Run the lab on a live plane: set LAB_PLANE to the binding file, LAB_PLANE_DECOY to the decoy credential of the plane gateway,
SSL_CERT_FILE to the CA of the plane and KUBECONFIG to its cluster (measure/plane-spike/live.sh). The step pod is the sandbox (D6)."""
import asyncio, base64, inspect, json, math, os, socket, statistics, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
import test_conformance  # noqa: E402  The scenarios of the other profiles, unchanged.
from test_glue import ROOT, cli, experiment_files, rows, script_command, temporary_root, tool_trial  # noqa: E402  On plane the command runs in the step pod, so no adapter wraps it.
from test_sandbox import PROBE  # noqa: E402

async def one_step():
    """Return the seconds of the first step of a stub agent, from the submit of its start event to its next kernel cursor."""
    from lab import arrangements
    from lab_plane.controller import Controller
    from lab_plane.journal import Journal
    from lab_plane.profile import binding, make_client, pool_entry
    config, run = {'model': 'stub', 'plane': binding()}, 'lab-c2-' + os.urandom(8).hex()
    client, agents = make_client(config), arrangements.single(calls=1, tokens=36000, messages=0).agents
    (owner,) = agents
    with tempfile.TemporaryDirectory() as folder:
        control = Controller(client, Journal(Path(folder) / 'c2.json', run), 0.1)
        await control.start('single', agents, SimpleNamespace(prompt='C2', files={}), {owner: pool_entry(config)}, None, 'stub',
                            {'calls': 1, 'tokens': 36000, 'messages': 0}, 600, False)
        begun = time.monotonic()
        while (actor := client.agent(run, owner))['cursor'] == 0:
            if actor['status'] in ('blocked', 'exhausted'):
                raise AssertionError(f'the C2 agent stopped: {actor.get("reason")}')
            await asyncio.sleep(0.1)
        took = time.monotonic() - begun
        control.cancel()
        await control.close()
    client.logout()
    return took

LIVE = unittest.skipUnless(os.environ.get('LAB_PLANE'), 'set LAB_PLANE to the binding file of a live plane')
DECOY = os.environ.get('LAB_PLANE_DECOY', '')
CANARY = {**os.environ, 'OPENROUTER_API_KEY': 'canary-value'}  # The lab key of the other profiles, planted in the driver.

def marked(blob, marks):  # The forms of the probe: each mark, and each mark in base64 at the 3 alignments.
    return any(f in blob for m in marks for f in [m] + [base64.b64encode(b'x' * k + m)[4 * (k > 0):-4] for k in range(3)])

def reaches(target):
    try: return socket.create_connection(tuple(target), 2).close() or True  # noqa: E701
    except OSError: return False  # noqa: E701

def kernel_decisions(out):
    """Yield the run and the decisions of each agent of each kernel run of a lab run, from the kernel API."""
    from lab_plane.profile import binding, make_client
    from lab_plane.record import decisions
    client = make_client({'plane': binding()})
    for journal in sorted((out / 'plane').glob('*.json')):
        run = journal.stem  # trial.py names the journal run + '.json'.
        for agent in client.agents(run)['agents']:
            yield run, list(decisions(client, run, agent['agent_id'], 0, agent['cursor']))
    client.logout()
INSIDE = r'''
import base64, json, os, subprocess, sys
from pathlib import Path
marks = [(a + b).encode() for a, b in MARKS]  # Each mark is in two parts, so the source of this program has no mark.
forms = [form for m in marks for form in [m] + [base64.b64encode(b'x' * k + m)[4 * (k > 0):-4] for k in range(3)]]
if CONTROL:  # Each place must give a finding: a child environment, a file of mode 600, an open descriptor of a deleted file.
    child = subprocess.Popen(['sleep', '30'], env={'K': marks[0].decode()}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    Path('/tmp/d1').write_bytes(base64.b64encode(b'xx' + marks[0])); os.chmod('/tmp/d1', 0o600)
    held = open('/tmp/d2', 'w+b'); held.write(marks[0]); held.flush(); os.unlink('/tmp/d2')
found, read, closed = [], 0, 0
def scan(name, blob):
    global read
    read += 1
    if any(form in blob for form in forms):
        found.append(name)
mounts = [line.split() for line in Path('/proc/mounts').read_text().splitlines()]
virtual = {'proc', 'sysfs', 'cgroup', 'cgroup2', 'devpts', 'mqueue'}
roots = sorted({m[1] for m in mounts if m[2] not in virtual and m[1] != '/'} | {'/dev', '/sys/fs/cgroup'})  # Also a read-only one.
for root in roots:  # The root file system is read-only, so it is the image, which was built before the decoy existed.
    for path in [root] if os.path.isfile(root) else (os.path.join(d, n) for d, _, names in os.walk(root) for n in names):
        try:
            if os.path.isfile(path):  # Follows a link to a regular file.
                scan(path, Path(path).read_bytes()[:1 << 22])
        except OSError:
            closed += 1
refused = []
for process in Path('/proc').iterdir():
    if process.name.isdigit() or process.name in ('self', 'thread-self'):
        descriptors = os.listdir(process / 'fd') if os.access(process / 'fd', os.R_OK) else []
        for part in ['environ', 'cmdline'] + ['fd/' + fd for fd in descriptors if os.path.isfile(process / 'fd' / fd)]:  # A pipe blocks a read.
            try:
                scan(f'{process}/{part}', (process / part).read_bytes()[:1 << 22])
            except OSError:
                refused.append(f'{process}/{part}')
scan('stdin', sys.stdin.buffer.read())
scan('environment', repr(dict(os.environ)).encode())
if CONTROL:
    child.kill()
root_ro = any(m[1] == '/' and 'ro' in m[3].split(',') for m in mounts)
kin, pid = [], os.getpid()
while (pid := int(Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[1])) > 1:  # The parent: field 4 of stat.
    kin.append(pid)
kin = [pid for pid in kin if Path(f'/proc/{pid}/status').read_text().split('Uid:')[1].split()[0] == str(os.getuid())]
REACHES
paths = [reaches(target) for target in TARGETS]
print(json.dumps({'found': sorted(set(found)), 'read': read, 'closed': closed, 'refused': refused, 'roots': roots, 'root_ro': root_ro, 'paths': paths, 'kin': kin}))
'''

@LIVE
class PlaneConformanceTests(test_conformance.Scenarios, unittest.TestCase):
    """The scenarios that the driver can witness on plane. A scenario that replaces the step function or the Inspect model
    in the driver cannot reach the step pod, which runs the step function of the image. It is a skip, not a pass."""
    profile = 'plane'
    test_C5_killed_trial_restarts_and_completed_record_stays = test_C7_saved_state_reaches_each_step = \
        test_C10_N05_refused_call_blocks_same_step_submission = test_C10_real_usage_over_allowance_ends_with_budget = \
        test_L2_independent_refuses_injected_sends = test_L5_key_refusal_stops_and_resume_runs_waiting_trials = \
        unittest.skip('the scenario replaces the step function or the Inspect model in the driver, not in the step pod')(lambda self: None)

    @classmethod
    def setUpClass(cls):  # One plane run with 3 trials at once (about 6 step pods on one node), and one local run for L4.
        work, cls.status = cls.enterClassContext(temporary_root()), []
        for name, profile, parallel in (('out', 'plane', 3), ('again', 'local', 1)):
            (work / name).mkdir()
            file, out = experiment_files(work / name)
            with open(work / name / 'log', 'w+') as log:
                child = subprocess.Popen(script_command('', file, out, profile, parallel), cwd=ROOT, stdout=log, stderr=log)
                while profile == 'plane' and child.poll() is None:  # L7: a new process of lab status each 2 s while the trials run.
                    if (out / 'run.json').exists():
                        begun, code = time.monotonic(), cli('status', out, check=False).returncode
                        cls.status.append((round(time.monotonic() - begun, 3), code))
                    time.sleep(2)
                if child.wait(timeout=3600):
                    raise AssertionError(Path(log.name).read_text())
            setattr(cls, name, out)
        cls.info = json.loads((cls.out / 'run.json').read_text())
        for trial in cls.info['trials']:
            record = rows(cls.out / 'trials' / (trial['id'] + '.jsonl'))
            if (record[0]['profile'], record[-1]['class'], record[-1]['quality']) != ('plane', 'scored', 1):
                raise AssertionError(record[-1])

    def test_L7_lab_status_answers_in_one_second_while_the_plane_trials_run(self):
        """Fault: lab status waits for a trial or the kernel. Witness: a new process of lab status each 2 s while the 6 trials of the
        setup run on the plane. Verdict: more than 10 calls, each with exit code 0 in less than 1 s."""
        self.assertTrue(len(self.status) > 10 and all(took < 1 and code == 0 for took, code in self.status), self.status)

    def test_C11_full_rows_match_across_profiles(self):  # The kernel runs the agents of a trial at one time: each agent keeps its order.
        with patch.object(test_conformance, 'rows', lambda path: sorted(rows(path), key=lambda r: (r['type'] == 'End', r.get('agent') or '', r.get('seq') or 0))):
            super().test_C11_full_rows_match_across_profiles()

    def test_C7_the_kernel_gives_each_step_the_state_of_the_step_before(self):
        """Fault: the kernel loses or changes the state that a step returns. Witness: the decisions of each agent of the
        conformance run in the kernel API. Verdict: the input state of each decision is the output state of the decision before it."""
        chains = list(kernel_decisions(self.out))
        for run, chain in chains:
            self.assertTrue(len(chain) > 2 and all(b['output']['state'] == a['input']['state'] for b, a in zip(chain, chain[1:])), run)
        self.assertGreaterEqual(len(chains), 10)  # 6 trials: 2 with one agent and 4 with two.

@LIVE
class PlanePodTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lab_plane.profile import binding
        kube = lambda *a: subprocess.run(['kubectl', *a], capture_output=True, text=True, check=True).stdout
        cls.targets = [(urlsplit(binding()['api']).hostname, 443), (kube('get', 'service', 'kubernetes', '-o', 'jsonpath={.spec.clusterIP}'), 443),
                       (kube('get', 'nodes', '-o', 'jsonpath={.items[0].status.addresses[?(@.type=="InternalIP")].address}'), 10250), ('169.254.169.254', 80),
                       (kube('get', 'service', '-n', 'kube-system', 'kube-dns', '-o', 'jsonpath={.spec.clusterIP}'), 53),
                       (kube('get', 'pods', '-n', 'kube-system', '-l', 'k8s-app=kube-dns', '-o', 'jsonpath={.items[0].status.podIP}'), 53)]
        cls.host_paths = [reaches(target) for target in cls.targets]  # The control of C4: the host reaches each target.
        cls.out, cls.record = tool_trial(cls.enterClassContext(temporary_root()), PROBE, 'plane', env=CANARY)
        cls.witness = json.loads(next(r['output'] for r in cls.record if r['type'] == 'RunResult'))
        (cls.control, control), (cls.real, real) = cls.inside('control'), cls.inside('real')
        cls.inputs = [json.dumps(d['input']).encode() for out in (control, real) for _, chain in kernel_decisions(out) for d in chain]

    @classmethod
    def inside(cls, mode):
        parts = [(DECOY[:8], DECOY[8:]), ('canary', '-value')]
        program = INSIDE.replace('MARKS', repr(parts)).replace('CONTROL', repr(mode == 'control')).replace('TARGETS', repr(cls.targets)).replace('REACHES', 'import socket\n' + inspect.getsource(reaches))
        out, record = tool_trial(cls.enterClassContext(temporary_root()), program, 'plane', env=CANARY)
        return json.loads(next(r['output'] for r in record if r['type'] == 'RunResult')), out

    def test_C3_inside_view_the_step_program_finds_no_credential(self):
        """Fault: the credential of the plane gateway or the lab key (planted in the driver) reaches a step pod. Witness: the probe, a
        command of the step program, reads each file of each mount but the read-only image root, also /dev and /sys/fs/cgroup, the
        environment, command line and descriptors of each process, and its stdin, raw and in base64. The stdin of the step program is its
        decision input (launcher.go:66), so the test scans each decision input of the two runs in the kernel API. The environment of the
        step program is the 4 fixed variables of the launcher (launcher.go:73-75), and a command gets a refusal for it (PR_SET_DUMPABLE 0).
        Controls: a Secret of the plane holds the decoy. A control run plants the decoy in a child environment, a file of mode 600 and an
        open descriptor. The scan of the decision inputs finds the task prompt. Verdict: each control finds its place, the probe gets the
        refusal, and no real place and no decision input has a mark."""
        marks = [DECOY.encode(), b'canary-value']
        self.assertTrue(DECOY.startswith('sk-or-'), 'set LAB_PLANE_DECOY to the decoy credential of the plane')
        secrets = subprocess.run(['kubectl', 'get', 'secrets', '-A', '-o', 'json'], capture_output=True, check=True).stdout
        self.assertTrue(marked(secrets, marks[:1]), 'no Secret of the plane holds the decoy')  # The message has no Secret value.
        control, real = self.control, self.real
        self.assertTrue({'/tmp/d1'} <= set(control['found']), control)
        self.assertTrue(any('/environ' in f for f in control['found']) and any('/fd/' in f for f in control['found']), control)
        self.assertEqual((real['found'], real['root_ro']), ([], True), real)
        self.assertTrue(real['read'] > 20 and any(f'/proc/{pid}/environ' in real['refused'] for pid in real['kin']), real)  # The step program.
        self.assertTrue(any(b'Return only the requested' in blob for blob in self.inputs), len(self.inputs))
        self.assertEqual(sum(marked(blob, marks) for blob in self.inputs), 0)
        self.assertEqual((self.witness['environment_leak'], self.witness['process_leak'], self.witness['leaks']), (False, False, []))

    def test_C1_exact_stdout_and_stderr_bytes_reach_the_record(self):
        """Fault: the step pod or the kernel cuts white space or empty lines of a run. Witness: literal UTF-8 bytes on both streams of a
        command in the step pod. Verdict: RunResult keeps each byte, stdout first."""
        program = "import sys\nsys.stdout.write('out \\t\\n\\né  \\n')\nsys.stderr.write('err\\t \\n\\n')\n"
        with temporary_root() as root:
            _, record = tool_trial(root, program, 'plane')
        self.assertEqual([r['output'].encode() for r in record if r['type'] == 'RunResult'], [b'out \t\n\n\xc3\xa9  \nerr\t \n\n'])

    def test_C4_the_step_pod_has_no_network_path(self):
        """Fault: a step pod reaches the internet, DNS or the cluster. Witness: TCP and DNS calls of the step program, and TCP calls to the
        kernel API, the Kubernetes API, the kubelet, the metadata service, and the cluster DNS as a Service and as a pod. Control: the host
        reaches each of the 6. Verdict: the pod reaches none."""
        self.assertEqual((self.witness['network'], self.host_paths, self.real['paths']), ([False, False], [True] * 6, [False] * 6))

    def test_C8_the_step_pod_runs_in_gVisor_as_the_program_user(self):
        """Fault: a step runs on the host kernel or as root. Witness: the kernel log, the uid and the folder of the step program.
        Verdict: gVisor, uid 65532 and a new folder under /work/output."""
        self.assertIn('gVisor', self.witness['kernel'])
        self.assertEqual(self.witness['uid'], 65532)
        self.assertTrue(self.witness['directory'].startswith('/work/output/'), self.witness['directory'])

    def test_C12_no_private_answer_in_the_step_pod(self):
        """Fault: the private answers of a task module reach an agent. Witness: a file scan in a trial of the task module my_tasks.
        Verdict: no file in the step pod has a private answer."""
        with temporary_root() as root:
            _, record = tool_trial(root, PROBE, 'plane')
        self.assertEqual(json.loads(next(r['output'] for r in record if r['type'] == 'RunResult'))['hidden'], [])

    def test_C6_a_command_over_the_limit_is_killed_and_recorded(self):
        """Fault: a command ignores the 10 s limit of a run. Witness: a command that sleeps 30 s. Verdict: the result names the timeout,
        and the trial ends with an End row."""
        with temporary_root() as root:
            _, record = tool_trial(root, "import time\nprint('timeout witness', flush=True)\ntime.sleep(30)\n", 'plane')
        result = next(r for r in record if r['type'] == 'RunResult')
        self.assertTrue(result['timed_out'])
        self.assertIn('timeout witness', result['output'])
        self.assertEqual(record[-1]['type'], 'End')

    def test_C9_no_step_pod_stays_after_the_trials(self):
        """Fault: a step pod or a scorer sandbox stays after its trial. Witness: the pods and Sandbox objects of the kernel namespace
        workloads, which must exist, and the pods of each namespace lab-* (the scorer sandboxes, D12). Verdict: none in 120 s."""
        kube = lambda *a: subprocess.run(['kubectl', *a], capture_output=True, text=True, check=True).stdout.split()
        self.assertEqual(kube('get', 'namespace', 'workloads', '-o', 'name'), ['namespace/workloads'])
        left = lambda: kube('get', 'pods,sandboxes', '-n', 'workloads', '-o', 'name') + [p for p in kube(
            'get', 'pods', '-A', '-o', 'jsonpath={range .items[*]}{.metadata.namespace}/{.metadata.name} {end}') if p.startswith('lab-')]
        deadline = time.monotonic() + 120
        while (found := left()) and time.monotonic() < deadline:
            time.sleep(2)
        self.assertEqual(found, [])

    def test_C2_the_time_of_one_step(self):
        """Fault: a step on the plane is slower than its limit. Witness: the host clock from the submit of a start event to the next
        cursor of the agent in the kernel API, read each 0.1 s. Verdict: of 10 steps one at a time,
        the median is at most 4.5 s and the 95th percentile at most 13.5 s."""
        times = sorted(asyncio.run(one_step()) for _ in range(10))
        print(f'C2 plane: {len(times)} steps, median {statistics.median(times):.3f} s, max {times[-1]:.3f} s, all {times}', file=sys.stderr)
        self.assertLessEqual(statistics.median(times), 4.5)
        self.assertLessEqual(times[math.ceil(0.95 * len(times)) - 1], 13.5)  # The nearest rank: with 10 steps, the largest.
