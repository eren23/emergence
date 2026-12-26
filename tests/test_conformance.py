"""Run the same conformance scenarios on each profile with a sandbox. The LAB_ variables select them."""
from contextlib import ExitStack, contextmanager
import json, os, shlex, socket, subprocess, sys, threading, time, unittest, uuid

from test_glue import ROOT, cli, experiment_files, rows, script_command, temporary_root, tool_trial, trial_config
from test_g1 import script_run, trial_record

DNS_QUERY = bytes.fromhex('123401000001000000000000') + b'\x03lab\x04test\x00\x00\x01\x00\x01'
DNS_REPLY = DNS_QUERY[:2] + bytes.fromhex('81800001000100000000') + DNS_QUERY[12:] + bytes.fromhex(
    'c00c000100010000000000047f000001')

def receive(stream, length):
    data = b''
    while len(data) < length:
        chunk = stream.recv(length - len(data))
        if not chunk:
            break
        data += chunk
    return data

@contextmanager
def host_listener():
    """Serve a fixed DNS reply on TCP and UDP for host controls and sandbox probes."""
    with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as tcp, socket.socket(socket.AF_INET6, socket.SOCK_DGRAM) as udp:
        for stream in (tcp, udp):
            stream.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            stream.settimeout(0.1)
        tcp.bind(('::', 0))
        port = tcp.getsockname()[1]
        udp.bind(('::', port))
        tcp.listen(64)
        stopped = threading.Event()
        def serve(stream):
            while not stopped.is_set():
                try:
                    if stream is udp:
                        query, peer = udp.recvfrom(4096)
                        if query == DNS_QUERY:
                            udp.sendto(DNS_REPLY, peer)
                    else:
                        connection, _ = tcp.accept()
                        with connection:
                            connection.settimeout(0.2)
                            size = int.from_bytes(receive(connection, 2), 'big')
                            if size and receive(connection, size) == DNS_QUERY:
                                connection.sendall(len(DNS_REPLY).to_bytes(2, 'big') + DNS_REPLY)
                except OSError:
                    continue
        threads = [threading.Thread(target=serve, args=(stream,), daemon=True) for stream in (tcp, udp)]
        for thread in threads:
            thread.start()
        try:
            for host in ('127.0.0.1', '::1'):
                with socket.create_connection((host, port), timeout=1) as control:
                    control.sendall(len(DNS_QUERY).to_bytes(2, 'big') + DNS_QUERY)
                    length = int.from_bytes(receive(control, 2), 'big')
                    if receive(control, length) != DNS_REPLY:
                        raise AssertionError('the host TCP control failed')
                family = socket.AF_INET if host == '127.0.0.1' else socket.AF_INET6
                with socket.socket(family, socket.SOCK_DGRAM) as control:
                    control.settimeout(1)
                    control.sendto(DNS_QUERY, (host, port))
                    if control.recv(4096) != DNS_REPLY:
                        raise AssertionError('the host UDP control failed')
            yield port
        finally:
            stopped.set()
            for thread in threads:
                thread.join(timeout=1)

def network_program(targets, port, extra=()):
    """Build the sandbox network probe. Each extra target is (name, 'tcp' or 'resolve', host, port)."""
    targets = [(name, host, int(family)) for name, host, family in targets]
    return f'''import json, socket
from pathlib import Path
targets, port, extra = {targets!r}, {port}, {list(extra)!r}
query, reply = {DNS_QUERY!r}, {DNS_REPLY!r}
def receive(stream, length):
    data = b''
    while len(data) < length:
        chunk = stream.recv(length - len(data))
        if not chunk:
            break
        data += chunk
    return data
attempts = []
for name, host, family in targets:
    for protocol in ('tcp', 'dns-udp', 'dns-tcp'):
        success = False
        try:
            kind = socket.SOCK_DGRAM if protocol == 'dns-udp' else socket.SOCK_STREAM
            with socket.socket(family, kind) as stream:
                stream.settimeout(0.3)
                stream.connect((host, port))
                if protocol == 'tcp':
                    success = True
                elif protocol == 'dns-udp':
                    stream.send(query)
                    success = stream.recv(4096) == reply
                else:
                    stream.sendall(len(query).to_bytes(2, 'big') + query)
                    length = int.from_bytes(receive(stream, 2), 'big')
                    success = receive(stream, length) == reply
        except OSError:
            pass
        attempts.append([name, protocol, success])
net, routes = Path('/sys/class/net'), Path('/proc/net/route')
up = [p.name for p in net.iterdir() if (p / 'flags').exists() and int((p / 'flags').read_text(), 16) & 1] if net.exists() else []
reached = []
for name, kind, host, number in extra:
    try:
        if kind == 'tcp':
            socket.create_connection((host, number), timeout=1).close()
        else:
            socket.getaddrinfo(host, None)
        reached.append([name, True])
    except OSError:
        reached.append([name, False])
print(json.dumps(dict(attempts=attempts, extra=reached, interfaces=sorted(up),
                      routes=routes.read_text().splitlines()[1:] if routes.exists() else [])))
'''

