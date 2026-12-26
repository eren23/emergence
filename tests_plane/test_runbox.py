"""Check the process and file boundaries of one local Run."""
import shlex
import tempfile
import time
import unittest
from pathlib import Path

class RunboxTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory(dir=Path.cwd())))

    def run_command(self, command, files=None, task_files=None, limit=10):
        from lab_plane.runbox import run
        return run(command, files or {}, task_files or {}, limit, base_dir=self.base)

    def test_new_directory_with_input_files(self):
        """Fault: runs share files. Witness: two working directories and overlapping inputs.
        Verdict: each run sees both inputs, action files win, and both directories are removed."""
        command = 'pwd -P; test ! -e old && touch old; cat folder/tool arg; exit 7'
        paths = []
        for _ in range(2):
            out, code, timed = self.run_command(command, {'arg': 'action'}, {'folder/tool': 'task ', 'arg': 'old'})
            folder, contents = out.split('\n', 1)
            paths.append(Path(folder))
            self.assertEqual((contents, code, timed), ('task action', 7, False))
        self.assertNotEqual(*paths)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_timeout_kills_background_child(self):
        """Fault: timeout only kills the shell. Witness: a child is ready to write after the deadline.
        Verdict: timeout is reported promptly and the background child never writes."""
        mark = self.base / 'survived'
        target = shlex.quote(str(mark))
        command = f'(printf ready; sleep 1; touch {target}) & wait'
        start = time.monotonic()
        out, code, timed = self.run_command(command, limit=0.3)
        self.assertLess(time.monotonic() - start, 1)
        self.assertEqual((out, code, timed), ('[run timed out: processes killed]\nready', 137, True))
        time.sleep(1)
        self.assertFalse(mark.exists())
        self.assertEqual(list(self.base.iterdir()), [])

    def test_output_bounded_and_stdin_closed(self):
        """Fault: output can grow or interleave, or a child reads the step input.
        Witness: an EOF check followed by oversized stderr then stdout. Verdict: each stream is capped and stdout comes first."""
        command = '''if read -r line; then exit 99; fi
head -c 20000 /dev/zero | tr '\\000' b >&2
head -c 20000 /dev/zero | tr '\\000' a'''
        self.assertEqual(self.run_command(command), ('a' * 16384 + 'b' * 16384, 0, False))

    def test_escape_refused(self):
        """Fault: a file can escape the run directory. Witness: absolute and parent-relative task and action paths.
        Verdict: each raises before launch or leaves files behind."""
        mark = self.base / 'escaped'
        for path in (str(mark), '../escaped', 'nested/../still-refused'):
            for side in ('files', 'task_files'):
                with self.subTest(path=path, side=side), self.assertRaisesRegex(ValueError, 'path'):
                    self.run_command('exit 0', **{side: {path: 'escaped'}})
                self.assertEqual(list(self.base.iterdir()), [])
