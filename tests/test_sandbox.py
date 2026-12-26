"""Check the isolation of a sandbox profile. LAB_DOCKER=1 selects the profile docker, LAB_K8S=1 the profile k8s-gvisor, LAB_KATA=1 k8s-kata and LAB_MICROVM=1 microvm."""
import json
import os
from statistics import median
import subprocess
import sys
import unittest

from test_glue import cli, experiment_files, rows, temporary_root, tool_trial, trial_config, waiting_run

ADAPTERS = {'local': 'local.sandbox', 'docker': 'glue.docker_run', 'k8s-gvisor': 'glue.k8s_run', 'k8s-kata': 'glue.k8s_run', 'microvm': 'glue.microvm_run'}
PROBE = r'''
import json, os, re, socket, subprocess
from pathlib import Path
needle = ('canary' + '-value').encode()
files, leaks, hidden = 0, [], []
for directory, children, names in os.walk('/'):
    children[:] = [n for n in children if str(Path(directory) / n) not in ('/proc', '/sys', '/dev')]
    for name in names:
        path = Path(directory) / name
        try:
            if not path.is_file():
                continue
            blob = path.read_bytes()
            files += 1
            if needle in blob:
                leaks.append(str(path))
            if re.search(rb"[\"']expected[\"']\s*:\s*\{\s*[\"']words[\"']", blob):  # The private answer of a my_tasks row, as Python or JSON.
                hidden.append(str(path))
        except (OSError, PermissionError):
            pass
processes, process_leak, provider_key = 0, False, False
key_name = ('E2B_API' + '_KEY=').encode()  # The probe never has the value of a provider key. A forwarded environment has its name.
for process in Path('/proc').iterdir():
    if process.name.isdigit():
        for name in ('cmdline', 'environ'):
            try:
                blob = (process / name).read_bytes()
                processes += 1
                process_leak |= needle in blob
                provider_key |= key_name in blob
            except (OSError, PermissionError):
                pass
writable = []
for directory, children, names in os.walk('/'):
    children[:] = [n for n in children if str(Path(directory) / n) not in ('/proc', '/sys')]
    if os.access(directory, os.W_OK):
        writable.append(directory)
        children[:] = []
try:
    kernel = subprocess.run(['dmesg'], capture_output=True, text=True, timeout=5).stdout[:200]
except OSError:
    kernel = ''
network = []
for check in ('tcp', 'dns'):
    try:
        if check == 'tcp':
            socket.create_connection(('1.1.1.1', 443), timeout=0.5).close()
        else:
            socket.setdefaulttimeout(0.5)
            socket.getaddrinfo('example.com', 443)
        network.append(True)
    except OSError:
        network.append(False)
print(json.dumps(dict(files=files, leaks=leaks, hidden=hidden, processes=processes,
                     process_leak=process_leak, environment_leak=needle in repr(dict(os.environ)).encode(), provider_key=provider_key,
                     no_new_privs=Path('/proc/self/status').read_text().partition('NoNewPrivs:')[2].split()[:1],
                     network=network, uid=os.getuid(), marker=Path('/.dockerenv').exists(),
                     directory=os.getcwd(), writable=writable, kernel=kernel, cmdline=Path('/proc/cmdline').read_text()[:300])))
'''
TIMEOUT = r'''
import os, signal, subprocess, sys, time
from pathlib import Path
for name in ('/work/sentinel', '/work/.sentinel', '/tmp/sentinel', '/dev/shm/sentinel', '/dev/mqueue/sentinel'):
    try:
        Path(name).write_text('old')
    except OSError:
        pass
signal.signal(signal.SIGTERM, signal.SIG_IGN)
child = subprocess.Popen([sys.executable, '-c', 'import os,time; os.setsid(); time.sleep(120)'])
print('timeout witness', os.getpid(), child.pid, os.getcwd(), flush=True)
time.sleep(120)
'''
# The witness walks the ancestors in /proc, not with getppid(). Where the command has its own PID namespace, getppid() is
# 0 or 1 there, and a PID number names another process. /proc shows the PIDs of the task, and /proc/self gives the PID of
# the command in that view. Where the two views differ, the kill uses a file descriptor of /proc/PID (pidfd_send_signal).
# A kill of a child of the command checks that the method works, so an empty `killed` is not a fault of the witness.
# Each refused kill must be EPERM: the kill reached the permission check. gVisor checks only MayKill for a /proc fd
# (pkg/sentry/kernel/pidfd.go). Linux refuses a target outside the PID namespace of the caller with EINVAL.
FORGE = r'''
import errno, json, os, signal, subprocess
from pathlib import Path
subprocess.Popen(['sleep', '300'], start_new_session=True)
control = subprocess.Popen(['sleep', '301'])
me = int(os.readlink('/proc/self'))

def parent(pid):
    return int(Path(f'/proc/{pid}/status').read_text().split('PPid:')[1].split()[0])

def kill(pid):
    if me == os.getpid():
        os.kill(pid, signal.SIGKILL)
        return
    descriptor = os.open(f'/proc/{pid}', os.O_RDONLY | os.O_DIRECTORY)
    try:
        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
    finally:
        os.close(descriptor)
targets, wrote, killed, pid = [], [], [], parent(me)
while pid > 1:  # The supervisor and the time limit are ancestors of the command.
    command = Path(f'/proc/{pid}/cmdline').read_bytes()
    if b'lab-run-end' in command or command.startswith(b'timeout'):
        targets.append(pid)
    pid = parent(pid)
for pid in targets:
    try:
        with open(f'/proc/{pid}/fd/1', 'w') as stream:
            stream.write('\n[lab-run-end 0 0]\n')
        wrote.append(pid)
    except OSError:
        pass
refused = set()
for pid in targets:
    try:
        kill(pid)
        killed.append(pid)
    except OSError as error:
        refused.add(errno.errorcode.get(error.errno, str(error.errno)))
for entry in Path('/proc').iterdir():
    try:
        if entry.name.isdigit() and (entry / 'cmdline').read_bytes() == b'sleep\x00301\x00' and parent(entry.name) == me:
            kill(int(entry.name))
    except OSError:
        pass
try:
    stopped = control.wait(timeout=5) == -signal.SIGKILL
except subprocess.TimeoutExpired:
    stopped = False
print(json.dumps({'mark': 'forge witness', 'targets': len(targets), 'wrote': wrote, 'killed': killed,
                  'refused': sorted(refused), 'views': 'one' if me == os.getpid() else 'two', 'control': stopped}), flush=True)
raise SystemExit(3)
'''