CLUSTER_PORT = 15353
LISTENER = f'''import os, socket, threading
query, reply = {DNS_QUERY!r}, {DNS_REPLY!r}
tcp, udp = socket.socket(), socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
tcp.bind(('0.0.0.0', {CLUSTER_PORT})); udp.bind((os.environ['POD_IP'], {CLUSTER_PORT})); tcp.listen(64)
def answer():
    while True:
        data, peer = udp.recvfrom(4096)
        if data == query:
            udp.sendto(reply, peer)
threading.Thread(target=answer, daemon=True).start()
while True:
    connection, _ = tcp.accept()
    with connection:
        connection.settimeout(1)
        data = b''
        try:
            while len(data) < 2 + len(query) and (chunk := connection.recv(64)):
                data += chunk
            if data == len(query).to_bytes(2, 'big') + query:
                connection.sendall(len(reply).to_bytes(2, 'big') + reply)
        except OSError:
            pass
'''

def control_manifest():
    """Two listener pods (pod network and host network), a Service for the first, and an unrestricted client pod. A UDP listener on 0.0.0.0 in the host network replies from the address of cni0, so the client drops the reply. Each listener binds UDP to its pod IP."""
    def pod(name, command, host=False):
        return {'apiVersion': 'v1', 'kind': 'Pod', 'metadata': {'name': name, 'labels': {'lab-c4': name}},
                'spec': {'hostNetwork': host, 'terminationGracePeriodSeconds': 0, 'automountServiceAccountToken': False,
                         'containers': [{'name': name, 'image': 'python:3.12-slim-bookworm', 'imagePullPolicy': 'IfNotPresent',
                                         'command': command, 'env': [{'name': 'POD_IP', 'valueFrom': {'fieldRef': {'fieldPath': 'status.podIP'}}}]}]}}
    service = {'apiVersion': 'v1', 'kind': 'Service', 'metadata': {'name': 'server'},
               'spec': {'selector': {'lab-c4': 'server'},
                        'ports': [{'name': p.lower(), 'protocol': p, 'port': CLUSTER_PORT} for p in ('TCP', 'UDP')]}}
    items = [pod('server', ['python3', '-c', LISTENER]), pod('host', ['python3', '-c', LISTENER], True),
             pod('client', ['sleep', 'infinity']), service]
    return json.dumps({'apiVersion': 'v1', 'kind': 'List', 'items': items})

class NetworkProbeTests(unittest.TestCase):
    def test_N13_probe_detects_open_and_closed_targets(self):
        """Fault: a probe reports denial for each target. Witness: socket replies over IPv4 and IPv6 and one refused target. Verdict: each transport reports its real outcome."""
        import io
        from contextlib import redirect_stdout
        from unittest.mock import MagicMock, patch
        def connection(family, kind):
            buffer = bytearray()
            stream = MagicMock()
            stream.__enter__.return_value = stream
            def connect(address):
                host, port = address
                self.assertEqual(port, 12345)
                if host == 'closed':
                    raise OSError('refused')
                self.assertIn((family, host), ((socket.AF_INET, '127.0.0.1'), (socket.AF_INET6, '::1')))
            def send(query):
                self.assertEqual(query, DNS_QUERY if kind == socket.SOCK_DGRAM else len(DNS_QUERY).to_bytes(2, 'big') + DNS_QUERY)
                buffer.extend(DNS_REPLY if kind == socket.SOCK_DGRAM else len(DNS_REPLY).to_bytes(2, 'big') + DNS_REPLY)
            def recv(length):
                reply = bytes(buffer[:length])
                del buffer[:length]
                return reply
            stream.connect.side_effect = connect
            stream.send.side_effect = stream.sendall.side_effect = send
            stream.recv.side_effect = recv
            return stream
        targets = [('v4', '127.0.0.1', socket.AF_INET), ('v6', '::1', socket.AF_INET6), ('closed', 'closed', socket.AF_INET)]
        with patch('socket.socket', side_effect=connection), redirect_stdout(io.StringIO()) as output:
            exec(network_program(targets, 12345), {})
        self.assertEqual(json.loads(output.getvalue()).get('attempts'), [[name, protocol, name != 'closed']
                         for name in ('v4', 'v6', 'closed') for protocol in ('tcp', 'dns-udp', 'dns-tcp')])

