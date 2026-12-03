import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "serverctl.sh"
FAKE_TMUX = """#!/usr/bin/env python
import os
from pathlib import Path
import sys

socket, config, action, *args = sys.argv[2:]
assert socket == "mc-server-client" and config == "-f"
assert action == "/dev/null"
action, *args = args
active = Path("active")
if action == "has-session":
    sys.exit(0 if active.exists() else 1)
if action == "new-session":
    assert not active.exists()
    assert args[-2:] == ["./start.sh", "nogui"]
    active.touch()
    record = "start"
elif action == "send-keys":
    assert args[:4] == ["-t", "=mc-server:", "-l", "--"]
    assert args[5:] == [";", "send-keys", "-t", "=mc-server:", "Enter"]
    record = args[4]
    if record == "stop" and not os.getenv("FAKE_STUCK"):
        active.unlink()
else:
    raise AssertionError(action)
with Path("actions").open("a") as log:
    print(record, file=log)
"""


class ServerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.script = self.directory / SCRIPT.name
        shutil.copyfile(SCRIPT, self.script)
        (self.directory / "start.sh").touch()
        fake = self.directory / "tmux"
        fake.write_text(FAKE_TMUX, encoding="utf-8")
        fake.chmod(0o700)
        self.env = dict(os.environ, PATH=temp.name + os.pathsep + os.environ["PATH"],
                        MC_STOP_TIMEOUT="1")

    def invoke(self, action, command=None, **environment):
        return subprocess.run(
            ["bash", self.script, action], input=command, text=True,
            capture_output=True, env=self.env | environment, timeout=8,
        )

    def recorded(self):
        return (self.directory / "actions").read_text().splitlines()

    def test_lifecycle_and_literal_command(self):
        self.assertEqual(self.invoke("status").stdout.strip(), "stopped")
        self.assertEqual(self.invoke("start").returncode, 0)
        self.assertEqual(self.invoke("status").stdout.strip(), "running")
        self.assertEqual(self.invoke("start").stdout.strip(), "already running")
        command = "say $(touch unexpected); &"
        self.assertEqual(self.invoke("command", command + "\n").returncode, 0)
        self.assertNotEqual(self.invoke("command", "say \x1b\n").returncode, 0)
        self.assertEqual(self.invoke("restart").returncode, 0)
        self.assertEqual(self.invoke("stop").returncode, 0)
        self.assertEqual(self.invoke("status").stdout.strip(), "stopped")
        self.assertFalse((self.directory / "unexpected").exists())
        self.assertEqual(self.recorded(), ["start", command, "stop", "start", "stop"])

    def test_restart_timeout_leaves_server_alone(self):
        self.assertEqual(self.invoke("start").returncode, 0)
        result = self.invoke("restart", FAKE_STUCK="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("timed out", result.stderr)
        self.assertEqual(self.invoke("status").stdout.strip(), "running")
        self.assertEqual(self.recorded(), ["start", "stop"])

    def test_concurrent_starts(self):
        processes = [
            subprocess.Popen(["bash", self.script, "start"], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for _ in range(4)
        ]
        for process in processes:
            output, error = process.communicate(timeout=8)
            self.assertEqual(process.returncode, 0, (output, error))
        self.assertEqual(self.recorded(), ["start"])