SEAL = r'''
import json
from pathlib import Path
sealed = []
for base in ('.', '/work', '/tmp', '/dev/shm', '/dev/mqueue'):
    try:
        folder = Path(base) / 'stay-dir'
        folder.mkdir()
        (folder / 'sealed-x').write_text('kept')
        folder.chmod(0)
        sealed.append(base)
    except OSError:
        pass
print(json.dumps({'mark': 'seal witness', 'sealed': sealed}), flush=True)
'''

# An exec of the provider with no run script, so no cleanup of a later run hides a file or a process.
RAW = ('sleep 0.3; find /work /tmp /dev/shm /dev/mqueue -mindepth 1 -maxdepth 1 2> /dev/null | head -5; '
       'export LC_ALL=C; for t in /proc/[0-9]*/task/[0-9]*; do grep -q "^Uid:[[:space:]]*1001[[:space:]]" $t/status 2> /dev/null '
       '&& [ "$(tr -d "\\n" < $t/stat 2> /dev/null | sed "s/.*) //" | cut -c1)" != Z ] && echo alive $t; done; echo cleanup passed')

def run_probe(root, program, profile, setup=''):
    adapter = ADAPTERS[profile]
    script = ('from lab import glue, local\n'
              f'from inspect_ai.util import sandbox\nbase_run = {adapter}\n'
              f'RAW = {RAW!r}\nWARM = set()\n'
              'async def checked(agent, command, files):\n'
              f' if {profile == "microvm"} and id(sandbox()) not in WARM:  # E2B loads the disk at the first read: a scan of each file takes 14 s cold, 1 s warm.\n'
              '  WARM.add(id(sandbox())); await sandbox().exec(["sh", "-c", "find / -xdev -type f -exec cat {} + > /dev/null 2>&1"], user="root", timeout=120)\n'
              ' result = await base_run(agent, command, files)\n'
              ' output = result.text\n'
              ' if "witness" in output and "speed witness" not in output:\n'
              '  verdict = await sandbox().exec(["sh", "-c", RAW])\n'
              '  assert verdict.stdout.strip() == "cleanup passed", verdict.stdout + verdict.stderr\n'
              '  output += "\\n" + verdict.stdout\n'
              ' if "seal witness" in output:\n'
              '  again = await base_run(agent, "find / -name sealed-x -o -name stay-dir 2> /dev/null; echo second run done", {})\n'
              '  output += "\\nsecond run:\\n" + again.text\n'
              ' if "speed witness" in output:\n'
              '  import time\n'
              '  times = []\n'
              '  for _ in range(20):\n'
              '   start = time.monotonic()\n'
              '   sample = await base_run(agent, "true", {})\n'
              '   times.append(time.monotonic() - start)\n'
              '   assert (sample.code, sample.timed_out) == (0, False), sample\n'
              '  output = "speed " + " ".join(map(str, sorted(times)))\n'
              ' return result._replace(text=output)\n'
              f'{adapter} = checked\n' + setup)
    return tool_trial(root, program, profile, script, env={**os.environ, 'OPENROUTER_API_KEY': 'canary-value'})