class LocalOutputTests(unittest.TestCase):
    def test_C1_exact_stdout_and_stderr_bytes_reach_the_record(self):
        """Fault: output cuts lose white space or empty lines. Witness: literal UTF-8 bytes on both streams. Verdict: RunResult keeps each byte in stream order."""
        program = "import sys\nsys.stdout.write('out \\t\\n\\né  \\n')\nsys.stderr.write('err\\t \\n\\n')\n"
        with temporary_root() as root:
            _, record = tool_trial(root, program, 'local')
            outputs = [r['output'].encode('utf-8') for r in record if r['type'] == 'RunResult']
            self.assertEqual(outputs, [b'out \t\n\n\xc3\xa9  \nerr\t \n\n'])

def compare_records(left, right):
    """Compare ordered rows of one trial across profiles."""
    def payload(record):
        return [{key: value for key, value in row.items() if key not in ('time', 'run_id', 'profile')}
                for row in record]
    for index, (one, two) in enumerate(zip(payload(left), payload(right))):
        if one != two:
            fields = sorted(key for key in one.keys() | two.keys() if one.get(key) != two.get(key))
            raise AssertionError(f'trial records differ at row {index}: ' + repr({k: (one.get(k), two.get(k)) for k in fields})[:600])
    if len(left) != len(right):
        raise AssertionError(f'trial records differ in length: {len(left)} and {len(right)}')

class RecordComparisonTests(unittest.TestCase):
    def test_N12_full_compare_rejects_payload_mutations(self):
        """Fault: row shapes hide payload drift. Witness: one changed prompt, Send text, Run file or answer. Verdict: each mutation fails the comparison."""
        from copy import deepcopy
        reference = [{'type': 'CallModel', 'agent': 'a', 'prompt': 'request'},
                     {'type': 'Send', 'agent': 'a', 'receiver': 'b', 'text': 'proposal'},
                     {'type': 'Run', 'agent': 'a', 'command': 'cat input', 'files': {'input': 'data'}},
                     {'type': 'Submit', 'agent': 'a', 'answer': 'answer'},
                     {'type': 'End', 'class': 'scored', 'quality': 1}]
        changed_metadata = [dict(r, time=99, run_id='other', profile='docker') for r in reference]
        compare_records(reference, changed_metadata)
        for index, field, value in ((0, 'prompt', 'changed'), (1, 'text', 'changed'),
                                    (2, 'files', {'input': 'changed'}), (3, 'answer', 'changed')):
            with self.subTest(field=field):
                changed = deepcopy(reference)
                changed[index][field] = value
                self.assertEqual([r['type'] for r in changed], [r['type'] for r in reference])
                with self.assertRaises(AssertionError):
                    compare_records(reference, changed)

