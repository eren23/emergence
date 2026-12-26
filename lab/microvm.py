"""Run the sandboxes of the profile microvm as E2B microVMs. The driver needs E2B_API_KEY. No sandbox gets it."""
import base64
import shlex
import uuid

from e2b import AsyncSandbox, CommandExitException, Sandbox, SandboxQuery, TimeoutException
from inspect_ai.util import ExecResult, SandboxEnvironment, sandboxenv
from pydantic import BaseModel, ConfigDict

# The template has the image of the profiles docker and k8s-gvisor. `python -m lab.microvm` builds it one time for the account.
TEMPLATE, IMAGE = 'lab-microvm', 'python:3.12-slim-bookworm'
# As in the profile docker, /work is a new tmpfs of 128 MiB. /tmp is a new tmpfs too, because systemd puts directories in the old one.
# The image lets each user write in /usr/local, /code, /var/tmp and /run/lock (read on 2026-11-22).
# Only the four directories that the run script cleans stay open to the user of a command.
# /tmp and /dev/shm get 64 MiB, so one run cannot fill the memory of the VM (512 MiB) and stop the agent of E2B.
PREPARE = ('mkdir -p /work && mount -t tmpfs -o rw,nosuid,nodev,size=128m,mode=1777 tmpfs /work && '
           'mount -t tmpfs -o rw,nosuid,nodev,size=64m,mode=1777 tmpfs /tmp && mount -o remount,size=64m /dev/shm && '
           'find / /run -xdev -type d -perm -0002 ! -path /tmp ! -path /work -exec chmod o-w {} +')
LIFETIME = 3600  # E2B deletes a sandbox at this age, also the sandbox of a killed driver. The Hobby plan permits 1 hour.
LIMIT = 8  # The Hobby plan permits 10 sandboxes at one time.


class Run(BaseModel):
    """The configuration of the sandbox type. Inspect reads a configuration of type str as a file path."""
    model_config = ConfigDict(frozen=True)  # Inspect uses the configuration as a key.
    run_id: str


@sandboxenv(name='e2b')
class MicroVM(SandboxEnvironment):
    """One E2B sandbox for each trial. Each sandbox has the run ID as the label lab.run."""

    def __init__(self, box):
        self.box = box

    @classmethod
    def config_deserialize(cls, config):
        return Run(**config)

    @classmethod
    def default_concurrency(cls):
        return LIMIT

    @classmethod
    async def sample_init(cls, task_name, config, metadata):
        box = await AsyncSandbox.create(TEMPLATE, timeout=LIFETIME, metadata={'lab.run': config.run_id}, allow_internet_access=False)
        try:
            await box.commands.run(PREPARE, user='root', timeout=60)
        except BaseException:
            await box.kill()
            raise
        return {'default': cls(box)}

    @classmethod
    async def sample_cleanup(cls, task_name, config, environments, interrupted):
        for environment in environments.values():
            await environment.box.kill()

    async def exec(self, cmd, input=None, cwd=None, env=None, user=None, timeout=None, timeout_retry=True, concurrency=True):
        line = shlex.join(cmd)
        data = input.encode() if isinstance(input, str) else input
        encoded = base64.b64encode(data or b'').decode()
        if data is not None and len(encoded) + len(line) <= 100_000:  # The command is one argument. Linux permits 128 KiB.
            line = f"printf %s '{encoded}' | base64 -d | {line}"
        elif data is not None:  # A larger input goes to a file that only root can read. The upload costs one more call (about 0.2 s).
            path = f'/root/.lab-input-{uuid.uuid4().hex}'
            await self.box.files.write(path, data, user='root')
            line = f'{line} < {path}; code=$?; rm -f {path}; exit $code'
        try:
            # As in the profile docker, a command starts in /work. The home of root is closed to the user of a command.
            result = await self.box.commands.run(line, user=user or 'user', cwd=cwd or '/work', envs=env, timeout=timeout or 60)
        except CommandExitException as exc:
            result = exc
        except TimeoutException:
            raise TimeoutError('the microVM did not complete the command in time') from None
        return ExecResult(result.exit_code == 0, result.exit_code, result.stdout, result.stderr)

    async def write_file(self, file, contents, *, user=None):
        await self.box.files.write(file, contents, user=user or 'user')

    async def read_file(self, file, text=True, *, user=None):
        return await self.box.files.read(file, format='text' if text else 'bytes', user=user or 'user')


def boxes(run_id: str) -> list[str]:
    """The sandboxes with the label of the run, on each page. A killed driver leaves its sandboxes until they reach LIFETIME."""
    pages, found = Sandbox.list(query=SandboxQuery(metadata={'lab.run': run_id})), []
    while pages.has_next:
        found += [box.sandbox_id for box in pages.next_items()]
    return found


if __name__ == '__main__':
    from e2b import Template
    print(Template.build(Template().from_image(IMAGE), name=TEMPLATE, cpu_count=2, memory_mb=512))
