"""Provide local execution without isolation and an ordered stub model."""
import asyncio
import contextlib
import os
import re
import signal
import sys
import tempfile
import uuid
from pathlib import Path

import psutil

from .contract import RUN_SECONDS
from .drive import Output


async def sandbox(agent, command, files, seconds=None):
    """Run in a fresh directory without isolation and kill the process group at the time limit."""
    with tempfile.TemporaryDirectory(prefix="emergence-") as directory:
        root, mark = Path(directory).resolve(), uuid.uuid4().hex
        for name, text in files.items():
            path = root / name
            if not path.resolve().is_relative_to(root):
                raise ValueError("file path escapes the run directory")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        process = await asyncio.create_subprocess_exec(
            "sh", "-c", command, cwd=root, start_new_session=True,
            # No variable of the driver reaches a command. `python3` is the Python of the driver, as in the sandbox image.
            env={"PATH": os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "/usr/bin:/bin")]),
                 "LAB_RUN": mark},
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, stderr = bytearray(), bytearray()

        async def collect(stream, buffer):
            while chunk := await stream.read(65536):
                buffer.extend(chunk)

        communication = asyncio.gather(process.wait(), collect(process.stdout, stdout), collect(process.stderr, stderr))
        timed_out = done = False
        try:
            try:
                await asyncio.wait_for(asyncio.shield(communication), RUN_SECONDS if seconds is None else seconds)
                done = True
            except TimeoutError:
                timed_out = True
        finally:
            # A descendant can leave the process group with setsid, and its parent can end first. Each process of the command
            # has the variable LAB_RUN, so a scan finds it. The scan takes about 0.1 s, so it runs only if the run did not end normally.
            # ponytail: a process that clears its environment, or that closes its output and outlives a fast parent, stays. The profile local runs trusted code only.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            for child in psutil.process_iter() if not done else ():
                # psutil 7.2.2 on macOS: after sysctl(KERN_PROCARGS2) -> errno 0, environ() returns with an exception set (SystemError).
                with contextlib.suppress(psutil.Error, OSError, SystemError):
                    if child.environ().get("LAB_RUN") == mark:
                        child.kill()
            try:
                await asyncio.wait_for(asyncio.shield(communication), 1)
            except TimeoutError:
                communication.cancel()
                await asyncio.gather(communication, return_exceptions=True)
                process._transport.close()  # Close our pipes without signalling an escaped session.
        output = (stdout + stderr).decode(errors="replace")
        code = process.returncode
        return Output(("[run timed out: processes killed]\n" if timed_out else "") + output,
                      None if code is None else code if code >= 0 else 128 - code, timed_out)


def stub(replies, *, tokens=1):
    """Return replies in order per agent or compute each reply from the agent and prompt."""
    positions = {}

    async def model(agent, prompt, max_tokens):
        if callable(replies):
            text = replies(agent, prompt)
        else:
            index = positions.get(agent, 0)
            positions[agent] = index + 1
            text = replies[index]
        return text, tokens, None

    return model


def echo(agent: str, prompt: str) -> str:
    """A model that asks for the tool and then gives the tool observation as its answer."""
    if " Tool observation: " not in prompt:
        return '{"tool": "numerical", "arguments": {}}'
    return prompt.split(" Tool observation: ", 1)[1].split(". Return only", 1)[0].strip()


NAMING = re.compile(r"pick one word from this list: (\w+), (\w+)\.")  # The first line of a prompt of studies/g7/naming.py.


def majority(_agent: str, prompt: str) -> str:
    """A policy with a known threshold for the naming game of study G7: the word that most of the remembered partners played.
    A tie gives the word that the prompt shows first."""
    shown = NAMING.search(prompt)
    if shown is None:
        raise ValueError("the prompt is not a prompt of the naming game")
    partners = re.findall(r"Partner: (\w+)\.", prompt)
    return max((shown[1], shown[2]), key=partners.count)


def reply(agent: str, prompt: str) -> str:
    """The stub model of an experiment: majority for a prompt of the naming game, else echo."""
    return majority(agent, prompt) if NAMING.search(prompt) else echo(agent, prompt)