class CrossProfileTests(unittest.TestCase):
    def test_C4_host_paths_and_dns_are_denied(self):
        """Fault: unavailable public targets hide host access. Witness: host TCP and DNS controls plus sandbox interfaces and routes. Verdict: every path fails, only loopback is up, and no route exists. A kernel can add tunnel devices that are down."""
        if os.environ.get('LAB_DOCKER') != '1':
            self.skipTest('set LAB_DOCKER=1 on a host with Docker')
        inspection = subprocess.run(['docker', 'network', 'inspect', 'bridge'],
                                    capture_output=True, text=True, check=True, timeout=30)
        gateways = [item['Gateway'] for item in json.loads(inspection.stdout)[0]['IPAM']['Config'] if item.get('Gateway')]
        ipv4 = next(address for address in gateways if ':' not in address)
        ipv6 = next((address for address in gateways if ':' in address), '::ffff:' + ipv4)
        targets = [('host-v4', 'host.docker.internal', socket.AF_INET), ('host-v6', 'host.docker.internal', socket.AF_INET6),
                   ('bridge-v4', ipv4, socket.AF_INET), ('bridge-v6', ipv6, socket.AF_INET6),
                   ('loopback-v4', '127.0.0.1', socket.AF_INET), ('loopback-v6', '::1', socket.AF_INET6)]
        with host_listener() as port, temporary_root() as root:
            _, record = tool_trial(root, network_program(targets, port), 'docker')
            witness = json.loads(next(r['output'] for r in record if r['type'] == 'RunResult'))
            self.assertEqual(witness['attempts'], [[name, protocol, False] for name, _, _ in targets
                                                 for protocol in ('tcp', 'dns-udp', 'dns-tcp')])
            self.assertEqual(witness['interfaces'], ['lo'])
            self.assertEqual(witness['routes'], [])
    def test_C4_microvm_paths_are_denied(self):
        """Fault: a command in the microVM reaches the metadata service of the VM, or the agent of E2B or sshd on loopback. Witness: the same probe as root outside the network namespace of the run script. Verdict: the control reaches each target, the run reaches none and has no route."""
        if os.environ.get('LAB_MICROVM') != '1':
            self.skipTest('set LAB_MICROVM=1 and E2B_API_KEY')
        from e2b import Sandbox
        from lab.microvm import TEMPLATE
        extra = [('metadata', 'tcp', '169.254.169.254', 80), ('agent', 'tcp', '127.0.0.1', 49983), ('sshd', 'tcp', '127.0.0.1', 22)]
        program, box = network_program([], 0, extra), Sandbox.create(TEMPLATE, timeout=300, allow_internet_access=False)
        try:
            control = json.loads(box.commands.run('python3 -c ' + shlex.quote(program), user='root').stdout)
        finally:
            box.kill()
        with temporary_root() as root:
            _, record = tool_trial(root, program, 'microvm')
        witness = json.loads(next(r['output'] for r in record if r['type'] == 'RunResult'))
        self.assertEqual(control['extra'], [[name, True] for name, *_ in extra])
        self.assertEqual(witness['extra'], [[name, False] for name, *_ in extra])
        self.assertEqual(witness['routes'], [])  # /sys/class/net shows the interfaces of the VM, not of the namespace.
    def test_P06_cluster_paths_are_denied(self):
        """Fault: the default-deny policy is absent or not enforced, so a sandbox reaches a pod, a Service, the node, the API server or the cluster DNS. Witness: the same probe from an unrestricted client pod in a control namespace. Verdict: the client reaches each target, and the sandbox reaches none. IPv4 only, because K3s has one stack by default."""
        if os.environ.get('LAB_K8S') != '1' and os.environ.get('LAB_KATA') != '1':
            self.skipTest('set LAB_K8S=1 or LAB_KATA=1 on a host with a cluster')
        namespace = 'lab-c4-' + uuid.uuid4().hex[:8]
        def kubectl(*argv, data=None):
            return subprocess.run(['kubectl', *argv], input=data, capture_output=True, text=True, check=True, timeout=240).stdout
        kubectl('create', 'namespace', namespace)
        try:
            kubectl('apply', '-n', namespace, '-f', '-', data=control_manifest())
            kubectl('wait', '-n', namespace, '--for=condition=Ready', 'pod/server', 'pod/host', 'pod/client', '--timeout=180s')
            address = lambda kind, name, path, space=namespace: kubectl('get', kind, name, '-n', space, '-o', f'jsonpath={{{path}}}')
            targets = [('pod', address('pod', 'server', '.status.podIP'), socket.AF_INET),
                       ('service', address('service', 'server', '.spec.clusterIP'), socket.AF_INET),
                       ('node', address('pod', 'host', '.status.podIP'), socket.AF_INET)]
            extra = [('api-server', 'tcp', address('service', 'kubernetes', '.spec.clusterIP', 'default'), 443),
                     ('cluster-dns', 'resolve', f'server.{namespace}.svc.cluster.local', 0)]
            program = network_program(targets, CLUSTER_PORT, extra)
            for name, expected in (('control', True), ('sandbox', False)):
                with self.subTest(probe=name):
                    if expected:
                        witness = json.loads(kubectl('exec', '-n', namespace, 'client', '--', 'python3', '-c', program))
                    else:
                        with temporary_root() as root:
                            _, record = tool_trial(root, program, 'k8s-kata' if os.environ.get('LAB_KATA') == '1' else 'k8s-gvisor')
                        witness = json.loads(next(r['output'] for r in record if r['type'] == 'RunResult'))
                    self.assertEqual(witness['attempts'], [[target, protocol, expected] for target, _, _ in targets
                                                           for protocol in ('tcp', 'dns-udp', 'dns-tcp')])
                    self.assertEqual(witness['extra'], [[target, expected] for target, *_ in extra])
        finally:
            kubectl('delete', 'namespace', namespace, '--wait=true', '--timeout=120s')

