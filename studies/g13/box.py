"""Run jobs of logic.py in a container with no network, no key and no files of this computer."""
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

IMAGE, WORKERS = 'emergence-g13:1', 2
LOGIC = (Path(__file__).resolve().parent / 'logic.py').read_text()


def _container(jobs):
    argv = ['docker', 'run', '--rm', '-i', '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '65534:65534',
            '--memory', '1g', '--memory-swap', '1g', '--cpus', '1', '--pids-limit', '64', '--pull', 'never', '--log-driver', 'none', IMAGE, 'python', '-I', '-B', '-u', '-c', LOGIC]
    done = subprocess.run(argv, input=''.join(json.dumps(job) + '\n' for job in jobs), capture_output=True, text=True, timeout=300 + 60 * len(jobs), check=False,
                          env={key: os.environ[key] for key in ('PATH', 'HOME')})
    found = [json.loads(line) for line in done.stdout.splitlines()]
    if done.returncode or len(found) != len(jobs):
        raise RuntimeError(f'the container ran {len(found)} of {len(jobs)} jobs: {done.stderr[-3000:]}')
    return found


def run(jobs, part=25):
    with ThreadPoolExecutor(WORKERS) as pool:
        return [row for rows in pool.map(_container, [jobs[at:at + part] for at in range(0, len(jobs), part)]) for row in rows]