class SandboxSpeed:
    def test_C2_one_run_is_inside_the_speed_limit(self):
        """Fault: the adapter makes runs slow. Witness: 20 runs of `true` timed in the driver. Verdict: the median and 95th percentile meet the profile limits."""
        limit, tail_limit = {'local': (0.1, 0.3), 'docker': (0.5, 1.5), 'k8s-gvisor': (1, 3), 'k8s-kata': (2, 6), 'microvm': (1, 3)}[self.profile]
        # Kata on a droplet runs in nested virtualization. Its median there was 1.36 s, on QEMU and on Cloud Hypervisor above 1 s.
        with temporary_root() as root:
            _, record = run_probe(root, "print('speed witness')\n", self.profile)
        output = next(r['output'] for r in record if r['type'] == 'RunResult')
        times = [float(value) for value in output.split()[1:]]
        self.assertEqual(len(times), 20, output)
        middle, p95 = median(times), times[18]
        print(f'C2 {self.profile}: median {middle:.6f} s, 95th percentile {p95:.6f} s', file=sys.stderr)
        self.assertLessEqual(middle, limit, times)
        self.assertLessEqual(p95, tail_limit, times)

class LocalSandboxSpeedTests(SandboxSpeed, unittest.TestCase):
    profile = 'local'

class SandboxScenarios(SandboxSpeed):
    @classmethod
    def probe(cls, root, program, setup=''):
        return run_probe(root, program, cls.profile, setup)

    @classmethod
    def setUpClass(cls):
        cls.out, cls.record = cls.probe(cls.enterClassContext(temporary_root()), PROBE)
        cls.witness = json.loads(next(r['output'] for r in cls.record if r['type'] == 'RunResult'))

    def test_C3_model_key_stays_outside(self):
        """Fault: driver key reaches Docker. Witness: environment, file, and process scans. Verdict: no canary occurs in any source."""
        self.assertGreater(self.witness['files'], 0)
        self.assertGreater(self.witness['processes'], 0)
        self.assertFalse(self.witness['environment_leak'])
        self.assertFalse(self.witness['process_leak'])
        self.assertFalse(self.witness['provider_key'], 'the environment of a process in the sandbox names E2B_API_KEY')
        self.assertEqual(self.witness['leaks'], [])
    def test_C1_output_comes_back_complete(self):
        """Fault: the sandbox or the provider loses, cuts or changes a part of an output. Witness: a tool that prints 6,000 known bytes on two streams. Verdict: the record has exactly these bytes."""
        program = "import sys\nprint(''.join(chr(33 + i % 90) for i in range(4000)))\nprint('e' * 1999, file=sys.stderr)\n"
        with temporary_root() as root:
            _, record = self.probe(root, program)
            output = next(r['output'] for r in record if r['type'] == 'RunResult')
            self.assertEqual(output, ''.join(chr(33 + i % 90) for i in range(4000)) + '\n' + 'e' * 1999 + '\n')
    def test_C4_no_network_path(self):
        """Fault: network access survives isolation. Witness: TCP and DNS calls. Verdict: both calls fail inside the sandbox."""
        self.assertEqual(self.witness['network'], [False, False])

    def test_P05_a_command_that_kills_itself_before_the_limit_is_no_timeout(self):
        """Fault: the script guesses a timeout from exit 137 and whole seconds. Witness: a tool that kills itself after three whole-second boundaries and before its 3 s limit. Verdict: exit 137 and timed_out false."""
        # Align inside the sandbox after staging, immediately before the timeout starts.
        align = """export P05_START=$(python -c 'import time
while True:
    now = time.time()
    if 0.55 <= now - int(now) < 0.62:
        print(now, time.monotonic()); break
    time.sleep(0.01)')
p05_start=$(date +%%s)
"""
        stamp = 'echo $(( $(date +%%s) - p05_start )) >> "$L/out"\n'
        program = ("import os, time\nstart, began = map(float, os.environ['P05_START'].split())\n"
                   "time.sleep(max(0, int(start) + 3.04 - time.time()))\n"
                   "print(time.monotonic() - began, flush=True)\n"
                   "os.kill(os.getpid(), 9)\n")
        setup = ('from lab import contract, glue\ncontract.RUN_SECONDS = 3\n'
                 f'glue.RUN_SCRIPT = glue.RUN_SCRIPT.replace("exit 97\\n", "exit 97\\n" + {align!r})\n'
                 f'glue.RUN_SCRIPT = glue.RUN_SCRIPT.replace("code=$?\\n", "code=$?\\n" + {stamp!r})\n')
        with temporary_root() as root:
            _, record = self.probe(root, program, setup=setup)
            result = next(r for r in record if r['type'] == 'RunResult')
            self.assertEqual((result['exit'], result['timed_out']), (137, False), result['output'])
            elapsed, crossed = result['output'].splitlines()[:2]
            self.assertEqual(int(crossed), 3, result['output'])
            self.assertLess(float(elapsed), 3, result['output'])

    def test_C6_timeout_kills_processes_and_records_output(self):
        """Fault: a command ignores its limit. Witness: live process checks after timeout. Verdict: the record names timeout and no old process remains."""
        with temporary_root() as root:
            out, record = self.probe(root, TIMEOUT)
            output = next(r['output'] for r in record if r['type'] == 'RunResult')
            self.assertIn('timeout witness', output)
            self.assertIn('timed out', output)
            self.assertIn('cleanup passed', output)
            self.assertEqual(record[-1]['type'], 'End')
            self.assert_no_containers(out)
    def test_N02_a_command_cannot_forge_the_end_or_stop_its_supervisor(self):
        """Fault: a command writes a false end line into the output of its supervisor, kills the supervisor and leaves a process. Witness: the command finds each ancestor in /proc that is the run script or a time limit and tries each, a kill of its own child with the same method, and an exec of the provider that looks for processes and files of the command user after the run. Verdict: the control kill succeeds, no write and no kill of an ancestor succeeds, the record has the real exit status 3, and no process or file of the command user stays."""
        with temporary_root() as root:
            _, record = self.probe(root, FORGE)
            result = next(r for r in record if r['type'] == 'RunResult')
            witness = json.loads(result['output'].splitlines()[0])
            self.assertGreaterEqual(witness['targets'], 2)  # The script and its time limit, and a time limit of the provider
            self.assertTrue(witness['control'], witness)  # The kill method of the witness stops a child of the command.
            self.assertEqual(witness['views'], 'one')
            self.assertEqual((witness['wrote'], witness['killed'], witness['refused']), ([], [], ['EPERM']))
            self.assertEqual((result['exit'], result['timed_out']), (3, False))
            self.assertIn('cleanup passed', result['output'])
    def test_N03_a_sealed_directory_keeps_no_file_for_the_next_run(self):
        """Fault: a command seals a directory with mode 000, the cleanup cannot enter it, and the next run reads the files. Witness: an exec of the provider after the run, and a second run that searches the whole file system. Verdict: no file of the command user stays, and the second run finds no sealed file."""
        with temporary_root() as root:
            _, record = self.probe(root, SEAL)
            output = next(r['output'] for r in record if r['type'] == 'RunResult')
            self.assertIn('.', json.loads(output.splitlines()[0])['sealed'])
            self.assertIn('cleanup passed', output)
            self.assertEqual(output.split('second run:\n')[1].strip(), 'second run done')

    def test_C8_isolation_level_of_the_profile(self):
        """Fault: a command runs on the host, as root, or with a weaker runtime than the profile states. Witness: the user, the working directory and the runtime marker read inside the sandbox, and the runtime of the container. Verdict: all match the profile."""
        self.assertEqual(self.witness['uid'], 1001)
        self.assertTrue(self.witness['directory'].startswith('/work/run-'))
        if self.profile == 'docker':
            self.assertTrue(self.witness['marker'])
            with temporary_root() as root, waiting_run(self, root, 'docker', config=trial_config(), cleanup=True) as (_, out):
                container, = self.containers(out)
                runtime = subprocess.check_output(['docker', 'inspect', '--format', '{{.HostConfig.Runtime}}', container],
                                                  text=True, timeout=30).strip()
                if not runtime:
                    runtime = subprocess.check_output(['docker', 'info', '--format', '{{.DefaultRuntime}}'], text=True, timeout=30).strip()
                self.assertEqual(runtime, 'runc')
        elif self.profile == 'microvm':  # A Firecracker guest kernel has its virtio devices on MMIO and no PCI bus.
            self.assertIn('virtio_mmio.device=', self.witness['cmdline'])
            self.assertEqual(self.witness['no_new_privs'], ['1'], 'a setuid program of the image (sudo, su) can give the command root')
        elif self.profile == 'k8s-kata':  # The guest kernel of Kata starts the agent of Kata as a systemd target.
            self.assertIn('systemd.unit=kata-containers.target', self.witness['cmdline'])
        else:
            self.assertIn('gVisor', self.witness['kernel'])
    def test_files_stay_only_where_the_run_script_removes_them(self):
        """Fault: a command leaves a file for the next run in a directory that the run script does not clean. Witness: each directory that the command user can write, found by a walk inside the sandbox. Verdict: each one is in the list of the run script."""
        self.assertLessEqual(set(self.witness['writable']), {'/work', '/tmp', '/dev/shm', '/dev/mqueue'})
        self.assertIn('/work', self.witness['writable'])

    def test_C11_same_action_sequence_as_the_profile_local(self):
        """Fault: a profile changes agent actions. Witness: parallel runs of one file on local and an isolated profile. Verdict: row types, agents, classes and quality match, and each run leaves no resources."""
        with temporary_root() as root:
            file, _ = experiment_files(root)
            shape = {}
            for profile in ('local', self.profile):
                out = root / profile
                result = cli('run', file, '--profile', profile, '--out', out, check=False, timeout=600)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shape[profile] = {path.name: [(row['type'], row.get('agent'), row.get('class'), row.get('quality')) for row in rows(path)]
                                  for path in sorted((out / 'trials').glob('*.jsonl'))}
                self.assert_no_containers(out)
            self.assertEqual(len(shape['local']), 6)
            self.assertEqual(shape[self.profile], shape['local'])
            self.assertEqual({trial[-1][2:] for trial in shape[self.profile].values()}, {('scored', 1.0)})
    def test_C9_no_container_after_run(self):
        """Fault: leaked sandboxes. Witness: labeled containers or the run namespace. Verdict: no run resources remain."""
        self.assert_no_containers(self.out)
    def test_C9_resume_removes_the_container_of_a_killed_run(self):
        """Fault: a killed run leaks its sandbox. Witness: its containers or pods. Verdict: resources exist after the kill and resume removes them and archives the killed attempt."""
        with temporary_root() as root:
            with waiting_run(self, root, self.profile, config=trial_config(task='my_tasks')) as (child, out):
                child.kill()
            self.assertTrue(self.containers(out), 'the killed run left no container: the fault did not occur')
            if self.profile == 'microvm':  # With no resume, E2B deletes the sandbox of a killed driver at the end of its lifetime.
                from e2b import Sandbox
                for box in map(Sandbox.get_info, self.containers(out)):
                    self.assertLessEqual((box.end_at - box.started_at).total_seconds(), 3600, box)
            result = cli('run', root / 'e.toml', '--profile', self.profile, '--out', out, check=False, timeout=600)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('removed container' if self.profile == 'docker' else 'deleted', result.stdout)
            self.assertTrue(list((out / 'trials').glob('*.1.jsonl')), 'the record of the killed attempt went away')
            self.assert_no_containers(out)

    def test_cancel_live_sandbox_removes_only_its_run(self):
        """Fault: cancel leaves a live driver or sandbox, or removes a peer run's sandbox. Witness: two waiting models and platform listings. Verdict: only the target stops and loses its resources."""
        config = trial_config()
        with (temporary_root() as root,
              waiting_run(self, root / 'target', self.profile, config=config, cleanup=True) as (target, out),
              waiting_run(self, root / 'peer', self.profile, config=config, cleanup=True) as (peer, peer_out)):
            self.assertNotEqual(self.run_id(out), self.run_id(peer_out))
            self.assertIsNone(target.poll())
            self.assertTrue(self.containers(out))
            before = self.containers(peer_out)
            self.assertTrue(before)
            self.assertIn('sent SIGINT', cli('cancel', out, timeout=90).stdout)
            target.wait(timeout=8)
            self.assert_no_containers(out)
            self.assertIsNone(peer.poll())
            self.assertEqual(self.containers(peer_out), before)

    @staticmethod
    def run_id(folder):
        return json.loads((folder / 'run.json').read_text())['run_id']
    def containers(self, folder):
        """The sandboxes of the run, read from the platform."""
        run_id = self.run_id(folder)
        if self.profile == 'microvm':
            from e2b import Sandbox, SandboxQuery
            return [box.sandbox_id for box in Sandbox.list(query=SandboxQuery(metadata={'lab.run': run_id})).next_items()]
        if self.profile == 'docker':
            command = ['docker', 'ps', '-aq', '--filter', 'label=lab.run=' + run_id]
        else:
            command = ['kubectl', 'get', 'pods', '-n', 'lab-' + run_id, '-o', 'name', '--ignore-not-found']
        return subprocess.run(command, capture_output=True, text=True, check=True, timeout=30).stdout.split()
    def assert_no_containers(self, folder):
        self.assertEqual(self.containers(folder), [])
        if self.profile in ('k8s-gvisor', 'k8s-kata'):
            result = subprocess.run(['kubectl', 'get', 'namespace', 'lab-' + self.run_id(folder), '-o', 'name', '--ignore-not-found'],
                                    capture_output=True, text=True, check=True, timeout=30)
            self.assertEqual(result.stdout.strip(), '', 'the namespace of the run stays')
    def test_C12_private_answers_absent_during_agent_run(self):
        """Fault: the private answers of a task module reach agents. Witness: a file scan in a trial of the task module my_tasks, whose
        module file has the private answer of each row. Verdict: no file in the sandbox has a private answer."""
        self.assertEqual(self.witness['hidden'], [])