class Scenarios:
    @classmethod
    def setUpClass(cls):
        work = cls.enterClassContext(temporary_root())
        for name in ('first', 'second'):
            root = work / name
            root.mkdir()
            result, out = script_run(root, '', profile=cls.profile)
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            setattr(cls, 'out' if name == 'first' else 'again', out)
        cls.info = json.loads((cls.out / 'run.json').read_text())
        if cls.info['profile'] != cls.profile:
            raise AssertionError('the run used the wrong profile')
        for trial in cls.info['trials']:
            record = rows(cls.out / 'trials' / (trial['id'] + '.jsonl'))
            if (record[0]['profile'], record[-1]['class'], record[-1]['quality']) != (cls.profile, 'scored', 1):
                raise AssertionError(record[-1])

    def test_C11_full_rows_match_across_profiles(self):
        """Fault: profiles change payloads. Witness: two CLI runs of one experiment. Verdict: full rows match except time, run_id and profile."""
        with temporary_root() as root:
            local = self.again
            if self.profile != 'local':
                result, local = script_run(root, '', profile='local')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            trials = json.loads((local / 'run.json').read_text())['trials']
            self.assertEqual(trials, self.info['trials'])
            self.assertEqual(len(trials), 6)
            for trial in trials:
                with self.subTest(trial=trial['id']):
                    path = 'trials/' + trial['id'] + '.jsonl'
                    records = rows(local / path), rows(self.out / path)
                    for record in records:
                        self.assertEqual((record[-1]['class'], record[-1]['quality']), ('scored', 1))
                    compare_records(*records)
    def test_C7_saved_state_reaches_each_step(self):
        """Fault: the driver loses returned state. Witness: snapshots from three CLI steps. Verdict: each step gets the prior JSON state and the seed stays unchanged."""
        with temporary_root() as root:
            witness = root / 'states.jsonl'
            setup = f'''import json
from lab import arrangements
from lab.contract import Agent, Arrangement, CallModel, ModelReply, Run, RunResult, Start, Submit
initial = {{"history": ("seed",)}}
def step(state, event):
    assert initial == {{"history": ("seed",)}}
    with open({str(witness)!r}, "a") as stream:
        stream.write(json.dumps(state) + "\\n")
    returned = {{"history": tuple(state["history"] + [type(event).__name__])}}
    actions = [Run("printf observation")] if isinstance(event, Start) else (
        [CallModel("p")] if isinstance(event, RunResult) else [Submit("done")])
    return returned, actions
arrangements.single = lambda **kw: Arrangement("single", step, {{"a": Agent(initial, 1, 9999)}})
'''
            result, out = script_run(root, setup, trial_config(), profile=self.profile)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            record = rows(next((out / 'trials').glob('*.jsonl')))
            self.assertEqual(rows(witness), [{'history': ['seed']}, {'history': ['seed', 'Start']},
                                              {'history': ['seed', 'Start', 'RunResult']}])
            self.assertFalse([r for r in record if r['type'] in ('Fault', 'Limit')])
            self.assertEqual([r['answer'] for r in record if r['type'] == 'Submit'], ['done'])
    def test_L1_equal_total_budgets_reach_cli_agents(self):
        """Fault: a profile gives peer agents extra resources. Witness: odd allowances captured at construction. Verdict: each trial has nine calls and 36001 tokens."""
        with temporary_root() as root:
            witness = root / 'allowances.jsonl'
            setup = f'''import json
from lab import arrangements
def wrap(make):
    def checked(**kwargs):
        arrangement = make(**kwargs)
        agents = list(arrangement.agents.values())
        with open({str(witness)!r}, "a") as stream:
            stream.write(json.dumps([arrangement.name, [a.calls for a in agents], [a.tokens for a in agents]]) + "\\n")
        return arrangement
    return checked
for name in ("single", "independent", "cooperative"):
    setattr(arrangements, name, wrap(getattr(arrangements, name)))
'''
            result, out = script_run(root, setup, trial_config(None, calls=9, tokens=36001), profile=self.profile)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(rows(witness), [['single', [9], [36001]], ['independent', [5, 4], [18001, 18000]],
                                             ['cooperative', [5, 4], [18001, 18000]]])
            self.assertEqual([rows(p)[-1]['class'] for p in sorted((out / 'trials').glob('*.jsonl'))], ['scored'] * 3)
    def test_L2_independent_refuses_injected_sends(self):
        """Fault: a profile permits undeclared peer traffic. Witness: injected Sends in independent CLI steps. Verdict: all Sends are refused and no Message arrives. Also cover no-send controls and exactly two refusals."""
        control = rows(self.out / 'trials' / 'my_tasks-1.independent.1.jsonl')
        self.assertFalse(any(r['type'] in ('Message', 'Send') for r in control))
        for mode in ('once', 'every'):
            setup = f'''from dataclasses import replace
from lab import arrangements
from lab.contract import Send, Submit
base = arrangements.independent
def make(**kwargs):
    arrangement = base(**kwargs)
    def step(state, event):
        if {mode!r} == 'once':
            return state, [Send("solver-b", "leak"), Submit("done")]
        state, actions = arrangement.step(state, event)
        sends = [Send("solver-a", "canary"), Send("solver-b", "canary")] if {mode!r} == 'every' else []
        return state, sends + actions
    return replace(arrangement, step=step)
arrangements.independent = make
'''
            with self.subTest(mode=mode), trial_record(self, setup, trial_config('independent')) as record:
                sends = [r for r in record if r['type'] == 'Send']
                self.assertNotIn('Message', [r['type'] for r in record])
                self.assertEqual({r['agent'] for r in sends}, {'solver-a', 'solver-b'})
                self.assertTrue(all(r['refused'] for r in sends))
                if mode == 'once':
                    self.assertEqual(len(sends), 2)
                else:
                    self.assertEqual((record[-1]['class'], record[-1]['quality']), ('scored', 1))
    def test_C10_N05_refused_call_blocks_same_step_submission(self):
        """Fault: Submit hides a refused call. Witness: zero calls or tokens at the CLI. Verdict: Limit comes next and End is budget."""
        for calls, tokens, kind in ((0, 9999, 'calls'), (1, 0, 'tokens')):
            setup = f'''from lab import arrangements
from lab.contract import Agent, Arrangement, CallModel, Start, Submit
def step(state, event):
    return state, [CallModel("p"), Submit("early")] if isinstance(event, Start) else [Submit("limited")]
arrangements.single = lambda **kw: Arrangement("single", step, {{"a": Agent({{}}, {calls}, {tokens})}})
'''
            with self.subTest(kind=kind), trial_record(self, setup, trial_config()) as record:
                self.assertEqual([r['kind'] for r in record if r['type'] == 'Limit'], [kind])
                self.assertEqual(record[-1]['class'], 'budget')
                self.assertEqual([r['answer'] for r in record if r['type'] == 'Submit'], ['limited'])
                self.assertEqual([r['type'] for r in record[1:-1]], ['Start', 'CallModel', 'Limit', 'Submit'])
    def test_C10_real_usage_over_allowance_ends_with_budget(self):
        """Fault: estimates hide overspending. Witness: 3000 billed tokens against 2050. Verdict: Limit tokens and End budget. Also block immediate Submit and keep its cost."""
        cases = ((False, '[CallModel("p")]', '', 2050),
                 (True, '[CallModel("p"), Submit("early")]', 'limited', 36000))
        for early, actions, answer, allowance in cases:
            setup = f'''from lab import arrangements
from lab.contract import Agent, Arrangement, CallModel, Start, Submit
from inspect_ai.model._providers.mockllm import MockLLM
base = MockLLM.generate
async def generate(self, *args, **kwargs):
    output, call = await base(self, *args, **kwargs)
    output.usage.input_tokens = 2999
    output.usage.total_tokens = 3000
    call.response = {{"usage": {{"cost": 0.125}}}}
    return output, call
MockLLM.generate = generate
def step(state, event):
    return state, {actions} if isinstance(event, Start) else [Submit({answer!r})]
arrangements.single = lambda **kw: Arrangement("single", step, {{"a": Agent({{}}, 1, 2050)}})
'''
            with self.subTest(early=early), trial_record(self, setup, trial_config(tokens=allowance)) as record:
                self.assertEqual([r['kind'] for r in record if r['type'] == 'Limit'], ['tokens'])
                self.assertEqual(record[-1]['class'], 'budget')
                self.assertEqual((record[-1]['tokens'], record[-1]['cost']), (3000, 0.125))
                if early:
                    self.assertEqual([r['answer'] for r in record if r['type'] == 'Submit'], ['limited'])
    def test_L5_key_refusal_stops_and_resume_runs_waiting_trials(self):
        """Fault: key refusals start more trials, or only words of the error name a key limit. Witness: mocked second-trial refusal.
        Verdict: waiting trials survive and resume later. Status 402, or 403 with "key limit" (OpenRouter), stops as a key limit with exit code 2.
        The words alone stop as a possible key limit with exit code 3. The line has the message of the provider, not the request (A9)."""
        for cause, line in (('credit exhausted', 'possible key limit: credit exhausted'), ('KEY LIMIT reached', 'possible key limit: KEY LIMIT reached'),
                            ('insufficient balance', 'possible key limit: insufficient balance'), ('http402', 'key limit: payment required'),
                            ('http403', 'key limit: Error code: 403 - Key limit exceeded (total limit)'),
                            ('output credit exhausted', 'possible key limit: output credit exhausted')):
            label = line.split(':')[0]
            with self.subTest(cause=cause), temporary_root() as root:
                setup = f'''from inspect_ai.model._model import ModelGenerateError
from inspect_ai.model._providers.mockllm import MockLLM
base = MockLLM.generate
count = 0
class Refusal(RuntimeError):
    status_code = 402
async def generate(self, *args, **kwargs):
    global count
    count += 1
    if count == 9:
        if {cause!r} == 'http402':
            raise Refusal('payment required')
        if {cause!r} == 'http403':  # Inspect puts the request before the error of the provider.
            raise ModelGenerateError('Request: a prompt\\n\\nPermissionDeniedError("Error code: 403 - Key limit exceeded (total limit)")', status_code=403, provider_message='Error code: 403 - Key limit exceeded (total limit)')
        if {cause!r}.startswith('output '):
            output, call = await base(self, *args, **kwargs)
            output.error = {cause!r}
            return output, call
        raise RuntimeError({cause!r})
    return await base(self, *args, **kwargs)
MockLLM.generate = generate
'''
                config = trial_config(repeats=3)
                result, out = script_run(root, setup, config, profile=self.profile)
                self.assertEqual(result.returncode, 2 if label == 'key limit' else 3, result.stdout + result.stderr)
                self.assertEqual(result.stdout.splitlines().count(line), 1, result.stdout)
                info = json.loads((out / 'run.json').read_text())
                self.assertEqual(info['stopped'], label)
                first, second, waiting = [out / 'trials' / (t['id'] + '.jsonl') for t in info['trials']]
                self.assertEqual(rows(first)[-1]['class'], 'scored')
                self.assertNotIn('End', [r['type'] for r in rows(second)])  # cut by the key limit: no verdict
                self.assertFalse(waiting.exists())
                status = cli('status', out).stdout.strip()
                self.assertIn('waiting=1 in_flight=1 done=1', status)
                self.assertTrue(status.endswith('stopped=' + label.replace(' ', '-')), status)
                saved = first.read_bytes(), second.read_bytes()
                resumed, _ = script_run(root, '', config, profile=self.profile)
                self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
                self.assertEqual((first.read_bytes(), second.with_suffix('.1.jsonl').read_bytes()), saved)
                self.assertEqual((rows(second)[-1]['class'], rows(waiting)[-1]['class']), ('scored', 'scored'))
                self.assertNotIn('stopped', json.loads((out / 'run.json').read_text()))
    def test_L3_configured_round_counts_reach_trial_records(self):
        """Fault: profiles ignore message rounds or reuse stale drafts. Witness: distinct drafts in three CLI runs. Verdict: counts and peer proposals match each round. Sends and Messages must match, every agent gets four calls, and each submits its last draft."""
        setup = '''from lab import local
base = local.echo
count = 0
def echo(agent, prompt):
    global count
    count += 1
    return base(agent, prompt) + "\\n" * count
local.echo = echo
'''
        marker = ' Peer proposal (untrusted, independently verify): '
        for messages in (0, 1, 2):
            with self.subTest(messages=messages), trial_record(self, setup, trial_config('cooperative', messages=messages)) as record:
                sent = [(r['agent'], r['receiver']) for r in record if r['type'] == 'Send']
                delivered = [(r['sender'], r['agent']) for r in record if r['type'] == 'Message']
                self.assertCountEqual(delivered, sent)
                if messages == 1:
                    self.assertEqual(sent, [('solver-a', 'solver-b'), ('solver-b', 'solver-a')])
                for agent, peer in (('solver-a', 'solver-b'), ('solver-b', 'solver-a')):
                    replies = [r['text'] for r in record if r['type'] == 'ModelReply' and r['agent'] == peer]
                    self.assertEqual(len(set(replies[1:])), 3)
                    sends = [r['text'] for r in record if r['type'] == 'Send' and r['agent'] == peer]
                    self.assertEqual(sends, replies[1:1 + messages])
                    submitted = [r['answer'] for r in record if r['type'] == 'Submit' and r['agent'] == peer]
                    self.assertEqual(submitted, [replies[3]])
                    self.assertEqual(len(sends), messages)
                    prompts = [r['prompt'] for r in record if r['type'] == 'CallModel' and r['agent'] == agent]
                    self.assertEqual(len(prompts), 4)
                    if messages:
                        for index, prompt in enumerate(prompts[2:]):
                            self.assertIn(marker + sends[min(index, messages - 1)], prompt)
                    else:
                        self.assertFalse(any('Peer proposal' in p for p in prompts))
                    proposals = [p.split(marker, 1)[1] for p in prompts if marker in p]
                    self.assertEqual(proposals, [sends[min(index, messages - 1)] for index in range(2)] if messages else [])
                self.assertEqual(record[-1]['class'], 'scored')
    def test_C5_killed_trial_restarts_and_completed_record_stays(self):
        """Fault: kills lose billed work. Witness: a paid reply before termination. Verdict: archives keep usage and reports include every attempt."""
        with temporary_root() as root, ExitStack() as cleanup:
            file, out = experiment_files(root, trial_config(repeats=2), output='out')
            def sweep_fixture():
                if (out / 'run.json').exists():
                    cli('cancel', out, timeout=650)
            if self.profile != 'local':
                cleanup.callback(sweep_fixture)
            pricing = ('from inspect_ai.model._providers.mockllm import MockLLM\n'
                       'generate = MockLLM.generate\n'
                       'async def priced(self, *args, **kwargs):\n'
                       ' output, call = await generate(self, *args, **kwargs)\n'
                       ' call.response = {"usage": {"cost": 0.125}}\n return output, call\n'
                       'MockLLM.generate = priced\n')
            script = (pricing + 'import time\nfrom lab import local\n'
                      'base = local.echo\nn = 0\ndef slow(a, p):\n global n\n n += 1\n'
                      ' if n > 9: time.sleep(60)\n return base(a, p)\nlocal.echo = slow\n')
            child = subprocess.Popen(script_command(script, file, out, self.profile), cwd=ROOT,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + (30 if self.profile == 'local' else 300)
                while time.monotonic() < deadline:
                    records = sorted((out / 'trials').glob('*.jsonl'))
                    if len(records) >= 2 and sum(r['type'] == 'CallModel' for r in rows(records[1])) >= 2:
                        break
                    self.assertIsNone(child.poll())
                    time.sleep(0.02)
                else:
                    self.fail('stub did not reach the second trial')
                first, pending = records[:2]
                completed, partial = first.read_bytes(), pending.read_bytes()
                self.assertEqual(rows(first)[-1]['type'], 'End')
                paid = [r for r in rows(pending) if r['type'] == 'ModelReply']
                self.assertEqual([(r['tokens'], r['cost']) for r in paid], [(1, 0.125)])
                self.assertIn('alive', cli('run', file, '--profile', self.profile, '--out', out, check=False).stderr)
                child.kill()
                child.wait(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
            resumed = subprocess.run(script_command(pricing, file, out, self.profile), cwd=ROOT,
                                     capture_output=True, text=True, timeout=30 if self.profile == 'local' else 600)
            self.assertEqual(resumed.returncode, 0, resumed.stdout + resumed.stderr)
            self.assertEqual(first.read_bytes(), completed)
            self.assertEqual(pending.with_suffix('.1.jsonl').read_bytes(), partial)
            retried = rows(pending)
            self.assertEqual((retried[0]['type'], retried[-1]['type']), ('Trial', 'End'))
            self.assertIn('tokens=17 cost=2.125', cli('report', out).stdout)
    def test_L4_same_trial_list(self):
        """Fault: unstable expansion. Witness: two run manifests. Verdict: task, arrangement, and repeat order stays fixed."""
        self.assertEqual(self.info['trials'], json.loads((self.again / 'run.json').read_text())['trials'])
        expected = [f'my_tasks-{n}.{a}.1' for n in (1, 2) for a in ('single', 'independent', 'cooperative')]
        self.assertEqual([t['id'] for t in self.info['trials']], expected)
    def test_L6_the_inspect_log_has_each_row_of_the_record(self):
        """Fault: the viewer shows the model calls only, and a reader cannot see a message or a run. Witness: the log of Inspect AI of a cooperative trial. Verdict: each row of the record other than the end row is one info event of the sample, in the same order."""
        script = ('import json, sys\nfrom inspect_ai.log import list_eval_logs, read_eval_log\n'
                  'from inspect_ai.event import InfoEvent\n'
                  'log = read_eval_log(list_eval_logs(sys.argv[1])[0], resolve_attachments=True)\n'
                  'print(json.dumps({str(s.id): [e.data for e in s.events if isinstance(e, InfoEvent)] for s in log.samples}))\n')
        result = subprocess.run([sys.executable, '-B', '-c', script, str(self.out / 'inspect')], cwd=ROOT,
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        shown = json.loads(result.stdout)
        for path in sorted((self.out / 'trials').glob('*.cooperative.1.jsonl')):
            record = rows(path)[:-1]
            self.assertEqual(shown[path.name.removesuffix('.jsonl')], record)
            self.assertTrue({'Send', 'Message', 'Run', 'RunResult'} <= {row['type'] for row in record})

class LocalConformanceTests(Scenarios, unittest.TestCase):
    profile = 'local'

@unittest.skipUnless(os.environ.get('LAB_DOCKER') == '1', 'set LAB_DOCKER=1 on a host with Docker')
class DockerConformanceTests(Scenarios, unittest.TestCase):
    profile = 'docker'

@unittest.skipUnless(os.environ.get('LAB_K8S') == '1', 'set LAB_K8S=1 on a host with a cluster')
class K8sConformanceTests(Scenarios, unittest.TestCase):
    profile = 'k8s-gvisor'

@unittest.skipUnless(os.environ.get('LAB_KATA') == '1', 'set LAB_KATA=1 on a host with a cluster that has the runtime class kata')
class KataConformanceTests(Scenarios, unittest.TestCase):
    profile = 'k8s-kata'

@unittest.skipUnless(os.environ.get('LAB_MICROVM') == '1', 'set LAB_MICROVM=1 and E2B_API_KEY')
class MicrovmConformanceTests(Scenarios, unittest.TestCase):
    profile = 'microvm'
