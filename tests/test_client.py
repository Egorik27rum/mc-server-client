import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from client import send_action, ssh_args


class ClientTest(unittest.TestCase):
    def test_command_is_passed_through_stdin(self):
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp, "ssh")
            fake.write_text(
                "#!/usr/bin/env sh\n"
                """[ "$1" = -T ] || exit 4
for arg do remote=$arg; done
[ "$remote" = 'bash "$HOME/mc-server/serverctl.sh" command' ] || exit 5
cat
""",
                encoding="utf-8",
            )
            fake.chmod(0o700)
            with patch.dict(os.environ, {"PATH": temp + os.pathsep + os.environ["PATH"]}):
                command = 'say "hi"; $(echo test) & ♫'
                self.assertEqual(send_action("mc-termux", "command", command), command)

    def test_invalid_inputs(self):
        for host in ("", "-oProxyCommand=foo", "two words"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                ssh_args(host, "status")
        for command in ("", "  ", "list\nstop", "say \x1b"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                send_action("mc-termux", "command", command)