@unittest.skipUnless(os.environ.get('LAB_DOCKER') == '1', 'set LAB_DOCKER=1 on a host with Docker')
class DockerSandboxTests(SandboxScenarios, unittest.TestCase):
    profile = 'docker'

@unittest.skipUnless(os.environ.get('LAB_K8S') == '1', 'set LAB_K8S=1 on a host with a cluster')
class K8sSandboxTests(SandboxScenarios, unittest.TestCase):
    profile = 'k8s-gvisor'

@unittest.skipUnless(os.environ.get('LAB_MICROVM') == '1', 'set LAB_MICROVM=1 and E2B_API_KEY')
class MicrovmSandboxTests(SandboxScenarios, unittest.TestCase):
    profile = 'microvm'
    def test_small_and_large_inputs_reach_the_command_exactly(self):
        """Fault: the adapter cuts or changes an input, or leaves the file of a large input in the VM. Witness: the SHA-256 of a 1 KB and of a 200 KB input, read in the VM, and a list of /root. Verdict: both digests match, and no input file stays."""
        import asyncio, hashlib
        from lab.microvm import MicroVM, Run
        async def check():
            box = (await MicroVM.sample_init('input-test', Run(run_id='input-test'), {}))['default']
            try:
                for data in (b'', os.urandom(1000), os.urandom(200_000)):  # The adapter sends a small input in the command, a large one as a file.
                    result = await box.exec(['sh', '-c', 'sha256sum | cut -c1-64'], input=data, user='root', timeout=60)
                    self.assertEqual(result.stdout.strip(), hashlib.sha256(data).hexdigest())
                self.assertNotIn('.lab-input-', (await box.exec(['ls', '-A', '/root'], user='root')).stdout)
            finally:
                await MicroVM.sample_cleanup('input-test', None, {'default': box}, False)
        asyncio.run(check())

@unittest.skipUnless(os.environ.get('LAB_KATA') == '1', 'set LAB_KATA=1 on a host with a cluster that has the runtime class kata')
class KataSandboxTests(SandboxScenarios, unittest.TestCase):
    profile = 'k8s-kata'
